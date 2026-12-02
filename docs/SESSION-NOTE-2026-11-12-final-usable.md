# Folio usable-build handoff — November 12, 2026

## Current working app

- Folio is open at `http://127.0.0.1:8766/` on the **Updates** desk. It shows 81 tracked companies, 343 updates in the last seven days, 201 unread alerts, and 313 of 364 recent source checks successful. The News screen showed **Local AI ready**, 1,777 saved stories, and 201 unread alerts. The unread count is preserved; no bulk read-state changes were made.
- The first loaded page groups 10 near-identical NVDA publisher headlines under **Possible repeated headlines** and lists the publisher names. The repeat filter is available. This is an exact title clue from loaded items, not confirmation or independent reporting.
- The legacy NVIDIA transition analysis now shows a warning that one generated cause claim was hidden because the same review says the source did not disclose the reason. The saved AI output is unchanged. This warning and repeat panel were visible in the live browser after the latest reload.
- The user can continue using News, Analysis, Company news source reader, Updates, and the other existing Folio sections. For an overview of practical next actions, use **Updates**.

## Changes made in this continuation

- Added the live Company news repeat grouping and filter, plus the display guard for unsupported causal claims.
- Added backend AI validation and prompt guidance so a future analysis cannot simultaneously claim a cause and say that the source did not disclose it. This backend code has not taken effect in the running monitor until a safe restart.
- Integrated the side build's persistent canonical source-URL identity index into the main backend. It adds a one-time migration/backfill and returns a count for saved stories with the same normalized link. The live database has not been migrated: a read-only check found no `event_url_identities` table. The UI remains compatible while this field is absent.
- Added a separate GDELT DOC API background discovery worker to complement SearXNG. It rotates one verified ticker/company-name or generic-theme query every 15 minutes, requests up to eight results from a three-day window, and stores only bounded candidate leads. It does not fetch story pages, create saved news or alerts, or queue AI. GDELT `seendate` stays separate from publisher time. The UI labels results as leads and falls back to **pending service restart** if the active API lacks the new fields.
- Created private backup `data/folio-before-url-identity-20261112.sqlite3` before the migration code was written; SQLite integrity check returned `ok`.
- Frontend production build succeeded with `npm run build`. Python AST parsing passed for `backend/store.py`, `backend/research/engine.py`, `backend/research/ai.py`, `backend/web_discovery.py`, and `backend/providers.py` after the edits. No tests were run.

## Runtime, storage, and limitations

- The existing app had previously returned `/api/health` with `ok:true`, version `0.3.0`, and `network:true`; the live News screen remains loaded and reports Local AI ready. Do not start another collector against the same database.
- Current disk check after the latest build: C: 6.13 GiB free and D: 2.14 GiB free. Both exceed the requested 1 GiB reserve. D: is connected. Keep the existing 5 GiB available-RAM gate before loading any model.
- The backend URL-identity migration, AI consistency validator, and GDELT worker are source changes only until the existing monitor is safely restarted. The sandbox cannot inspect or control the current monitor process; a restart could not be safely verified here. The live SQLite database was not modified, and the GDELT status table has not yet been created by the running service.
- Docker Desktop is stopped and its Linux engine pipe is absent. Launch attempts did not expose a usable window, and service-manager inspection is denied in this environment. No image was pulled, container reset, data removed, or second collector started. SearXNG at `127.0.0.1:8080` is unavailable; its last success was reported on Nov 9.
- Price data remains unavailable, pending the user's separate semi-live price system. Publisher headlines are delayed/incomplete. Analyst changes, options, Google Trends, X, and other coverage areas remain partial or missing. No missing data source is described as complete.

## Public research and privacy

TinyFish was used for public documentation: [SearXNG Search API](https://docs.searxng.org/dev/search_api.html), [Scrapy AutoThrottle](https://docs.scrapy.org/en/latest/topics/autothrottle.html), [Scrapy settings](https://docs.scrapy.org/en/latest/topics/settings.html), the [RSSHub license](https://github.com/DIYgod/RSSHub/blob/master/LICENSE), and the official [GDELT DOC API overview](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) and [API updates](https://blog.gdeltproject.org/updates-doc-2-0-api/). The public GDELT endpoint was queried with generic `NVIDIA` to confirm its live JSON response shape; translated/noisy items reinforced keeping results lead-only. SearXNG sends search terms to its configured upstream engines. RSSHub's upstream license is AGPL-3.0. No package or third-party source code was installed or copied. Only generic queries and public URLs were sent to TinyFish/GDELT; no private Folio database, holdings, credentials, alerts, notes, or account data left this PC.

## Best next work

1. Safely restart the existing monitor once process ownership is visible, then verify it serves the new backend and migrates the private DB. Confirm the identity counts, story history route, and AI contradiction validation without changing alert/read state.
2. Improve story trust: canonical URL and syndication clues, primary-source cross-checks, clear provenance, and “needs verification” labels. Do not treat repeated headlines as corroboration.
3. Restore or diagnose the existing D: Docker/SearXNG setup without pruning, resetting, or pulling large images before checking disk/RAM. Keep all searches generic and local-private data local.
4. Continue triaging the unread backlog with filters; inspect the local-AI queue and failures individually. Never bulk-mark alerts read or blindly retry sources.
5. Integrate the user's future semi-live price provider through Folio's existing provider boundary, preserving timestamps and delay labels.

The continuing, copyable implementation goal is [FOLIO-FORWARD-GOAL.md](../../../FOLIO-FORWARD-GOAL.md).
