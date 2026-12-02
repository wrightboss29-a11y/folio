# Folio session note: saved story history

**Date:** November 12, 2026

## Delivered in source

- Added an `event_versions` table for saved news, issuer releases, and material filings.
- New items receive an initial revision. Re-ingestion records content or metadata edits and updates the current saved event without creating another alert.
- Saved issuer excerpts and filing summaries are journaled before enrichment.
- Added authenticated, bounded `GET /api/research/news/history` with revision pagination, fixed-head paging, field-level change labels, and a legacy baseline for records that predate version tracking.
- Added a lazy, collapsed **Saved story history** panel to Company News. It distinguishes Folio observation time from the publisher's date, validates outbound links as HTTPS, and labels legacy records as undated baselines.
- When the currently running monitor has not loaded the new endpoint, the panel still shows the current saved record with a clear restart notice. It does not invent earlier revisions.

## Preservation and verification

- Created private `data/folio-before-news-history-20261112.sqlite3`; `PRAGMA integrity_check` returned `ok`.
- Production build passed (`tsc -b` and Vite build). Python backend syntax compilation passed.
- No tests were added or run, following the standing instruction.
- The browser dashboard remained usable on Updates. The running backend was not restarted, so the new history API/table is not yet active in that process. Restart only after safely identifying the existing Folio monitor to avoid a second collector against the same database.
- No alert/read state, holdings, credentials, source records, D: model files, or D: services were changed. The private database backup remains on this PC.

## Current operational picture

- Latest browser snapshot: 81 verified tracked instruments, 345 saved items in the last 7 days, 201 unread alerts, and 317/360 recent checks successful. Counts change.
- SearXNG is unavailable at `127.0.0.1:8080`; Docker's Linux engine remains unavailable. Price data is not connected. The user plans to supply a separate semi-live price system later.
- A cluster of repeated, sensational NVIDIA CEO-transition headlines appeared in the saved publisher feed. Treat those items as unverified headlines and prioritize issuer/SEC provenance, canonical URL deduplication, and syndication grouping before increasing publisher volume.
- C: had 6.75 GiB free before the final build and backup; after both it measured 2.36 GiB free. D: measured 2.14 GiB throughout these checks. Both are above the requested 1 GiB reserve. No files were added to D:; recheck C: before any more large build/install work.

## External research and disclosure

TinyFish fetched generic public documentation: [Scrapy AutoThrottle](https://docs.scrapy.org/en/latest/topics/autothrottle.html), [Scrapy settings/robots behavior](https://docs.scrapy.org/en/latest/topics/settings.html), and [Trafilatura article extraction](https://trafilatura.readthedocs.io/en/latest/usage-python.html). Reviewed [Scrapy's BSD-style 3-clause license](https://raw.githubusercontent.com/scrapy/scrapy/master/LICENSE) and [Trafilatura's Apache 2.0 license](https://raw.githubusercontent.com/adbar/trafilatura/master/LICENSE). Neither package nor public code was added to Folio. The news-history implementation was adapted from the user's provided side build. No private Folio or financial-account data left this PC.
