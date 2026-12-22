# Folio
Wright's personal stock monitor. React/TypeScript front end (`src/`), Python monitor (`backend/`), Tauri desktop.

## Check your own work
- Front end change: `pnpm run test:frontend`, then `pnpm build`. One screenshot at 1280px and 380px for anything visual.
- Backend change: `python3 -m unittest tests/test_<area>.py`; the full `python3 -m unittest discover -s tests` once at the end.
- Copy or style edit: check only that screen.
- On 2026-12-22 main already failed 1 front-end test and 7 of 431 Python tests. Compare against that; do not count them as yours.

## Never
- Reset, reseed or overwrite holdings, history, schedules, the database or settings. Schema changes are additive.
- Give buy or sell recommendations, or infer holdings.
