# Make a copy of Folio for another computer

There are two kinds of copy. Neither one carries your data: no database, holdings, keys, alerts
or saved settings. The new copy starts empty; bring your lists across afterwards with
**Settings > Data & privacy > Move your data**.

| You want | Use | Needs on the other computer |
|---|---|---|
| A normal app with an icon and installer | Installer (below) | Nothing else (it carries its own Python) |
| A folder you can unzip and run, nothing installed | Portable copy (below) | Python 3.11 or newer, a browser |

## Installer (recommended)

1. On GitHub open **Actions > Build desktop installers > Run workflow** (or push a `v*` tag).
2. When it finishes, download `folio-windows-latest` (`.exe`) or `folio-macos-latest` (`.dmg`).
3. Install it. The installers are not code-signed: on Windows press **More info > Run anyway**;
   on a Mac right-click the app and choose **Open** the first time.

Details: [START-WINDOWS.md](../START-WINDOWS.md) and [START-MAC.md](../START-MAC.md).

## Portable copy

Run one of these in the Folio source folder after `pnpm install`. They build the screens, then
call the existing packagers (`scripts/package_folio_mac.py`, `scripts/package_folio_windows.py`).
They never read `data/`.

```sh
pnpm package:portable:mac       # writes ../Folio-Mac-portable.zip
pnpm package:portable:windows   # writes ../Folio-Windows-portable.zip
```

Add `-- --out path/to/name.zip` to choose another file name. An existing file is never
overwritten. Either command runs on Mac, Windows or Linux; it needs Node 22 and Python 3.

### Start the portable copy

- **Mac:** unzip, then double-click **Open Folio.command** in the `Folio` folder (the first time:
  right-click > Open). Data goes to `~/Library/Application Support/Folio`.
- **Windows:** unzip, then double-click `Folio\scripts\Open-Folio-Windows.cmd`. Data goes to the
  `data` folder inside the unzipped `Folio` folder, so keep the folder somewhere you can write to
  (not `Program Files`). It opens in Edge's app window, or your default browser.

Both start one local service on `http://127.0.0.1:8766` (or the next free port of 8767, 8768,
18766) and reuse a Folio service that is already running. Quit the other copy first if you want
this one.

Optional extras (PDF import, second article extractor, Web Push) need
`python -m pip install -r requirements.txt` in that Python.

## What was checked

On Linux (2026-12-14): both commands built the screens and wrote a zip; the zip contents were
checked for the launcher, `backend/server.py` and `dist/index.html`, and for the absence of
`data/` and database files. Not tested here: opening the copies on a real Mac or Windows PC.
