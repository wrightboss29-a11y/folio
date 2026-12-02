"""Assemble claude-desktop/pub from the Vite build, the shell, and the backend source (.py served as .py.txt)."""
import hashlib, json, re, shutil
from pathlib import Path
root = Path(__file__).resolve().parents[1]; cd = root / "claude-desktop"; pub = cd / "pub"; dist = cd / ".dist"
shutil.rmtree(pub, ignore_errors=True); pub.mkdir()
shutil.copytree(dist / "assets", pub / "assets")
for f in dist.glob("icon*"): shutil.copy(f, pub)
(pub / "folio-claude").mkdir(); shutil.copy(cd / "folio-claude.js", pub / "folio-claude")
shutil.copy(cd / "bridge.py", pub / "folio-claude" / "bridge.py.txt")
files = sorted(str(p.relative_to(root)).replace("\\", "/") for p in (root / "backend").rglob("*.py") if "__pycache__" not in p.parts) + ["requirements.txt"]
h = hashlib.sha256()
for f in files:
    data = (root / f).read_bytes(); h.update(f.encode()); h.update(data)
    dest = pub / "folio-src" / (f + ".txt"); dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data)
(pub / "folio-src" / "manifest.json").write_text(json.dumps({"version": "0.3.0-" + h.hexdigest()[:10], "files": files}))
html = (dist / "index.html").read_text()
m = re.search(r'<script type="module" crossorigin src="([^"]+)"></script>', html)
html = html.replace(m.group(0), '<script type="application/json" id="claude-artifacts-manifest">{"permissions": ["full-access"]}</script>\n  <script src="./folio-claude/folio-claude.js"></script>\n  <script type="text/plain" id="folio-app" data-src="%s"></script>' % m.group(1))
html = html.replace('<link rel="manifest" href="./manifest.webmanifest"/>', "").replace("<title>Folio — Your market, in focus</title>", "<title>Folio</title>")
(pub / "index.html").write_text(html); print("Built", pub)
