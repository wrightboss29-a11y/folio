"""Private single-user server. Run: python -m backend.server"""
import argparse
import collections
import datetime as dt
import hashlib
import http.cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import sqlite3
import threading
import time
import urllib.parse
from .store import Store, now
from .live_updates import LiveUpdateHub
from .providers import Collector, discover_feeds, public_url, resolve_public
from .push import PushService, push_test_report
from .research.engine import Research
from .web_discovery import LocalWebDiscovery
from .credentials import load as load_credentials,save_market_key,save_alpaca_keys,has_foreign_protected_credentials
from .featured_events import add_featured_events
from . import daily_snapshot
from . import target_weights
from .tracking import seed_official_feeds,seed_official_newsrooms,seed_palantir_newsroom,seed_micron_newsroom,seed_oklo_newsroom,seed_nuscale_feed,seed_coreweave_feed,seed_aaoi_feed,seed_arista_feed,seed_lam_feed,seed_sofi_feed,seed_hims_snow_feeds,seed_ionq_newsroom,seed_gevernova_feed,seed_official_research_feeds,seed_official_technical_feeds
from .portfolio_import import PortfolioCsvImporter
from .portfolio_cash_import import PortfolioCashCsvImporter
from .portfolio_statement_compare import compare_holdings_statement
from .local_runtime import LocalRuntime
from .market_price_feeds import PRICE_FEEDS
from . import migrate
from .publisher_reader import ARTICLE_TEXT_VERSION
from . import reflexio_bridge
import gzip
import logging
from . import extras
from . import insights
from .market_calendar import session_detail
from . import rounds
from . import rounds2
from . import rounds3
from . import rounds4
from .diagnostics import build as build_diagnostics, worker_status, storage_status
from .alert_preview import preview as alert_rule_preview
from .alert_replay import replay as alert_rule_replay
from .market_calendar import market_session_status

ROOT=Path(__file__).resolve().parents[1]
def problem(e):
    """Short client-facing text for a validation failure; a bare KeyError would show only a quoted name."""
    return f'Missing field: {e.args[0]}' if isinstance(e,KeyError) and e.args else str(e)[:200]
class App:
    def __init__(self,directory,network=True):
        self.started_at=now();self._closing=False
        self.directory=Path(directory).resolve();self.directory.mkdir(parents=True,exist_ok=True)
        try:self.directory.chmod(0o700)
        except OSError:pass
        self.store=Store(self.directory/'folio.sqlite3')
        self.portfolio_import=PortfolioCsvImporter(self.store)
        self.portfolio_cash_import=PortfolioCashCsvImporter(self.store)
        self.store.seed_rule_once('macro','macro')
        self.store.seed_rule_once('nuclear-sector-milestones','sector_nuclear')
        seed_official_feeds(self.store)
        rounds.daily_backup(self.directory,self.store)
        seed_official_newsrooms(self.store)
        seed_palantir_newsroom(self.store)
        seed_micron_newsroom(self.store)
        seed_oklo_newsroom(self.store)
        seed_nuscale_feed(self.store)
        seed_coreweave_feed(self.store)
        seed_aaoi_feed(self.store)
        seed_arista_feed(self.store)
        seed_lam_feed(self.store)
        seed_sofi_feed(self.store)
        seed_hims_snow_feeds(self.store)
        seed_ionq_newsroom(self.store)
        seed_gevernova_feed(self.store)
        if network:
            with self.store.db() as connection:
                add_featured_events(connection)
        keyfile=self.directory/'access-key.txt'
        configured=os.environ.get('STOCK_MONITOR_TOKEN')
        if configured:self.secret=configured
        else:
            if not keyfile.exists():keyfile.write_text(secrets.token_urlsafe(32));keyfile.chmod(0o600)
            self.secret=keyfile.read_text().strip()
        self.live_updates=LiveUpdateHub()
        self.collector=Collector(self.store)
        self.collector.alpaca_stream.on_quote_update=self.live_updates.publish
        self.credential_notice=''
        if has_foreign_protected_credentials(self.directory):
            self.credential_notice='Provider keys protected by Windows cannot be used on this Mac. Enter each key you need again in Settings → Market data.'
        saved=load_credentials(self.directory)
        saved_key=saved.get('massive_api_key','')
        if saved_key:self.collector.key=saved_key
        self.collector.alpaca_key=saved.get('alpaca_key_id',self.collector.alpaca_key)
        self.collector.alpaca_secret=saved.get('alpaca_secret_key',self.collector.alpaca_secret)
        self.push=PushService(self.store,self.directory);self.research=Research(self.store);self.web_discovery=LocalWebDiscovery(self.store)
        self.collector.web_discovery=self.web_discovery
        self.collector.article_robots_cache=self.research.article_robots_cache
        self.local_runtime=LocalRuntime(ROOT,self.directory,self.store,self.research.config,on_ready=self.research.wake.set,managed=False if not network else None)
        self.research.local_runtime=self.local_runtime
        seed_official_research_feeds(self.store)
        seed_official_technical_feeds(self.store)
        self.store.source('calendar:bls','BLS economic release calendar','setup',
                          'Waiting for the first check of the official BLS calendar subscription.')
        self.store.source('calendar:nbis','Nebius event calendar','setup',
                          'Official Nebius investor-events connector is configured in the updated monitor. Its first check is pending a monitor reload.')
        self.failures=collections.defaultdict(list);self.auth_lock=threading.Lock()
        if network:self.collector.start();self.push.start();self.local_runtime.start();self.research.start()
        else:self.store.source('monitor','Background monitor','paused','Network collectors disabled for this local preview.')
        self.network=network
    def close(self):
        self._closing=True
        self.live_updates.close()
        self.collector.stop.set();self.collector.wake.set();self.collector.live_wake.set();self.push.stop.set();self.research.stop.set();self.research.wake.set()
        self.collector.alpaca_stream.close()
        self.local_runtime.stop.set();self.local_runtime.wake.set()
        try:self.store.optimize()
        except sqlite3.Error:pass # statistics are an optimization; shutting down must not fail on them

class FolioHTTPServer(ThreadingHTTPServer):
    # Windows permits two listeners on the same address with SO_REUSEADDR.
    # Exclusive binding keeps one collector and research worker per port.
    allow_reuse_address=os.name!='nt'
    def server_bind(self):
        if os.name=='nt' and hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

