# Folio current usability note — November 12, 2026

## Current state

- The existing browser tab is at `http://127.0.0.1:8765/?view=analysis&tab=source-reader`.
- The updated backend is running in a persistent foreground session on `127.0.0.1:8765`; it printed `Folio is ready at http://127.0.0.1:8765`.
- The local Llama.cpp log reports the configured D: `Llama-3.2-3B-Instruct-Q4_K_M.gguf` loaded and listening on `127.0.0.1:1235`. The launcher retains the 5 GiB available-RAM gate; the configured free-space reserve is 1 GiB.
- After the backup C: had 2.31 GiB free; at the latest recheck C: had 2.05 GiB and D: 2.14 GiB free. Both still exceed the 1 GiB floor; C: has only about 1 GiB of headroom, so avoid large builds/installations without rechecking.
- The `event_versions` table is present, but had zero revision rows at the last local read. Existing stories can show a current-item baseline; later source ingestion should populate revision history.
- A fresh private backup at `data/folio-before-usability-20261112.sqlite3` passed `PRAGMA integrity_check` (`ok`).

## Verification limits

The supported Windows launcher was attempted first, but this environment cleaned up its detached child when the launcher shell exited. The backend was then started directly in a persistent foreground session using the same loopback service entry point and existing data directory. This environment blocks loopback HTTP health checks from its shell. The foreground server startup message confirms it started; an HTTP response and the rendered history panel were not independently checked from this shell. Do not launch a second collector while a healthy service is already running. Use the existing desktop shortcut for a future normal launch.

No tests were run, and no source code was changed in this continuation. The production build and backend syntax check passed in the preceding build step. Starting Folio may resume its configured public SEC, issuer, and publisher-feed requests. No private Folio database, holdings, quantities, credentials, notes, or alerts were sent to TinyFish or another public service. TinyFish received only generic public searches; no package or third-party code was added.

## Main remaining gaps

1. Verify saved story history in the live browser and confirm that future source updates create revisions without duplicate alerts or read-state changes.
2. Continue source provenance and safe near-duplicate/syndication grouping before increasing news volume. Treat repeated headlines as discovery leads, not independent confirmation.
3. Diagnose the existing SearXNG/Docker service without resetting, pruning, or pulling images; retain the 1 GiB C:/D: floor.
4. Keep price integration pending until the user supplies the separate semi-live source.

The complete copyable work order is [FOLIO-FORWARD-GOAL.md](../../../FOLIO-FORWARD-GOAL.md).
