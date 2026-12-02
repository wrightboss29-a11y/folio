# Folio reader pacing update — November 12, 2026

## What changed

- Folio's on-demand publisher reader now uses a bounded, process-local cache for each host's `robots.txt` rules. It honors `Cache-Control: max-age`, `no-cache`, and `no-store`, never caches rules longer than 24 hours, and keeps a short failure cooldown while still failing closed if the rules cannot be confirmed.
- The reader now applies a publisher's `Crawl-delay` or `Request-rate` as the minimum spacing between separate article reads to that host, including redirect destinations. Redirect hops within a single read complete without an artificial wait. Folio retains its existing 30-second minimum.
- Redirect destinations still receive their own `robots.txt` check before their page is fetched. The article reader remains on-demand; no background page crawl was added.
- Updated the README and the continuing goal with the behavior and source references.

## Evidence and limits

- The live Folio app was inspected in Computer on the **Updates** desk: 81 tracked instruments, 342 saved updates in seven days, 201 unread alerts, and 313/364 recent source checks successful. Price data is unavailable and SearXNG needs attention. No changes were made through the UI.
- The change reuses Python 3.11's standard-library `urllib.robotparser`; it adds no dependency and does not fetch article pages in the background.
- Read the existing `tests/test_publisher_reader.py` and `tests/test_article_integration.py` before editing. No tests were added or run. Python AST parsing passed for the two changed backend modules.
- Backend changes require a safe restart of the existing monitor. The current process could not be safely controlled here, so the live service/database remain unchanged and the new cache is not yet active. Computer Management did not open before its app-approval window timed out; Task Manager was open but Windows integrity limited its process details to the Computer helper. Folio was left running, and no process or task was stopped or started.
- Current disk snapshot: C: 6.11 GiB free, D: 2.14 GiB free. Both exceed the requested 1 GiB reserve; available RAM remains unmeasured. Do not load a model without the separate 5 GiB RAM check.

## Public research disclosure

TinyFish fetched the official [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html) and [Python `urllib.robotparser` documentation](https://docs.python.org/3.11/library/urllib.robotparser.html). It also reviewed [Trafilatura 2.3.1 usage](https://trafilatura.readthedocs.io/en/latest/usage-python.html), [download/crawl guidance](https://trafilatura.readthedocs.io/en/latest/downloads.html), and the [Apache-2.0 license](https://github.com/adbar/trafilatura/blob/master/LICENSE). Trafilatura was not installed or adopted because Folio's existing reader already provides bounded extraction and site-rule checks; this change uses only Python's standard library. No private Folio/account data left this PC.

