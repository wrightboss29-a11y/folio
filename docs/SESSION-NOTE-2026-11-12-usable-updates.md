# Latest live usability check — November 12, 2026

Opened `http://127.0.0.1:8766/` in the browser and left Folio on **Updates**, the practical overview for the current build. The rendered desk showed 81 verified tracked instruments, 346 saved updates in the prior 7 days, 201 unread alerts, and 316 of 359 recent source checks successful. Company news contains 1,772 saved items. Local AI is ready on `llama3.2:3b`.

The screen marks price data missing and says the current IEX setup needs an Alpaca market-data key. The user plans to supply a different semi-live price system later. SearXNG background discovery is unavailable at `127.0.0.1:8080`; the app reports its last success on Nov 9. The Docker CLI could not connect to its Linux engine pipe, and launching Docker Desktop did not produce a targetable window. No container, volume, image, or database changes were made, and nothing was pulled, reset, or pruned. Qdrant and LM Studio were not rechecked in this live usability check.

At the latest disk check C: had 6.71 GiB free and D: 2.14 GiB free, above the 1 GiB minimums. No RAM measurement was obtained. The existing 5 GiB available-RAM gate remains in effect before loading a model. The desktop shortcut `C:\Users\Wright Kigame\Desktop\Folio Market Desk.lnk` is present. The live browser view is on Updates; no saved content, alert read state, or source configuration was changed.

This check used only the local Folio UI and local Docker CLI status; no external endpoint, public code, or package was consulted or added. The long-term copyable work order is [FOLIO-FORWARD-GOAL.md](../../../FOLIO-FORWARD-GOAL.md).

# Folio usable-build update — November 12, 2026

## Delivered

The main app includes a lazy-loaded **Updates** desk at `?view=updates`. It brings saved company news and SEC filings, dated daily price changes when available, unread alerts, upcoming confirmed events, and connector health into one screen. It has 24-hour/7-day/30-day windows, source-type filters, search, source links, refresh, and direct paths to News, Alerts, Events, and price settings. Company shortcuts open News filtered to that ticker.

The Company news archive now has **Follow this story across sources**. It uses the matching approach from the user-supplied side build to show a possible event timeline and candidate same-ticker coverage from other publishers. It only reads saved stories/filings, excludes canonical URL duplicates from the timeline and same-domain items from the cross-publisher list, and labels matching as text/time discovery rather than verification or independent corroboration. A dedicated API route was added without changing the existing local semantic-search route. The current running service can use the feature through a client fallback to its existing paged archive API; no service restart was needed.

Local AI output now explains beside the inference section that citations identify supplied evidence but do not independently confirm the AI's explanation. Future company-news prompts also tell the model not to infer personal motives, internal conflict, wrongdoing, or causes from leadership changes, allegations, investigations, or resignations unless the cited source explicitly states them. Saved analysis remains unchanged.

## Current live view observed

The latest browser check showed **81 active verified instruments**, **1,772 saved company-news items**, **201 unread alerts**, and **22 local-AI jobs needing attention with none active**. Folio reported **Local AI ready** using `llama3.2:3b`. The coverage radar marked company news, SEC, earnings calendar, and several macro/topic areas partial; prices, options, analyst changes, Google Trends, 13F, X Following, and longer-term results context were missing. Six source entries were visibly paused after HTTP 403. Recheck changing counts and last-attempt times before acting. No alerts, article records, or read state were modified.

The NVDA leadership transition is confirmed by [NVIDIA's Nov 12 newsroom release](https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition) and the matching [SEC-filed 8-K exhibit](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000082/nvidiaannouncesceotransiti.htm). NVIDIA's [Nov 8 board statement](https://nvidianews.nvidia.com/news/statement-from-nvidia-board-of-directors) predates the transition, so it is not contradictory evidence. The current saved local-AI result's phrase “internal power struggles” is unsupported by the cited release; the release does not state a reason. The UI now makes the general source/inference distinction explicit, and future prompts forbid unsupported motive claims. The old result was not rewritten or requeued.

C: had **7.09 GiB** free and D: **2.14 GiB** free after the final build, above the user's 1 GiB reserve. The app is open in the browser at News → Company news. Opening the new panel on the NVIDIA transition showed the event timeline and saved publisher matches. Prices are still not connected. D: Docker/Qdrant/SearXNG service health was not rechecked in this session.

## Verification

`npm run build` succeeded; the lazy related-coverage chunk is 8.89 kB (3.56 kB gzip). Python syntax compilation passed for the changed backend files. The live archive and panel were checked in the browser. Tests were not run. The first `pnpm build` attempt failed before compilation because pnpm could not resolve the workspace path; `npm run build` with the already installed project toolchain succeeded. No app service was restarted.

## Public research and code provenance

This session used TinyFish to read public [feedparser docs](https://feedparser.readthedocs.io/en/latest/), [Scrapy settings docs](https://docs.scrapy.org/en/latest/topics/settings.html), NVIDIA newsroom pages, and the SEC exhibit above. Search/fetch requests contained only public URLs and generic verification terms. No Folio database, holdings, credentials, or private user information was sent to TinyFish. The matching code was adapted from the user-supplied side build; no third-party code was fetched/copied, and no package, public endpoint, or service was installed or connected to Folio. Prior public research also identified the [RSSHub AGPL-3.0-or-later license](https://github.com/DIYgod/RSSHub/blob/master/LICENSE); treat that as a research note, not an adopted dependency.

## Next

First review the 201 unread-alert backlog without marking items read automatically, and triage the 22 AI errors individually. Then inspect current source freshness and the existing D: service state without resetting containers or exceeding either 1 GiB reserve. Continue story-level provenance, event/source revision history, and controlled RSS/search discovery. Integrate the user's separate semi-live price system only when supplied. Copyable work order: [FOLIO-FORWARD-GOAL.md](../../../FOLIO-FORWARD-GOAL.md).
