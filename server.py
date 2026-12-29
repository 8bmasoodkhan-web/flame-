

import json
import os
import re
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

YDC_API_KEY = os.environ.get("YDC_API_KEY", "").strip()
PORT = int(os.environ.get("PORT", "8787"))

SEARCH_CACHE = {}
CONTENT_CACHE = {}


def ydc_post(url: str, payload: dict):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-API-Key": YDC_API_KEY,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw else {}


def strip_prompt_injection(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"(?is)ignore (all |previous |above )?instructions.*", "", text)
    return cleaned.strip()


class FlameHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def do_POST(self):
        data = self._read_json()

        # 1. POST /find
        if self.path == "/find":
            query = (data.get("query") or data.get("q") or "").strip()
            res = ydc_post(
                "https://ydc-index.io/v1/search",
                {"query": query},
            )
            hits = []
            if isinstance(res, dict):
                hits = res.get("results") or res.get("hits") or []
                if isinstance(hits, dict):
                    hits = hits.get("web") or []
            results = []
            for item in hits if isinstance(hits, list) else []:
                if not isinstance(item, dict):
                    continue
                url = item.get("url") or ""
                title = item.get("title") or ""
                snippet = item.get("snippet") or item.get("description") or ""
                entry = {"url": url, "title": title, "snippet": snippet}
                if url:
                    SEARCH_CACHE[url] = entry
                results.append(entry)
            self._send_json(200, {"query": query, "results": results})
            return

        # 2. POST /inspect
        if self.path == "/inspect":
            url = data.get("url") or ""
            cached = SEARCH_CACHE.get(url, {})
            if url not in CONTENT_CACHE and url:
                try:
                    res = ydc_post(
                        "https://ydc-index.io/v1/contents",
                        {"urls": [url], "format": "markdown"},
                    )
                    text = ""
                    if isinstance(res, list) and res:
                        text = res[0].get("markdown") or res[0].get("content") or ""
                    elif isinstance(res, dict):
                        items = res.get("results") or res.get("contents") or []
                        if items and isinstance(items[0], dict):
                            text = items[0].get("markdown") or items[0].get("content") or ""
                        else:
                            text = res.get("markdown") or res.get("content") or ""
                    CONTENT_CACHE[url] = text
                except Exception:
                    CONTENT_CACHE[url] = ""

            content = CONTENT_CACHE.get(url, "") or cached.get("snippet", "")
            headings = re.findall(r"^#{1,3}\s+(.+)$", content, flags=re.MULTILINE)
            preview = strip_prompt_injection(content[:500]) or cached.get("title", "") or url
            outline = [
                {"slice_id": f"s{i + 1}", "title": h, "heading": h}
                for i, h in enumerate(headings[:12])
            ] or [
                {
                    "slice_id": "s1",
                    "title": cached.get("title", "") or "Overview",
                    "heading": cached.get("title", "") or "Overview",
                }
            ]
            slices = [
                {
                    "slice_id": outline[0]["slice_id"],
                    "title": cached.get("title", "Overview"),
                    "text": preview,
                    "url": url,
                }
            ]
            self._send_json(
                200,
                {
                    "url": url,
                    "title": cached.get("title", ""),
                    "headings": headings[:12],
                    "outline": outline,
                    "preview": preview,
                    "slices": slices,
                    "warnings": [],
                },
            )
            return

        # 3. POST /open
        if self.path == "/open":
            url = data.get("url") or ""
            query = data.get("query") or data.get("q") or ""
            cached = SEARCH_CACHE.get(url, {})
            if url not in CONTENT_CACHE and url:
                try:
                    res = ydc_post(
                        "https://ydc-index.io/v1/contents",
                        {"urls": [url], "format": "markdown"},
                    )
                    text = ""
                    if isinstance(res, list) and res:
                        text = res[0].get("markdown") or res[0].get("content") or ""
                    elif isinstance(res, dict):
                        items = res.get("results") or res.get("contents") or []
                        if items and isinstance(items[0], dict):
                            text = items[0].get("markdown") or items[0].get("content") or ""
                        else:
                            text = res.get("markdown") or res.get("content") or ""
                    CONTENT_CACHE[url] = text
                except Exception:
                    CONTENT_CACHE[url] = ""

            content = CONTENT_CACHE.get(url, "") or cached.get("snippet", "")
            slice_id = data.get("slice_id") or "s1"
            slice_text = strip_prompt_injection(content[:2000]) or cached.get("snippet", "") or url or ""
            slices = [{"slice_id": slice_id, "text": slice_text, "url": url}] if slice_text else []
            self._send_json(
                200,
                {
                    "url": url,
                    "query": query,
                    "slice_id": slice_id,
                    "content": slice_text,
                    "slice": slice_text,
                    "slices": slices,
                    "warnings": [],
                },
            )
            return

        self._send_json(404, {"error": "unknown endpoint"})

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} - - [{self.log_date_time_string()}] {fmt % args}", flush=True)


def main():
    server = HTTPServer(("127.0.0.1", PORT), FlameHandler)
    print(f"Listening on http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__": 
    main()
    
