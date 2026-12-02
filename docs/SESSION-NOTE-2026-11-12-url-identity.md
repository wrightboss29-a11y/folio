# Folio URL identity and runtime check

**Checked:** November 12, 2026, about 9:26 PM Eastern

## Live state

- The local `/api/health` endpoint returned `{"ok":true,"version":"0.3.0","network":true}` through the browser.
- The authenticated Analysis view loaded from the same monitor and reported Local AI ready, 256 discovery leads, SearXNG in error, GDELT pending a service restart, and 6 monitoring/AI items needing attention. The BLS calendar is paused after HTTP 403. These are the current visible states; they do not prove SearXNG/GDELT recovered.
- The app was returned to News → Company news and left displaying the NVIDIA source-check card and 11-story repeated-headline group. No saved state was edited.
- C: had 7.21 GiB free and D: 2.14 GiB free; both exceed the requested 1 GiB reserve.

## Backend change

`backend/source_url_identity.py` already provided shared normalization for saved source identities: strip fragments and known tracking parameters, lowercase/IDNA-normalize hostnames, drop `www.` and default ports, and preserve query-parameter order. `backend/web_discovery.py` had a separate, narrower implementation that also sorted query parameters, so discovery leads and saved news could assign different identities to the same URL.

The discovery helper now delegates common normalization to `source_url_identity()` and passes its existing extra tracking parameters (`ref` and `source`). Search-result `original_urls` remain untouched. Sorting query parameters was removed from discovery canonicalization so both paths preserve query order. This keeps the code on Python's standard library and the existing Folio helper; no package was installed.

The TypeScript UI from the previous continuation remains in the production bundle. `python -m py_compile` passed for the two changed backend files. No tests were added or run. The Python service was not restarted: although the local health API works, I could not identify the monitor PID through the shell or Task Manager UI, so I did not risk stopping the wrong process or starting a duplicate. The URL identity behavior therefore needs runtime verification after the existing monitor can be safely restarted.

## Public research and privacy

TinyFish fetched the official [w3lib URL documentation](https://w3lib.readthedocs.io/en/latest/w3lib.html) and [BSD-3-Clause license](https://github.com/scrapy/w3lib/blob/master/LICENSE). The docs show that `w3lib.url.canonicalize_url()` sorts query arguments, normalizes percent-encoding, and drops fragments. That was useful as a reference; the package was not adopted because this app already has a standard-library helper and query-order changes could merge URLs that a publisher treats differently. No third-party code or package was copied or installed. Only generic public search terms and public documentation URLs went to TinyFish; no private Folio database, holdings, notes, alerts, credentials, or account information left this PC.

## Next step

Safely identify the existing monitor and make a private database backup before adopting backend changes. Then verify the shared URL identities and migration behavior in the running service, diagnose SearXNG/GDELT, and continue source provenance and syndication grouping. Keep price integration paused until the separate provider is supplied. Continue from [FOLIO-FORWARD-GOAL.md](../../../FOLIO-FORWARD-GOAL.md) and the [usable-now guide](FOLIO-USABLE-NOW.md).
