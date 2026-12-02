# Folio next-stage goal

**Updated:** November 14, 2026, 9:31 PM Eastern.

The copyable full goal is in [FOLIO-FORWARD-GOAL.md](../../../FOLIO-FORWARD-GOAL.md). The persistent Folio goal in this chat remains active; continue it rather than creating a duplicate.

## Usable state now

Folio is running at http://127.0.0.1:8766/ on Analysis → News Pulse. The production frontend build succeeded this session, and Computer Use confirmed the live dashboard and its current controls. Local AI is reported ready. The saved brief says it reviewed bounded excerpts from 9 of 24 supplied sources. No saved data or source settings were changed.

Latest visible counts: 644 loaded items in the selected 7-day view; 21 tracked-name links / 185 linked items; 45 reviews ready in the filtered view; 23 items need attention in the separate review queue; 257 discovery leads; archive activity for 58 of 81 names. SEC shows 65/65 issuers checked within 10 minutes. Counts reflect saved source activity, not full-market coverage.

C: had 7.40 GiB free and D: had 2.14 GiB free. Keep each above 1 GiB and require 5 GiB available RAM before loading an unloaded model. SearXNG is unavailable; GDELT has an HTTP 429 backoff; BLS and five issuer feeds are paused after HTTP 403. Prices remain disconnected. Last Docker/WSL diagnosis found the Linux engine unavailable; no Docker changes were made this session.

## Next priorities

1. Diagnose Docker Desktop's existing WSL/Linux backend through supported Troubleshoot UI; inspect existing containers and volumes read-only if it returns.
2. Triage the 23 AI failures one at a time from saved evidence/error details.
3. Improve source provenance, dates, revisions/syndication context, excerpt bounds, deduplication explanations and visible coverage gaps.
4. Compare existing feeds/D: systems and collector candidates before adding two independent background paths beyond SearXNG. Preserve 403/429 pauses and resource limits.
5. Connect the separate semi-live price provider when supplied; do not add a duplicate collector.

No new package or public project was installed, copied or connected in this usability pass. Read the copyable goal for privacy, public-code disclosure, licensing, tests and resource requirements.