class Handler(BaseHTTPRequestHandler):
    server_version='Folio/0.3'
    timeout=30 # A stalled client must not hold a worker thread forever.
    def send_error(self,code,message=None,explain=None):
        # Protocol-level failures (unknown method, oversized request line) use the same JSON shape as the API.
        body=json.dumps({'error':message or self.responses.get(code,('Request failed',))[0]}).encode()
        try:
            self.send_response(code);self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','no-store');self.send_header('Connection','close');self.send_header('Content-Length',str(len(body)));self.end_headers()
            if self.command!='HEAD':self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        self.close_connection=True
    protocol_version='HTTP/1.1'
    @property
    def app(self):return self.server.app
    def log_message(self,fmt,*args):pass # Avoid putting tokens, source identifiers, or holdings in logs.
    def origin_allowed(self):
        origin=self.headers.get('Origin','')
        if not origin:return True
        host=self.headers.get('Host','')
        allowed={f'http://{host}',f'https://{host}','tauri://localhost','http://tauri.localhost','https://tauri.localhost','http://localhost:5173','http://127.0.0.1:5173','http://localhost:4173','http://127.0.0.1:4173'}
        allowed.update(x.strip() for x in os.environ.get('FOLIO_ALLOWED_ORIGINS','').split(',') if x.strip())
        return origin in allowed
    def headers_common(self):
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        if self.headers.get('Origin') and self.origin_allowed():
            self.send_header('Access-Control-Allow-Origin',self.headers['Origin']);self.send_header('Access-Control-Allow-Credentials','true');self.send_header('Vary','Origin');self.send_header('Access-Control-Expose-Headers','ETag, Date')
    def parse_request(self):
        self._started=time.monotonic();return super().parse_request()
    def handle_one_request(self):
        self._started=None;super().handle_one_request()
        # Slow-request log: route name and duration only, never a query, ticker, id or body.
        if self._started is not None and getattr(self,'command',None):
            ms=int((time.monotonic()-self._started)*1000)
            if ms>=extras.slow_threshold_ms():logging.getLogger('folio').warning('slow request %s took %d ms',extras.route_label(self.command,urllib.parse.urlsplit(self.path).path),ms)
    def send(self,status,data=None,headers=None):
        if status>=400 and isinstance(data,dict) and 'error' in data and 'code' not in data:data={**data,'code':extras.error_code(status)} # additive machine-readable code
        body=json.dumps(data,allow_nan=False).encode() if data is not None else b''
        if status==200 and data is not None and getattr(self,'command',None)=='GET' and not (headers and 'ETag' in headers) and extras.etag_path(urllib.parse.urlsplit(self.path).path):
            etag='"'+hashlib.sha256(body).hexdigest()[:32]+'"';headers={**(headers or {}),'ETag':etag}
            if extras.etag_matches(self.headers.get('If-None-Match'),etag):status=304;body=b''
        gzipped=status==200 and len(body)>2048 and extras.accepts_gzip(self.headers.get('Accept-Encoding',''))
        if gzipped:body=gzip.compress(body,compresslevel=5)
        try:
            self.send_response(status);self.headers_common();self.send_header('Content-Type','application/json')
            if not any(k.lower()=='cache-control' for k in (headers or {})):self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)))
            if gzipped:self.send_header('Content-Encoding','gzip');self.send_header('Vary','Accept-Encoding')
            for k,v in (headers or {}).items():self.send_header(k,v)
            self.end_headers()
            if getattr(self,'command',None)!='HEAD':self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            # Clients can close a request during navigation or a timeout.
            # Do not attempt a second response on the same closed connection.
            self.close_connection=True
    def do_OPTIONS(self):
        if not self.origin_allowed():return self.send(403,{'error':'Origin is not allowed'})
        self.send(204,headers={'Access-Control-Allow-Methods':'GET, POST, PUT, DELETE, OPTIONS','Access-Control-Allow-Headers':'Content-Type, Authorization, If-None-Match'})
    def authorized(self):
        token=self.headers.get('Authorization','').removeprefix('Bearer ')
        if not token:
            try:
                c=http.cookies.SimpleCookie(self.headers.get('Cookie',''));token=c['folio_session'].value if 'folio_session' in c else ''
            except http.cookies.CookieError:return False
        return self.app.store.valid_session(token) if token else False
    def body(self):
        try:size=int(self.headers.get('Content-Length','0'))
        except ValueError:raise ValueError('Invalid request size')
        maximum=8_000_000 if urllib.parse.urlsplit(self.path).path in ('/api/import/apply','/api/import/from-database') else 7_000_000 if urllib.parse.urlsplit(self.path).path=='/api/research/document/pdf' else 6_100_000 if urllib.parse.urlsplit(self.path).path in ('/api/portfolio/import/preview','/api/portfolio/statement/preview','/api/portfolio/cash/import/preview','/api/portfolio/cash-import/preview') else 1_000_000 if urllib.parse.urlsplit(self.path).path in ('/api/research/document','/api/import/validate') else 200_000
        if size>maximum or size<0:raise ValueError('Request too large')
        if self.headers.get_content_type()!='application/json':raise ValueError('Send JSON requests')
        try:data=json.loads(self.rfile.read(size))
        except ValueError:raise ValueError('Send valid JSON') from None
        if not isinstance(data,dict):raise ValueError('Send a JSON object')
        return data
    def stream_live_updates(self):
        hub=getattr(self.app,'live_updates',None)
        if hub is None:return self.send(503,{'error':'Live price updates are unavailable'})
        subscription=hub.subscribe()
        if subscription is None:
            return self.send(503,{'error':'Too many live price viewers; retry shortly'},headers={'Retry-After':'5'})
        try:
            self.close_connection=False
            self.send_response(200);self.headers_common()
            self.send_header('Content-Type','text/event-stream; charset=utf-8')
            self.send_header('Cache-Control','no-cache, no-transform')
            self.send_header('Connection','close')
            self.send_header('X-Accel-Buffering','no')
            self.end_headers()
            self.wfile.write(b'retry: 5000\n\n');self.wfile.flush()
            while not self.app._closing:
                update=subscription.wait(15)
                if update is None:break
                if not self.authorized():break
                revision,quotes=update
                if quotes:
                    data=json.dumps({'quotes':quotes},allow_nan=False,separators=(',',':'))
                    frame=f'id: {revision}\nevent: quotes\ndata: {data}\n\n'.encode('utf-8')
                else:frame=b': keepalive\n\n'
                self.wfile.write(frame);self.wfile.flush()
        except (BrokenPipeError,ConnectionAbortedError,ConnectionResetError,TimeoutError,OSError,ValueError):
            self.close_connection=True
        finally:
            hub.unsubscribe(subscription)
            self.close_connection=True
    def do_GET(self):
        try:
            path=urllib.parse.urlsplit(self.path).path
            if path=='/api/health':return self.send(200,{'ok':True,'version':'0.3.0','network':self.app.network,'article_reader_version':ARTICLE_TEXT_VERSION,'api_revision':2})
            if path=='/api/ready':
                try:
                    critical={'Company and SEC monitor','Reports and research','Notification delivery'}
                    workers=worker_status(self.app)
                    observed=[worker for worker in workers if worker['label'] in critical]
                    ready=not getattr(self.app,'_closing',False) and (not self.app.network or (len(observed)==len(critical) and all(worker['state']=='running' for worker in observed)))
                except Exception:ready=False
                return self.send(200 if ready else 503,{'ready':ready,'state':'ready' if ready else 'not_ready','checked_at':now()},headers={'Cache-Control':'no-store'})
            if path.startswith('/api/'):
                if not self.origin_allowed():return self.send(403,{'error':'Origin is not allowed'})
                if not self.authorized():return self.send(401,{'error':'Sign in to your monitor'})
                store=self.app.store
                if path=='/api/stories/flags':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=2)
                    if set(query)-{'limit'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid story flags query')
                    try:limit=int(query.get('limit',['1000'])[0])
                    except ValueError:raise ValueError('Choose a limit from 1 to 2000') from None
                    return self.send(200,{'flags':store.story_flags(limit)})
                if path=='/api/alerts':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=7)
                    if set(query)-{'limit','before_created_at','before_id','symbol','unread','kind','since'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid alert history query')
                    try:limit=int(query.get('limit',['50'])[0])
                    except ValueError:raise ValueError('Choose a page size from 1 to 200') from None
                    if query.get('unread',['0'])[0] not in ('0','1'):raise ValueError('Invalid unread filter')
                    return self.send(200,store.alerts_page(limit,query.get('before_created_at',[None])[0],query.get('before_id',[None])[0],query.get('symbol',[''])[0].upper() or None,query.get('unread',['0'])[0]=='1',query.get('kind',[''])[0] or None,query.get('since',[''])[0] or None))
                if path=='/api/events/history':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=6)
                    if set(query)-{'limit','before_published_at','before_id','symbol','kind','since'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid event history query')
                    try:limit=int(query.get('limit',['50'])[0])
                    except ValueError:raise ValueError('Choose a page size from 1 to 200') from None
                    return self.send(200,store.events_page(limit,query.get('before_published_at',[None])[0],query.get('before_id',[None])[0],query.get('symbol',[''])[0].upper() or None,query.get('kind',[''])[0] or None,query.get('since',[''])[0] or None))
                if path=='/api/health/details':return self.send(200,{**store.diagnostics(),'network':self.app.network,'pragmas':extras.pragmas(store),'started_at':self.app.started_at})
                if path=='/api/diagnostics/integrity':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('The integrity check does not take query options')
                    return self.send(200,store.quick_check(),headers={'Cache-Control':'no-store'})
                if path=='/api/capabilities':return self.send(200,extras.capabilities(self.app))
                if path=='/api/market/session':return self.send(200,session_detail(dt.datetime.now(dt.timezone.utc)))
                if path=='/api/positions/removed':return self.send(200,{'removed':store.removed_positions()})
                if path=='/api/ui-presets':return self.send(200,{'presets':migrate.get_presets(store)})
                if path=='/api/export/full':return self.send(200,extras.full_export(store),headers={'Content-Disposition':'attachment; filename="folio-export.json"'})
                if path=='/api/live-updates':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Live updates do not accept query parameters')
                    return self.stream_live_updates()
                if path=='/api/diagnostics':
                    details=build_diagnostics(store,self.app.network,self.app.started_at);details={**rounds2.diagnostics(self.app),**details} # keep the copyable support summary's fields too
                    details['workers']=worker_status(self.app)
                    details['storage']=storage_status(self.app.directory)
                    return self.send(200,details)
                if path=='/api/alerts/rules/replay':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=2)
                    if set(query)-{'symbol','sessions'} or any(len(v)!=1 for v in query.values()):raise ValueError('Choose one ticker and time window')
                    return self.send(200,alert_rule_replay(store,query.get('symbol',[''])[0],int(query.get('sessions',['60'])[0])))
                if path=='/api/alerts/rules/preview':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'symbol'} or len(query.get('symbol',[]))>1:raise ValueError('Choose one ticker')
                    return self.send(200,alert_rule_preview(store,symbol=query.get('symbol',[''])[0]))
                if path=='/api/research/overview':return self.send(200,self.app.research.overview_research())
                if path=='/api/research/market-mentions':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)!={'symbol'} or len(query['symbol'])!=1:raise ValueError('Choose one tracked company')
                    return self.send(200,self.app.research.saved_market_mentions(query['symbol'][0]))
                if path=='/api/research/storylines':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=4)
                    if set(query)-{'days','q','scope','symbol'} or any(len(v)!=1 for v in query.values()):raise ValueError('Invalid storyline filters')
                    try:days=int(query.get('days',['7'])[0])
                    except ValueError:raise ValueError('Invalid storyline period') from None
                    return self.send(200,self.app.research.saved_storylines(days,query.get('q',[''])[0],query.get('scope',['all'])[0],query.get('symbol',[''])[0]))
                if path=='/api/research/reports/search':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=2)
                    if set(query)-{'q','offset'} or len(query.get('q',[]))!=1 or len(query.get('offset',[]))>1:raise ValueError('Invalid report search')
                    try:offset=int(query.get('offset',['0'])[0])
                    except ValueError:raise ValueError('Invalid report page') from None
                    return self.send(200,self.app.research.search_reports(query['q'][0],offset))
                if path=='/api/research/reports/by-id':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)!={'id'} or len(query['id'])!=1:raise ValueError('Invalid report ID')
                    return self.send(200,self.app.research.report_by_id(query['id'][0]))
                if path=='/api/research/queue':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=4)
                    if set(query)-{'q','status','offset','limit'} or any(len(v)!=1 for v in query.values()):raise ValueError('Invalid queue search')
                    try:offset=int(query.get('offset',['0'])[0]);limit=int(query.get('limit',['30'])[0])
                    except ValueError:raise ValueError('Invalid queue page') from None
                    return self.send(200,self.app.research.queue_page(query.get('q',[''])[0],query.get('status',['all'])[0],offset,limit))
                if path=='/api/research/job':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)!={'id'} or len(query['id'])!=1:raise ValueError('Choose one analysis job')
                    return self.send(200,self.app.research.job(query['id'][0]))
                if path=='/api/research/event-jobs':return self.send(200,self.app.research.event_jobs())
                if path=='/api/research/financial-analysis-jobs':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)!={'symbol'} or len(query['symbol'])!=1:raise ValueError('Choose a valid ticker')
                    return self.send(200,self.app.research.financial_analysis_jobs(query['symbol'][0]))
                if path=='/api/research/earnings-jobs':return self.send(200,self.app.research.earnings_jobs())
                if path=='/api/research/document-jobs':return self.send(200,self.app.research.document_jobs())
                if path=='/api/research/news/related':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=2)
                    source_id=query.get('id',[''])[-1];origin=query.get('origin',[''])[-1]
                    return self.send(200,self.app.research.semantic_news.related(source_id,origin))
                if path=='/api/research/news/coverage':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'hours'} or any(len(values)!=1 for values in query.values()):
                        raise ValueError('Invalid coverage window')
                    try:hours=int(query.get('hours',['168'])[0])
                    except ValueError:raise ValueError('Invalid coverage window') from None
                    return self.send(200,self.app.research.news_coverage(hours))
                if path=='/api/research/news/publisher-coverage':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'days'} or any(len(values)!=1 for values in query.values()):
                        raise ValueError('Invalid publisher coverage window')
                    try:days=int(query.get('days',['30'])[0])
                    except ValueError:raise ValueError('Invalid publisher coverage window') from None
                    return self.send(200,self.app.research.publisher_page_coverage(days))
                if path=='/api/research/news/cross-source':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    return self.send(200,self.app.research.related_news(query.get('id',[''])[-1]))
                if path=='/api/research/news/history':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=4)
                    if set(query)-{'id','offset','limit','head'} or any(len(values)!=1 for values in query.values()):
                        raise ValueError('Invalid revision query')
                    if 'id' not in query:raise ValueError('Choose a saved news item')
                    def history_int(name,default):
                        try:return int(query.get(name,[str(default)])[0])
                        except ValueError:raise ValueError('Invalid revision page') from None
                    head=history_int('head',0) if 'head' in query else None
                    return self.send(200,self.app.research.news_history(query['id'][0],history_int('limit',10),history_int('offset',0),head))
                if path=='/api/research/topics/history':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=4)
                    if set(query)-{'id','offset','limit','head'} or any(len(values)!=1 for values in query.values()):
                        raise ValueError('Invalid topic history query')
                    if 'id' not in query:raise ValueError('Choose a saved topic-feed item')
                    def topic_history_int(name,default):
                        try:return int(query.get(name,[str(default)])[0])
                        except ValueError:raise ValueError('Invalid topic history page') from None
                    head=topic_history_int('head',0) if 'head' in query else None
                    return self.send(200,self.app.research.topic_history(query['id'][0],topic_history_int('limit',10),topic_history_int('offset',0),head))
                if path=='/api/research/discovery/related':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    lead_id=query.get('id',[''])[-1]
                    return self.send(200,self.app.research.semantic_news.related_lead(lead_id))
                if path=='/api/research/web-search':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    return self.send(200,self.app.web_discovery.search(query.get('q',[''])[-1]))
                if path=='/api/research/discovery/useful':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Useful leads does not take query options')
                    return self.send(200,self.app.web_discovery.useful_leads())
                if path=='/api/research/discovery/archive-search':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=5)
                    if 'q' not in query or set(query)-{'q','before_seen','before_id','review','symbol'} or any(len(values)!=1 for values in query.values()):
                        raise ValueError('Invalid saved-lead search')
                    return self.send(200,self.app.web_discovery.search_saved(query['q'][0],query.get('before_seen',[None])[0],query.get('before_id',[None])[0],query.get('review',['all'])[0],query.get('symbol',[''])[0]))
                if path=='/api/research/discovery':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=3)
                    if set(query)-{'limit','before_seen','before_id'} or any(len(values)!=1 for values in query.values()):
                        raise ValueError('Invalid discovery page')
                    if ('before_seen' in query) != ('before_id' in query):
                        raise ValueError('Invalid discovery page')
                    try:limit=int(query.get('limit',['100'])[0])
                    except ValueError:raise ValueError('Invalid discovery page') from None
                    return self.send(200,self.app.web_discovery.state(
                        limit=limit,before_seen=query.get('before_seen',[None])[-1],before_id=query.get('before_id',[None])[-1]))
                if path=='/api/research/news':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=120)
                    def one(name,default=''):return query.get(name,[default])[-1]
                    try:limit=int(one('limit','50'));offset=int(one('offset','0'));days=int(one('days','0'))
                    except ValueError:raise ValueError('Invalid archive page')
                    raw_snapshot=one('snapshot','')
                    try:snapshot=int(raw_snapshot) if raw_snapshot else None
                    except ValueError:raise ValueError('Invalid archive snapshot')
                    restricted=one('restrict','0')=='1'
                    if one('restrict','0') not in ('0','1'):raise ValueError('Invalid company filter')
                    unique=one('unique','0')
                    if unique not in ('0','1'):raise ValueError('Invalid archive grouping')
                    return self.send(200,self.app.research.news_archive(one('q'),one('kind','all'),query.get('symbol',[]),restricted,limit,offset,one('reading','all'),one('sort','latest'),snapshot,one('as_of',''),days=days,source_label=one('source'),text_scope=one('text','all'),unique=unique=='1',page_access=one('page_access','all')))
                if path=='/api/research':return self.send(200,self.app.research.state())
                if path=='/api/integrations/reflexio':return self.send(200,reflexio_bridge.status())
                if path.startswith('/api/integrations/reflexio/report/'):
                    run_id=urllib.parse.unquote(path.removeprefix('/api/integrations/reflexio/report/'))
                    return self.send(200,reflexio_bridge.report(run_id))
                if path.startswith('/api/financials/'):
                    symbol=urllib.parse.unquote(path.removeprefix('/api/financials/')).upper()
                    instrument=store.instrument(symbol)
                    if not instrument:return self.send(404,{'error':'Unknown instrument'})
                    source=store.rows('SELECT status,message,last_success FROM sources WHERE id=?',('sec-facts:'+symbol,))
                    from .financials import trailing_four_quarter_totals, summarize_financial_fact_coverage
                    facts=store.financial_facts(symbol)
                    return self.send(200,{'symbol':symbol,'name':instrument['name'],'cik':instrument['cik'],
                        'facts':facts,'trailing_four_quarters':trailing_four_quarter_totals(facts),'coverage':summarize_financial_fact_coverage(facts),'source':source[0] if source else None})
                if path.startswith('/api/research/report/'):
                    return self.send(200,{'markdown':self.app.research.markdown(path.removeprefix('/api/research/report/'))})
                if path=='/api/market-data/history-audit':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Price history audit does not take query options')
                    return self.send(200,store.market_data_history_audit(),headers={'Cache-Control':'no-store'})
                if path=='/api/portfolio/cash/dividends':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Dividend summary does not take query options')
                    return self.send(200,store.recorded_dividend_summary())
                if path=='/api/portfolio/cash/reconcile':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Cash reconciliation does not take query options')
                    return self.send(200,store.reconcile_portfolio_cash_activity())
                if path=='/api/portfolio/cash':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'limit'} or any(len(v)!=1 for v in query.values()):raise ValueError('Cash activity takes only a limit')
                    raw=query.get('limit',['100'])[0]
                    if not re.fullmatch(r'\d{1,3}',raw):raise ValueError('Choose between 1 and 500 cash activity entries')
                    return self.send(200,store.portfolio_cash_activity(int(raw)))
                if path=='/api/portfolio/risk-limits':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Risk limits do not take query options')
                    return self.send(200,store.portfolio_weight_limits())
                if path in ('/api/portfolio/activity/reconcile','/api/portfolio/reconciliation'):
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Activity reconciliation does not take query options')
                    return self.send(200,store.reconcile_portfolio_activity(),headers={'Cache-Control':'no-store'})
                if path=='/api/portfolio/historical-risk':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Historical portfolio risk does not take query options')
                    return self.send(200,store.portfolio_historical_risk(),headers={'Cache-Control':'no-store'})
                if path=='/api/portfolio/activity':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Activity does not take query options')
                    return self.send(200,store.portfolio_activity_view())
                if path=='/api/portfolio/correlation':
                    args=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=2)
                    if set(args)-{'sessions','symbols'} or any(len(values)!=1 for values in args.values()):raise ValueError('Use one correlation window and one ticker list')
                    sessions_raw=args.get('sessions',['60'])[0]
                    if not re.fullmatch(r'\d{1,3}',sessions_raw):raise ValueError('Choose 20, 60, 120, or 252 trading sessions')
                    raw=args.get('symbols',[''])[0].strip();symbols=raw.split(',') if raw else None
                    return self.send(200,store.portfolio_return_correlation(int(sessions_raw),symbols),headers={'Cache-Control':'no-store'})
                if path=='/api/state':
                    snap=store.snapshot();snap['market_price_feeds']=list(PRICE_FEEDS);snap['push']={'available':self.app.push.available,'public_key':self.app.push.public_key};snap['connections']={'market_key_configured':bool(self.app.collector.key),'alpaca_key_configured':bool(self.app.collector.alpaca_key and self.app.collector.alpaca_secret),'credential_notice':self.app.credential_notice}
                    market_now=dt.datetime.now(dt.timezone.utc).replace(second=0,microsecond=0)
                    snap['market_session']=market_session_status(market_now)
                    pause_notice=self.app.directory/'ai-paused-disk-space.txt'
                    try:snap['ai_pause_notice']=pause_notice.read_text(encoding='utf-8').strip() if pause_notice.is_file() else ''
                    except OSError:snap['ai_pause_notice']=''
                    research_config=self.app.research.config()
                    if not research_config['enabled'] or research_config['node']!='local':snap['ai_pause_notice']=''
                    snap['local_ai_runtime']=self.app.local_runtime.status()
                    model_status=self.app.research.model_status
                    snap['article_ai_ready']=bool(research_config['enabled'] and research_config['model']
                                              and model_status.get('status')=='ready'
                                              and research_config['model'] in model_status.get('models',[]))
                    # The browser will not revalidate a no-store response by itself; clients send If-None-Match explicitly.
                    etag=extras.state_etag(snap)
                    if extras.etag_matches(self.headers.get('If-None-Match'),etag):return self.send(304,headers={'ETag':etag})
                    return self.send(200,snap,headers={'ETag':etag})
                if path.startswith('/api/history/'):
                    symbol=urllib.parse.unquote(path.removeprefix('/api/history/')).upper()
                    from .market_price_feeds import SECTOR_BENCHMARKS
                    if not store.instrument(symbol) and symbol not in SECTOR_BENCHMARKS:return self.send(404,{'error':'Unknown instrument'})
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'limit'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid history query')
                    try:limit=int(query['limit'][0]) if 'limit' in query else None
                    except ValueError:raise ValueError('Choose a bar count from 1 to 5000') from None
                    return self.send(200,{'bars':store.bars(symbol,limit)})
                if path.startswith('/api/intraday/'):
                    symbol=urllib.parse.unquote(path.removeprefix('/api/intraday/')).upper()
                    from .market_price_feeds import REFERENCE_SYMBOLS
                    if not store.instrument(symbol) and symbol not in REFERENCE_SYMBOLS:return self.send(404,{'error':'Unknown instrument'})
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'limit'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid intraday query')
                    try:limit=int(query['limit'][0]) if 'limit' in query else 390
                    except ValueError:raise ValueError('Choose a bar count from 1 to 2000') from None
                    if not 1<=limit<=2000:raise ValueError('Choose a bar count from 1 to 2000')
                    return self.send(200,{'bars':store.intraday_bars(symbol,limit=limit,feed=store.settings().get('alpaca_price_feed','iex'))})
                if path=='/api/market-screen/tick-rsi':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)!={'symbol'} or len(query['symbol'])!=1:raise ValueError('Choose one ticker for trade-sampled RSI')
                    symbol=query['symbol'][0].upper()
                    if not re.fullmatch(r'[A-Z0-9.-]{1,20}',symbol):raise ValueError('Invalid ticker')
                    if not store.instrument(symbol):return self.send(404,{'error':'Unknown instrument'})
                    return self.send(200,self.app.collector.alpaca_stream.tick_rsi(symbol),headers={'Cache-Control':'no-store'})
                if path=='/api/market-screen/moves':
                    from .market_screen_moves import hourly_moves
                    return self.send(200,hourly_moves(store),headers={'Cache-Control':'no-store'})
                if path=='/api/market-screen/charts':
                    from .market_price_feeds import REFERENCE_SYMBOLS
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=3)
                    if set(query)-{'symbols','points','sessions'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid market chart query')
                    symbols=list(dict.fromkeys(query.get('symbols',[''])[-1].upper().split(',')))
                    if len(symbols)>25:raise ValueError('Choose at most 25 tickers')
                    raw_points=query.get('points',[''])[0]
                    try:points=int(raw_points) if raw_points else None
                    except ValueError:raise ValueError('Choose between 20 and 160 chart points') from None
                    if points is not None and not 20<=points<=160:raise ValueError('Choose between 20 and 160 chart points')
                    raw_sessions=query.get('sessions',[''])[0]
                    try:sessions=json.loads(raw_sessions) if raw_sessions else {}
                    except (TypeError,ValueError):raise ValueError('Choose valid market session dates') from None
                    if not isinstance(sessions,dict) or len(sessions)>len(symbols):raise ValueError('Choose valid market session dates')
                    for symbol,session in sessions.items():
                        if symbol not in symbols or not isinstance(session,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',session):raise ValueError('Choose valid market session dates')
                        try:dt.date.fromisoformat(session)
                        except ValueError:raise ValueError('Choose valid market session dates') from None
                    active={item['symbol'] for item in store.instruments() if item['verified'] and item['status']=='watching'}
                    allowed=active|set(REFERENCE_SYMBOLS)
                    if any(symbol not in allowed for symbol in symbols):raise ValueError('Unknown or inactive ticker')
                    feed=store.settings().get('alpaca_price_feed','iex')
                    bars_by_symbol={};sampled_by_symbol={}
                    for symbol in symbols:
                        session=sessions.get(symbol)
                        bars=store.intraday_bars(symbol,limit=2000 if session else 390,feed=feed,session=session)
                        sampled=False
                        if points is not None and len(bars)>points:
                            indexes={round(index*(len(bars)-1)/(points-1)) for index in range(points)}
                            bars=[bars[index] for index in sorted(indexes)]
                            sampled=True
                        bars_by_symbol[symbol]=bars;sampled_by_symbol[symbol]=sampled
                    return self.send(200,{'feed':feed,'bars':bars_by_symbol,'sampled':sampled_by_symbol},headers={'Cache-Control':'no-store'})
                if path=='/api/market-screen/volume-profile':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Time-of-day volume profile does not take query options')
                    from .market_screen_volume import time_of_day_volume_profile
                    return self.send(200,time_of_day_volume_profile(store),headers={'Cache-Control':'no-store'})
                if path=='/api/market-screen/treemap':
                    if urllib.parse.urlsplit(self.path).query:raise ValueError('Market-cap treemap does not take query options')
                    from .market_screen_treemap import market_cap_treemap
                    return self.send(200,market_cap_treemap(store),headers={'Cache-Control':'no-store'})
                if path=='/api/market-screen/news':
                    items=self.app.research.recent_market_evidence(limit=200)
                    return self.send(200,{'market_evidence':items},headers={'Cache-Control':'no-store'})
                if path=='/api/iex-prices/history':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=2)
                    if set(query)-{'symbol','days'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid sampled-price history query')
                    symbol=query.get('symbol',[''])[0].upper()
                    try:days=int(query.get('days',['30'])[0])
                    except ValueError:raise ValueError('Invalid sampled-price history window') from None
                    instrument=store.instrument(symbol)
                    if not instrument or not instrument['verified'] or instrument['status']!='watching':return self.send(404,{'error':'Sampled history is available for confirmed active companies'})
                    samples=store.iex_trade_history(symbol,days)
                    return self.send(200,{'symbol':symbol,'days':days,'retention_days':35,'sample_interval_seconds':7200,
                                          'checked_at':samples[-1]['checked_at'] if samples else None,'samples':samples})
                if path=='/api/portfolio/allocation':return self.send(200,rounds.allocation(store))
                if path=='/api/market/breadth':return self.send(200,rounds.breadth(store))
                if path=='/api/groups/performance':return self.send(200,rounds4.group_performance(store),headers={'Cache-Control':'no-store'})
                if path=='/api/notes/export.md':
                    body=rounds4.notes_markdown(store).encode()
                    self.send_response(200);self.headers_common();self.send_header('Content-Type','text/markdown; charset=utf-8');self.send_header('Cache-Control','no-store')
                    self.send_header('Content-Disposition',f'attachment; filename="folio-notes-{dt.date.today().isoformat()}.md"');self.send_header('Content-Length',str(len(body)))
                    self.end_headers();self.wfile.write(body);return
                if path=='/api/backups':return self.send(200,rounds.list_backups(self.app.directory))
                if path=='/api/watchlist/movers':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'window'} or any(len(v)!=1 for v in query.values()):raise ValueError('Invalid movers window')
                    return self.send(200,rounds2.movers(store,query.get('window',['1d'])[0]),headers={'Cache-Control':'no-store'})
                if path=='/api/calendar/week':return self.send(200,rounds2.calendar_week(store),headers={'Cache-Control':'no-store'})
                if path=='/api/diagnostics':return self.send(200,rounds2.diagnostics(self.app),headers={'Cache-Control':'no-store'})
                if path.startswith('/api/backups/') and path.endswith('/check'):
                    result=rounds2.check_backup(self.app.directory,urllib.parse.unquote(path.removeprefix('/api/backups/').removesuffix('/check')))
                    return self.send(200,result,headers={'Cache-Control':'no-store'}) if result else self.send(404,{'error':'Unknown backup'})
                if path=='/api/alerts/stats':
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=1)
                    if set(query)-{'days'} or any(len(v)!=1 for v in query.values()):raise ValueError('Invalid alert statistics window')
                    try:days=int(query.get('days',['30'])[0])
                    except ValueError:raise ValueError('Invalid alert statistics window') from None
                    return self.send(200,rounds.alert_stats(store,days))
                if path.startswith('/api/instruments/') and path.endswith('/returns'):
                    symbol=urllib.parse.unquote(path.removeprefix('/api/instruments/').removesuffix('/returns')).upper()
                    if not store.instrument(symbol):return self.send(404,{'error':'Unknown instrument'})
                    return self.send(200,rounds3.returns(store,symbol),headers={'Cache-Control':'no-store'})
                if path in ('/api/compare','/api/portfolio/upcoming'):
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,keep_blank_values=True,max_num_fields=2)
                    if set(query)-({'symbols','days'} if path=='/api/compare' else {'days'}) or any(len(v)!=1 for v in query.values()):raise ValueError('Invalid query')
                    try:days=int(query.get('days',['90' if path=='/api/compare' else '30'])[0])
                    except ValueError:raise ValueError('Choose a whole number of days') from None
                    if path=='/api/portfolio/upcoming':return self.send(200,rounds3.upcoming(store,min(max(days,1),90)),headers={'Cache-Control':'no-store'})
                    symbols=query.get('symbols',[''])[0].split(',')
                    if not 2<=len(symbols)<=5 or len(set(symbols))!=len(symbols) or any(s!=s.upper() or not store.instrument(s) for s in symbols):raise ValueError('Choose 2 to 5 known symbols')
                    return self.send(200,rounds3.compare(store,symbols,min(max(days,20),365)),headers={'Cache-Control':'no-store'})
                if path.startswith('/api/instruments/') and path.endswith('/range'):
                    symbol=urllib.parse.unquote(path.removeprefix('/api/instruments/').removesuffix('/range')).upper()
                    if not store.instrument(symbol):return self.send(404,{'error':'Unknown instrument'})
                    return self.send(200,rounds.price_range(store,symbol))
                if path=='/api/export/holdings.csv':
                    body=rounds.holdings_csv(store).encode()
                    self.send_response(200);self.headers_common();self.send_header('Content-Type','text/csv; charset=utf-8');self.send_header('Cache-Control','no-store')
                    self.send_header('Content-Disposition',f'attachment; filename="folio-holdings-{dt.date.today().isoformat()}.csv"');self.send_header('Content-Length',str(len(body)))
                    self.end_headers();self.wfile.write(body);return
                if path=='/api/export':
                    snap=store.snapshot();return self.send(200,{k:snap[k] for k in ['instruments','events','rules','alerts','topics']},headers={'Content-Disposition':'attachment; filename="folio-records.json"'})
                if path in insights.GET_ROUTES:return self.send(200,insights.GET_ROUTES[path](store,urllib.parse.urlsplit(self.path).query))
                return self.send(404,{'error':'Not found'})
            self.static(path)
        except (ValueError,KeyError,TypeError) as e:self.send(400,{'error':problem(e)})
        except TimeoutError:self.send(408,{'error':'The request took too long to arrive.'})
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        except Exception:self.send(500,{'error':'The monitor could not complete this request.'})
    def do_POST(self):
        try:
            if not self.origin_allowed():return self.send(403,{'error':'Origin is not allowed'})
            path=urllib.parse.urlsplit(self.path).path;store=self.app.store
            # Sign-in is checked before the body is read so an unsigned client cannot make the service buffer megabytes.
            if path not in ['/api/login','/api/local-session'] and not self.authorized():return self.send(401,{'error':'Sign in to your monitor'})
            data=self.body()
            if path in ['/api/login','/api/local-session']:
                ip=self.client_address[0]
                host=urllib.parse.urlsplit('http://'+self.headers.get('Host','')).hostname
                local=path=='/api/local-session' and ip in ['127.0.0.1','::1'] and host in ['localhost','127.0.0.1','::1'] and not self.headers.get('X-Forwarded-For') and not self.headers.get('Forwarded')
                # Proxied (tailnet) and rebound requests also arrive from 127.0.0.1; their bad keys must not lock out this machine's own sign-in.
                if not local:
                    with self.app.auth_lock:
                        attempts=[t for t in self.app.failures.get(ip,[]) if time.monotonic()-t<300]
                        if attempts:self.app.failures[ip]=attempts
                        else:self.app.failures.pop(ip,None) # an address with no recent failure keeps no entry
                        if len(attempts)>=10:return self.send(429,{'error':'Too many attempts. Try again in five minutes.'},headers={'Retry-After':str(max(1,int(300-(time.monotonic()-attempts[-10]))+1))})
                if not local and not secrets.compare_digest(str(data.get('key','')).encode(),self.app.secret.encode()):
                    with self.app.auth_lock:
                        self.app.failures[ip].append(time.monotonic())
                        # Forget addresses whose newest failure is older than the lockout window, so the table cannot grow without end.
                        for old in [k for k,v in self.app.failures.items() if not v or time.monotonic()-v[-1]>=300]:del self.app.failures[old]
                    return self.send(401,{'error':'The access key is incorrect.'})
                token=store.session();secure='; Secure' if self.headers.get('X-Forwarded-Proto')=='https' else ''
                return self.send(200,{'token':token},headers={'Set-Cookie':f'folio_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000{secure}'})
            if path=='/api/logout':
                token=self.headers.get('Authorization','').removeprefix('Bearer ')
                if not token:
                    c=http.cookies.SimpleCookie(self.headers.get('Cookie',''));token=c['folio_session'].value if 'folio_session' in c else ''
                with store.db() as c:c.execute('DELETE FROM sessions WHERE token_hash=?',(hashlib.sha256(token.encode()).hexdigest(),))
                return self.send(200,{'ok':True},headers={'Set-Cookie':'folio_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'})
            if path=='/api/research/discovery/review':
                result=self.app.web_discovery.review_lead(data)
                if result.get('status')=='useful' and result.get('auto_read_enabled'):
                    self.app.research.wake.set()
            elif path.startswith('/api/research/'):
                result=self.app.research.post(path.removeprefix('/api/research/'),data)
                if path=='/api/research/feed':self.app.collector.request_refresh()
            elif path=='/api/instruments':result=store.save_instrument(data)
            elif path=='/api/connections/market':
                collector=self.app.collector
                with collector.live_lock:
                    save_market_key(self.app.directory,data.get('key'))
                    collector.key=data['key']
                    collector.reset_live_prices()
                result=True
            elif path=='/api/connections/alpaca/test':
                collector=self.app.collector
                key=str(data.get('key_id') or '').strip() or collector.alpaca_key;secret=str(data.get('secret_key') or '').strip() or collector.alpaca_secret
                result=extras.alpaca_check(key,secret)
            elif path=='/api/connections/alpaca':
                key=data.get('key_id');secret=data.get('secret_key')
                collector=self.app.collector
                with collector.live_lock:
                    save_alpaca_keys(self.app.directory,key,secret)
                    collector.alpaca_key=key;collector.alpaca_secret=secret
                    collector.reset_live_prices()
                result=True
            elif path in insights.POST_ROUTES:result=insights.POST_ROUTES[path](store,data)
            elif path=='/api/portfolio/trade/reverse':
                if set(data)!={'id'}:raise ValueError('Choose one recorded trade')
                result=store.reverse_portfolio_trade(data['id'])
            elif path=='/api/portfolio/trade':result=store.post_portfolio_trade(data)
            elif path=='/api/portfolio/splits':result=store.post_portfolio_split(data)
            elif path=='/api/portfolio/target-weights':
                result={'saved':target_weights.save(store,data)}
            elif path=='/api/portfolio/risk-limits':
                store.save_portfolio_weight_limit(data);result=store.evaluate_portfolio_weight_limits()
            elif path in ('/api/portfolio/cash/import/preview','/api/portfolio/cash-import/preview'):result=self.app.portfolio_cash_import.preview(data)
            elif path in ('/api/portfolio/cash/import/commit','/api/portfolio/cash-import/commit'):result=self.app.portfolio_cash_import.commit(data)
            elif path=='/api/portfolio/cash/reverse':
                if set(data)!={'id'}:raise ValueError('Choose one recorded cash entry')
                result=store.reverse_portfolio_cash(data['id'])
            elif path=='/api/portfolio/cash':result=store.post_portfolio_cash_activity(data)
            elif path=='/api/portfolio/statement/preview':return self.send(200,{'ok':True,'result':compare_holdings_statement(store,data)})
            elif path=='/api/portfolio/import/preview':result=self.app.portfolio_import.preview(data)
            elif path=='/api/portfolio/import/commit':result=self.app.portfolio_import.commit(data)
            elif path=='/api/positions':store.save_position(data);result=True
            elif path=='/api/positions/restore':result=store.restore_position(data.get('symbol'))
            elif path=='/api/import/validate':result=extras.validate_import(store,data)
            elif path in ('/api/import/apply','/api/import/from-database'):
                try:
                    flags=(data.get('dry_run',True),data.get('overwrite_positions',False))
                    if not all(isinstance(x,bool) for x in flags):raise ValueError('dry_run and overwrite_positions must be true or false')
                    with self.app.collector.live_lock:
                        previous_feed=store.settings().get('alpaca_price_feed','iex')
                        result=migrate.apply_export(store,data.get('export'),*flags) if path=='/api/import/apply' else migrate.apply_database(store,data.get('path'),*flags)
                        if store.settings().get('alpaca_price_feed','iex')!=previous_feed:
                            store.clear_live_quotes()
                            self.app.collector.reset_live_prices()
                except migrate.ImportProblems as e:return self.send(400,{'error':'The import has problems; nothing was changed.','problems':e.problems})
            elif path=='/api/settings':
                collector=self.app.collector
                with collector.live_lock:
                    previous_feed=store.settings().get('alpaca_price_feed','iex')
                    store.update_settings(data)
                    if store.settings().get('alpaca_price_feed','iex')!=previous_feed:
                        store.clear_live_quotes()
                        collector.reset_live_prices()
                result=True
            elif path=='/api/rules':result=store.save_rule(data)
            elif path=='/api/backups/now':result={'name':rounds.manual_backup(self.app.directory,store)}
            elif path=='/api/daily-snapshot/run':result=daily_snapshot.run_now(store,self.app.directory)
            elif path=='/api/events':result=store.save_event(data)
            elif path=='/api/stories/flag':
                flag=store.set_story_flag(data.get('story_id'),data.get('read'),data.get('saved'));return self.send(200,{'ok':True,'result':flag,**flag})
            elif path=='/api/stories/flags/read-many':
                return self.send(200,{'ok':True,'result':store.mark_stories_read(data.get('story_ids'))})
            elif path=='/api/alerts/action':
                action=data.get('action');ids=data.get('ids',[data.get('id')])
                if action not in ('read','unread','snooze','unsnooze'):raise ValueError('Unknown alert action')
                if not isinstance(ids,list) or len(ids)>500 or any(not isinstance(i,str) or not i for i in ids):raise ValueError('Invalid alert selection')
                if ids and not store.mark_alerts(ids,action,data.get('hours',1)):raise ValueError('Alert not found')
                result=True
            elif path=='/api/feeds':
                symbol=str(data.get('symbol','')).upper();i=store.instrument(symbol)
                if not i or not i['verified']:raise ValueError('Confirm the instrument first')
                mode=data.get('mode')
                if mode not in (None,'feed','newsroom','sitemap','jsonfeed','wordpress'):raise ValueError('Choose a supported source type')
                url=resolve_public(data.get('url',''));label=str(data.get('label','')).strip()[:160]
                if mode=='wordpress':
                    from .web_news_crawler import is_wordpress_content_endpoint
                    if not is_wordpress_content_endpoint(url):raise ValueError('Enter a public WordPress article API URL.')
                if not label:raise ValueError('Provide a source label')
                id=hashlib.sha256((symbol+url).encode()).hexdigest()[:20]
                with store.db() as c:
                    existing=c.execute('SELECT id,symbol FROM feeds WHERE url=?',(url,)).fetchone()
                    if existing and existing['symbol']!=symbol:raise ValueError('This source is already connected to another company')
                    previous_mode='feed'
                    if existing:
                        if c.execute('SELECT 1 FROM company_wordpress_sources WHERE feed_id=?',(existing['id'],)).fetchone():previous_mode='wordpress'
                        elif c.execute('SELECT 1 FROM company_json_feed_sources WHERE feed_id=?',(existing['id'],)).fetchone():previous_mode='jsonfeed'
                        elif c.execute('SELECT 1 FROM company_sitemap_sources WHERE feed_id=?',(existing['id'],)).fetchone():previous_mode='sitemap'
                        elif c.execute('SELECT 1 FROM company_newsroom_sources WHERE feed_id=?',(existing['id'],)).fetchone():previous_mode='newsroom'
                    c.execute('INSERT INTO feeds VALUES(?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET label=excluded.label,enabled=excluded.enabled',(id,symbol,url,label,1))
                    if existing:id=existing['id']
                    if mode is None:
                        mode=previous_mode
                    if mode=='newsroom':c.execute('INSERT OR IGNORE INTO company_newsroom_sources(feed_id) VALUES(?)',(id,))
                    else:c.execute('DELETE FROM company_newsroom_sources WHERE feed_id=?',(id,))
                    if mode=='sitemap':c.execute('INSERT OR IGNORE INTO company_sitemap_sources(feed_id) VALUES(?)',(id,))
                    else:c.execute('DELETE FROM company_sitemap_sources WHERE feed_id=?',(id,))
                    if mode=='jsonfeed':c.execute('INSERT OR IGNORE INTO company_json_feed_sources(feed_id) VALUES(?)',(id,))
                    else:c.execute('DELETE FROM company_json_feed_sources WHERE feed_id=?',(id,))
                    if mode=='wordpress':c.execute('INSERT OR IGNORE INTO company_wordpress_sources(feed_id) VALUES(?)',(id,))
                    else:c.execute('DELETE FROM company_wordpress_sources WHERE feed_id=?',(id,))
                    c.execute('UPDATE feed_polling SET failures=0,next_attempt_at=NULL WHERE source_id=?',('feed:'+id,))
                    if existing and mode!=previous_mode:
                        c.execute('UPDATE feed_polling SET etag=NULL,last_modified=NULL WHERE source_id=?',('feed:'+id,))
                result=id
            elif path=='/api/feeds/discover':
                symbol=str(data.get('symbol','')).upper();instrument=store.instrument(symbol)
                if not instrument or not instrument['verified'] or instrument['status']!='watching':
                    raise ValueError('Choose a confirmed active company first')
                page_url=data.get('page_url','')
                if not isinstance(page_url,str) or len(page_url)>2048:
                    raise ValueError('Enter a valid public issuer page URL')
                page_url=resolve_public(page_url)
                try:discovered=discover_feeds(page_url,self.app.research.article_robots_cache,include_newsroom=True)
                except urllib.error.HTTPError as error:
                    raise ValueError(f'The publisher returned HTTP {error.code}; check access before trying again.') from None
                result={'symbol':symbol,'page_url':page_url,**discovered,'stories':discovered['stories'][:20]}
            elif path=='/api/feeds/discover-sitemap':
                from .providers import discover_news_sitemap
                symbol=str(data.get('symbol','')).upper();instrument=store.instrument(symbol)
                if not instrument or not instrument['verified'] or instrument['status']!='watching':
                    raise ValueError('Choose a confirmed active company first')
                url=data.get('url','')
                if not isinstance(url,str) or len(url)>2048:raise ValueError('Enter a valid sitemap URL')
                try:_,discovered=discover_news_sitemap(url,self.app.research.article_robots_cache)
                except urllib.error.HTTPError as error:
                    raise ValueError(f'The publisher returned HTTP {error.code}; check access before trying again.') from None
                result={'symbol':symbol,**discovered,'items':discovered['items'][:20]}
            elif path=='/api/feeds/discover-json':
                from .providers import discover_json_feed
                symbol=str(data.get('symbol','')).upper();instrument=store.instrument(symbol)
                if not instrument or not instrument['verified'] or instrument['status']!='watching':
                    raise ValueError('Choose a confirmed active company first')
                url=data.get('url','')
                if not isinstance(url,str) or len(url)>2048:raise ValueError('Enter a valid JSON Feed URL')
                try:discovered=discover_json_feed(url,self.app.research.article_robots_cache)
                except urllib.error.HTTPError as error:
                    raise ValueError(f'The publisher returned HTTP {error.code}; check access before trying again.') from None
                result={'symbol':symbol,'quality':discovered['quality'],
                        'stories':[{key:story.get(key) for key in ('title','url','published_at','source_date_precision')}
                                   for story in discovered['stories'][:20]]}
            elif path=='/api/feeds/discover-wordpress':
                from .providers import discover_wordpress_feed
                symbol=str(data.get('symbol','')).upper();instrument=store.instrument(symbol)
                if not instrument or not instrument['verified'] or instrument['status']!='watching':
                    raise ValueError('Choose a confirmed active company first')
                url=data.get('url','')
                if not isinstance(url,str) or len(url)>2048:raise ValueError('Enter a valid WordPress API URL')
                try:discovered=discover_wordpress_feed(url,self.app.research.article_robots_cache)
                except urllib.error.HTTPError as error:
                    raise ValueError(f'The publisher returned HTTP {error.code}; check access before trying again.') from None
                result={'symbol':symbol,'quality':discovered['quality'],'total_pages':discovered['total_pages'],
                        'stories':[{key:story.get(key) for key in ('title','url','published_at','source_date_precision')}
                                   for story in discovered['stories'][:20]]}
            elif path=='/api/refresh':
                result=self.app.collector.request_refresh()
                discovery=getattr(self.app,'web_discovery',None)
                if result and discovery:discovery.request_background_refresh()
            elif path=='/api/push/subscribe':
                if not self.app.push.available:raise ValueError('Install the optional push dependency on the service first')
                subscription=data.get('subscription',{});endpoint=public_url(subscription.get('endpoint',''))
                # Subscription delivery is an outbound HTTP request: restrict it to known push providers.
                host=urllib.parse.urlsplit(endpoint).hostname
                if not any(host==h or host.endswith('.'+h) for h in ['push.apple.com','fcm.googleapis.com','updates.push.services.mozilla.com','notify.windows.com']):raise ValueError('This browser uses a Web Push provider Folio cannot deliver to. Desktop alerts can still work on this computer; try a supported browser or device for Web Push.')
                keys=subscription.get('keys',{})
                if not isinstance(keys.get('p256dh'),str) or not isinstance(keys.get('auth'),str):raise ValueError('Invalid notification subscription')
                store.register_push_subscription(endpoint,subscription)
                result=True
            elif path=='/api/push/test':
                store.create_alert('test:'+secrets.token_hex(8),None,'FOLIO','system','Your Folio notifications are connected','This is a test notification. Quiet hours still apply.','/')
                result=push_test_report(store.settings(),self.app.push.available,len(store.rows('SELECT 1 FROM push_subscriptions')))
            else:return self.send(404,{'error':'Not found'})
            self.app.collector.wake.set();return self.send(200,{'ok':True,'result':result})
        except (ValueError,KeyError,TypeError) as e:self.send(400,{'error':problem(e)})
        except TimeoutError:self.send(408,{'error':'The request took too long to arrive.'})
        except socket.gaierror:self.send(400,{'error':'Could not look up this source address. Check the URL and your connection.'})
        except sqlite3.ProgrammingError as e:
            # A list or object where a text id belongs is a bad request, not a server fault.
            if 'binding parameter' in str(e):self.send(400,{'error':'A field in the request has the wrong type.'})
            else:self.send(500,{'error':'The monitor could not save this change.'})
        except Exception:self.send(500,{'error':'The monitor could not save this change.'})
    def do_PUT(self):
        try:
            if not self.origin_allowed():return self.send(403,{'error':'Origin is not allowed'})
            if not self.authorized():return self.send(401,{'error':'Sign in to your monitor'})
            if urllib.parse.urlsplit(self.path).path!='/api/ui-presets':return self.send(404,{'error':'Not found'})
            data=self.body();presets=data.get('presets')
            return self.send(200,{'ok':True,'result':migrate.put_presets(self.app.store,presets)})
        except (ValueError,KeyError,TypeError) as e:self.send(400,{'error':problem(e)})
        except Exception:self.send(500,{'error':'The monitor could not save this change.'})
    def do_DELETE(self):
        try:
            if not self.origin_allowed():return self.send(403,{'error':'Origin is not allowed'})
            if not self.authorized():return self.send(401,{'error':'Sign in to your monitor'})
            path=urllib.parse.urlsplit(self.path).path
            if path.startswith('/api/portfolio/target-weights/'):
                symbol=urllib.parse.unquote(path.removeprefix('/api/portfolio/target-weights/'))
                if not re.fullmatch(r'[A-Za-z0-9.\-]{1,20}',symbol):raise ValueError('Choose a valid ticker')
                target_weights.delete(self.app.store,symbol)
                return self.send(200,{'ok':True})
            if path.startswith('/api/portfolio/risk-limits/'):
                symbol=urllib.parse.unquote(path.removeprefix('/api/portfolio/risk-limits/'))
                if not re.fullmatch(r'[A-Za-z0-9.\-]{1,20}',symbol):raise ValueError('Choose a valid ticker')
                self.app.store.delete_portfolio_weight_limit(symbol)
                return self.send(200,{'ok':True})
            routes={'/api/rules/':('rules','id'),'/api/feeds/':('feeds','id'),'/api/events/':('events','id'),'/api/saved-searches/':('saved_searches','id')}
            for prefix,(table,key) in routes.items():
                if path.startswith(prefix):
                    id=urllib.parse.unquote(path.removeprefix(prefix))
                    with self.app.store.db() as c:
                        if table=='feeds':c.execute('INSERT OR REPLACE INTO official_feed_suppressions SELECT id,url,? FROM feeds WHERE id=?',(now(),id))  # before the delete: remembers the url so a default feed is not re-seeded
                        c.execute(f'DELETE FROM {table} WHERE {key}=?',(id,))
                        if table=='events':c.execute('DELETE FROM alerts WHERE event_id=?',(id,))
                        if table=='feeds':c.execute('DELETE FROM sources WHERE id=?',('feed:'+id,))
                    return self.send(200,{'ok':True})
            return self.send(404,{'error':'Not found'})
        except (ValueError,KeyError,TypeError):self.send(400,{'error':'Could not remove this record'})
        except Exception:self.send(500,{'error':'The monitor could not remove this record.'}) # a database fault is not the client's mistake
    def do_HEAD(self):
        try:
            path=urllib.parse.urlsplit(self.path).path
            if path.startswith('/api/'):return self.send_error(501) # unchanged API contract: HEAD stays unsupported there
            self.static(path,head=True)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        except Exception:self.send_error(500)
    def static(self,path,head=False):
        if '\x00' in urllib.parse.unquote(path):return self.send(404,{'error':'Not found'})
        base=ROOT/'dist';candidate=(base/urllib.parse.unquote(path).lstrip('/')).resolve()
        if not candidate.is_relative_to(base.resolve()):return self.send(404,{'error':'Not found'})
        if path=='/':candidate=base/'index.html'
        if not candidate.is_file():
            if '.' not in Path(path).name:candidate=base/'index.html'
            else:return self.send(404,{'error':'Not found'})
        if not candidate.is_file():return self.send(503,{'error':'Build the frontend first; see README.md.'})
        stat=candidate.stat();etag=f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"';kind=mimetypes.guess_type(candidate)[0] or 'application/octet-stream'
        if extras.etag_matches(self.headers.get('If-None-Match'),etag):
            self.send_response(304);self.headers_common();self.send_header('ETag',etag);self.send_header('Content-Length','0');self.end_headers();return
        body=candidate.read_bytes();gzipped=stat.st_size>1024 and kind.startswith(extras.COMPRESSIBLE) and extras.accepts_gzip(self.headers.get('Accept-Encoding',''))
        if gzipped:body=extras.gzip_file(str(candidate),stat.st_mtime_ns,stat.st_size)
        self.send_response(200);self.headers_common()
        self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('ETag',etag);self.send_header('Vary','Accept-Encoding')
        if gzipped:self.send_header('Content-Encoding','gzip')
        self.send_header('Cache-Control','no-cache' if candidate.name in ['index.html','sw.js'] else 'public, max-age=3600')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' https: http://127.0.0.1:8766 http://localhost:8766; worker-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'")
        self.end_headers()
        if not head:self.wfile.write(body)

