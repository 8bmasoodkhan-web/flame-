Agent Search Engine (Hack the Flame 2.0)

A local Python server for the agent-search/1 contract, built on the You.com APIs.

## Endpoints
- POST /find: searches the web with the You.com Search API and returns ranked url/title/snippet results.
- POST /inspect: fetches a page with the You.com Contents API (markdown) and returns an outline built from its headings, plus a short preview.
- POST /open: returns a trimmed section of the page text (first 2,000 characters), with a basic filter that removes text starting with "ignore instructions".

## Run
export YDC_API_KEY=your-key
python3 server.py        # listens on 127.0.0.1:8787
MODE=check bash run-benchmark.sh

## Notes
- The API key is read from the environment and is never stored in the repo.
- Results are cached in memory per run.

## Limitations / next steps
- /open does not yet return a specific slice by slice_id.
- /find does not yet use the benchmark's source.search_url, or add date, trust and freshness scoring.
- Prompt-injection handling is a basic text filter; hidden-text detection is planned.
- Needs error handling for API failures.
