# Folio current usability and source check

**Checked:** November 12, 2026, about 9:14 PM Eastern

## Current app

Folio remains open at `http://127.0.0.1:8766/` on **News → Company news**. The visible screen reports 1,782 saved stories, 201 unread alerts, and **Local AI ready**. It shows one possible-repeat group with 11 matching publisher stories on the loaded page. The current News list is useful for review, but its counts do not mean full-market coverage.

The NVIDIA card displays **Primary-source check** and links to NVIDIA's official [CEO transition announcement](https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition). The check only links a related issuer release or SEC filing already loaded for the same ticker, role, and 72-hour window. It explicitly says the match does not verify the reason in the publisher headline. If no match is loaded, the UI says that is unknown in this view, not that the story is false. A separate generic public-source search and fetch confirmed the official [NVIDIA newsroom release](https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition) and [SEC exhibit](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000082/nvidiaannouncesceotransiti.htm); neither establishes the sensational reason appearing in publisher copies.

Use **Show possible repeats** to inspect the group. Repeated titles and publisher names identify copies for review, not independent corroboration. Open the original article and the official source before relying on an explanation. The **Analyze shown stories** button queues up to 12 eligible items; headline-only stories can be skipped.

## What changed and how it was checked

- Added a local News-card cue that pairs executive-change publisher headlines with a same-ticker, same-role issuer release or SEC filing from the prior 72 hours, when that evidence is already loaded.
- The first repeated item receives the cue so the UI does not duplicate the same official link across a whole publisher cluster. The cue differentiates a loaded match from missing evidence and does not infer motive or truth.
- The direct TypeScript project build (`tsc -b`) and Vite production build completed successfully in the previous implementation pass. The app was reloaded, and the browser visibly showed the repeat group, the **Primary-source check**, the official link, and the limitation text.
- No tests were run, per the standing instruction. No database, tracking, portfolio, alert, read/unread, credential, or service state was changed in this continuation.
- C: had 7.05 GiB free and D: 2.14 GiB free at the latest local check, above the requested 1 GiB reserve.

## Remaining limits and privacy

Price data is not connected; the user plans to provide a separate semi-live provider later. The previous snapshot showed 23 local-AI reviews needing attention, but recheck the live queue and inspect failures individually. SearXNG previously reported an error, GDELT awaited a service restart, and some configured sources had returned HTTP 403 or DNS failures. Recheck them before relying on coverage or changing service state. Backend URL-identity migration, AI consistency validation, and GDELT-worker code still require safe verification against the existing single monitor; do not start a duplicate collector.

TinyFish received only generic public search terms and public NVIDIA/SEC URLs. No private Folio database, holdings, credentials, alerts, notes, or account information left this PC. No third-party code or package was copied or installed for the primary-source UI cue.

## Next priority

First safely establish which monitor process is serving Folio and make a verified database backup before any restart. Then confirm the backend additions are active, improve canonical URL and syndication handling, triage AI failures individually, and restore SearXNG/GDELT only after inspecting existing D: services. Keep price integration paused until the separate provider is supplied. Continue from the reusable [forward goal](../../../FOLIO-FORWARD-GOAL.md) and the [usable-now guide](FOLIO-USABLE-NOW.md).