def main():
    p=argparse.ArgumentParser(description='Folio private stock monitor');p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8766)
    p.add_argument('--data-dir',default=str(ROOT/'data'));p.add_argument('--no-network',action='store_true');p.add_argument('--backup',metavar='PATH');p.add_argument('--check',action='store_true',help='read-only integrity and schema report for the data folder, then exit');p.add_argument('--verify-backup',metavar='PATH')
    args=p.parse_args()
    if args.verify_backup:
        try:report=Store.verify_backup(args.verify_backup)
        except ValueError as e:raise SystemExit(f'Backup check failed: {e}')
        print(f"Backup is readable and passed the integrity check ({report['bytes']} bytes; rows: "+', '.join(f'{k} {v}' for k,v in report['rows'].items())+').');return
    if args.check:
        live=Path(args.data_dir)/'folio.sqlite3'
        if not live.is_file():raise SystemExit(f'No Folio database found in {Path(args.data_dir).resolve()}; nothing to check.')
        try:report=Store.verify_backup(live)
        except ValueError as e:raise SystemExit(f'Database check failed: {e}')
        print(f"Database passed the integrity check ({report['bytes']} bytes; SQLite {sqlite3.sqlite_version}; schema migrations: "+(', '.join(report['migrations']) or 'none')+'). Rows: '+', '.join(f'{k} {v}' for k,v in report['rows'].items())+'.');return
    if args.backup:
        live=Path(args.data_dir)/'folio.sqlite3'
        # Never create an empty database just to back it up: a wrong --data-dir would otherwise report success.
        if not live.is_file():raise SystemExit(f'No Folio database found in {Path(args.data_dir).resolve()}; nothing was backed up.')
        try:Store(live).backup(args.backup)
        except ValueError as e:raise SystemExit(f'Backup not created: {e}')
        print('Database backup created and verified. Keep it private.');return
    # Bind first: a duplicate launch must not initialize the shared database,
    # recover another worker's jobs, or start any background collectors.
    server=FolioHTTPServer((args.host,args.port),Handler)
    try:
        app=App(args.data_dir,not args.no_network);server.app=app
        server.daemon_threads=True
        # SIGTERM (launchd, Tauri, systemd) takes the same clean path as Ctrl+C so collectors are told to stop.
        if hasattr(signal,'SIGTERM') and threading.current_thread() is threading.main_thread():signal.signal(signal.SIGTERM,signal.default_int_handler)
        migrations=[r['version'] for r in app.store.rows('SELECT version FROM schema_migrations ORDER BY version')]
        print(f"Database ready: SQLite {sqlite3.sqlite_version}, {len(migrations)} schema migrations applied (latest: {migrations[-1] if migrations else 'none'}).",flush=True)
        extras.setup_logging(app.directory)
        backup=extras.AutoBackup(app.store,app.directory,extras.auto_backup_keep());backup.start()
        print('Startup self-check:',*extras.startup_lines(extras.capabilities(app)),sep='\n',flush=True)
        # The prints sit inside the try: a stop signal right after "ready" must still shut down cleanly.
        try:
            print(f'Folio is ready at http://{args.host}:{args.port}',flush=True)
            print(f'Remote device access key: stored in {Path(args.data_dir).resolve()/"access-key.txt"} (keep private).',flush=True)
            server.serve_forever()
        except KeyboardInterrupt:pass
        finally:backup.stop.set();app.close()
    finally:server.server_close()

if __name__=='__main__':main()
