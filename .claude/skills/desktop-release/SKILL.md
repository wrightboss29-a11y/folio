---
name: desktop-release
description: Build the Folio Claude desktop-app bundle (claude-desktop/pub), check it, and republish the artifact only after Wright approves. Works on macOS, Windows and Linux.
disable-model-invocation: true
argument-hint: "[publish]"
---

# Folio desktop release

## 1. Verify first

Run `/verify-folio` (or `node .claude/skills/verify-folio/scripts/verify.mjs`). Do not build
a release from a tree whose tests or UI audit fail; report the failure instead.

## 2. Build

```bash
node claude-desktop/build.mjs
```

(`bash claude-desktop/build.sh` does the same on macOS/Linux.) Both run the bundle check at the
end, so a non-zero exit means either the build or the check failed. Report the real exit code.

## 3. Check the bundle

The build already ran this; run it again on its own to report the result, or after any change
to `pub/`:

```bash
node claude-desktop/check-bundle.mjs          # add --json for machine-readable output
```

It asserts, and prints one `ok`/`FAIL` line for each:

- `pub/index.html` has `claude-artifacts-manifest` (full-access), loads `folio-claude.js`, has no
  leftover Vite module script, and its app script and stylesheet exist.
- `pub/folio-src/manifest.json` lists `backend/server.py` and `requirements.txt`, every listed
  file exists as `.py.txt`, the `version` hash matches the bundled files, and they match the
  working tree (a stale bundle fails). Note the `version` in your report.
- `pub/folio-claude/bridge.py.txt` exists.
- The CSS in `pub/assets/` has `html[data-theme=dark]` rules and no `invert(`; every lazy script
  chunk it references exists.
- No `data/` folder, `*.sqlite3`, `*.db`, `access-key.txt`, `.env`, credentials file or private
  key anywhere in `pub/`.
- Size: file count and total against one `publish_files` call (256 files, 32 MiB per file, 64 MiB
  in all). Include the size line in your report.

Do not publish a bundle that fails any line.

## 4. Publish (only with approval)

Publishing replaces what Wright opens in the Claude desktop app on both Mac and Windows.
Only continue if the arguments say `publish` **and** Wright confirms in this conversation.

- Target artifact: the slug in `claude-desktop/README.md` (capability `desktop`).
- Call `get_artifact` for the current version, then `list_files`, then `publish_files` in
  patch mode with every file under `claude-desktop/pub` (`as` = its path inside `pub/`).
- `.py` files are already served as `.py.txt`; keep it that way.
- Report the new version id and the artifact link.

## 5. Native installers (optional)

The Tauri `.dmg`/`.app` and Windows `.exe` installers are built by GitHub Actions
(`.github/workflows/desktop.yml`) when a `v*` tag is pushed or the workflow is run by hand.
Do not push tags without Wright's explicit OK.
