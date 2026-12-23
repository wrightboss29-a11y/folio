# Folio for Mac — quick start

This portable build uses the same Folio interface and monitor as Windows. It
starts a local monitor and stores new Mac data under
`~/Library/Application Support/Folio`. It does not need or read the Windows
D: drive. It does not include your Windows database, saved credentials, or
model files.

## Start Folio

1. Install [Python 3.11 or newer for Mac](https://www.python.org/downloads/macos/)
   if you don't already have it. With the python.org installer, run its
   **Install Certificates.command** after installation so secure feeds work.
2. Unzip Folio on the Mac and open **Open Folio.command** inside the Folio
   folder. In a source checkout, the launcher lives in `scripts/`.
3. Keep the Folio folder where you can reopen it. No build tools, Windows
   drive, or Windows service are needed for the local portable build.

The launcher starts one local monitor, waits for its health check, then opens
Folio. It prefers a standalone Chrome or Edge window when one is installed;
otherwise it opens the default browser. The local address is
`http://127.0.0.1:8766`.
The Market Screen opens separately, and its company panel links to that
company's news, earnings releases, transcripts and financials. Bell alerts
can be marked read there and update the same inbox as the dashboard.

The app reuses a monitor already listening on that port. If another Folio
copy is running, quit its monitor before switching builds. If startup
fails, check `service-launch.log` in the Folio data folder.

## Install the Mac app (.dmg)

The `.dmg` comes from the **Build desktop installers** run on GitHub (Actions, then the `folio-macos-latest`
artifact). It is for Apple Silicon and Intel Macs and is **not notarized**.

1. Install [Python 3.11 or newer](https://www.python.org/downloads/macos/) first. The app does not bundle
   Python; it starts its local monitor with yours. Without it Folio shows "Install Python 3.11 or newer for Mac".
2. Open the `.dmg` and drag **Folio** into **Applications**. Open it from there, not from the disk image.
3. First open: macOS says Folio is from an unidentified developer. Control-click (right-click) **Folio** in
   Applications, choose **Open**, then **Open** again. Or go to **System Settings > Privacy & Security**, scroll
   down and press **Open Anyway**. If macOS says the app is "damaged", run
   `xattr -dr com.apple.quarantine /Applications/Folio.app` in Terminal once.
4. Notifications: in Folio open **Settings > Desktop notifications**, press **Turn on desktop notifications**,
   then **Send test notification**. If nothing appears, open **System Settings > Notifications > Folio** and
   allow it, and check **Focus** in Control Centre. The test says only that the notification was handed to macOS,
   because macOS does not let an app confirm it was seen.
5. The menu-bar icon shows the unread alert count. **Quit Folio** there closes the window but leaves the local
   monitor running on port 8766 so alerts keep arriving. To stop it, quit the `python` process in Activity
   Monitor. Logs: `~/Library/Application Support/Folio/service-launch.log`; app crashes:
   `~/Library/Logs/com.wright.folio/`.

Not tested on a real Mac in this repository's checks: the dmg itself, the first-open steps above and macOS
notification delivery. Signing and notarization need Apple credentials.

## Local AI and shared data

This source package does not install a Mac model. News, filings, calendars,
and other monitor features can run without one; local AI analysis needs a
Mac-compatible model runtime and model configured separately.

Semi-live price history and trade-interval reviews need an Alpaca market-data
connection configured privately in Settings → Market data. IEX observations
cover one exchange and may not match consolidated market prices. Without a
connection, Folio still opens and its news, filings, and other saved research
remain available.

**Latest prices** appears in Overview and Watchlists. It shows the provider,
the observation time, and the delay when applicable. Open a company to see
its saved intraday samples or set a price alert. Portfolio can model a uniform
drop across priced holdings, and Financials shows margins for periods with
matching SEC facts.

The Mac starts a separate local database. For one shared portfolio across
Mac and Windows, use the private Windows service address from Settings →
Connections and keep that service computer awake. Do not copy the private
Windows database or credentials into a shared source archive.

The source also seeds NVIDIA's official Developer Blog as a research feed.
NVIDIA's RSS directory limits individual use to information-only,
non-commercial purposes. Keep the feed and its content in this private
personal app; do not redistribute it. General feed matches are research
context and do not trigger issuer alerts.

## Build the native desktop client

From the full source checkout on a Mac, build the Tauri client with
Node.js 22, pnpm 10, Rust stable, Python 3.11+, and the macOS developer
tools. Run `pnpm install --frozen-lockfile`, then
`pnpm desktop:build --bundles app,dmg`. The Mac build includes the same
frontend and monitor as the portable build. It starts or reuses the local
monitor and uses the same Mac data folder. The Mac CI job builds a universal
installer for Apple Silicon and Intel. Code signing and notarization require
Apple credentials. The portable ZIP contains the runnable files for the
browser version.

If you need PDF import, the secondary article extractor, or Web Push, create
a local Python environment and install the optional packages. Folio detects
this environment on startup:

```sh
FOLIO_DATA="$HOME/Library/Application Support/Folio"
python3 -m venv "$FOLIO_DATA/.venv"
"$FOLIO_DATA/.venv/bin/python" -m pip install -r requirements.txt
```


## Company news reading

The News page offers **Read article** on saved stories. It opens the in-app reader, requests the public page, expands all text Folio captured, and labels its source, word count, capture limit, and completeness. **Refresh text from publisher** can re-read an existing page capture; if access is blocked, the saved copy remains available. If the page is unavailable, Folio shows publisher-supplied RSS/Atom text when available and labels it as a possible excerpt. A saved extraction version makes the next read refresh older cached text after reader improvements. Local-AI analysis remains a separate explicit action. The company detail screen also offers saved stories and a public-text reader.

In **News → Company feed → More filters**, **Publisher page** separates saved page text, recent publisher access blocks, temporary fetch failures, previously read copies that have expired, and stories Folio has not checked recently. Feed text is labeled separately because RSS text may be only an excerpt. A saved Techmeme roundup can resolve to one exact publisher link when its headline match is clear. Folio checks the publisher's public access rules; some stories remain partial or unavailable, and the original publisher link stays available.

When you request public page text, Folio uses its built-in reader first and the Apache-2.0 Trafilatura extractor as a second pass over that same page. Both readers skip publisher modules marked as related stories, related quotes, or recommendations, and keep collecting article paragraphs that follow those modules. The Trafilatura pass uses its documented XPath-pruning option for related-content and quote-widget classes. This can clean up some page layouts; it does not log in, fetch extra links, or bypass a publisher's access rules. Folio also considers longer public articleBody metadata when it closely matches the visible story and keeps pages marked isAccessibleForFree=false blocked. See [Schema.org Article](https://schema.org/articleBody) and its [free-access flag](https://schema.org/isAccessibleForFree). The result may still be incomplete, and News shows the publisher status and original link.


Company profile news now groups publisher stories whose headlines name the tracked company first. Saved stories where the company appears only in the excerpt sit under a collapsed context section. Long saved excerpts have a short preview and can be expanded; full publisher text and local-AI review are separate opt-in actions.

## Current company detail layout

The company detail screen keeps optional technical readings collapsed until you open them. Sampled IEX trade history is also deferred until selected. The price chart, tracking notes, recent company stories, and editing actions remain on the main view.
