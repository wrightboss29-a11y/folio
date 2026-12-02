/* Folio desktop shell for Claude.
   Runs the real Folio UI inside a Claude desktop-app window and connects it to the
   Folio Python service on this computer through a small stdin/stdout bridge
   (pages cannot fetch 127.0.0.1 directly). */
(() => {
  window.__FOLIO_CLAUDE__ = true;
  const WEB_URL = "https://claude.ai/artifact/RycjYaDW5cFSUj7TVnH8po";
  const PORT = 8766;
  let D = null, child = null, ready = false, seq = 0, plat = "", home = "", sep = "/";
  let paths = {}, cfg = null, info = null;
  const pending = new Map(), waiting = [];

  /* ---------- small helpers ---------- */
  const $ = (s) => document.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const join = (...p) => p.filter(Boolean).join(sep).replace(/[\\/]+/g, sep);
  const q = (p) => (plat === "win32" ? `"${p}"` : `'${String(p).replace(/'/g, "'\\''")}'`);
  function b64(u8) { let s = ""; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); }
  function unb64(s) { const bin = atob(s || ""); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; }

  /* ---------- fetch shim: /api/* goes through the bridge ---------- */
  const realFetch = window.fetch.bind(window);
  function apiPath(u) {
    try {
      const url = new URL(u, location.href);
      const local = url.origin === location.origin || (["127.0.0.1", "localhost"].includes(url.hostname) && String(url.port || "80") === String(PORT));
      return local && url.pathname.startsWith("/api/") ? url.pathname + url.search : null;
    } catch { return null; }
  }
  async function toBytes(body, headers) {
    if (body == null) return null;
    if (typeof body === "string") return new TextEncoder().encode(body);
    if (body instanceof ArrayBuffer) return new Uint8Array(body);
    if (ArrayBuffer.isView(body)) return new Uint8Array(body.buffer, body.byteOffset, body.byteLength);
    const r = new Response(body);
    const ct = r.headers.get("content-type");
    if (ct && !headers["content-type"]) headers["content-type"] = ct;
    return new Uint8Array(await r.arrayBuffer());
  }
  window.fetch = async (input, init = {}) => {
    const req = input instanceof Request ? input : null;
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : req.url;
    const p = apiPath(url);
    if (!p) return realFetch(input, init);
    const method = String(init.method || req?.method || "GET").toUpperCase();
    const headers = {};
    new Headers(init.headers || req?.headers || {}).forEach((v, k) => { headers[k] = v; });
    let body = init.body;
    if (body === undefined && req && method !== "GET" && method !== "HEAD") body = await req.arrayBuffer();
    const bytes = await toBytes(body, headers);
    const res = await send({ m: method, p, h: headers, b: bytes ? b64(bytes) : null, t: 90 }, init.signal || req?.signal);
    const data = [101, 204, 205, 304].includes(res.s) ? null : unb64(res.b);
    return new Response(data, { status: res.s, headers: res.h || [] });
  };
  function send(msg, signal) {
    return new Promise((resolve, reject) => {
      const go = () => {
        if (signal?.aborted) return reject(new DOMException("Aborted", "AbortError"));
        const id = ++seq; pending.set(id, resolve);
        signal?.addEventListener?.("abort", () => { if (pending.delete(id)) reject(new DOMException("Aborted", "AbortError")); }, { once: true });
        child.stdin.write(JSON.stringify({ ...msg, id }) + "\n").catch((e) => { pending.delete(id); reject(e); });
      };
      ready ? go() : waiting.push(go);
    });
  }

  /* ---------- gate UI ---------- */
  const css = `#fc-gate{position:fixed;inset:0;z-index:2000;background:#0f1713;color:#e9efe9;font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;display:grid;place-items:center;padding:24px;overflow:auto}
#fc-gate[hidden]{display:none}
#fc-gate .box{width:min(620px,100%)}#fc-gate h1{font:600 30px/1.1 system-ui;margin:14px 0 6px}#fc-gate p{color:#b9c6bb;margin:8px 0}
#fc-gate .logo{display:flex;align-items:center;gap:10px;font:600 24px system-ui}#fc-gate .logo i{display:grid;place-items:center;width:38px;height:38px;border-radius:10px;background:#b9d7b0;color:#15251a;font:italic 600 24px Georgia,serif}
#fc-gate button,#fc-gate input{font:inherit;min-height:44px;border-radius:9px;border:1px solid #33443a;background:#18231d;color:#e9efe9;padding:0 14px}
#fc-gate button{cursor:pointer}#fc-gate button.pri{background:#b9d7b0;color:#15251a;border-color:#b9d7b0;font-weight:600}#fc-gate button:disabled{opacity:.55}
#fc-gate .card{background:#141f19;border:1px solid #2a3a30;border-radius:12px;padding:16px;margin-top:14px}#fc-gate .row{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}#fc-gate .row input{flex:1 1 260px}
#fc-gate .log{font:12px/1.45 ui-monospace,Menlo,Consolas,monospace;background:#0a110d;border:1px solid #23322a;border-radius:8px;padding:10px;max-height:220px;overflow:auto;white-space:pre-wrap;color:#a9b8ac;margin-top:12px}
#fc-gate .err{color:#ffb4a6}#fc-gate a{color:#b9d7b0}#fc-gate code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;color:#d6e6d4;overflow-wrap:anywhere}
#fc-pill{position:fixed;left:12px;bottom:12px;z-index:1500;font:12px system-ui;background:#141f19;color:#cfe0cf;border:1px solid #2f4236;border-radius:99px;padding:6px 11px;cursor:pointer}
#fc-pill b{display:inline-block;width:8px;height:8px;border-radius:50%;background:#7fd49a;margin-right:6px}#fc-pill.off b{background:#ff8a7a}
#fc-panel{position:fixed;left:12px;bottom:50px;z-index:1500;width:min(380px,calc(100vw - 24px));background:#141f19;color:#e9efe9;border:1px solid #2f4236;border-radius:12px;padding:14px;font:13px/1.5 system-ui;box-shadow:0 10px 30px rgba(0,0,0,.4)}
#fc-panel button{font:inherit;min-height:36px;border-radius:8px;border:1px solid #33443a;background:#18231d;color:#e9efe9;padding:0 10px;cursor:pointer;margin:6px 6px 0 0}#fc-panel code{font-size:12px;overflow-wrap:anywhere;color:#b9c6bb}
html[data-theme="dark"]:not([data-screen="true"]) :is(#fc-pill,#fc-panel,#fc-back,#fc-gate){filter:brightness(.847) hue-rotate(180deg) invert(1.11)}
#fc-back{position:fixed;left:12px;top:12px;z-index:1500;font:13px system-ui;background:#141f19;color:#e9efe9;border:1px solid #2f4236;border-radius:8px;padding:8px 12px;cursor:pointer}`;
  let gate;
  function ensureGate() {
    if (gate) return gate;
    const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
    gate = document.createElement("div"); gate.id = "fc-gate"; gate.setAttribute("role", "dialog"); gate.setAttribute("aria-live", "polite");
    document.body.appendChild(gate); return gate;
  }
  function show(html) { ensureGate().innerHTML = `<div class="box"><div class="logo"><i>f</i><span>folio.</span></div>${html}</div>`; gate.hidden = false; }
  let logLines = [];
  function status(line) { logLines.push(line); const el = $("#fc-log"); if (el) { el.textContent = logLines.slice(-40).join("\n"); el.scrollTop = 1e9; } }

  function showInstall(state) {
    const btn = state === "available" ? `<button class="pri" id="fc-inst">Install Folio as an app</button>` : state === "installed" ? `<button class="pri" id="fc-open">Open the Folio app</button>` : "";
    show(`<h1>Folio runs as a desktop app</h1>
<p>This is your full Folio: it starts the Folio service on your computer and uses your own prices, news, SEC filings, alerts and local AI. Claude installs it as an app with its own window.</p>
${btn ? `<div class="row">${btn}</div>` : `<p>Open this page in the <b>Claude desktop app</b> on your Mac or Windows PC and choose <b>Install as app</b>.</p>`}
<div class="card"><b>On your phone or in a browser?</b><p>Use the lightweight web version, which runs on the Alpha Vantage connector: <a href="${WEB_URL}" target="_blank" rel="noopener">Folio (web)</a>.</p></div>`);
    $("#fc-inst")?.addEventListener("click", () => D.install.request().then((r) => { if (r !== "installed") showInstall(state); }));
    $("#fc-open")?.addEventListener("click", () => D.install.open?.());
  }

  function showPermission(st) {
    show(`<h1>Allow Folio to run on this computer</h1>
<p>Folio needs <b>full access</b> to start its local service (Python), read its own settings, and keep your data in <code>${esc(defaultBase())}</code>. It doesn't upload your data anywhere.</p>
${st === "unavailable" ? `<p class="err">Full access isn't available in this window right now (it may be turned off for your account, or still loading).</p><div class="row"><button id="fc-retry">Try again</button></div>` : `<div class="row"><button class="pri" id="fc-allow">${st === "denied" ? "Open permissions" : "Allow and start Folio"}</button></div>`}`);
    $("#fc-retry")?.addEventListener("click", () => location.reload());
    $("#fc-allow")?.addEventListener("click", async () => {
      try {
        if (st === "denied") { await D.permissions.manage(); }
        else await D.permissions.request(["full-access"]);
      } catch {}
      const now = await D.permissions.state("full-access");
      now === "granted" ? start() : showPermission(now);
    });
  }

  /* ---------- paths, config, python ---------- */
  function defaultBase() {
    if (plat === "darwin") return join(home || "~", "Library", "Application Support", "Folio");
    if (plat === "win32") return join(home || "~", "Folio-Claude");
    return join(home || "~", ".local", "share", "Folio");
  }
  async function readJSON(p) { try { return JSON.parse(await D.fs.readFile(p, "utf8")); } catch { return null; } }
  async function saveCfg() { await D.fs.mkdir(paths.base, { recursive: true }); await D.fs.writeFile(paths.cfg, JSON.stringify(cfg, null, 2), "utf8"); }
  function layout() {
    paths.base = defaultBase();
    paths.cfg = join(paths.base, "claude-app.json");
    paths.managed = join(paths.base, "claude-app");
    paths.log = join(paths.base, "claude-service.log");
    paths.pid = join(paths.base, "claude-service.pid");
  }
  function folderOf() { return cfg?.mode === "existing" ? cfg.folder : paths.managed; }
  function dataOf() { return cfg?.mode === "existing" ? (cfg.data || join(cfg.folder, "data")) : (plat === "darwin" ? paths.base : join(paths.base, "data")); }

  async function tryPython(cmd) {
    try {
      const r = await D.childProcess.exec(`${cmd} -c "import sys;print(sys.version_info>=(3,10));print(sys.executable)"`, { timeout: 20000 });
      const [ok, exe] = r.stdout.trim().split(/\r?\n/);
      return r.code === 0 && ok === "True" && exe ? exe.trim() : null;
    } catch { return null; }
  }
  async function findPython() {
    const c = [];
    if (cfg?.python) c.push(q(cfg.python));
    const f = folderOf(), d = dataOf();
    if (plat === "win32") {
      c.push(q(join(f, ".venv", "Scripts", "python.exe")), q(join(d, ".venv", "Scripts", "python.exe")), "py -3", "python", "python3");
    } else {
      c.push(q(join(d, ".venv", "bin", "python")), q(join(f, ".venv", "bin", "python")), "/opt/homebrew/bin/python3", "/usr/local/bin/python3",
        "/Library/Frameworks/Python.framework/Versions/Current/bin/python3", "python3", "/usr/bin/python3");
    }
    for (const cmd of c) { const exe = await tryPython(cmd); if (exe) return exe; }
    return null;
  }

  /* ---------- managed install: copy Folio's backend from this artifact ---------- */
  async function installCode(force) {
    const man = await (await realFetch("./folio-src/manifest.json")).json();
    if (!force && cfg?.codeVersion === man.version && await D.fs.exists(join(paths.managed, "backend", "server.py"))) return false;
    status(`Copying Folio ${man.version} (${man.files.length} files) to ${paths.managed}`);
    for (const rel of man.files) {
      const text = await (await realFetch("./folio-src/" + rel + ".txt")).text();
      const dest = join(paths.managed, ...rel.split("/"));
      await D.fs.mkdir(dest.slice(0, dest.lastIndexOf(sep)), { recursive: true });
      await D.fs.writeFile(dest, text, "utf8");
    }
    cfg.codeVersion = man.version; await saveCfg(); return true;
  }

  /* ---------- the bridge process ---------- */
  let bridgeCode = null;
  function openBridge(python, startIt) {
    return new Promise(async (resolve) => {
      bridgeCode = bridgeCode || await (await realFetch("./folio-claude/bridge.py.txt")).text();
      const args = ["-u", "-c", bridgeCode, "--port", String(PORT), "--start", startIt ? "1" : "0", "--log", paths.log, "--pidfile", paths.pid];
      if (cfg) args.push("--folder", folderOf(), "--data-dir", dataOf());
      const p = D.childProcess.spawn(python, args, {});
      let buf = "", settled = false;
      const done = (v) => { if (!settled) { settled = true; resolve(v); } };
      p.stdout.on("data", (chunk) => {
        buf += chunk; let i;
        while ((i = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, i); buf = buf.slice(i + 1);
          let m; try { m = JSON.parse(line); } catch { continue; }
          if (m.id != null) { const r = pending.get(m.id); if (r) { pending.delete(m.id); r(m); } continue; }
          if (m.status) status(m.status);
          if (m.ready) { child = p; done(m); }
          if (m.fatal) done(m);
        }
      });
      p.stderr.on("data", (s) => status(String(s).trim()));
      p.on("error", (e) => done({ fatal: "Could not run Python: " + (e?.message || e) }));
      p.on("exit", (code) => {
        done({ fatal: `The bridge exited (code ${code}).` });
        if (child === p) { ready = false; child = null; lost(); }
      });
    });
  }
  async function logTail() { try { const t = await D.fs.readFile(paths.log, "utf8"); return t.split(/\r?\n/).slice(-25).join("\n"); } catch { return ""; } }

  /* ---------- setup screens ---------- */
  function showSetup(python, note) {
    show(`<h1>Set up Folio on this computer</h1>
<p>No Folio service is running on this computer yet. Choose one:</p>
${note ? `<p class="err">${esc(note)}</p>` : ""}
<div class="card"><b>Use my existing Folio folder</b><p>The folder that contains <code>backend</code> and <code>data</code> (for example your <code>stock-monitor</code> checkout). Folio uses that folder's own database and settings, as its launcher does.</p>
<div class="row"><input id="fc-folder" placeholder="${plat === "win32" ? "C:\\Users\\you\\stock-monitor" : "/Users/you/Folio"}" aria-label="Existing Folio folder"><button id="fc-use">Use this folder</button></div></div>
<div class="card"><b>Install Folio here</b><p>Copies Folio's service code to <code>${esc(paths.managed)}</code> and keeps data in <code>${esc(plat === "darwin" ? paths.base : join(paths.base, "data"))}</code>${plat === "darwin" ? " (the same folder the Folio Mac app uses)" : ""}. Your Windows database is not copied.</p>
<div class="row"><button class="pri" id="fc-new">Install and start</button></div></div>
<p style="font-size:13px">Python: <code>${esc(python)}</code></p><div class="log" id="fc-log"></div>`);
    $("#fc-use").onclick = async () => {
      const f = $("#fc-folder").value.trim().replace(/^["']|["']$/g, "");
      if (!f) return;
      const full = f.startsWith("~") ? join(home, f.slice(1)) : f;
      if (!(await D.fs.exists(join(full, "backend", "server.py")))) { showSetup(python, `No backend/server.py inside ${full}.`); return; }
      cfg = { mode: "existing", folder: full }; await saveCfg(); start();
    };
    $("#fc-new").onclick = async (e) => { e.target.disabled = true; cfg = { mode: "managed" }; await saveCfg(); start(); };
  }
  function showNoPython() {
    show(`<h1>Folio needs Python</h1>
<p>Folio's service is written in Python 3.10 or newer, and none was found on this computer.</p>
${plat === "darwin" ? `<p>Install Python 3.11+ from <a href="https://www.python.org/downloads/macos/" target="_blank" rel="noopener">python.org</a>, then run its <b>Install Certificates.command</b> so secure feeds work.</p>` : `<p>Install Python 3.11+ from <a href="https://www.python.org/downloads/windows/" target="_blank" rel="noopener">python.org</a> (tick “Add python.exe to PATH”).</p>`}
<div class="row"><button class="pri" id="fc-retry">I installed it, try again</button></div>`);
    $("#fc-retry").onclick = () => start();
  }
  async function showFatal(msg) {
    const tail = await logTail();
    show(`<h1>Folio couldn't start</h1><p class="err">${esc(msg)}</p>
<div class="row"><button class="pri" id="fc-retry">Try again</button><button id="fc-reset">Change setup</button>${tail ? `<button id="fc-openlog">Open service log</button>` : ""}</div>
<div class="log" id="fc-log">${esc([...logLines.slice(-12), tail && "--- service log ---", tail].filter(Boolean).join("\n"))}</div>`);
    $("#fc-retry").onclick = () => location.reload();
    $("#fc-reset").onclick = async () => { try { await D.fs.rename(paths.cfg, paths.cfg + ".old"); } catch {} location.reload(); };
    $("#fc-openlog")?.addEventListener("click", () => D.shell.openPath(paths.log).catch(() => {}));
  }

  /* ---------- start ---------- */
  async function start() {
    show(`<h1>Starting Folio…</h1><p>Checking for a running Folio service.</p><div class="log" id="fc-log"></div>`);
    status("Looking for Python…");
    try {
      home = await D.os.homedir(); layout();
      cfg = await readJSON(paths.cfg);
      const python = await findPython();
      if (!python) return showNoPython();
      status("Python: " + python);
      let r = await openBridge(python, false);
      if (!r.ready) {
        if (!cfg) return showSetup(python);
        if (cfg.mode === "managed") await installCode(false);
        status(`Starting Folio from ${folderOf()}`);
        r = await openBridge(python, true);
      } else if (cfg?.mode === "managed") {
        const man = await (await realFetch("./folio-src/manifest.json")).json().catch(() => null);
        if (man && man.version !== cfg.codeVersion) info = { update: man.version };
      }
      if (!r.ready) return showFatal(r.fatal || "Unknown error.");
      cfg && !cfg.python && (cfg.python = python, saveCfg().catch(() => {}));
      info = { ...(info || {}), ...r, python };
      launch();
    } catch (e) { showFatal(String(e?.message || e)); }
  }

  function launch() {
    ready = true; waiting.splice(0).forEach((go) => go());
    gate.hidden = true;
    const src = document.getElementById("folio-app")?.dataset.src;
    if (src && !document.querySelector("script[data-folio-main]")) {
      const s = document.createElement("script"); s.type = "module"; s.src = src; s.dataset.folioMain = "1"; document.head.appendChild(s);
    }
    pill();
    if (location.hash === "#market-screen") {
      const b = document.createElement("button"); b.id = "fc-back"; b.textContent = "← Back to Folio";
      b.onclick = () => { history.replaceState(null, "", location.pathname); location.reload(); };
      document.body.appendChild(b);
    }
  }
  function pill() {
    let p = $("#fc-pill");
    if (!p) { p = document.createElement("button"); p.id = "fc-pill"; p.type = "button"; document.body.appendChild(p); p.onclick = togglePanel; }
    p.className = ready ? "" : "off";
    p.innerHTML = `<b></b>${ready ? "Folio service" : "Service offline"}${info?.update ? " · update ready" : ""}`;
  }
  function togglePanel() {
    const old = $("#fc-panel"); if (old) return old.remove();
    const el = document.createElement("div"); el.id = "fc-panel";
    const h = info?.health || {};
    el.innerHTML = `<b>Folio service</b><div>${ready ? "Connected" : "Not connected"} · 127.0.0.1:${PORT}${h.version ? " · v" + esc(h.version) : ""}${info?.started ? " · started by this app" : ""}</div>
<div>Python <code>${esc(info?.python || "")}</code></div>${cfg ? `<div>Code <code>${esc(folderOf())}</code></div><div>Data <code>${esc(dataOf())}</code></div>` : `<div>Using a Folio service that was already running.</div>`}
${info?.update ? `<div>A newer Folio service (${esc(info.update)}) is included in this app. Restart the service to use it.</div>` : ""}
<div><button id="fc-p-log">Open log</button>${cfg ? `<button id="fc-p-data">Show data folder</button>` : ""}${info?.started || info?.update ? `<button id="fc-p-restart">Restart service</button>` : ""}<button id="fc-p-stop">Stop service</button><button id="fc-p-setup">Change setup</button></div><div id="fc-p-msg"></div>`;
    document.body.appendChild(el);
    const msg = (t) => { $("#fc-p-msg").textContent = t; };
    $("#fc-p-log").onclick = () => D.shell.openPath(paths.log).catch(() => msg("No service log yet."));
    $("#fc-p-data") && ($("#fc-p-data").onclick = () => D.shell.showItemInFolder(dataOf()).catch(() => {}));
    const stop = () => send({ cmd: "stop" }).then((r) => { msg(r.msg || ""); return r; });
    $("#fc-p-stop").onclick = () => stop();
    $("#fc-p-restart") && ($("#fc-p-restart").onclick = async () => { const r = await stop(); if (r.ok) { if (cfg?.mode === "managed") await installCode(true).catch(() => {}); location.reload(); } });
    $("#fc-p-setup").onclick = async () => { try { await D.fs.rename(paths.cfg, paths.cfg + ".old"); } catch {} location.reload(); };
  }
  function lost() {
    pill();
    const b = document.createElement("div"); b.id = "fc-panel"; b.innerHTML = `<b>Lost the connection to the Folio service.</b><div><button id="fc-re">Reconnect</button></div>`;
    $("#fc-panel")?.remove(); document.body.appendChild(b); $("#fc-re").onclick = () => location.reload();
    for (const [id, r] of pending) { pending.delete(id); r({ s: 502, h: [["Content-Type", "application/json"]], b: btoa('{"error":"The Folio service connection closed."}') }); }
  }

  function drawIcon() {
    const c = document.createElement("canvas"); c.width = c.height = 256; const x = c.getContext("2d");
    x.fillStyle = "#101c17"; x.fillRect(0, 0, 256, 256);
    x.fillStyle = "#b9d7b0"; x.beginPath(); x.roundRect(36, 36, 184, 184, 44); x.fill();
    x.fillStyle = "#15251a"; x.font = "italic 600 150px Georgia, serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText("f", 132, 138);
    return c.toDataURL("image/png");
  }

  /* ---------- OS notifications ----------
     The artifact window may not allow the Notification API, so Folio's alerts use the same full-access shell
     as the service: osascript on macOS, a Windows PowerShell toast on Windows. ok:true means the command exited 0, not that
     the notification was seen (Focus / Do Not Disturb and per-app switches can still hide it). */
  async function osNotify(title, body) {
    const clean = (v, n) => String(v ?? "").replace(/[\r\n]+/g, " ").slice(0, n);
    const t = clean(title, 120), b = clean(body, 240);
    try {
      let cmd;
      if (plat === "darwin") {
        const as = (v) => `"${v.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
        cmd = `osascript -e ${q(`display notification ${as(b)} with title ${as(t)}`)}`;
      } else if (plat === "win32") {
        // Everything except letters, digits and spaces becomes a numeric entity: PowerShell treats the curly quotes
        // U+2018 to U+201B as string delimiters, so escaping only ASCII quotes lets a headline break out of the script.
        const x = (v) => v.replace(/[^A-Za-z0-9 ]/gu, (c) => `&#${c.codePointAt(0)};`);
        const ps = `[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime];` +
          `$x=New-Object Windows.Data.Xml.Dom.XmlDocument;$x.LoadXml('<toast><visual><binding template="ToastGeneric"><text>${x(t)}</text><text>${x(b)}</text></binding></visual></toast>');` +
          `[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($x))`;
        const u = new Uint8Array(ps.length * 2);
        for (let i = 0; i < ps.length; i++) { u[2 * i] = ps.charCodeAt(i) & 255; u[2 * i + 1] = ps.charCodeAt(i) >> 8; }
        cmd = `powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand ${b64(u)}`;
      } else return { ok: false, message: "System notifications from this window are supported on macOS and Windows only." };
      const r = await D.childProcess.exec(cmd, { timeout: 20000 });
      return r.code === 0 ? { ok: true } : { ok: false, message: String(r.stderr || "").trim().slice(0, 200) || `The notification command exited with code ${r.code}.` };
    } catch (e) { return { ok: false, message: String(e?.message || e).slice(0, 200) }; }
  }

  async function boot() {
    D = window.claude?.use ? await window.claude.use("desktop").catch(() => null) : null;
    if (!D?.fs) {
      const st = await D?.install?.state?.().catch(() => "unavailable");
      return showInstall(st || "unavailable");
    }
    plat = await D.os.platform(); sep = plat === "win32" ? "\\" : "/";
    window.__FOLIO_CLAUDE_NOTIFY__ = osNotify;
    D.app?.dock?.setIcon(drawIcon()).catch(() => {});
    const st = await D.permissions.state("full-access");
    st === "granted" ? start() : showPermission(st);
  }
  const go = () => { ensureGate(); show(`<h1>Opening Folio…</h1>`); boot(); };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", go) : go();
})();
