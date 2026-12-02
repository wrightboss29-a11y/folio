"""Optional PC/Mac AI worker. Keep loopback; expose only via private Tailscale HTTPS."""
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .ai import analyze,model_names

TOKEN=os.environ.get('FOLIO_WORKER_TOKEN','')
GATE=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,body):
        raw=json.dumps(body).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        if not TOKEN or not secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+TOKEN):return self.send(401,{'error':'Unauthorized'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if size<0 or size>180000:raise ValueError('Request too large')
            p=json.loads(self.rfile.read(size))
            if not isinstance(p,dict):raise ValueError('Invalid request')
            if self.path=='/models':return self.send(200,{'models':model_names()})
            if self.path!='/analyze':return self.send(404,{'error':'Not found'})
            if not GATE.acquire(blocking=False):return self.send(429,{'error':'Worker busy; retry later'})
            try:
                evidence=p.get('evidence')
                if not isinstance(evidence,list) or not 1<=len(evidence)<=24:raise ValueError('Invalid evidence')
                if any(not isinstance(e,dict) or not isinstance(e.get('text'),str) or not isinstance(e.get('id'),str) for e in evidence):raise ValueError('Invalid evidence item')
                if sum(len(e['text']) for e in evidence)>30000:raise ValueError('Evidence exceeds context limit')
                result=analyze(p.get('model'),evidence,task=str(p.get('task','Source-grounded research'))[:1500])
                self.send(200,result)
            finally:GATE.release()
        except Exception:self.send(400,{'error':'Worker unavailable or output failed provenance validation'})

def main():
    if len(TOKEN)<32:raise SystemExit('Set FOLIO_WORKER_TOKEN to a unique random secret of at least 32 characters.')
    server=ThreadingHTTPServer(('127.0.0.1',11435),Handler);server.daemon_threads=True
    print('Private Folio AI worker ready on loopback port 11435.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
