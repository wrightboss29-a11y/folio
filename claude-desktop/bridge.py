# Folio <-> Claude desktop bridge. Reads one JSON request per line on stdin,
# forwards it to the local Folio service on 127.0.0.1, writes one JSON reply per line.
# It can also start the Folio service (python -m backend.server) when it is not running.
import base64, http.client, json, os, subprocess, sys, threading, time

A = dict(port=8766, folder="", data="", start=False, log="", pidfile="")
it = iter(sys.argv[1:])
for k in it:
    v = next(it, "")
    if k == "--port": A["port"] = int(v)
    elif k == "--folder": A["folder"] = v
    elif k == "--data-dir": A["data"] = v
    elif k == "--start": A["start"] = v == "1"
    elif k == "--log": A["log"] = v
    elif k == "--pidfile": A["pidfile"] = v

out_lock = threading.Lock()
cookies = {}

def emit(obj):
    line = json.dumps(obj, separators=(",", ":"))
    with out_lock:
        sys.stdout.write(line + "\n"); sys.stdout.flush()

def call(method, path, headers=None, body=None, timeout=60):
    c = http.client.HTTPConnection("127.0.0.1", A["port"], timeout=timeout)
    h = {k: v for k, v in (headers or {}).items() if k.lower() not in ("host", "origin", "referer", "cookie", "content-length", "connection")}
    if cookies: h["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    h["Host"] = f"127.0.0.1:{A['port']}"
    c.request(method, path, body=body, headers=h)
    r = c.getresponse(); data = r.read()
    for k, v in r.getheaders():
        if k.lower() == "set-cookie":
            nv = v.split(";", 1)[0]
            if "=" in nv:
                n, val = nv.split("=", 1); cookies[n.strip()] = val.strip()
    hs = [[k, v] for k, v in r.getheaders() if k.lower() not in ("set-cookie", "content-length", "connection", "transfer-encoding")]
    c.close(); return r.status, hs, data

def health():
    try:
        s, _, d = call("GET", "/api/health", timeout=4)
        return json.loads(d) if s == 200 else None
    except Exception:
        return None

def start_service():
    folder, data = A["folder"], A["data"]
    if not folder or not os.path.isfile(os.path.join(folder, "backend", "server.py")):
        return f"Folio's backend was not found in {folder!r}."
    if data: os.makedirs(data, exist_ok=True)
    args = [sys.executable, "-u", "-m", "backend.server", "--port", str(A["port"])]
    if data: args += ["--data-dir", data]
    log = open(A["log"] or os.devnull, "ab")
    kw = dict(cwd=folder, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # detached, new group, no window
    else:
        kw["start_new_session"] = True
    p = subprocess.Popen(args, **kw)
    if A["pidfile"]:
        with open(A["pidfile"], "w") as f: f.write(str(p.pid))
    for i in range(180):
        if p.poll() is not None:
            return f"The Folio service stopped while starting (exit code {p.returncode}). See the service log."
        if health(): return None
        if i % 10 == 0: emit({"status": f"Waiting for the Folio service… {i // 2}s"})
        time.sleep(0.5)
    return "The Folio service did not answer within 90 seconds."

def stop_service():
    try:
        pid = int(open(A["pidfile"]).read().strip())
    except Exception:
        return "Folio was not started from this app, so it was left running."
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            import signal; os.kill(pid, signal.SIGTERM)
        os.remove(A["pidfile"])
        return None
    except Exception as e:
        return f"Could not stop the service: {e}"

def handle(req):
    rid = req.get("id")
    try:
        cmd = req.get("cmd")
        if cmd == "stop":
            err = stop_service(); emit({"id": rid, "ok": err is None, "msg": err or "Folio service stopped."}); return
        if cmd == "health": emit({"id": rid, "health": health()}); return
        body = base64.b64decode(req["b"]) if req.get("b") else None
        s, hs, data = call(req.get("m", "GET"), req["p"], req.get("h") or {}, body, timeout=req.get("t", 60))
        emit({"id": rid, "s": s, "h": hs, "b": base64.b64encode(data).decode()})
    except Exception as e:
        emit({"id": rid, "s": 502, "h": [["Content-Type", "application/json"]],
              "b": base64.b64encode(json.dumps({"error": f"Folio service unreachable: {e}"}).encode()).decode()})

def main():
    h = health(); started = False
    if not h and A["start"]:
        emit({"status": "Starting the Folio service…"})
        err = start_service()
        if err: emit({"fatal": err}); return
        h = health(); started = True
    if not h:
        emit({"fatal": f"No Folio service is answering on 127.0.0.1:{A['port']}."}); return
    emit({"ready": True, "started": started, "health": h, "python": sys.version.split()[0]})
    for line in sys.stdin:
        line = line.strip()
        if not line: continue
        try: req = json.loads(line)
        except Exception: continue
        threading.Thread(target=handle, args=(req,), daemon=True).start()

main()
