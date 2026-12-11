"""Durable research inbox, evidence ledger, local analysis queue and report scheduler."""
import datetime as dt
import hashlib
import json
import math
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo
from ..store import now, UTC, parse_time
from ..event_dates import is_date_only_event, date_only_event_day
from ..providers import public_url
from ..market_price_feeds import MARKET_BENCHMARKS, price_feed
from ..indicators import calculate, calculate_intraday
from . import ai
from .report_evidence import prepare as prepare_report_evidence
from .schedules import SCHEDULES, slots
from ..local_semantic import LocalSemanticNews
from ..news_quality import article_text_quality
from ..publisher_reader import ARTICLE_TEXT_VERSION, MAX_ARTICLE_CHARS, RobotsPolicyCache, is_news_roundup_url, read_public_article, read_public_pdf, read_roundup_article

EXTERNAL={'macro','policy','geopolitics','trends','options','analysts','13f','expectations','history','earnings'}
DEFAULT={'enabled':False,'model':'','node':'local','auto_analyze':False,'auto_read_leads':True,'auto_filings':True,'auto_events':True,'auto_moves':True,'auto_technicals':True,'chat_url':'','delivery':'both'}
AUTO_READ_LEAD_INTERVAL=dt.timedelta(minutes=15)
AUTO_READ_LEAD_RETRY=dt.timedelta(hours=6)
AUTO_READ_LEAD_DAILY_LIMIT=6
PUBLISHER_ARTICLE_CACHE_LIMIT=250
JOB_QUEUE_ORDER_SQL="""CASE WHEN p.job_id IS NULL THEN 1 ELSE 0 END,
    p.requested_at,
    CASE WHEN (j.id LIKE 'auto-move:%' OR j.id LIKE 'auto-technical:%')
         AND julianday(j.created_at)>=julianday('now','-1 day') THEN 0 ELSE 1 END,
    CASE WHEN julianday(j.created_at)>=julianday('now','-1 day') THEN 0 ELSE 1 END,
    j.created_at"""
MODEL_EVIDENCE_MAX_ITEMS=12
MODEL_EVIDENCE_MAX_CHARS=9000
MODEL_EVIDENCE_MAX_ITEM_CHARS=8000
MODEL_TASK_MAX_CHARS=1800
MARKET_CONTEXT_TERMS=(
    'monetary policy','policy rate','interest rate decision','rate decision','rate cuts','rate cut',
    'rate hikes','rate hike','policy easing','policy tightening','treasury yield','treasury yields',
    'government bond yield','government bond yields','sovereign bond yield','bond yield','bond yields',
    'yield curve','foreign exchange','currency intervention','fx intervention','exchange rate',
    'euro area','eurozone','japanese yen','yen intervention','european central bank','bank of japan',
    'central bank','ecb','boj',
)

def sector_terms_for(instrument,symbol=None):
    groups=' '.join(instrument.get('groups') or []).casefold();symbol=(symbol or instrument.get('symbol') or '').upper();terms=[]
    if any(x in groups for x in ('compute','silicon','semiconductor','server','ai universe','expanded ai')):
        terms+=['semiconductor','chip','gpu','data center','data centre','hyperscaler','foundry','advanced packaging','artificial intelligence']
    if any(x in groups for x in ('enterprise','software','hyperscale')):
        terms+=['cloud computing','hyperscaler','enterprise software','artificial intelligence','data center','cybersecurity','cyber security','zero-day','ransomware','data breach','identity security','exploited vulnerability']
    if any(x in groups for x in ('optical','transceiver')):terms+=['optical transceiver','optical networking','data center networking']
    if any(x in groups for x in ('power','nuclear','smr','storage','baseload')):
        terms+=['nuclear energy','small modular reactor','power grid','electricity demand','energy storage','data center power',
            'regional transmission planning','electric transmission','generator interconnection','interconnection queue',
            'capacity market','resource adequacy','wholesale electricity','wholesale power','grid reliability']
    if any(x in groups for x in ('hedge','utilities','water')):terms+=['treasury bills','utilities','water infrastructure','interest rates']
    if symbol in ('SOFI','BNKU'):terms+=['bank','banking','financial services','consumer credit','regulatory capital','lending standards','credit conditions','deposit insurance']
    return list(dict.fromkeys(terms))

def context_topic_match(text,instrument,symbol=None):
    """Find a narrowly matched market or saved-group phrase in saved evidence."""
    searchable=str(text or '').casefold()
    def contains_phrase(term):
        return re.search(r'(?<![a-z0-9])'+re.escape(term)+r'(?![a-z0-9])',searchable) is not None
    market=next((term for term in MARKET_CONTEXT_TERMS if contains_phrase(term)),None)
    if market:return ('market',market)
    sector=next((term.casefold() for term in sector_terms_for(instrument,symbol) if term.casefold() in searchable),None)
    return ('sector',sector) if sector else (None,None)

def clean(value,limit=1000):return str(value or '').strip()[:limit]

def document_sections(text,limit=6000):
    """Split bounded source text near natural breaks while preserving every character."""
    if limit<2:raise ValueError('Section limit is too small')
    sections=[]
    while len(text)>limit:
        minimum=limit//2
        boundary=text.rfind('\n\n',minimum,limit)
        if boundary>=minimum:
            boundary+=2
        else:
            sentences=list(re.finditer(r'[.!?][\"\'\)\]]*\s+',text[minimum:limit]))
            boundary=minimum+sentences[-1].end() if sentences else -1
        if boundary<minimum:
            boundary=text.rfind(' ',minimum,limit)
            if boundary>=minimum:boundary+=1
        if boundary<minimum:boundary=limit
        sections.append(text[:boundary]);text=text[boundary:]
    if text:sections.append(text)
    return sections
def analysis_failure_detail(error):
    """Return a safe, actionable reason without storing model output or internals."""
    if isinstance(error,ValueError):
        reason=str(error).lower()
        if 'quote or citation' in reason:return 'A generated quote or citation did not match the saved evidence.'
        if 'number absent' in reason or 'introduced a number' in reason:return 'The model added a number that was not in its cited evidence.'
        if 'trading recommendation' in reason:return 'The response included investment advice and was withheld.'
        if 'source credibility' in reason:return 'The response questioned a named source’s credibility without evidence.'
        if 'repeated' in reason:return 'The response repeated a fact, inference, or uncertainty.'
        if 'json' in reason or 'structure' in reason or 'analysis size' in reason:return 'The model response did not match Folio’s required format.'
        return 'The response did not pass Folio’s evidence and safety checks.'
    if isinstance(error,TimeoutError):return 'The local AI worker did not finish the review in time.'
    if type(error).__name__ in ('HTTPError','URLError','ConnectionError'):
        return 'Folio could not complete the request with the local AI worker.'
    return 'The local review could not be completed.'

def join_scope_notes(*notes):
    unique=[]
    for note in notes:
        note=clean(note,5000)
        if note and not any(note in existing for existing in unique):
            unique=[existing for existing in unique if existing not in note]
            unique.append(note)
    return ' '.join(unique)
def stamp(value):return parse_time(clean(value,80)).astimezone(UTC).isoformat()
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def source_item(id,title,text,url='',source='',published_at='',symbol=''):
    return dict(id=id,title=title,text=text,url=url,source=source,published_at=published_at,symbol=symbol)

def quarter_comparison_evidence(symbol, period, filed, facts):
    """Supplement displayed comparisons with saved facts available by the review filing date."""
    labels={'revenue':'Revenue','diluted_eps':'Diluted EPS','operating_income':'Operating income','net_income':'Net income','operating_cash_flow':'Operating cash flow','capital_expenditures':'Capital expenditures'}
    try:
        current_date=dt.date.fromisoformat(period)
        filing_date=dt.date.fromisoformat(filed)
    except ValueError:return []
    eligible=[]
    for fact in facts:
        try:
            end=dt.date.fromisoformat(fact['period_end']); fact_filed=dt.date.fromisoformat(fact['filed'])
            url=urlsplit(fact['source_url'])
            if (fact['period_type']!='quarter' or fact['metric'] not in labels or end>current_date or fact_filed>filing_date
                or url.scheme!='https' or url.hostname not in ('www.sec.gov','sec.gov') or url.username or url.password
                or not url.path.startswith('/Archives/edgar/data/')):continue
            float(fact['value'])
        except (ValueError,TypeError,KeyError):continue
        eligible.append((fact,end))
    selected=[]
    for metric,label in labels.items():
        current=next((pair for pair in eligible if pair[0]['metric']==metric and pair[1]==current_date),None)
        if not current:continue
        selected.append(current[0])
        for lower,upper,target in ((70,120,90),(330,400,365)):
            candidates=[pair for pair in eligible if pair[0]['metric']==metric and pair[0]['unit']==current[0]['unit'] and lower<=(current_date-pair[1]).days<=upper]
            if candidates:selected.append(min(candidates,key=lambda pair:abs((current_date-pair[1]).days-target))[0])
    evidence=[]
    for fact in selected:
        unit='USD per share' if 'shares' in fact['unit'].lower() else fact['unit']
        value=format(float(fact['value']),'.15g')
        text=(f"SEC CompanyFacts standardized value: {symbol}, {labels[fact['metric']]} = {value} {unit}; "
              f"quarterly reporting period from {fact['period_start']} to {fact['period_end']}; form {fact['form']}, filed {fact['filed']}; standard XBRL tag {fact['tag']}. This is a reported fact, not an estimate.")
        evidence.append(source_item(f"sec-fact:{symbol}:{fact['metric']}:{fact['period_end']}",labels[fact['metric']],text,fact['source_url'],f"SEC CompanyFacts ({fact['form']})",fact['filed']+'T00:00:00+00:00',symbol))
    return evidence

def bound_model_evidence(evidence):
    """Keep local inference inside a conservative prompt budget and report omissions."""
    evidence=list(evidence or []);selected=[];changed=False
    for original in evidence[:MODEL_EVIDENCE_MAX_ITEMS]:
        item=dict(original);text=str(item.get('text') or '')
        if len(text)>MODEL_EVIDENCE_MAX_ITEM_CHARS:
            item['text']=text[:MODEL_EVIDENCE_MAX_ITEM_CHARS];changed=True
        candidate=selected+[item]
        if len(json.dumps(candidate,ensure_ascii=False))>MODEL_EVIDENCE_MAX_CHARS:
            base=len(json.dumps(selected,ensure_ascii=False)) if selected else 2
            empty=dict(item,text='')
            allowance=MODEL_EVIDENCE_MAX_CHARS-base-len(json.dumps(empty,ensure_ascii=False))-2
            if allowance<120:break
            item['text']=text[:allowance]
            candidate=selected+[item]
            if len(json.dumps(candidate,ensure_ascii=False))>MODEL_EVIDENCE_MAX_CHARS:break
            changed=True
        selected.append(item)
    if len(selected)<len(evidence):changed=True
    note=''
    if changed:
        note=f'The local model reviewed bounded excerpts from {len(selected)} of {len(evidence)} supplied sources (up to {MODEL_EVIDENCE_MAX_CHARS:,} characters total). The complete source ledger remains available in the report.'
    return selected,note

def story_analysis_source_id(payload):
    """Identify dedicated single-story reviews, never cross-source briefings."""
    if not isinstance(payload,dict):return None
    evidence=payload.get('evidence');task=payload.get('task','')
    if not isinstance(evidence,list) or len(evidence)!=1 or not isinstance(evidence[0],dict):return None
    dedicated=(task=='news' or task.startswith('Analyze only this source item about ') or task.startswith('Explain what this source reports and possible implications.'))
    return evidence[0].get('id') if dedicated else None

def story_evidence_revision(payload):
    """Return the substantive RSS revision a single-story review analyzed."""
    if not isinstance(payload,dict):return None
    evidence=payload.get('evidence')
    if not isinstance(evidence,list) or len(evidence)!=1 or not isinstance(evidence[0],dict):return None
    item=evidence[0]
    if not str(item.get('id') or '').startswith('rss:'):return None
    try:return max(1,int(item.get('content_revision',1)))
    except (TypeError,ValueError):return 1

def article_analysis_metadata(payload):
    evidence=payload.get('evidence') if isinstance(payload,dict) else None
    if not isinstance(evidence,list) or len(evidence)!=1 or not isinstance(evidence[0],dict):return {}
    item=evidence[0]
    if item.get('article_origin') not in ('company','market','lead') or not isinstance(item.get('article_source_id'),str) or not isinstance(item.get('article_captured_at'),str):return {}
    return {key:item[key] for key in ('article_origin','article_source_id','article_captured_at')}

def review_source_links(payload):
    """Expose only bounded public source labels and links, never review prompts or excerpts."""
    if not isinstance(payload,dict):return []
    evidence=[]
    for key in ('evidence','comparison_evidence'):
        rows=payload.get(key)
        if isinstance(rows,list):
            for item in rows:
                if isinstance(item,dict):
                    is_comp=key=='comparison_evidence' or bool(item.get('comparison_for')) or item.get('change_status')=='earlier'
                    evidence.append((item,is_comp))
    links=[];seen=set()
    for item,is_comp in evidence[:MODEL_EVIDENCE_MAX_ITEMS*2]:
        try:href=public_url(clean(item.get('url'),2048))
        except (TypeError,ValueError):continue
        if href in seen:continue
        seen.add(href)
        title=re.sub(r'\s+',' ',clean(item.get('title'),500)).strip()[:240]
        source=re.sub(r'\s+',' ',clean(item.get('source'),300)).strip()[:120]
        published_at=clean(item.get('published_at'),80)
        symbol=re.sub(r'[^A-Za-z0-9.\-]','',clean(item.get('symbol'),24))[:20]
        link={'title':title,'source':source,'published_at':published_at,'symbol':symbol,'url':href}
        if is_comp:
            link['comparison']=True
        links.append(link)
    return links

def safe_article_result(result):
    """Keep source-validated quotes; do not publish unsupported model inferences."""
    result=dict(result)
    result['reasoning']=[]
    result['uncertainties']=[item for item in result.get('uncertainties',[]) if item==ai.PARTIAL_REVIEW_NOTICE]
    note='Only source-validated quotations are shown; model-generated implications and uncertainties are withheld.'
    scope=result.get('scope_note') or ''
    if note not in scope:
        result['scope_note']=join_scope_notes(scope,note)
    return result

def source_story_key(evidence):
    """Fingerprint one excerpt across feeds without conflating distinct source text."""
    if not isinstance(evidence,dict):return None
    raw_url=str(evidence.get('url') or '').strip()
    if not raw_url:return None
    try:
        parsed=urlsplit(public_url(raw_url))
        host=(parsed.hostname or '').lower().removeprefix('www.')
        path=re.sub(r'/+$','',parsed.path) or '/'
        query=urlencode(sorted((key,value) for key,value in parse_qsl(parsed.query,keep_blank_values=True)
                               if not key.lower().startswith('utm_') and key.lower() not in {'fbclid','gclid','mc_cid','mc_eid'}))
        url=urlunsplit((parsed.scheme.lower(),host+(':'+str(parsed.port) if parsed.port else ''),path,query,''))
    except (TypeError,ValueError):return None
    text=' '.join(str(evidence.get('text') or '').casefold().split())
    if not text:return None
    return hashlib.sha256((url+'\n'+text).encode('utf-8')).hexdigest()

def equivalent_story_job(rows,evidence,*,dedicated_only=False,statuses=None):
    """Find an existing analysis of the same exact URL and excerpt, across feed IDs."""
    key=source_story_key(evidence)
    if not key:return None
    allowed=set(statuses or ('queued','running','ready'))
    rank={'ready':0,'running':1,'queued':2,'error':3}
    for row in sorted(rows,key=lambda item:rank.get(item.get('status'),4)):
        if row.get('status') not in allowed:continue
        try:payload=json.loads(row['payload'])
        except (KeyError,TypeError,ValueError):continue
        if dedicated_only and not story_analysis_source_id(payload):continue
        items=payload.get('evidence') if isinstance(payload,dict) else None
        if isinstance(items,list) and len(items)==1 and source_story_key(items[0])==key:return row['id']
    return None

def has_substantive_excerpt(evidence):
    """Keep title-only RSS records out of automatic inference; they remain readable."""
    text=str(evidence.get('text') or '')
    title=str(evidence.get('title') or '')
    _,_,excerpt=text.partition('\n')
    if not excerpt.strip():return False
    normalize=lambda value:re.sub(r'[^a-z0-9]+',' ',value.casefold()).strip()
    title_words=set(normalize(title).split())
    excerpt_words=[word for word in normalize(excerpt).split() if word not in title_words]
    # RSS descriptions commonly repeat the title, append a publisher name, or say
    # only "read more". Require actual additional source detail before auto-AI.
    detail=' '.join(excerpt_words)
    return len(excerpt_words)>=8 and len(detail)>=45

def market_evidence_task(evidence):
    if str(evidence.get('id','')).startswith('treasury:yield-curve:'):
        return ('Review only the dated U.S. Treasury par-yield data supplied. State the reporting date and exact available maturities/rates, then describe the deterministic day-over-day basis-point changes. Explain at most one general, cautious market implication; do not say rates caused any stock move without direct evidence. The Treasury table gives indicative par yields based on bid-side quotations, not transactions, and its date has no exact publication time. Separate reported data from inference, note freshness and missing coverage, and give no forecasts or trade advice.')
    return ('Review only the supplied source excerpt. State one important source-reported fact with one exact short quote when available. Add at most one concise inference only when the excerpt supports a specific, explainable link to a tracked company or to an AI, semiconductor, hyperscaler, optical, power, nuclear, or macro theme. If no specific link is supported, leave reasoning empty; do not manufacture a generic connection just to relate the story to markets. Separate fact from inference. Do not claim this item explains a stock or market move unless the excerpt explicitly says so; do not invent a catalyst, sentiment, price effect, source details, publication details, or missing article content. Use at most one brief uncertainty, and only when it changes how the reported fact or supported inference should be interpreted. No trade advice. Folio displays the source and publication time separately. This is a partial excerpt, not a full article or complete market coverage.')

def market_evidence_max_age(evidence):
    return dt.timedelta(days=7) if str(evidence.get('id','')).startswith('treasury:yield-curve:') else dt.timedelta(hours=48)

def market_evidence_job_id(evidence):
    """Keep prior reviews intact and give each substantive RSS revision its own job."""
    evidence_id=str(evidence.get('id') or '')
    base='auto-market:'+evidence_id
    if evidence_id.startswith('rss:'):
        try:revision=int(evidence.get('content_revision',1))
        except (TypeError,ValueError):revision=1
        if revision>1:return base+':content:'+str(revision)
    return base

def x_posts(payload,moment):
    if payload.get('timeline')!='following':raise ValueError('Only Following timeline exports are accepted; never For You')
    posts=payload.get('posts')
    if not isinstance(posts,list) or len(posts)>300:raise ValueError('Import at most 300 posts')
    result=[]
    for p in posts:
        if not isinstance(p,dict):raise ValueError('Invalid post')
        date=parse_time(clean(p.get('published_at'),80)).astimezone(UTC)
        if date>moment or moment-date>dt.timedelta(hours=20):continue
        media=p.get('media_types')
        if not isinstance(media,list) or any(str(x).lower() not in ['image','photo','text'] for x in media) or p.get('contains_video'):continue
        url=public_url(p.get('url',''));u=__import__('urllib.parse',fromlist=['urlsplit']).urlsplit(url)
        match=re.fullmatch(r'/([A-Za-z0-9_]{1,15})/status/(\d+)',u.path)
        handle=clean(p.get('handle'),30).lstrip('@')
        if u.hostname not in ['x.com','www.x.com','twitter.com','www.twitter.com'] or not match or match[1].lower()!=handle.lower() or u.query or u.fragment:raise ValueError('Each post needs its matching source handle and original status link')
        text=clean(p.get('text'),12000)
        if not text:continue
        result.append(source_item('x:'+match[2],'@'+handle,text,url,'@'+handle,date.isoformat(),clean(p.get('symbol'),32).upper()))
    return result

class Research:
    def __init__(self,store):
        from ..worker_heartbeat import WorkerHeartbeat
        self.heartbeat=WorkerHeartbeat()
        self.store=store;self.stop=threading.Event();self.wake=threading.Event();self.startup_briefing_lock=threading.Lock();self.article_gate=threading.BoundedSemaphore(2);self.article_lock=threading.Lock();self.article_last={};self.article_robots_cache=RobotsPolicyCache();self.model_status={'status':'setup','message':'Use Check installed models to check the selected local AI worker. No paid AI API is used.','models':[]};self._last_model_probe=0.0
        with store.db() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS research_config(id INTEGER PRIMARY KEY,body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS report_schedules(id TEXT PRIMARY KEY,body TEXT NOT NULL,activated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS report_runs(id TEXT PRIMARY KEY,schedule_id TEXT NOT NULL,slot TEXT NOT NULL,created_at TEXT NOT NULL,status TEXT NOT NULL,body TEXT NOT NULL,UNIQUE(schedule_id,slot));
            CREATE TABLE IF NOT EXISTS report_pins(run_id TEXT PRIMARY KEY REFERENCES report_runs(id) ON DELETE CASCADE,pinned_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS report_notes(run_id TEXT PRIMARY KEY REFERENCES report_runs(id) ON DELETE CASCADE,body TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_evidence(id TEXT PRIMARY KEY,kind TEXT NOT NULL,body TEXT NOT NULL,imported_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_evidence_versions(evidence_id TEXT NOT NULL REFERENCES research_evidence(id) ON DELETE CASCADE,revision INTEGER NOT NULL CHECK(revision>=1),observed_at TEXT,body TEXT NOT NULL,change_kind TEXT NOT NULL CHECK(change_kind IN ('initial','content','metadata')),PRIMARY KEY(evidence_id,revision));
            CREATE TABLE IF NOT EXISTS research_documents(id TEXT PRIMARY KEY,title TEXT NOT NULL,symbol TEXT,body TEXT NOT NULL,url TEXT,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_jobs(id TEXT PRIMARY KEY,label TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL,result TEXT,error TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_priority(job_id TEXT PRIMARY KEY,requested_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS diary(id TEXT PRIMARY KEY,symbol TEXT NOT NULL,body TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS report_outbox(run_id TEXT PRIMARY KEY,status TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_feeds(id TEXT PRIMARY KEY,label TEXT NOT NULL,kind TEXT NOT NULL,url TEXT UNIQUE NOT NULL,enabled INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS research_feed_suppressions(kind TEXT NOT NULL,url TEXT NOT NULL,removed_at TEXT NOT NULL,PRIMARY KEY(kind,url));
            CREATE TABLE IF NOT EXISTS news_reading(event_id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,read_at TEXT NOT NULL,read_version TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS publisher_article_reads(origin TEXT NOT NULL,source_id TEXT NOT NULL,source_url TEXT NOT NULL,final_url TEXT NOT NULL,article_text TEXT NOT NULL,fetched_at TEXT NOT NULL,truncated INTEGER NOT NULL,extractor_version INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(origin,source_id));
            CREATE INDEX IF NOT EXISTS publisher_article_reads_source ON publisher_article_reads(origin,source_url);
            CREATE TABLE IF NOT EXISTS publisher_article_access(origin TEXT NOT NULL,source_id TEXT NOT NULL,source_url TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('available','blocked','unavailable')),message TEXT NOT NULL DEFAULT '',checked_at TEXT NOT NULL,PRIMARY KEY(origin,source_id));
            CREATE INDEX IF NOT EXISTS publisher_article_access_status ON publisher_article_access(origin,status,checked_at DESC);
            CREATE TABLE IF NOT EXISTS discovery_article_auto_state(id INTEGER PRIMARY KEY CHECK(id=1),next_run_at TEXT,last_run_at TEXT,last_lead_id TEXT);
            INSERT OR IGNORE INTO discovery_article_auto_state(id) VALUES(1);
            CREATE TABLE IF NOT EXISTS issuer_page_checks(event_id TEXT PRIMARY KEY,signature TEXT NOT NULL,last_attempt TEXT NOT NULL,next_attempt_at TEXT NOT NULL,status TEXT NOT NULL,last_success TEXT,completed_at TEXT);
            CREATE TABLE IF NOT EXISTS issuer_page_observations(event_id TEXT NOT NULL,signature TEXT NOT NULL,revision INTEGER NOT NULL,observed_at TEXT NOT NULL,base TEXT NOT NULL,text TEXT NOT NULL,PRIMARY KEY(event_id,signature,revision));
            CREATE TABLE IF NOT EXISTS issuer_page_analysis_pending(event_id TEXT NOT NULL,signature TEXT NOT NULL,revision INTEGER NOT NULL,PRIMARY KEY(event_id,signature,revision));
            CREATE INDEX IF NOT EXISTS research_jobs_updated_idx ON research_jobs(updated_at DESC,created_at DESC);
            CREATE INDEX IF NOT EXISTS research_jobs_status_updated_idx ON research_jobs(status,updated_at DESC);
            CREATE INDEX IF NOT EXISTS research_jobs_article_idx ON research_jobs(
                json_extract(payload,'$.evidence[0].article_origin'),
                json_extract(payload,'$.evidence[0].article_source_id'),
                json_extract(payload,'$.evidence[0].article_captured_at'),
                updated_at DESC
            ) WHERE json_valid(payload) AND json_extract(payload,'$.evidence[0].article_origin') IS NOT NULL;
            CREATE INDEX IF NOT EXISTS research_evidence_kind_imported_idx ON research_evidence(kind,imported_at DESC);
            CREATE INDEX IF NOT EXISTS research_evidence_versions_observed_idx ON research_evidence_versions(evidence_id,revision DESC);
            ''')
            article_read_columns={row['name'] for row in c.execute('PRAGMA table_info(publisher_article_reads)')}
            if 'extractor_version' not in article_read_columns:
                c.execute('ALTER TABLE publisher_article_reads ADD COLUMN extractor_version INTEGER NOT NULL DEFAULT 0')
            # Older public-page reviews may contain unsupported inferences.
            # Preserve validated quotations while removing those claims.
            article_rows=c.execute("SELECT id,payload,result FROM research_jobs WHERE status='ready' AND result IS NOT NULL AND json_valid(payload) AND json_extract(payload,'$.evidence[0].article_origin') IN ('company','market','lead')").fetchall()
            for row in article_rows:
                try:
                    payload=json.loads(row['payload']);old=json.loads(row['result'])
                    if not article_analysis_metadata(payload) or not isinstance(old,dict):continue
                    corrected=safe_article_result(old)
                    if corrected!=old:c.execute('UPDATE research_jobs SET result=? WHERE id=?',(json.dumps(corrected),row['id']))
                except (ValueError,TypeError,KeyError):continue
            c.execute('INSERT OR IGNORE INTO research_config VALUES(1,?)',(json.dumps(DEFAULT),))
            for s in SCHEDULES:c.execute('INSERT OR IGNORE INTO report_schedules VALUES(?,?,?)',(s['id'],json.dumps(s),now()))
            # Refresh briefing guidance for existing workspaces without replacing
            # user-edited delivery times, enabled state, or calendar gates.
            briefing=next(s for s in SCHEDULES if s['id']=='briefing')
            row=c.execute('SELECT body FROM report_schedules WHERE id=?',('briefing',)).fetchone()
            if row:
                saved=json.loads(row['body'])
                if saved.get('description')!=briefing['description']:
                    saved['description']=briefing['description']
                    c.execute('UPDATE report_schedules SET body=? WHERE id=?',(json.dumps(saved),'briefing'))
            c.execute("UPDATE research_jobs SET status='queued',error='Recovered after service restart' WHERE status='running'")
            for name in ('URLError','TimeoutError','ConnectionResetError','ConnectionAbortedError','BrokenPipeError'):
                c.execute("UPDATE research_jobs SET status='queued',error=NULL,updated_at=? WHERE status='error' AND error LIKE ?",(now(),f'Local analysis failed: {name}.%'))
            # Correct only queued event evidence; finished analyses remain untouched.
            for row in c.execute("SELECT j.id,j.payload,e.id AS event_id,e.* FROM research_jobs j JOIN events e ON j.id IN ('earnings-event:' || e.id, 'company-event:' || e.id) WHERE j.status='queued'").fetchall():
                event=dict(row)
                if not is_date_only_event(event):continue
                try:
                    payload=json.loads(row['payload']); stamp=event['occurs_at']
                    day=date_only_event_day(event,store.settings()['timezone']).isoformat()
                    replacement=f'Source-reported event date: {day}. No event time was supplied.'
                    changed=False
                    for item in payload.get('evidence',[]):
                        if not isinstance(item,dict) or item.get('id')!=event['event_id']:continue
                        old='Manually confirmed event time: '+stamp
                        if old in item.get('text',''):
                            item['text']=item['text'].replace(old,replacement);changed=True
                    for value in (stamp,parse_time(stamp).isoformat()):
                        if value in payload.get('task',''):
                            payload['task']=payload['task'].replace(value,day+' (date only; no event time supplied)');changed=True
                    if changed:c.execute("UPDATE research_jobs SET payload=? WHERE id=? AND status='queued'",(json.dumps(payload),row['id']))
                except (ValueError,TypeError,KeyError):continue
            for row in c.execute("SELECT id,payload FROM research_jobs WHERE status='error' AND error LIKE 'Local analysis failed: HTTPError.%'").fetchall():
                payload=json.loads(row['payload']);bounded,note=bound_model_evidence(payload.get('evidence'))
                if note:
                    payload['evidence']=bounded;payload['scope_note']=join_scope_notes(payload.get('scope_note',''),note)
                    payload['task']=clean(payload.get('task'),MODEL_TASK_MAX_CHARS)
                    c.execute("UPDATE research_jobs SET status='queued',payload=?,error=NULL,updated_at=? WHERE id=?",(json.dumps(payload),now(),row['id']))
        self.archive_fts_available=self._ensure_news_search_index()
        self.semantic_news=LocalSemanticNews(store,self.stop)
    def _ensure_news_search_index(self):
        """Build a small FTS5 candidate index; archive LIKE predicates remain authoritative."""
        def refresh(predicate):
            return f"""
                DELETE FROM news_archive_fts
                WHERE rowid IN (SELECT e.rowid FROM events e WHERE {predicate});
                INSERT INTO news_archive_fts(rowid,event_id,symbol,title,summary,source,article_text)
                SELECT e.rowid,COALESCE(e.id,''),COALESCE(e.symbol,''),COALESCE(e.title,''),
                       COALESCE(e.summary,''),COALESCE(e.source,''),
                       TRIM(COALESCE(ac.article_text,'')) || ' ' || COALESCE((
                           SELECT page.article_text FROM publisher_article_reads page
                           WHERE page.origin='company' AND page.source_url=TRIM(e.url)
                           ORDER BY page.fetched_at DESC,page.source_id DESC LIMIT 1
                       ),'')
                FROM events e LEFT JOIN event_article_content ac ON ac.event_id=e.id
                WHERE {predicate};
            """
        try:
            with self.store.db() as c:
                c.execute('''CREATE VIRTUAL TABLE IF NOT EXISTS news_archive_fts USING fts5(
                    event_id UNINDEXED,symbol,title,summary,source,article_text)''')
                c.executescript(f'''
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_event_insert
                    AFTER INSERT ON events BEGIN
                        {refresh('e.rowid=NEW.rowid')}
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_event_update
                    AFTER UPDATE OF symbol,title,summary,source,url ON events BEGIN
                        {refresh('e.rowid IN (OLD.rowid,NEW.rowid)')}
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_event_delete
                    AFTER DELETE ON events BEGIN
                        DELETE FROM news_archive_fts WHERE rowid=OLD.rowid;
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_content_insert
                    AFTER INSERT ON event_article_content BEGIN
                        {refresh('e.id=NEW.event_id')}
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_content_update
                    AFTER UPDATE OF article_text ON event_article_content BEGIN
                        {refresh('e.id IN (OLD.event_id,NEW.event_id)')}
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_content_delete
                    AFTER DELETE ON event_article_content BEGIN
                        {refresh('e.id=OLD.event_id')}
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_page_insert
                    AFTER INSERT ON publisher_article_reads WHEN NEW.origin='company' BEGIN
                        {refresh("e.kind IN ('news','company') AND (e.id=NEW.source_id OR TRIM(e.url)=TRIM(NEW.source_url))")}
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_page_update
                    AFTER UPDATE OF origin,source_id,source_url,article_text,fetched_at ON publisher_article_reads
                    WHEN OLD.origin='company' OR NEW.origin='company' BEGIN
                        {refresh("e.kind IN ('news','company') AND ((OLD.origin='company' AND (e.id=OLD.source_id OR TRIM(e.url)=TRIM(OLD.source_url))) OR (NEW.origin='company' AND (e.id=NEW.source_id OR TRIM(e.url)=TRIM(NEW.source_url))))")}
                    END;
                    CREATE TRIGGER IF NOT EXISTS news_archive_fts_page_delete
                    AFTER DELETE ON publisher_article_reads WHEN OLD.origin='company' BEGIN
                        {refresh("e.kind IN ('news','company') AND (e.id=OLD.source_id OR TRIM(e.url)=TRIM(OLD.source_url))")}
                    END;
                ''')
                if c.execute("SELECT 1 FROM schema_migrations WHERE version='news_archive_fts_v1'").fetchone() is None:
                    c.execute('DELETE FROM news_archive_fts')
                    c.execute('''INSERT INTO news_archive_fts(rowid,event_id,symbol,title,summary,source,article_text)
                        SELECT e.rowid,COALESCE(e.id,''),COALESCE(e.symbol,''),COALESCE(e.title,''),
                               COALESCE(e.summary,''),COALESCE(e.source,''),
                               TRIM(COALESCE(ac.article_text,'')) || ' ' || COALESCE((
                                   SELECT page.article_text FROM publisher_article_reads page
                                   WHERE page.origin='company' AND page.source_url=TRIM(e.url)
                                   ORDER BY page.fetched_at DESC,page.source_id DESC LIMIT 1
                               ),'')
                        FROM events e LEFT JOIN event_article_content ac ON ac.event_id=e.id''')
                    c.execute('INSERT INTO schema_migrations(version,applied_at) VALUES(?,?)',('news_archive_fts_v1',now()))
            return True
        except sqlite3.OperationalError:
            # Python builds without SQLite FTS5 keep the established LIKE path.
            return False
    def config(self):
        config={**DEFAULT,**json.loads(self.store.rows('SELECT body FROM research_config WHERE id=1')[0]['body'])}
        for key in ['enabled','auto_analyze','auto_read_leads','auto_filings','auto_events','auto_moves','auto_technicals']:
            if not isinstance(config.get(key),bool):config[key]=DEFAULT[key]
        return config
    def schedules(self):
        return [{**json.loads(r['body']),'activated_at':r['activated_at']} for r in self.store.rows('SELECT * FROM report_schedules ORDER BY rowid')]
    def start(self):
        self.semantic_news.start()
        self.thread=threading.Thread(target=self.run,daemon=True,name='folio-research');self.thread.start()
    def run(self):
        while not self.stop.is_set():
            self.heartbeat.start();success=False
            try:self.tick();success=True
            except Exception:self.store.source('research','Research scheduler','error','A cycle failed; pending jobs are retained and will retry.')
            finally:self.heartbeat.finish(success)
            self.wake.wait(10);self.wake.clear()
    def tick(self,moment=None,process=True):
        moment=moment or dt.datetime.now(UTC)
        for s in self.schedules():
            for slot in slots(s,moment,self.store.settings()['timezone'],parse_time(s['activated_at'])):
                self.make_report(s['id'],slot,moment)
        config=self.config()
        pending=self.store.rows("SELECT COUNT(*) AS n FROM research_jobs WHERE status IN ('queued','running')")[0]['n']
        news_room=max(0,100-pending)
        if config['enabled'] and config['auto_analyze'] and news_room:
            queued=0;active={i['symbol'] for i in self.store.instruments() if i['verified'] and i['status']=='watching'}
            # A model change must not enqueue every already-seen news item again.
            story_jobs=self.store.rows('SELECT id,status,payload FROM research_jobs ORDER BY created_at DESC')
            known_news={source_id for row in story_jobs
                        for source_id in [story_analysis_source_id(json.loads(row['payload']))] if source_id}
            for e in self.store.rows("SELECT * FROM events WHERE kind IN ('news','company','filing') ORDER BY published_at DESC LIMIT 1000"):
                if e['id'] in known_news:continue
                if e['symbol'] in active and dt.timedelta(0)<=moment-parse_time(e['published_at'])<dt.timedelta(hours=24):
                    if e['kind']=='filing' and (not config['auto_filings'] or not re.search(r'filed (?:8-K|10-K|10-Q|6-K|20-F)(?:/A)?$',e['title'])):continue
                    evidence=[self.event_evidence(e)]
                    if e['kind']!='filing' and not has_substantive_excerpt(evidence[0]):continue
                    if equivalent_story_job(story_jobs,evidence[0]):continue
                    payload=dict(model=config['model'],node=config['node'],evidence=evidence,task='news')
                    if e['kind']=='filing':payload.update(fetch_url=e['url'],filing_analysis_version=2)
                    key=digest(payload)
                    if not self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(key,)):
                        job_id=self.enqueue(e['title'],evidence,'news',e['url'] if e['kind']=='filing' else None);queued+=1
                        story_jobs.insert(0,{'id':job_id,'status':'queued','payload':json.dumps({'evidence':evidence})})
                        if queued>=min(12,news_room):break
            # Company-story reviews carry verified ticker context. Queue those first;
            # the broader market pass reuses them when the URL and excerpt are exact.
            if news_room>queued:self.auto_analyze_market_evidence(moment,limit=min(4,news_room-queued))
        if config['enabled'] and config.get('auto_filings',True):self.auto_analyze_recent_earnings(moment,limit=1)
        if config['enabled'] and config.get('auto_events',True):self.auto_analyze_upcoming_events(moment,limit=2)
        if config['enabled'] and config.get('auto_moves',True):
            self.analyze_recent_moves(moment)
            self.auto_refresh_significant_moves(moment)
        if config['enabled'] and config.get('auto_technicals',True):self.analyze_recent_technical_alerts(moment)
        if process:
            # A single supported issuer page is checked per scheduler pass. The
            # feature is isolated from the feed record and uses the shared
            # public-IP-pinned, robots-aware article fetch path.
            try:
                from .issuer_monitor import refresh_one, queue_one
                refresh_one(self,moment)
                queue_one(self)
            except Exception:
                self.store.source('issuer-page-history','Official issuer page history','error',
                                  'A page check failed; saved feed items and prior observations are unchanged.')
            try:self.auto_read_useful_lead(moment)
            except Exception:self.store.source('search:lead-pages','Public discovery page reader','error',
                                               'A public page review could not complete; saved leads and prior source text remain unchanged.')
            try:self.auto_read_eia_article(moment)
            except Exception:self.store.source('research:eia-pages','EIA public article reader','error',
                                               'A public article check failed; saved feed evidence remains available.')
            for feed_url,host,path,source_id,label in (
                ('https://www.federalreserve.gov/feeds/press_all.xml','www.federalreserve.gov','/newsevents/pressreleases/','research:fed-pages','Federal Reserve public article reader'),
                ('https://www.energy.gov/rss/ne/2282917','www.energy.gov','/ne/articles/','research:doe-pages','DOE nuclear public article reader'),
                ('https://www.nasa.gov/news-release/feed/','www.nasa.gov','/news-release/','research:nasa-pages','NASA public article reader'),
                ('https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml','www.fda.gov','/news-events/press-announcements/','research:fda-pages','FDA public article reader')):
                try:self.auto_read_official_article(moment,feed_url,host,path,source_id,label)
                except Exception:self.store.source(source_id,label,'error','A public article check failed; saved feed evidence remains available.')
            try:self.auto_read_nist_article(moment)
            except Exception:self.store.source('research:nist-readers','NIST public article readers','error','The NIST reader rotation could not complete; saved feed evidence remains available.')
            try:self.queue_deferred_lead_review(moment)
            except Exception:self.store.source('search:lead-review','Discovery article analysis','error',
                                               'A saved discovery article could not be queued; its public text remains available.')
            self.process_one()
        note=' Automatic news reviews wait for queue capacity; recent eligible items are reconsidered as work completes.' if config['enabled'] and config['auto_analyze'] and not news_room else ''
        self.store.source('research','Research scheduler','ok','Running. Reports with incomplete inputs are saved with coverage gaps. Chat delivery waits for a supported bridge.'+note,True)
    def queue_deferred_lead_review(self,moment=None):
        """Reconsider saved useful pages skipped while the local queue was full."""
        config=self.config()
        if not (config['enabled'] and config['auto_analyze'] and config.get('auto_read_leads',True)):
            return False
        if self.store.rows("SELECT COUNT(*) AS n FROM research_jobs WHERE status IN ('queued','running')")[0]['n']>=100:
            return False
        moment=moment or dt.datetime.now(UTC)
        cutoff=(moment.astimezone(UTC)-dt.timedelta(days=7)).isoformat()
        candidates=self.store.rows('''SELECT a.lead_id FROM web_discovery_article_reads a
            JOIN web_discovery_lead_reviews r ON r.lead_id=a.lead_id AND r.status='useful'
            JOIN publisher_article_reads p ON p.origin='lead' AND p.source_id=a.lead_id
            WHERE a.status='available' AND a.message LIKE '%local review queue is full%'
              AND p.fetched_at>=? AND r.reviewed_at>=?
            ORDER BY a.fetched_at,a.lead_id LIMIT 1''',(cutoff,cutoff))
        if not candidates:return False
        lead_id=candidates[0]['lead_id']
        try:
            self.analyze_saved_article({'id':lead_id,'origin':'lead'})
            message='Public page text is saved. Local source review queued after capacity became available.'
            status='ok'
        except (ValueError,TypeError,KeyError):
            message='Public page text is saved. Automatic review could not be queued; review it manually.'
            status='partial'
        with self.store.db() as c:
            c.execute("UPDATE web_discovery_article_reads SET message=? WHERE lead_id=? AND status='available'",(message,lead_id))
        self.store.source('search:lead-review','Discovery article analysis',status,message,status=='ok')
        return True
    def auto_read_nist_article(self,moment=None):
        """Rotate NIST feeds and make at most one host request per 15 minutes."""
        moment=moment or dt.datetime.now(UTC)
        sources=(
            ('https://www.nist.gov/news-events/electronics/rss.xml','/news-events/news/','research:nist-pages','NIST electronics public article reader'),
            ('https://www.nist.gov/news-events/information%20technology/rss.xml','/news-events/news/','research:nist-it-pages','NIST information technology public article reader'),
            ('https://www.nist.gov/news-events/cybersecurity/rss.xml','/news-events/news/','research:nist-cyber-pages','NIST cybersecurity public article reader'),
            ('https://www.nist.gov/news-events/standards/rss.xml','/news-events/news/','research:nist-standards-pages','NIST standards public article reader'),
            ('https://www.nist.gov/blogs/cybersecurity-insights/rss.xml','/blogs/cybersecurity-insights/','research:nist-blog-pages','NIST cybersecurity insights reader'))
        ids=[source[2] for source in sources]
        rows=self.store.rows('SELECT id,last_attempt FROM sources WHERE id IN ('+','.join('?' for _ in ids)+')',tuple(ids))
        last={}
        for row in rows:
            try:last[row['id']]=parse_time(row['last_attempt'])
            except (ValueError,TypeError,OverflowError):pass
        if any(moment-t<dt.timedelta(minutes=15) for t in last.values()):return False
        oldest=dt.datetime.min.replace(tzinfo=UTC)
        for feed,path,source_id,label in sorted(sources,key=lambda source:last.get(source[2],oldest)):
            try:
                if self.auto_read_official_article(moment,feed,'www.nist.gov',path,source_id,label):return True
            except Exception:
                self.store.source(source_id,label,'error','A public article check failed; saved feed evidence remains available.')
                return True
        return False

    def auto_read_eia_article(self,moment=None):
        """Read at most one saved official EIA story per 15 minutes when its feed is enabled."""
        return self.auto_read_official_article(moment,'https://www.eia.gov/rss/todayinenergy.xml','www.eia.gov','/todayinenergy/','research:eia-pages','EIA public article reader')

    def auto_read_official_article(self,moment,feed_url,host,path,source_id,label):
        """Fetch a bounded saved article from one enabled official source."""
        moment=moment or dt.datetime.now(UTC)
        feed=self.store.rows('SELECT label FROM research_feeds WHERE url=? AND enabled=1',(feed_url,))
        if not feed:return False
        previous=self.store.rows('SELECT last_attempt FROM sources WHERE id=?',(source_id,))
        if previous and previous[0]['last_attempt']:
            try:
                if moment-parse_time(previous[0]['last_attempt'])<dt.timedelta(minutes=15):return False
            except (ValueError,TypeError,OverflowError):pass
        cutoff=(moment-dt.timedelta(days=30)).isoformat();retry=(moment-dt.timedelta(days=1)).isoformat()
        prefixes=tuple('https://'+domain+path for domain in (host,host.removeprefix('www.')))
        rows=self.store.rows('''SELECT e.id,e.body FROM research_evidence e
            WHERE e.imported_at>=? AND json_valid(e.body) AND json_extract(e.body,'$.source')=?
              AND (substr(lower(json_extract(e.body,'$.url')),1,length(?))=?
                   OR substr(lower(json_extract(e.body,'$.url')),1,length(?))=?)
              AND NOT EXISTS (SELECT 1 FROM publisher_article_reads p WHERE p.origin='market' AND p.source_id=e.id AND p.source_url=json_extract(e.body,'$.url') AND p.extractor_version=?)
              AND NOT EXISTS (SELECT 1 FROM publisher_article_access a WHERE a.origin='market' AND a.source_id=e.id AND a.source_url=json_extract(e.body,'$.url') AND a.checked_at>=?)
            ORDER BY e.imported_at DESC,e.id DESC LIMIT 100''',(cutoff,feed[0]['label'],prefixes[0],prefixes[0],prefixes[1],prefixes[1],ARTICLE_TEXT_VERSION,retry))
        for row in rows:
            try:
                item=json.loads(row['body']);parts=urlsplit(item.get('url',''))
                if parts.scheme!='https' or parts.hostname not in (host,host.removeprefix('www.')) or not parts.path.lower().startswith(path):continue
            except (ValueError,TypeError,AttributeError):continue
            self.store.source(source_id,label,'running','Checking one saved story using the public, robots-aware reader.',False)
            result=self.read_saved_article({'id':row['id'],'origin':'market','text_source':'publisher_page'})
            available=result.get('status')=='available' and result.get('source')=='publisher_page'
            reason=clean(result.get('message') or '',250)
            self.store.source(source_id,label,'ok' if available else 'partial',
                              'A public article was saved for the reader.' if available else
                              ('The public page could not be saved. '+reason if reason else 'The article page was unavailable; the saved feed excerpt remains available.'),available)
            return True
        return False

    def auto_read_useful_lead(self,moment=None):
        """Read a small number of user-rated public leads under the shared robots-aware limits."""
        moment=moment or dt.datetime.now(UTC)
        config=self.config()
        if not config.get('auto_read_leads',True):return False
        moment=moment.astimezone(UTC);stamp=moment.isoformat();retry_at=(moment+AUTO_READ_LEAD_RETRY).isoformat()
        state=self.store.rows('SELECT next_run_at FROM discovery_article_auto_state WHERE id=1')[0]
        if state['next_run_at']:
            try:
                if parse_time(state['next_run_at'])>moment:return False
            except (TypeError,ValueError):pass
        recent=(moment-dt.timedelta(hours=24)).isoformat()
        reads=self.store.rows('''SELECT COUNT(*) AS n FROM web_discovery_article_reads
            WHERE last_attempt_at>=? AND status IN ('reading','available','blocked','unavailable','error')''',(recent,))[0]['n']
        if reads>=AUTO_READ_LEAD_DAILY_LIMIT:
            self.store.source('search:lead-pages','Public discovery page reader','ok',
                f'The low-volume limit of {AUTO_READ_LEAD_DAILY_LIMIT} useful search-result pages per 24 hours has been reached. No additional publisher pages will be fetched until the window rolls forward.',True)
            return False
        retry_cutoff=(moment-dt.timedelta(minutes=20)).isoformat();fresh_cutoff=(moment-dt.timedelta(days=7)).isoformat()
        candidates=self.store.rows('''SELECT l.id,l.title FROM web_discovery_leads l
            JOIN web_discovery_lead_reviews r ON r.lead_id=l.id AND r.status='useful'
            LEFT JOIN web_discovery_article_reads a ON a.lead_id=l.id
            WHERE r.reviewed_at>=? AND l.last_seen_at>=?
              AND NOT EXISTS (SELECT 1 FROM publisher_article_reads p WHERE p.origin='lead' AND p.source_id=l.id
                    AND p.source_url=l.canonical_url AND p.extractor_version=? AND p.fetched_at>=?)
              AND (a.lead_id IS NULL OR a.status='queued'
                   OR (a.status IN ('unavailable','error') AND COALESCE(a.next_attempt_at,'')<=?)
                   OR (a.status='reading' AND COALESCE(a.last_attempt_at,'')<=?)
                   OR (a.status='available' AND COALESCE(a.fetched_at,'')<=?))
            ORDER BY r.reviewed_at DESC,l.last_seen_at DESC,l.id DESC LIMIT 1''',
            ((moment-dt.timedelta(days=7)).isoformat(),(moment-dt.timedelta(days=30)).isoformat(),ARTICLE_TEXT_VERSION,fresh_cutoff,stamp,retry_cutoff,fresh_cutoff))
        if not candidates:return False
        lead=candidates[0];next_cycle=(moment+AUTO_READ_LEAD_INTERVAL).isoformat()
        with self.store.db() as c:
            c.execute('UPDATE discovery_article_auto_state SET next_run_at=?,last_run_at=?,last_lead_id=? WHERE id=1',(next_cycle,stamp,lead['id']))
            c.execute('''INSERT INTO web_discovery_article_reads(lead_id,status,message,last_attempt_at,next_attempt_at,fetched_at)
                VALUES(?,?,?,?,?,NULL) ON CONFLICT(lead_id) DO UPDATE SET status='reading',message=excluded.message,
                last_attempt_at=excluded.last_attempt_at,next_attempt_at=excluded.next_attempt_at''',
                (lead['id'],'reading','Reading a user-rated public page under publisher rules.',stamp,retry_at))
        self.store.source('search:lead-pages','Public discovery page reader','running',
            'Reading one recently user-rated Useful lead. Folio checks robots.txt, uses a bounded request, applies publisher pacing, and stops at paywalls.',False)
        try:result=self.read_saved_article({'id':lead['id'],'origin':'lead'})
        except Exception:
            result={'status':'unavailable','message':'The public page could not be read. Folio will wait before another attempt.'}
        status=result.get('status');message=clean(result.get('message'),500)
        if status=='available' and result.get('text'):
            message='Public page text is saved. The search lead stays separate from confirmed news and alerts.'
            queue_state='not queued'
            if config['enabled'] and config['auto_analyze']:
                pending=self.store.rows("SELECT COUNT(*) AS n FROM research_jobs WHERE status IN ('queued','running')")[0]['n']
                if pending<100:
                    try:
                        self.analyze_saved_article({'id':lead['id'],'origin':'lead'})
                        queue_state='Local source review queued.'
                    except (ValueError,TypeError,KeyError):queue_state='Local review was not queued; the saved page remains available for manual review.'
                else:queue_state='The local review queue is full; the saved page remains available for manual review.'
            else:queue_state='Automatic local analysis is off; you can review the saved page manually.'
            message=message+' '+queue_state
            with self.store.db() as c:
                c.execute('''UPDATE web_discovery_article_reads SET status='available',message=?,next_attempt_at=NULL,fetched_at=? WHERE lead_id=?''',
                    (message,result.get('fetched_at') or stamp,lead['id']))
            self.store.source('search:lead-pages','Public discovery page reader','ok',
                f'Read one Useful search lead from {lead["title"][:120]}. {message} No news item or alert was created.',True)
            return True
        if status=='blocked':
            message=message or 'Publisher rules or access restrictions prevented reading this page.'
            with self.store.db() as c:c.execute("UPDATE web_discovery_article_reads SET status='blocked',message=?,next_attempt_at=NULL WHERE lead_id=?",(message,lead['id']))
            self.store.source('search:lead-pages','Public discovery page reader','partial',
                'A user-rated page could not be read under its public access rules. Folio did not bypass the restriction. '+message,False)
            return True
        delay=AUTO_READ_LEAD_RETRY
        spaced=re.search(r'about (\d+) seconds',message,re.I)
        if spaced:
            try:delay=max(dt.timedelta(seconds=60),min(AUTO_READ_LEAD_RETRY,dt.timedelta(seconds=int(spaced.group(1))+5)))
            except (TypeError,ValueError,OverflowError):pass
        retry_at=(moment+delay).isoformat()
        message=message or 'The publisher page was unavailable; Folio will retry later without bypassing its rules.'
        with self.store.db() as c:c.execute("UPDATE web_discovery_article_reads SET status='unavailable',message=?,next_attempt_at=? WHERE lead_id=?",(message,retry_at,lead['id']))
        self.store.source('search:lead-pages','Public discovery page reader','partial',
            'A user-rated page did not provide readable text. Folio saved the result and scheduled a limited retry. '+message,False)
        return True
    def auto_analyze_market_evidence(self,moment,limit=4):
        """Queue a small, deduplicated batch of recent, substantive market RSS excerpts."""
        from .evidence_history import records as evidence_records
        rows=evidence_records(self.store,limit=500,kinds=('news','macro','policy','geopolitics'))
        queued=0;story_jobs=self.store.rows('SELECT id,status,payload FROM research_jobs ORDER BY created_at DESC')
        for row in rows:
            evidence=row['item']
            try:age=moment-parse_time(evidence.get('activity_at') or evidence.get('published_at',''))
            except (ValueError,TypeError):continue
            if age<dt.timedelta(0) or age>market_evidence_max_age(evidence) or not has_substantive_excerpt(evidence):continue
            job_id=market_evidence_job_id(evidence)
            if self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(job_id,)):continue
            # A matching excerpt can belong to an earlier RSS revision (for
            # example, if a publisher corrects and later reverts an item). Keep
            # each substantive revision independently reviewable in the UI.
            revision=max(1,int(evidence.get('content_revision',1) or 1))
            if not (str(evidence.get('id','')).startswith('rss:') and revision>1):
                if equivalent_story_job(story_jobs,evidence):continue
            label=clean(evidence.get('title') or 'Market source',260)
            self.enqueue(label,[evidence],market_evidence_task(evidence),job_id=job_id);queued+=1
            story_jobs.insert(0,{'id':job_id,'status':'queued','payload':json.dumps({'evidence':[evidence]})})
            if queued>=limit:break
        return queued
    def event_evidence(self,e,include_article=False):
        text=e['title']+'\n'+(e.get('summary') or '')
        if include_article:
            article=self.store.rows('SELECT article_text FROM event_article_content WHERE event_id=?',(e['id'],))
            if article and article[0].get('article_text'):
                text+='\n\nPublisher-supplied RSS/Atom text (may be an excerpt; bounded to 6,000 characters):\n'+article[0]['article_text'][:6000]
        if e.get('occurs_at'):
            text+=('\nSource-reported event date: '+date_only_event_day(e,self.store.settings()['timezone']).isoformat()+'. No event time was supplied.' if is_date_only_event(e) else '\nScheduled event time: '+e['occurs_at'])
        return source_item(e['id'],e['title'],text,e['url'],e['source'],e['published_at'],e['symbol'])
    def add_saved_issuer_excerpt(self,evidence,event,moment,c=None):
        """Enrich report evidence only with an exact, saved issuer-page snapshot as of its cutoff."""
        if event.get('kind')!='company' or (event.get('summary') or '').strip():return evidence
        from ..issuer_articles import supported
        if not supported(event.get('symbol'),event.get('url')):return evidence
        base=self.event_evidence(event);signature=digest(base)
        if c is None:
            observations=self.store.rows('SELECT revision,observed_at,base,text FROM issuer_page_observations WHERE event_id=? AND signature=? ORDER BY revision DESC LIMIT 20',(event['id'],signature))
        else:
            observations=c.execute('SELECT revision,observed_at,base,text FROM issuer_page_observations WHERE event_id=? AND signature=? ORDER BY revision DESC LIMIT 20',(event['id'],signature)).fetchall()
        for observation in observations:
            try:
                observed=parse_time(observation['observed_at'])
                text=observation['text']
                if observed>moment or json.loads(observation['base'])!=base or not isinstance(text,str) or not 1<=len(text)<=4800:continue
            except (ValueError,TypeError,KeyError):continue
            enriched=dict(evidence)
            enriched.update(text=event['title']+'\n'+text,source=event['source']+' · official issuer page',
                            excerpt_origin='issuer_page',issuer_page_retrieved_at=observation['observed_at'],
                            content_updated_at=observation['observed_at'])
            return enriched
        return evidence
    def nearby_publisher_news(self,symbol,window_start,window_end,limit=3):
        """Return substantive, ticker-matched publisher excerpts in a move window."""
        result=[];seen_urls=set()
        for row in self.store.rows("SELECT id,body FROM research_evidence WHERE kind='news' AND julianday(json_extract(body,'$.published_at')) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(json_extract(body,'$.published_at')) DESC, imported_at DESC LIMIT 750",(window_start.isoformat(),window_end.isoformat())):
            item=json.loads(row['body'])
            if symbol not in [value.strip() for value in str(item.get('symbol') or '').split(',')] or not has_substantive_excerpt(item):continue
            try:published=parse_time(item.get('published_at',''))
            except (ValueError,TypeError):continue
            if not window_start<=published<=window_end:continue
            source_url=item.get('url','')
            if source_url and source_url in seen_urls:continue
            if source_url:seen_urls.add(source_url)
            result.append(source_item(row['id'],item.get('title','Publisher news'),item.get('text',''),item.get('url',''),item.get('source','Publisher news'),item.get('published_at',''),symbol))
            if len(result)>=limit:break
        return result
    def capabilities(self):
        sources={s['id']:s for s in self.store.rows('SELECT * FROM sources')}
        records=self.store.rows("SELECT kind,MAX(imported_at) AS latest,COUNT(*) AS count FROM research_evidence WHERE id NOT LIKE 'rss:%' GROUP BY kind")
        external={r['kind']:r for r in records};result={}
        for id,label in [('news','Company news'),('prices','Daily prices'),('filings','SEC filings'),('earnings','Earnings calendar'),('macro','Macro calendar/news'),('policy','Politics/policy'),('geopolitics','Geopolitics'),('options','Unusual options'),('analysts','Analyst changes'),('trends','Google Trends'),('13f','13F ownership'),('expectations','Consensus expectations'),('history','1–2 year results context'),('x','X Following evidence'),('x_live','X live scans'),('diary','Investment diary')]:
            status='missing';message='No source connected. Import cited evidence to include this coverage.';latest=None
            if id in ['news','prices','filings']:
                prefixes={'news':('news','feed:'),'prices':('price:',),'filings':('sec:',)}[id]
                relevant=[s for key,s in sources.items() if any(key==p or key.startswith(p) for p in prefixes)]
                good=[s for s in relevant if s['last_success']]
                if good:
                    latest=max(s['last_success'] for s in good);status='partial';message='Connected sources only; verify per-source health and timestamps. Coverage is not exhaustive.'
                if id=='news':message+=' Massive updates hourly; company feeds are polled every five minutes.'
            elif id=='earnings':
                if self.store.rows("SELECT 1 FROM events WHERE kind='earnings' LIMIT 1"):status='partial';message='Manually confirmed calendar; no complete consensus or reported-results feed.'
            elif id=='diary':status='available';message='Your saved entries; empty months receive a logging reminder.'
            elif id=='x_live':message='Not connected. Official X API access is metered; free continuous Following scans are not available in this build.'
            if id in external:
                status='imported';latest=external[id]['latest'];message='Manually imported source evidence; not a live feed and not proof of complete coverage.'
            feeds=self.store.rows('SELECT * FROM research_feeds WHERE kind=? AND enabled=1',(id,))
            connected=[sources.get('researchfeed:'+f['id']) for f in feeds]
            connected=[s for s in connected if s and s['last_success']]
            if connected:
                status='partial';latest=max(s['last_success'] for s in connected);message='Connected topic RSS sources; excerpts only, not comprehensive coverage. Review publication dates and source health.'
            if latest and (dt.datetime.now(UTC)-parse_time(latest)).total_seconds()>86400:status='stale'
            result[id]=dict(label=label,status=status,message=message,last_update=latest)
        return result
    def news_coverage(self,hours=168):
        """Summarize saved tracked-company news across the archive without changing it."""
        if isinstance(hours,bool) or not isinstance(hours,int) or hours not in (24,168,720):
            raise ValueError('Choose a coverage window of 24, 168, or 720 hours')
        coverage_now=dt.datetime.now(UTC)
        coverage_cutoff=(coverage_now-dt.timedelta(hours=hours)).isoformat()
        coverage_end=coverage_now.isoformat()
        def activity_for_sql(published,updated,change,body):
            try:
                source_date=parse_time(published)
                if change=='metadata':
                    if not body:return None
                    content=json.loads(body) if isinstance(body,str) else body
                    if not isinstance(content,dict) or not content.get('published_at'):return None
                    source_date=min(source_date,parse_time(content['published_at']))
                updated_at=parse_time(updated) if updated else None
                activity=updated_at if updated_at and updated_at>source_date else source_date
                return activity.astimezone(UTC).isoformat()
            except (ValueError,KeyError,TypeError,AttributeError,OverflowError):
                return None
        with self.store.db() as c:
            c.create_function('folio_coverage_activity',4,activity_for_sql)
            items=[dict(row) for row in c.execute('''
                WITH versions AS MATERIALIZED (
                    SELECT e.rowid AS seq,e.symbol,e.title,e.published_at,e.summary,
                        CASE WHEN ac.article_text IS NOT NULL AND TRIM(ac.article_text)<>'' THEN 1 ELSE 0 END AS has_feed_text,
                        (SELECT MAX(observed_at) FROM event_versions v WHERE v.event_id=e.id AND v.revision>1 AND v.change_kind='content') AS updated,
                        (SELECT change_kind FROM event_versions v WHERE v.event_id=e.id ORDER BY revision DESC LIMIT 1) AS change_kind,
                        (SELECT body FROM event_versions v WHERE v.event_id=e.id AND v.change_kind IN ('initial','content') ORDER BY revision DESC LIMIT 1) AS content_body
                    FROM events e LEFT JOIN event_article_content ac ON ac.event_id=e.id
                    WHERE e.occurs_at IS NULL AND e.kind IN ('news','company','filing')
                ), activity AS MATERIALIZED (
                    SELECT *,CASE WHEN julianday(published_at)<=julianday(?)
                        THEN folio_coverage_activity(published_at,updated,change_kind,content_body)
                        END AS activity_at
                    FROM versions
                ), recent_activity AS MATERIALIZED (
                    SELECT *,CASE WHEN julianday(activity_at) BETWEEN julianday(?) AND julianday(?) THEN 1 ELSE 0 END AS recent
                    FROM activity
                ), totals AS (
                    SELECT symbol,COUNT(*) AS total_count,SUM(recent) AS recent_count,
                        SUM(CASE WHEN recent=1 AND has_feed_text=1 THEN 1 ELSE 0 END) AS feed_text_count,
                        SUM(CASE WHEN recent=1 AND has_feed_text=0 AND TRIM(COALESCE(summary,''))<>'' THEN 1 ELSE 0 END) AS excerpt_count,
                        SUM(CASE WHEN recent=1 AND has_feed_text=0 AND TRIM(COALESCE(summary,''))='' THEN 1 ELSE 0 END) AS headline_count
                    FROM recent_activity GROUP BY symbol
                ), latest AS (
                    SELECT *,ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY julianday(activity_at) DESC,seq DESC) AS rn
                    FROM activity WHERE julianday(activity_at)<=julianday(?)
                )
                SELECT i.symbol,i.name,COALESCE(t.total_count,0) AS total_count,COALESCE(t.recent_count,0) AS recent_count,
                    COALESCE(t.feed_text_count,0) AS feed_text_count,COALESCE(t.excerpt_count,0) AS excerpt_count,COALESCE(t.headline_count,0) AS headline_count,
                    latest.activity_at AS latest_at,latest.title AS latest_title
                FROM instruments i LEFT JOIN totals t ON t.symbol=i.symbol
                    LEFT JOIN latest ON latest.symbol=i.symbol AND latest.rn=1
                WHERE i.verified=1 AND i.status='watching'
                ORDER BY recent_count DESC,julianday(latest_at) DESC,i.symbol
            ''',(coverage_end,coverage_cutoff,coverage_end,coverage_end))]
        return {'hours':hours,'generated_at':coverage_end,'items':items}

    def publisher_page_coverage(self,days=30):
        """Summarize recent public-page reader outcomes by publisher host, without URLs or article text."""
        from ..source_url_identity import source_url_identity
        if isinstance(days,bool) or not isinstance(days,int) or days not in (7,30,90):
            raise ValueError('Choose a publisher coverage window of 7, 30, or 90 days')
        generated=dt.datetime.now(UTC)
        cutoff=(generated-dt.timedelta(days=days)).isoformat()
        outcomes={}

        def record(url,status,stamp,has_text=False,truncated=False):
            try:
                identity=source_url_identity(url)
                if not identity:return
                parsed=urlsplit(identity)
                if not parsed.hostname:return
                host=parsed.hostname.lower().rstrip('.')
                if host.startswith('www.'):host=host[4:]
                checked=parse_time(stamp).astimezone(UTC).isoformat()
            except (ValueError,TypeError,AttributeError):return
            previous=outcomes.get(identity)
            if previous and previous['checked_at']>checked:return
            outcomes[identity]={'host':host,'status':status,'checked_at':checked,
                           'has_text':bool(has_text),'truncated':bool(truncated)}

        accesses=self.store.rows("""SELECT source_url,status,checked_at FROM publisher_article_access
            WHERE julianday(checked_at)>=julianday(?) ORDER BY julianday(checked_at) DESC LIMIT 2000""",(cutoff,))
        for item in accesses:
            record(item.get('source_url'),item.get('status'),item.get('checked_at'))
        reads=self.store.rows("""SELECT source_url,fetched_at,truncated FROM publisher_article_reads
            WHERE extractor_version=? AND TRIM(article_text)<>''
            AND julianday(fetched_at)>=julianday(?)
            ORDER BY julianday(fetched_at) DESC LIMIT ?""",(ARTICLE_TEXT_VERSION,cutoff,PUBLISHER_ARTICLE_CACHE_LIMIT))
        for item in reads:
            record(item.get('source_url'),'available',item.get('fetched_at'),True,item.get('truncated'))

        publishers={}
        for item in outcomes.values():
            row=publishers.setdefault(item['host'],{'publisher':item['host'],'checked':0,'text_saved':0,
                'blocked':0,'unavailable':0,'capture_limited':0,'last_checked':item['checked_at']})
            row['checked']+=1
            if item['status']=='available' and item['has_text']:
                row['text_saved']+=1
                if item['truncated']:row['capture_limited']+=1
            elif item['status']=='blocked':row['blocked']+=1
            elif item['status']=='unavailable':row['unavailable']+=1
            if item['checked_at']>row['last_checked']:row['last_checked']=item['checked_at']
        all_items=list(publishers.values())
        items=sorted(all_items,key=lambda item:(-item['checked'],-item['text_saved'],item['publisher']))[:40]
        totals={'publishers':len(all_items),'checked':sum(item['checked'] for item in all_items),
                'text_saved':sum(item['text_saved'] for item in all_items),'blocked':sum(item['blocked'] for item in all_items),
                'unavailable':sum(item['unavailable'] for item in all_items),
                'capture_limited':sum(item['capture_limited'] for item in all_items)}
        return {'days':days,'generated_at':generated.isoformat(),'items':items,'totals':totals,
                'note':'Distinct publisher URLs Folio explicitly checked or saved during this window. This is a sample of requested stories, not a publisher catalog or guarantee of full-text access.'}

    def recent_market_evidence(self,limit=500):
        from .evidence_history import records as evidence_records
        moment=dt.datetime.now(UTC)
        items=[]
        for record in evidence_records(self.store,limit=limit,kinds=('news','macro','policy','geopolitics'),not_after=moment):
            item=record['item']
            try:
                if parse_time(item['published_at'])>moment or parse_time(item['activity_at'])>moment:continue
            except (ValueError,KeyError,TypeError):continue
            items.append(item)
        return items

    def saved_market_mentions(self,symbol):
        """Find explicit company mentions in saved market sources without writing archive state."""
        from .evidence_history import records as evidence_records
        from ..providers import publisher_mentions_instrument
        from ..source_url_identity import source_url_identity
        if not isinstance(symbol,str) or not re.fullmatch(r'[A-Z0-9.-]{1,15}',symbol):raise ValueError('Choose a valid ticker')
        instrument=self.store.instrument(symbol)
        if not instrument or not instrument.get('verified') or instrument.get('status')!='watching':raise ValueError('Choose a verified tracked company')
        records=evidence_records(self.store,limit=15000,kinds=('news','macro','policy','geopolitics'))
        moment=dt.datetime.now(UTC);cutoff=moment-dt.timedelta(days=365);items=[];seen=set()
        for record in records:
            item=record['item']
            try:published=parse_time(item['published_at'])
            except (ValueError,TypeError,KeyError,OverflowError):continue
            if published<cutoff or published>moment:continue
            if publisher_mentions_instrument(item.get('title',''),item.get('text',''),instrument):
                identity=source_url_identity(item.get('url'))
                if not identity or identity in seen:continue
                seen.add(identity)
                items.append({key:(str(item.get(key) or '')[:1200] if key=='text' else item.get(key,'')) for key in ('id','title','text','url','source','published_at','symbol')})
        return {'symbol':symbol,'items':items[:100],'matches':len(items),'scanned':len(records),'scan_limited':len(records)==15000,'result_limited':len(items)>100,'days':365}

    def search_reports(self, query, offset=0):
        """Search saved report bodies without loading the entire library into the UI."""
        query=str(query or '').strip()
        if not query or len(query)>120 or offset<0 or offset>100000:
            raise ValueError('Enter a report search of 1 to 120 characters')
        rows=self.store.rows('''SELECT id,created_at,status,body,EXISTS(SELECT 1 FROM report_pins p WHERE p.run_id=report_runs.id) AS pinned,
            COALESCE((SELECT n.body FROM report_notes n WHERE n.run_id=report_runs.id),'') AS note FROM report_runs
            WHERE json_valid(body) AND (EXISTS(SELECT 1 FROM report_notes n WHERE n.run_id=report_runs.id AND instr(lower(n.body),lower(?))>0) OR EXISTS (
                SELECT 1 FROM json_tree(CASE WHEN json_valid(body) THEN body ELSE '{}' END) AS field
                WHERE field.type='text' AND instr(lower(field.value),lower(?))>0))
            ORDER BY created_at DESC,id DESC LIMIT 26 OFFSET ?''',(query,query,offset))
        more=len(rows)>25
        for row in rows[:25]:row['body']=json.loads(row['body'])
        return {'items':rows[:25],'has_more':more,'offset':offset}

    def saved_storylines(self,days=7,query='',scope='all',symbol=''):
        """Cluster a bounded, point-in-time selection of saved public news."""
        from .news_clusters import cluster_headlines, unique_article_count
        if type(days) is not int or days not in (1,7,30):raise ValueError('Choose 1, 7, or 30 days')
        if not isinstance(query,str) or len(query)>160:raise ValueError('Invalid storyline search')
        if scope not in ('all','company','market'):raise ValueError('Choose a storyline source scope')
        if not isinstance(symbol,str) or (symbol and not re.fullmatch(r'[A-Z0-9.-]{1,15}',symbol)):raise ValueError('Choose a valid ticker')
        moment=dt.datetime.now(UTC);cutoff=(moment-dt.timedelta(days=days)).isoformat();stamp=moment.isoformat()
        needle=query.strip().casefold()
        # Restrict both source sets before merging. A single SQLite read
        # transaction keeps the saved records consistent for this one request.
        with self.store.db() as c:
            c.execute('BEGIN')
            events=c.execute('''SELECT id,symbol,title,url,published_at,source,summary FROM events
                WHERE kind IN ('news','company') AND occurs_at IS NULL
                  AND julianday(published_at) BETWEEN julianday(?) AND julianday(?)
                ORDER BY julianday(published_at) DESC,id DESC LIMIT 601''',(cutoff,stamp)).fetchall() if scope!='market' else []
            market=c.execute('''SELECT id,body FROM research_evidence WHERE kind IN ('news','macro','policy','geopolitics')
                AND json_valid(body) AND julianday(json_extract(body,'$.published_at')) BETWEEN julianday(?) AND julianday(?)
                ORDER BY julianday(json_extract(body,'$.published_at')) DESC,id DESC LIMIT 601''',(cutoff,stamp)).fetchall() if scope!='company' else []
        items=[{'id':r['id'],'symbol':r['symbol'] or '', 'title':r['title'] or '', 'url':r['url'] or '', 'published_at':r['published_at'], 'source':r['source'] or '', 'text':(r['summary'] or '')[:1200], 'origin':'company'} for r in events] if scope!='market' else []
        for row in market if scope!='company' else ():
            try:item=json.loads(row['body'])
            except (ValueError,TypeError):continue
            if not isinstance(item,dict):continue
            items.append({key:str(item.get(key) or '')[:limit] for key,limit in (('title',400),('text',1200),('url',2048),('published_at',80),('source',240),('symbol',2048))}|{'id':row['id'],'origin':'market'})
        topic_patterns=(('AI chips',r'\b(?:semiconductor|chips?|gpu|foundry|wafer|hbm)\b'),('AI infrastructure',r'\b(?:data cent(?:er|re)s?|cloud|server|hyperscalers?|compute)\b'),('Energy',r'\b(?:power|electricity|nuclear|reactor|uranium|grid|energy)\b'),('Policy',r'\b(?:tariff|sanction|regulation|export controls?|trade policy)\b'))
        valid_items=[];invalid_dates=0
        for item in items:
            try:published=parse_time(item['published_at'])
            except (TypeError,ValueError,OverflowError):
                invalid_dates+=1
                continue
            item['_published_sort']=published
            valid_items.append(item)
            text=item['title']+' '+item['text']
            item['industry_themes']=[name for name,pattern in topic_patterns if re.search(pattern,text,re.I)]
        items=valid_items
        items.sort(key=lambda item:(item.pop('_published_sort'),item['id']),reverse=True)
        truncated=len(items)>600;items=items[:600]
        clusters=cluster_headlines(items)
        if needle:
            clusters=[cluster for cluster in clusters if any(needle in str(label).casefold()
                      for label in cluster.get('source_labels', [])) or any(needle in ' '.join(str(item.get(field) or '')
                      for field in ('title','text','source','symbol')).casefold() for item in cluster['items'])]
        if symbol:
            from ..providers import publisher_mentions_instrument
            instrument=self.store.instrument(symbol)
            if instrument and instrument.get('verified') and instrument.get('status')=='watching':
                for cluster in clusters:
                    cluster['matched_by_text']=any(publisher_mentions_instrument(item['title'],item['text'],instrument) for item in cluster['items'])
                clusters=[cluster for cluster in clusters if symbol in cluster['symbols'] or cluster['matched_by_text']]
            else:
                clusters=[cluster for cluster in clusters if symbol in cluster['symbols']]
        return {'items':clusters,'scanned':len(items),'invalid_dates':invalid_dates,'unique_articles':unique_article_count(items),'truncated':truncated,'as_of':stamp,'days':days,'query':query.strip(),'scope':scope,'symbol':symbol,'note':'Candidate groups use saved text and dates. Similar wording or domains do not prove the same event, independent reporting, agreement, or price impact.'}

    def overview_research(self):
        """Return the data needed by the Overview research card without report ledgers."""
        jobs=self.store.rows('SELECT id,label,status,result FROM research_jobs ORDER BY updated_at DESC,created_at DESC LIMIT 100')
        for job in jobs:job['result']=json.loads(job['result']) if job['result'] else None
        rows=self.store.rows("SELECT id,created_at,status,body FROM report_runs WHERE schedule_id='briefing' ORDER BY created_at DESC,id DESC LIMIT 1")
        for row in rows:
            body=json.loads(row['body'])
            row['body']={key:body.get(key) for key in ('title','analysis_job','analysis_note','observations','gaps')}
        runtime=getattr(self,'local_runtime',None)
        pending=self.store.rows("SELECT COUNT(*) AS n FROM research_jobs WHERE status IN ('queued','running')")[0]['n']
        return {'config':self.config(),'jobs':jobs,'pending_count':pending,'runs':rows,'ai':self.model_status,'runtime':runtime.status() if runtime else None}

    def report_by_id(self, report_id):
        """Load one saved report outside the bounded recent-report list."""
        if not isinstance(report_id,str) or not re.fullmatch(r'[0-9a-f]{64}',report_id):
            raise ValueError('Invalid report ID')
        rows=self.store.rows('''SELECT r.*,EXISTS(SELECT 1 FROM report_pins p WHERE p.run_id=r.id) AS pinned,
            COALESCE((SELECT n.body FROM report_notes n WHERE n.run_id=r.id),'') AS note
            FROM report_runs r WHERE r.id=?''',(report_id,))
        if not rows:raise ValueError('Report not found')
        rows[0]['body']=json.loads(rows[0]['body'])
        return rows[0]

    def state(self):
        latest_scheduled=self.store.rows('''SELECT schedule_id,id,created_at,status,
            CASE WHEN json_valid(body) AND json_type(body,'$.gaps')='array'
                 THEN json_array_length(body,'$.gaps') ELSE NULL END AS gap_count
            FROM (SELECT *,ROW_NUMBER() OVER (PARTITION BY schedule_id ORDER BY created_at DESC,id DESC) AS position
                  FROM report_runs WHERE slot GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]') WHERE position=1''')
        runs=self.store.rows('''SELECT r.*,EXISTS(SELECT 1 FROM report_pins p WHERE p.run_id=r.id) AS pinned,
            COALESCE((SELECT n.body FROM report_notes n WHERE n.run_id=r.id),'') AS note
            FROM report_runs r WHERE r.id IN (SELECT id FROM report_runs ORDER BY created_at DESC LIMIT 80)
                OR EXISTS(SELECT 1 FROM report_pins p WHERE p.run_id=r.id)
            ORDER BY pinned DESC,r.created_at DESC,r.id DESC''')
        for r in runs:r['body']=json.loads(r['body'])
        jobs=self.store.rows('SELECT id,label,status,result,error,created_at,updated_at,payload FROM research_jobs ORDER BY updated_at DESC,created_at DESC LIMIT 100')
        saved_source_cache={}
        for j in jobs:
            try:payload=json.loads(j.pop('payload') or '{}')
            except (ValueError,TypeError):payload={}
            j['story_evidence_id']=story_analysis_source_id(payload)
            reviewed_revision=story_evidence_revision(payload)
            if reviewed_revision is not None:j['story_evidence_revision']=reviewed_revision
            j.update(article_analysis_metadata(payload))
            evidence=payload.get('evidence') if isinstance(payload,dict) else None
            j['story_key']=source_story_key(evidence[0]) if isinstance(evidence,list) and len(evidence)==1 else None
            j['saved_sources']=review_source_links(payload) if j.get('status') in ('queued','running','error') else []
            if j.get('status') in ('queued','running','error'):saved_source_cache[j['id']]=j['saved_sources']
            j['result']=json.loads(j['result']) if j['result'] else None
        counts={row['status']:row['count'] for row in self.store.rows("SELECT status,COUNT(*) AS count FROM research_jobs WHERE status IN ('queued','running','error') GROUP BY status")}
        active=self.store.rows(f"SELECT j.id,j.label,j.status,j.error,j.created_at,j.payload,CASE WHEN p.job_id IS NULL THEN 0 ELSE 1 END AS priority FROM research_jobs j LEFT JOIN research_priority p ON p.job_id=j.id WHERE j.status IN ('queued','running') ORDER BY CASE j.status WHEN 'running' THEN 0 ELSE 1 END,{JOB_QUEUE_ORDER_SQL} LIMIT 100")
        failed=self.store.rows("SELECT id,label,status,error,created_at,payload FROM research_jobs WHERE status='error' ORDER BY updated_at DESC LIMIT 100")
        for item in active+failed:
            try:payload=json.loads(item.pop('payload') or '{}')
            except (ValueError,TypeError):payload={}
            evidence=payload.get('evidence') if isinstance(payload,dict) else []
            if not isinstance(evidence,list):evidence=[]
            reviewed_revision=story_evidence_revision(payload)
            if reviewed_revision is not None:item['story_evidence_revision']=reviewed_revision
            item['saved_sources']=saved_source_cache.get(item['id'])
            if item['saved_sources'] is None:item['saved_sources']=review_source_links(payload)
            story_id=story_analysis_source_id(payload)
            if not story_id and item['id'].startswith('auto-market:') and len(evidence)==1 and isinstance(evidence[0],dict):story_id=evidence[0].get('id')
            item['story_evidence_id']=story_id
            item.update(article_analysis_metadata(payload))
            item['story_key']=source_story_key(evidence[0]) if story_id and len(evidence)==1 else None
            item['result']=None
        review_queue={'queued':counts.get('queued',0),'running':counts.get('running',0),'error':counts.get('error',0),'items':active+failed}
        market_evidence=self.recent_market_evidence();market_now=dt.datetime.now(UTC)
        for item in market_evidence:item['story_key']=source_story_key(item)
        news=self.store.rows("""SELECT e.*,(SELECT precision FROM event_publication_precision p WHERE p.event_id=e.id) AS source_date_precision,
            CASE WHEN EXISTS(SELECT 1 FROM event_article_content ac WHERE ac.event_id=e.id AND TRIM(ac.article_text)<>'') THEN 1 ELSE 0 END AS article_text_available
            FROM events e WHERE (e.kind IN ('news','company') OR (e.kind='filing' AND (e.title LIKE '%filed 8-K%' OR e.title LIKE '%filed 10-K%' OR e.title LIKE '%filed 10-Q%' OR e.title LIKE '%filed 6-K%' OR e.title LIKE '%filed 20-F%')))
            AND e.occurs_at IS NULL ORDER BY e.published_at DESC LIMIT 700""")
        # Keep article bodies on the per-story reader endpoint so dashboard state stays small.
        page_reads=self.store.rows("""SELECT origin,source_id,source_url,fetched_at,extractor_version FROM publisher_article_reads
            WHERE extractor_version=? AND TRIM(article_text)<>''
            AND julianday(fetched_at) BETWEEN julianday(?) AND julianday(?)
            ORDER BY julianday(fetched_at)""",
            (ARTICLE_TEXT_VERSION,(market_now-dt.timedelta(days=7)).isoformat(),market_now.isoformat()))
        page_access=self.store.rows('SELECT origin,source_id,source_url,status,message,checked_at FROM publisher_article_access')
        pages_by_id={(row['origin'],row['source_id'],row['source_url']):row for row in page_reads}
        pages_by_url={}
        for row in page_reads:pages_by_url[(row['origin'],row['source_url'])]=row
        access_by_id={(row['origin'],row['source_id'],row['source_url']):row for row in page_access}
        def attach_article_status(item,origin):
            url=str(item.get('url') or '').strip();source_id=str(item.get('id') or '')
            cached=pages_by_id.get((origin,source_id,url))
            if cached is None and origin=='company':cached=pages_by_url.get((origin,url))
            page_saved=False
            if cached and cached.get('extractor_version')==ARTICLE_TEXT_VERSION:
                page_saved=True
            access=access_by_id.get((origin,source_id,url));status='unchecked';checked=None;message=''
            if page_saved:status='saved'
            elif access:
                try:age=(market_now-parse_time(access['checked_at'])).total_seconds()
                except (ValueError,TypeError,KeyError):age=-1
                if 0<=age<=30*24*3600:
                    checked=access['checked_at'];message=access.get('message') or ''
                    if access['status'] in ('blocked','unavailable'):status=access['status']
                    elif access['status']=='available':status='expired'
            item['publisher_page_saved']=page_saved
            item['publisher_page_status']=status
            item['publisher_page_checked_at']=checked
            item['publisher_page_message']=message
            item['article_text_available']=bool(str(item.get('article_text') or '').strip()) if origin=='market' else bool(item.get('article_text_available'))
        for item in market_evidence:attach_article_status(item,'market')
        for item in news:
            attach_article_status(item,'company')
            item['story_key']=source_story_key(self.event_evidence(item))
        try:worker_nodes=[{'id':n['id'],'name':n['name']} for n in ai.nodes().values()]
        except ValueError:worker_nodes=[{'id':'local','name':'This computer'}]
        runtime=getattr(self,'local_runtime',None)
        counts=self.store.rows('SELECT (SELECT COUNT(*) FROM report_runs) runs,(SELECT COUNT(*) FROM research_documents) documents,(SELECT COUNT(*) FROM diary) diary')[0]  # the lists below are capped; the totals say so
        return dict(config=self.config(),schedules=self.schedules(),latest_scheduled_runs=latest_scheduled,runs=runs,totals=dict(counts),jobs=jobs,review_queue=review_queue,capabilities=self.capabilities(),ai=self.model_status,nodes=worker_nodes,runtime=runtime.status() if runtime else None,semantic_news=self.semantic_news.status(),
            news=news,
            market_evidence=market_evidence,
            documents=self.store.rows('SELECT id,title,symbol,url,created_at FROM research_documents ORDER BY created_at DESC LIMIT 100'),diary=self.store.rows('SELECT * FROM diary ORDER BY created_at DESC LIMIT 100'),
            feeds=self.store.rows('SELECT * FROM research_feeds ORDER BY label'),outbox=self.store.rows('SELECT * FROM report_outbox ORDER BY updated_at DESC LIMIT 100'),outbox_waiting_count=self.store.rows("SELECT COUNT(*) AS n FROM report_outbox WHERE status='awaiting_bridge'")[0]['n'],delivery={'status':'pending_bridge','message':'ChatGPT has no configured unattended message bridge. Copy a report or connect a supported companion integration; existing chat schedules are unchanged.'})
    def news_archive(self,query='',kind='all',symbols=None,restrict_symbols=False,limit=50,offset=0,reading='all',sort='latest',snapshot=None,as_of='',days=0,source_label='',text_scope='all',unique=False,page_access='all'):
        """Page a frozen archive, optionally sorted by transparent review-priority rules."""
        query=str(query or '').strip()
        if len(query)>160:raise ValueError('Search text is too long')
        if kind not in ('all','stories','filings','issuer','publisher'):raise ValueError('Choose a news item type')
        if type(days) is not int or days not in (0,1,7,30,90,365):raise ValueError('Choose a published date range')
        if not isinstance(source_label,str) or len(source_label)>240:raise ValueError('Invalid source filter')
        if text_scope not in ('all','saved','full','page','headline'):raise ValueError('Choose a text availability filter')
        if page_access not in ('all','saved','blocked','unavailable','expired','unchecked'):raise ValueError('Choose a publisher page status')
        if reading not in ('all','read','unread','updated'):raise ValueError('Choose a reading status')
        if sort not in ('latest','priority'):raise ValueError('Choose newest or review-priority order')
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=100:raise ValueError('Choose a page size from 1 to 100')
        if isinstance(offset,bool) or not isinstance(offset,int) or not 0<=offset<=1_000_000:raise ValueError('Invalid archive page')
        if snapshot is not None and (isinstance(snapshot,bool) or not isinstance(snapshot,int) or not 0<=snapshot<=9_223_372_036_854_775_807):raise ValueError('Invalid archive snapshot')
        moment=parse_time(as_of).astimezone(UTC) if as_of else dt.datetime.now(UTC)
        if moment>dt.datetime.now(UTC)+dt.timedelta(minutes=1):raise ValueError('Archive time cannot be in the future')
        symbols=list(dict.fromkeys(str(symbol).upper() for symbol in (symbols or [])))
        if len(symbols)>100 or any(not re.fullmatch(r'[A-Z0-9.-]{1,15}',symbol) for symbol in symbols):raise ValueError('Invalid company filter')
        clauses=["e.occurs_at IS NULL", "(e.kind IN ('news','company') OR (e.kind='filing' AND (e.title LIKE '%filed 8-K%' OR e.title LIKE '%filed 10-K%' OR e.title LIKE '%filed 10-Q%' OR e.title LIKE '%filed 6-K%' OR e.title LIKE '%filed 20-F%')))","e.rowid<=?","julianday(e.published_at)<=julianday(?)"]
        params=[snapshot,moment.isoformat()]
        if kind=='stories':clauses.append("e.kind IN ('news','company')")
        elif kind=='filings':clauses.append("e.kind='filing'")
        elif kind=='issuer':clauses.append("e.kind='company'")
        elif kind=='publisher':clauses.append("e.kind='news'")
        if days:
            clauses.append("julianday(e.published_at)>=julianday(?)")
            params.append((moment-dt.timedelta(days=days)).isoformat())
        excerpt="TRIM(COALESCE(e.summary,''))"
        cached_page_query=f"""SELECT 1 FROM publisher_article_reads page
            WHERE page.origin='company' AND page.source_url=TRIM(e.url)
            AND page.extractor_version={ARTICLE_TEXT_VERSION}
            AND julianday(page.fetched_at) BETWEEN folio_archive_day()-7 AND folio_archive_day()
            AND TRIM(page.article_text)<>''"""
        cached_page=f"(e.kind IN ('news','company') AND EXISTS({cached_page_query}))"
        recent_page_check="(julianday(pa.checked_at) BETWEEN folio_archive_day()-30 AND folio_archive_day())"
        page_status_sql=f"CASE WHEN {cached_page} THEN 'saved' WHEN pa.status='blocked' AND {recent_page_check} THEN 'blocked' WHEN pa.status='unavailable' AND {recent_page_check} THEN 'unavailable' WHEN pa.status='available' AND {recent_page_check} THEN 'expired' ELSE 'unchecked' END"
        if page_access!='all':clauses.append(f"({page_status_sql})=?");params.append(page_access)
        full_text=f"(TRIM(COALESCE(ac.article_text,''))<>'' OR {cached_page})"
        extra_text=f"({excerpt}<>'' AND {excerpt}<>TRIM(COALESCE(e.title,'')))"
        if text_scope=='saved':clauses.append(f"({extra_text} OR {full_text})")
        elif text_scope=='full':clauses.append(full_text)
        elif text_scope=='page':clauses.append(cached_page)
        elif text_scope=='headline':clauses.append(f"(NOT {extra_text} AND NOT {full_text})")
        if restrict_symbols:
            if not symbols:clauses.append('0')
            else:clauses.append('e.symbol IN ('+','.join('?' for _ in symbols)+')');params.extend(symbols)
        if query:
            escaped=query.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
            if self.archive_fts_available and query.isascii():
                terms=re.findall(r'[A-Za-z0-9]+',query)
                indexed_terms=[term for term in terms if len(term)>=2]
                if indexed_terms:
                    candidates=' OR '.join(f'"{term}"*' for term in indexed_terms)
                    clauses.append('e.id IN (SELECT event_id FROM news_archive_fts WHERE news_archive_fts MATCH ?)')
                    params.append(candidates)
            fields=('e.symbol','e.title','e.summary','e.source','ac.article_text')
            matches=[f"{field} LIKE ? ESCAPE '\\'" for field in fields]
            matches.append(f"(e.kind IN ('news','company') AND EXISTS({cached_page_query} AND page.article_text LIKE ? ESCAPE '\\'))")
            clauses.append('('+' OR '.join(matches)+')')
            pattern='%'+escaped+'%';params.extend([pattern]*len(matches))
        current_version="folio_news_version(e.title,e.summary,e.url,e.source,e.published_at,e.id,ac.article_text)"
        source='events e LEFT JOIN event_article_content ac ON ac.event_id=e.id LEFT JOIN news_reading nr ON nr.event_id=e.id LEFT JOIN event_url_identities eui ON eui.event_id=e.id LEFT JOIN (SELECT v.event_id,MAX(CASE WHEN v.revision>1 AND v.change_kind=\'content\' THEN v.observed_at END) AS content_updated_at,(SELECT last.change_kind FROM event_versions last WHERE last.event_id=v.event_id ORDER BY last.revision DESC LIMIT 1) AS latest_change_kind,(SELECT body.body FROM event_versions body WHERE body.event_id=v.event_id AND body.change_kind IN (\'initial\',\'content\') ORDER BY body.revision DESC LIMIT 1) AS content_body FROM event_versions v GROUP BY v.event_id) ev ON ev.event_id=e.id LEFT JOIN publisher_article_access pa ON pa.origin=\'company\' AND pa.source_id=e.id AND pa.source_url=TRIM(e.url)'
        with self.store.db() as c:
            c.create_function('folio_archive_day',0,lambda:moment.timestamp()/86400+2440587.5,deterministic=True)
            issuer_versions=self.issuer_page_revision_map(c)
            c.create_function('folio_news_version',7,lambda title,summary,url,label,published,event_id,article_text:self.news_read_version(
                {'title':title,'summary':summary,'url':url,'source':label,'published_at':published,'article_text':article_text},issuer_versions.get(str(event_id))),deterministic=True)
            if reading=='read':clauses.append(f'(nr.read_at IS NOT NULL AND nr.read_version={current_version})')
            elif reading=='unread':clauses.append(f'(nr.read_at IS NULL OR nr.read_version<>{current_version})')
            elif reading=='updated':clauses.append(f'(nr.read_at IS NOT NULL AND nr.read_version<>{current_version})')
            where=' AND '.join(clauses)
            if snapshot is None:snapshot=int(c.execute('SELECT COALESCE(MAX(rowid),0) FROM events').fetchone()[0])
            params[0]=snapshot
            c.execute('BEGIN')
            def priority_score(kind_value,title,published,symbol,url_value,updated,change,body):
                from .news_priority import activity_for_sql,describe
                event={'kind':kind_value,'title':title,'published_at':published,'symbol':symbol,'url':url_value,
                       'content_updated_at':updated,'latest_change_kind':change,'content_body':body}
                return describe(event,profiles.get(str(symbol)),str(symbol) in owned,moment,
                                activity_override=activity_for_sql(published,updated,change,body))['score']
            from .news_priority import activity_for_sql,describe
            instrument_list=self.store.instruments()
            profiles={item['symbol']:item for item in instrument_list}
            owned={row['symbol'] for row in c.execute('SELECT symbol FROM positions WHERE quantity>0')}
            c.create_function('folio_activity',4,activity_for_sql,deterministic=True)
            c.create_function('folio_news_priority',8,priority_score,deterministic=True)
            filter_source='events e LEFT JOIN event_article_content ac ON ac.event_id=e.id LEFT JOIN news_reading nr ON nr.event_id=e.id LEFT JOIN publisher_article_access pa ON pa.origin=\'company\' AND pa.source_id=e.id AND pa.source_url=TRIM(e.url)'
            available_sources=[]
            if offset==0:
                available_sources=[row['label'] for row in c.execute(
                    "SELECT DISTINCT e.source AS label FROM "+filter_source+" WHERE "+where+
                    " AND length(e.source) BETWEEN 1 AND 240 ORDER BY e.source COLLATE NOCASE,e.source LIMIT 160",tuple(params))]
            if source_label:
                where+=' AND e.source=?'
                params.append(source_label)
            prefix=''
            if unique:
                identity="COALESCE('url:'||NULLIF(ident.identity,''),'url:'||NULLIF(TRIM(e.url),''),'item:'||e.id)"
                prefix=("WITH ranked AS (SELECT e.rowid AS row_id, ROW_NUMBER() OVER (PARTITION BY "+identity+
                        " ORDER BY julianday(e.published_at) DESC,e.id DESC) AS link_rank FROM "+filter_source+
                        " LEFT JOIN event_url_identities ident ON ident.event_id=e.id WHERE "+where+") ")
                total=int(c.execute(prefix+'SELECT COUNT(*) AS n FROM ranked WHERE link_rank=1',tuple(params)).fetchone()['n'])
                where='e.rowid IN (SELECT row_id FROM ranked WHERE link_rank=1)'
            else:
                total=int(c.execute('SELECT COUNT(*) AS n FROM '+filter_source+' WHERE '+where,tuple(params)).fetchone()['n'])
            order=("folio_news_priority(e.kind,e.title,e.published_at,e.symbol,e.url,ev.content_updated_at,ev.latest_change_kind,ev.content_body) DESC,julianday(folio_activity(e.published_at,ev.content_updated_at,ev.latest_change_kind,ev.content_body)) DESC,julianday(e.published_at) DESC,e.rowid DESC" if sort=='priority' else "julianday(e.published_at) DESC,e.id DESC")
            items=[dict(row) for row in c.execute(prefix+'''SELECT e.*,e.rowid AS archive_rowid,ac.article_text,ac.updated_at AS article_updated_at,(SELECT precision FROM event_publication_precision p WHERE p.event_id=e.id) AS source_date_precision,nr.read_at,nr.read_version AS saved_read_version,
                COALESCE(eui.identity,'') AS canonical_url,ev.content_updated_at,ev.latest_change_kind,ev.content_body,
                CASE WHEN eui.identity IS NULL OR eui.identity='' THEN 1 ELSE
                    (SELECT COUNT(*) FROM event_url_identities same_url WHERE same_url.identity=eui.identity) END AS same_source_count
                , '''+cached_page+''' AS publisher_page_saved, '''+page_status_sql+''' AS publisher_page_status,
                CASE WHEN pa.status IN (\'available\',\'blocked\',\'unavailable\') AND '''+recent_page_check+''' THEN pa.checked_at ELSE NULL END AS publisher_page_checked_at,
                CASE WHEN pa.status IN (\'blocked\',\'unavailable\') AND '''+recent_page_check+''' THEN pa.message ELSE \'\' END AS publisher_page_message
                FROM '''+source+' WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',tuple([*params,limit,offset]))]
        for item in items:
            item['story_key']=source_story_key(self.event_evidence(item))
            version=self.news_read_version(item,issuer_versions.get(item['id']))
            item['updated_since_read']=bool(item['read_at'] and item.pop('saved_read_version')!=version)
            item.pop('saved_read_version',None)
            item['read_version']=version
            item['activity_at']=activity_for_sql(item['published_at'],item.get('content_updated_at'),item.get('latest_change_kind'),item.get('content_body'))
            if sort=='priority':item['priority']=describe(item,profiles.get(item['symbol']),item['symbol'] in owned,moment,activity_override=item['activity_at'])
            item.pop('content_body',None);item.pop('latest_change_kind',None);item.pop('archive_rowid',None)
        if items:
            from ..news_matching import explain_event_match, explicit_tracked_mentions
            from .news_connections import canonical_source_ticker_links
            configured_feeds=self.store.rows('SELECT symbol,label,enabled FROM feeds WHERE enabled=1')
            with self.store.db() as c:
                shared_links=canonical_source_ticker_links(c,items,snapshot,moment.isoformat(),instrument_list,configured_feeds,limit=len(instrument_list))
            for item in items:
                attribution=explain_event_match(item,instrument_list,configured_feeds)
                if attribution:
                    item['attribution']=attribution
                item['mentioned_tickers']=explicit_tracked_mentions(
                    item.get('title'), item.get('summary'), item.get('symbol'), instrument_list)
                shared=shared_links.get(item.get('id'),{})
                item['shared_tickers']=shared.get('items',[])
                item['shared_ticker_count']=shared.get('total_count',0)
        return {'items':items,'total':total,'limit':limit,'offset':offset,'has_more':offset+len(items)<total,'snapshot':snapshot,'as_of':moment.isoformat(),'sort':sort,
                'unique':unique,**({'available_sources':available_sources} if offset==0 else {})}
    def related_news(self,event_id):
        """Find likely related coverage using saved items only; never fetch or analyze."""
        if not isinstance(event_id,str) or not event_id or len(event_id)>300:
            raise ValueError('Choose a saved news item')
        rows=self.store.rows("SELECT * FROM events WHERE id=? AND occurs_at IS NULL AND kind IN ('news','company','filing')",(event_id,))
        if not rows:
            raise ValueError('Saved news item is unavailable')
        anchor=rows[0]
        instrument=self.store.instrument(anchor['symbol'])
        if not instrument or not instrument['verified'] or instrument['status']!='watching':
            raise ValueError('Related coverage is limited to confirmed active companies')
        moment=dt.datetime.now(UTC)
        try:
            published=parse_time(anchor['published_at']).astimezone(UTC)
        except (ValueError,TypeError,KeyError):
            raise ValueError('This item has no usable publication date') from None
        if published>moment or published<moment-dt.timedelta(days=30):
            raise ValueError('Find related coverage for stories from the past 30 days')
        window=dt.timedelta(hours=72)
        candidates=self.store.rows("""SELECT id,symbol,kind,title,url,published_at,source,summary,occurs_at FROM events
            WHERE symbol=? AND id<>? AND occurs_at IS NULL AND kind IN ('news','company','filing')
            AND julianday(published_at) BETWEEN julianday(?) AND julianday(?)
            AND julianday(published_at)<=julianday(?)
            ORDER BY abs(julianday(published_at)-julianday(?)),rowid DESC LIMIT 200""",
            (anchor['symbol'],event_id,(published-window).isoformat(),(published+window).isoformat(),
             moment.isoformat(),published.isoformat()))
        from .related_coverage import find_related,find_timeline
        saved_page_urls={row['source_url'] for row in self.store.rows("""SELECT source_url FROM publisher_article_reads
            WHERE origin='company' AND extractor_version=? AND TRIM(article_text)<>'' AND julianday(fetched_at) BETWEEN julianday(?) AND julianday(?)""",
            (ARTICLE_TEXT_VERSION,(moment-dt.timedelta(days=7)).isoformat(),moment.isoformat()))}
        matches=find_related(anchor,candidates,instrument['name'],moment,saved_page_urls=saved_page_urls)
        timeline=find_timeline(anchor,candidates,instrument['name'],moment)
        return {
            'anchor_id':event_id,'symbol':anchor['symbol'],'window_hours':72,
            'items':matches,'timeline':timeline,
            'note':'Candidates are already-saved items for this confirmed ticker. They share non-generic headline or excerpt terms and were published within 72 hours. Match percentages are text-search scores only; timing, shared wording, and publisher domains do not establish the same event, independent corroboration, source quality, or price impact.',
        }
    def explain_news_event(self,event_id):
        """Queue an on-demand local explanation from saved same-company coverage."""
        related=self.related_news(event_id)
        timeline=related['timeline']
        anchor=next((item for item in timeline if item.get('is_anchor')),None)
        if not anchor:
            raise ValueError('No saved source is available for this explanation')
        # Keep the selected story and the four strongest nearby text matches.
        candidates=sorted((item for item in timeline if not item.get('is_anchor')),
                          key=lambda item:(-int(item.get('match_percent') or 0),float(item.get('hours_apart') or 0),str(item.get('id') or '')))
        chosen=[anchor,*candidates[:4]]
        ids=[item['id'] for item in chosen]
        placeholders=','.join('?' for _ in ids)
        rows=self.store.rows(f'SELECT * FROM events WHERE id IN ({placeholders})',tuple(ids))
        events={row['id']:row for row in rows}
        evidence=[]
        for match in chosen:
            event=events.get(match['id'])
            if not event:continue
            item=self.event_evidence(event,include_article=True)
            # Bound each saved excerpt before the shared model evidence limiter.
            item['text']=(item.get('text') or '')[:1500]
            evidence.append(item)
        if not evidence:
            raise ValueError('Saved source text is unavailable for this explanation')
        task=(f"folio_neutral_summary: Return a neutral one- or two-sentence paraphrase of only the selected story in summary.text, citing the selected story's source ID in summary.source_ids. "
              f"Then explain the selected {related['symbol']} story using only the supplied saved source excerpts. "
              'The selected source and nearby candidates were found by same-ticker, 72-hour text matching. These are retrieval clues, not proof that sources describe the same event or independently corroborate one another. '
              'For each source, state only what it explicitly reports, using a short exact quote and the supplied evidence ID. Compare agreement and differences only when the excerpts support that comparison. Separate reported claims from verified facts and from inference. '
              'Do not infer missing motives, causation, sentiment, valuation, earnings impact, or stock-price impact. Do not make a forecast or buy, sell, or hold recommendation. If the saved text is too thin or sources may refer to different events, state that clearly. This is a partial review of saved excerpts, not the full articles or complete coverage.')
        job_id=self.enqueue(f"{related['symbol']} · explain saved news context",evidence,task)
        source_details=[]
        for match in chosen:
            if match['id'] not in events:continue
            source_details.append({key:match.get(key) for key in ('id','title','url','source','source_domain','published_at','is_anchor','domain_relation','match_percent','shared_terms','hours_apart','syndication_clue')})
        return {'job_id':job_id,'symbol':related['symbol'],'sources':source_details,
                'match_note':related['note']}
    def topic_history(self,evidence_id,limit=10,offset=0,head=None):
        """Return saved publisher-feed revisions for one general RSS item."""
        from .evidence_history import history
        return history(self.store,evidence_id,offset=offset,limit=limit,head=head)
    def news_history(self,event_id,limit=10,offset=0,head=None):
        """Return saved revisions for one archived company news item."""
        if not isinstance(event_id,str) or not event_id or len(event_id)>300:
            raise ValueError('Choose a saved news item')
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=25:
            raise ValueError('Choose a revision page size from 1 to 25')
        if isinstance(offset,bool) or not isinstance(offset,int) or not 0<=offset<=10000:
            raise ValueError('Invalid revision page')
        if head is not None and (isinstance(head,bool) or not isinstance(head,int) or head<1):
            raise ValueError('Invalid revision head')
        rows=self.store.rows("SELECT * FROM events WHERE id=? AND occurs_at IS NULL AND (kind IN ('news','company') OR (kind='filing' AND (title LIKE '%filed 8-K%' OR title LIKE '%filed 10-K%' OR title LIKE '%filed 10-Q%' OR title LIKE '%filed 6-K%' OR title LIKE '%filed 20-F%'))) ",(event_id,))
        if not rows:
            raise ValueError('Saved news item is unavailable')
        event=rows[0]
        latest=self.store.rows('SELECT MAX(revision) AS revision FROM event_versions WHERE event_id=?',(event_id,))[0]['revision']
        if latest is None:
            # Existing archive records predate revision tracking. Show their current
            # saved state as an undated baseline, never as an observed change.
            body=json.dumps(self.store._event_version_body(event),ensure_ascii=False)
            versions=[{'revision':1,'observed_at':None,'body':body,'change_kind':'baseline'}]
            selected_head=1;total=1
            page=versions[offset:offset+limit]
            next_version=None
        else:
            actual_head=int(latest)
            selected_head=actual_head if head is None else min(head,actual_head)
            total=int(self.store.rows('SELECT COUNT(*) AS count FROM event_versions WHERE event_id=? AND revision<=?',(event_id,selected_head))[0]['count'])
            fetched=self.store.rows('SELECT revision,observed_at,body,change_kind FROM event_versions WHERE event_id=? AND revision<=? ORDER BY revision DESC LIMIT ? OFFSET?',(event_id,selected_head,limit+1,offset))
            page=fetched[:limit];next_version=fetched[limit] if len(fetched)>limit else None
        output=[]
        for index,version in enumerate(page):
            body=json.loads(version['body'])
            older=page[index+1] if index+1<len(page) else next_version
            diff=[]
            if older:
                previous=json.loads(older['body'])
                labels={'title':'headline','summary':'saved excerpt','url':'source link','source':'source label','published_at':'publisher date','occurs_at':'event date'}
                diff=[{'label':labels[key]} for key in labels if body.get(key)!=previous.get(key)]
            output.append({'revision':int(version['revision']),'observed_at':version['observed_at'],'change_kind':version['change_kind'],'body':body,'diff':diff})
        issuer_observations=[];issuer_check=None
        try:
            from ..issuer_articles import supported
            if event['kind']=='company' and not (event.get('summary') or '').strip() and supported(event['symbol'],event['url']):
                base=self.event_evidence(event);signature=digest(base);moment=dt.datetime.now(UTC)
                for observation in self.store.rows('SELECT revision,observed_at,base,text FROM issuer_page_observations WHERE event_id=? AND signature=? ORDER BY revision DESC LIMIT 20',(event_id,signature)):
                    try:
                        observed=parse_time(observation['observed_at'])
                        saved_base=json.loads(observation['base'])
                        text=observation['text']
                        if observed>moment or saved_base!=base or not isinstance(text,str) or not 1<=len(text)<=4800:continue
                        issuer_observations.append({'revision':int(observation['revision']),'observed_at':observation['observed_at'],'text':text})
                    except (ValueError,TypeError,KeyError):continue
                checks=self.store.rows('SELECT status,last_attempt,last_success,next_attempt_at,completed_at FROM issuer_page_checks WHERE event_id=? AND signature=?',(event_id,signature))
                if checks:
                    check=checks[0]
                    try:
                        if parse_time(check['last_attempt'])<=moment:
                            issuer_check={key:check.get(key) for key in ('status','last_attempt','last_success','next_attempt_at','completed_at')}
                    except (ValueError,TypeError):pass
        except (ValueError,TypeError,KeyError):pass
        return {'event_id':event_id,'symbol':event['symbol'],'head':selected_head,'total_count':total,'offset':offset,'limit':limit,'has_more':offset+len(output)<total,'tracking_available':True,'versions':output,'issuer_page_observations':issuer_observations,'issuer_page_check':issuer_check}
    def issuer_page_revision(self,event_id,c=None,moment=None):
        """Return the latest validated page observation for this exact saved event."""
        owned=c is None
        if owned:
            connection=self.store.db();c=connection.__enter__()
        try:
            row=c.execute("SELECT * FROM events WHERE id=? AND kind='company' AND occurs_at IS NULL",(event_id,)).fetchone()
            if not row:return None
            event=dict(row)
            if (event.get('summary') or '').strip():return None
            from ..issuer_articles import supported
            if not supported(event['symbol'],event['url']):return None
            base=self.event_evidence(event);signature=digest(base);moment=moment or dt.datetime.now(UTC)
            for observation in c.execute("SELECT revision,observed_at,base,text FROM issuer_page_observations WHERE event_id=? AND signature=? ORDER BY revision DESC LIMIT 20",(event_id,signature)).fetchall():
                try:
                    if (parse_time(observation['observed_at'])<=moment and json.loads(observation['base'])==base
                            and isinstance(observation['text'],str) and 1<=len(observation['text'])<=4800):
                        return (signature,int(observation['revision']))
                except (ValueError,TypeError,KeyError):continue
            return None
        finally:
            if owned:connection.__exit__(None,None,None)
    def issuer_page_revision_map(self,c,moment=None):
        moment=moment or dt.datetime.now(UTC)
        ids=[row['event_id'] for row in c.execute('SELECT DISTINCT event_id FROM issuer_page_observations').fetchall()]
        return {event_id:revision for event_id in ids
                if (revision:=self.issuer_page_revision(event_id,c,moment)) is not None}
    @staticmethod
    def news_read_version(item,issuer_revision=None):
        base=digest([item.get(key) or '' for key in ('title','summary','url','source','published_at')])
        if item.get('article_text'):
            base=digest([base,item['article_text']])
        return digest([base,*issuer_revision]) if issuer_revision else base
    def mark_news_reading(self,p):
        event_id=p.get('id');action=p.get('action');version=p.get('read_version')
        if not isinstance(event_id,str) or not event_id or len(event_id)>300:raise ValueError('Choose a saved news item')
        if action not in ('read','unread'):raise ValueError('Choose read or unread')
        with self.store.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute("SELECT events.*,a.article_text FROM events LEFT JOIN event_article_content a ON a.event_id=events.id WHERE events.id=? AND events.occurs_at IS NULL AND events.kind IN ('news','company','filing')",(event_id,)).fetchone()
            if not row:raise ValueError('Saved news item is unavailable')
            current=self.news_read_version(dict(row),self.issuer_page_revision(event_id,c))
            versions=[(event_id,current)]
            if p.get('grouped') is True:
                linked=c.execute("""SELECT e.*, a.article_text FROM event_url_identities seed
                    JOIN event_url_identities links ON links.identity=seed.identity
                    JOIN events e ON e.id=links.event_id LEFT JOIN event_article_content a ON a.event_id=e.id
                    WHERE seed.event_id=? AND seed.identity<>'' AND e.id<>? AND e.occurs_at IS NULL
                      AND e.kind IN ('news','company','filing')""",(event_id,event_id))
                versions.extend((item['id'],self.news_read_version(dict(item),self.issuer_page_revision(item['id'],c))) for item in linked)
            if action=='read':
                if not isinstance(version,str) or version!=current:raise ValueError('This saved story changed. Refresh and review the updated excerpt before marking it read.')
                stamp=now()
                c.executemany('INSERT INTO news_reading(event_id,read_at,read_version) VALUES(?,?,?) ON CONFLICT(event_id) DO UPDATE SET read_at=excluded.read_at,read_version=excluded.read_version',
                              [(item_id,stamp,item_version) for item_id,item_version in versions])
            else:
                c.executemany('DELETE FROM news_reading WHERE event_id=?',[(item_id,) for item_id,_ in versions]);stamp=None
            return {'read_at':stamp,'read_version':current,'updated_since_read':False}
    def saved_article_source(self,p):
        source_id=p.get('id');origin=p.get('origin')
        if not isinstance(source_id,str) or not source_id or len(source_id)>300 or origin not in ('company','market','lead'):raise ValueError('Choose a saved news article')
        if origin=='company':
            rows=self.store.rows("SELECT title,summary,url,source,published_at,symbol FROM events WHERE id=? AND occurs_at IS NULL AND kind IN ('news','company')",(source_id,))
            item=rows[0] if rows else None
        elif origin=='market':
            rows=self.store.rows("SELECT body,imported_at FROM research_evidence WHERE id=? AND kind IN ('news','macro','policy','geopolitics')",(source_id,))
            try:item=json.loads(rows[0]['body']) if rows else None
            except (TypeError,ValueError):item=None
            if isinstance(item,dict):item['_saved_source_text_at']=rows[0].get('imported_at')
        else:
            # A lead is eligible only by its saved database identity. Never accept
            # an article URL supplied by the browser for this fetch path.
            rows=self.store.rows('SELECT canonical_url,title,site,published_at,symbols FROM web_discovery_leads WHERE id=?',(source_id,))
            if rows:
                lead=rows[0]
                try:symbols=json.loads(lead.get('symbols') or '[]')
                except (TypeError,ValueError):symbols=[]
                item={'url':lead.get('canonical_url'),'title':lead.get('title'),'source':lead.get('site'),
                      'published_at':lead.get('published_at') or '',
                      'symbol':symbols[0] if isinstance(symbols,list) and len(symbols)==1 else ''}
            else:item=None
        if not isinstance(item,dict):raise ValueError('Saved article is unavailable')
        url=public_url(item.get('url') or '')
        return source_id,origin,item,url
    def _record_lead_page_read(self,lead_id,status,message,fetched_at=None):
        """Keep the optional background-read badge in sync with manual article loads."""
        with self.store.db() as c:
            table=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_discovery_article_reads'").fetchone()
            if not table:return
            c.execute('''UPDATE web_discovery_article_reads SET status=?,message=?,fetched_at=COALESCE(?,fetched_at),
                next_attempt_at=NULL WHERE lead_id=?''',(status,clean(message,500),fetched_at,lead_id))
    def _cached_article_page(self, origin, source_id, url):
        """Share company article text by exact source link, with other origins kept separate."""
        rows=self.store.rows("""SELECT * FROM publisher_article_reads
            WHERE origin=? AND source_url=? AND (?='company' OR source_id=?)
            AND extractor_version=?
            AND julianday(fetched_at) BETWEEN julianday('now')-7 AND julianday('now')
            AND TRIM(article_text)<>''
            ORDER BY julianday(fetched_at) DESC, source_id LIMIT 1""",
            (origin,url,origin,source_id,ARTICLE_TEXT_VERSION))
        return rows[0] if rows else None

    def _save_article_access(self,c,origin,source_id,url,result,checked_at=None):
        """Persist a bounded access outcome, never publisher response text."""
        status=result.get('status')
        if status not in ('available','blocked','unavailable'):return
        try:source_url=public_url(url)
        except (TypeError,ValueError):return
        message=clean(result.get('message') or '',500)
        checked_at=checked_at or now()
        c.execute('''INSERT INTO publisher_article_access(origin,source_id,source_url,status,message,checked_at)
            VALUES(?,?,?,?,?,?) ON CONFLICT(origin,source_id) DO UPDATE SET
            source_url=excluded.source_url,status=excluded.status,message=excluded.message,checked_at=excluded.checked_at''',
            (origin,source_id,source_url,status,message,checked_at))
        cutoff=(dt.datetime.now(UTC)-dt.timedelta(days=90)).isoformat()
        c.execute('DELETE FROM publisher_article_access WHERE checked_at<?',(cutoff,))
        c.execute('''DELETE FROM publisher_article_access WHERE rowid IN (
            SELECT rowid FROM publisher_article_access ORDER BY checked_at DESC,rowid DESC LIMIT -1 OFFSET 2000
        )''')

    def _record_article_access(self,origin,source_id,url,result):
        with self.store.db() as c:self._save_article_access(c,origin,source_id,url,result)

    def read_saved_article(self,p):
        """Read only a saved public story after an explicit user request."""
        source_id,origin,item,url=self.saved_article_source(p)
        if origin=='company' and p.get('text_source')!='publisher_page':
            feed_text=self.store.rows('SELECT article_text,updated_at FROM event_article_content WHERE event_id=?',(source_id,))
            if feed_text and feed_text[0].get('article_text'):
                row=feed_text[0];text=row['article_text'][:12000]
                return {'status':'available','source':'publisher_feed','url':url,'text':text,'fetched_at':row['updated_at'],'truncated':len(row['article_text'])>=12000,
                        'message':'Publisher-supplied RSS/Atom text. It may be an excerpt rather than the complete article.'}
        if origin=='market' and p.get('text_source')!='publisher_page':
            text=item.get('article_text')
            if isinstance(text,str) and text.strip():
                text=text.strip()
                return {'status':'available','source':'publisher_feed','url':url,'text':text[:12000],
                        'fetched_at':item.get('_saved_source_text_at') or item.get('published_at'),'truncated':len(text)>12000,
                        'message':'Publisher-supplied text saved with this feed item. It may be an excerpt rather than the complete article.'}
        row=self._cached_article_page(origin,source_id,url)
        can_refresh=bool(row and row['truncated'] and len(row['article_text'])<MAX_ARTICLE_CHARS)
        refresh_truncated=(can_refresh and p.get('refresh_truncated') is True and p.get('text_source')=='publisher_page')
        refresh_saved_page=(p.get('refresh_page') is True and p.get('text_source')=='publisher_page')
        if row and not refresh_truncated and not refresh_saved_page:
            if origin=='lead':self._record_lead_page_read(source_id,'available','Public page text is saved and can be reviewed. Search leads remain separate from News and alerts.',row['fetched_at'])
            return {'status':'available','source':'publisher_page','url':row['final_url'],'text':row['article_text'],'fetched_at':row['fetched_at'],'truncated':bool(row['truncated']),'can_refresh':can_refresh,'message':'Saved from the public publisher page; formatting and context may be omitted.'}
        if not self.article_gate.acquire(blocking=False):return {'status':'unavailable','message':'Other article requests are in progress. Try again shortly.'}
        try:
            host=urlsplit(url).hostname or ''
            with self.article_lock:
                moment=time.monotonic();last=self.article_last.get(host)
                interval=max(30.0,self.article_robots_cache.minimum_delay(url))
                if last is not None and moment-last<interval:
                    remaining=max(1,math.ceil(interval-(moment-last)))
                    return {'status':'unavailable','message':f'This publisher’s request spacing is {math.ceil(interval)} seconds. Try again in about {remaining} seconds.'}
                self.article_last[host]=moment
                if len(self.article_last)>128:self.article_last.pop(min(self.article_last,key=self.article_last.get))
            title=item.get('title') or ''
            if is_news_roundup_url(url):
                result=read_roundup_article(url,title,item.get('summary') or '',robots_cache=self.article_robots_cache)
            else:
                result=read_public_article(url,title,robots_cache=self.article_robots_cache)
            if result.get('status')!='available' or not result.get('text'):
                if result.get('status')=='available':
                    result={'status':'unavailable','message':'The publisher did not return readable article text.'}
                self._record_article_access(origin,source_id,url,result)
                # If a public page blocks the reader, still show article text the
                # publisher itself supplied in RSS/Atom. Keep the access result
                # visible so this fallback never looks like a successful page read.
                if p.get('text_source')=='publisher_page' and p.get('refresh_truncated') is not True and not refresh_saved_page:
                    feed_text=self.store.rows('SELECT article_text,updated_at FROM event_article_content WHERE event_id=?',(source_id,)) if origin=='company' else []
                    saved_text=feed_text[0].get('article_text') if feed_text else item.get('article_text') if origin=='market' else None
                    saved_at=feed_text[0].get('updated_at') if feed_text else item.get('_saved_source_text_at') if origin=='market' else None
                    if isinstance(saved_text,str) and saved_text.strip():
                        article_text=saved_text
                        fallback_reason='blocked' if result.get('status')=='blocked' else 'unavailable'
                        reason='restricted access' if fallback_reason=='blocked' else 'unavailable'
                        return {'status':'available','source':'publisher_feed','url':url,'text':article_text[:12000],
                                'fetched_at':saved_at or item.get('published_at'),'truncated':len(article_text)>12000,
                                'page_status':fallback_reason,
                                'message':f'The publisher page was {reason}. Showing publisher-supplied feed text; it may be an excerpt.'}
                return result
            stamp=now();text=result['text'][:MAX_ARTICLE_CHARS];final_url=public_url(result.get('url') or url);truncated=bool(result.get('truncated'))
            if refresh_truncated and len(text)<=len(row['article_text']):
                return {'status':'unavailable','message':'The publisher did not provide more text. Your saved copy is still available.'}
            with self.store.db() as c:
                c.execute('''INSERT INTO publisher_article_reads
                    (origin,source_id,source_url,final_url,article_text,fetched_at,truncated,extractor_version)
                    VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(origin,source_id) DO UPDATE SET
                    source_url=excluded.source_url,final_url=excluded.final_url,article_text=excluded.article_text,
                    fetched_at=excluded.fetched_at,truncated=excluded.truncated,extractor_version=excluded.extractor_version''',
                    (origin,source_id,url,final_url,text,stamp,int(truncated),ARTICLE_TEXT_VERSION))
                self._save_article_access(c,origin,source_id,url,{'status':'available','message':result.get('message') or 'Readable publisher page text was saved.'},stamp)
                c.execute('''DELETE FROM publisher_article_reads WHERE rowid IN (
                    SELECT rowid FROM publisher_article_reads
                    ORDER BY fetched_at DESC,rowid DESC LIMIT -1 OFFSET ?
                )''',(PUBLISHER_ARTICLE_CACHE_LIMIT,))
            if origin=='lead':self._record_lead_page_read(source_id,'available','Public page text is saved and can be reviewed. Search leads remain separate from News and alerts.',stamp)
            return {'status':'available','source':'publisher_page','url':final_url,'text':text,'fetched_at':stamp,'truncated':truncated,'resolved_source':result.get('resolved_source'),'resolved_title':result.get('resolved_title'),'roundup_url':result.get('roundup_url'),'message':result.get('message') or 'Readable text from the public publisher page.'}
        finally:self.article_gate.release()
    def analyze_saved_article(self,p):
        """Queue a bounded local review of saved publisher feed or page text."""
        source_id,origin,item,url=self.saved_article_source(p)
        feed=self.store.rows('SELECT article_text,updated_at FROM event_article_content WHERE event_id=?',(source_id,)) if origin=='company' and p.get('text_source')!='publisher_page' else []
        if feed and feed[0].get('article_text'):
            row={'article_text':feed[0]['article_text'],'fetched_at':feed[0]['updated_at'],'final_url':url,'source_label':'Publisher feed'}
        elif origin=='market' and p.get('text_source')!='publisher_page' and isinstance(item.get('article_text'),str) and item['article_text'].strip():
            row={'article_text':item['article_text'],'fetched_at':item.get('_saved_source_text_at') or item.get('published_at'),'final_url':url,'source_label':'Publisher feed'}
        else:
            cached=self._cached_article_page(origin,source_id,url)
            if not cached:raise ValueError('Load public text before requesting its analysis')
            row={**cached,'source_label':'Publisher page'}
        try:age=(dt.datetime.now(UTC)-parse_time(row['fetched_at'])).total_seconds()
        except (TypeError,ValueError):age=-1
        if age<0 or age>7*24*3600:raise ValueError('Reload public text before requesting its analysis')
        final_url=public_url(row['final_url']);host=urlsplit(final_url).hostname or 'Publisher'
        text = row['article_text']
        if len(text) > 6000:
            # Sample the middle and end without increasing the local context budget.
            gap = '\n\n[…]\n\n'
            tail_length = 1500 - 2 * len(gap)
            midpoint = (3000 + len(text) - tail_length) // 2
            text = gap.join((text[:3000], text[midpoint-750:midpoint+750], text[-tail_length:]))
        evidence=source_item('public-page:'+digest([origin,source_id,row['fetched_at']])[:32],item.get('title') or 'Public article',text,final_url,row['source_label']+' · '+host,item.get('published_at') or '',item.get('symbol') or '')
        evidence.update(article_origin=origin,article_source_id=source_id,article_captured_at=row['fetched_at'])
        task='Analyze only this bounded saved source text. Return exact quotes with citations; never quote across a […] omission marker. Return empty reasoning and uncertainties arrays. Do not invent content, price impact, or trading advice. This is a partial source review.'
        job=self.enqueue('Public article · '+(item.get('title') or 'Source'),[evidence],task)
        self.prioritize_requested_jobs([job]);return {'job_id':job}
    def saved_article_job(self,p):
        """Find the review for the currently cached page, beyond recent-job limits."""
        source_id,origin,item,url=self.saved_article_source(p)
        feed=self.store.rows('SELECT updated_at FROM event_article_content WHERE event_id=?',(source_id,)) if origin=='company' and p.get('text_source')!='publisher_page' else []
        if feed:stamp=feed[0]['updated_at']
        elif origin=='market' and p.get('text_source')!='publisher_page' and item.get('article_text'):
            stamp=item.get('_saved_source_text_at') or item.get('published_at')
        else:
            cached=self._cached_article_page(origin,source_id,url)
            if not cached:return {'job':None}
            stamp=cached['fetched_at']
        rows=self.store.rows("""SELECT id,status,result,error,updated_at FROM research_jobs
            WHERE json_valid(payload) AND json_extract(payload,'$.evidence[0].article_origin')=?
              AND json_extract(payload,'$.evidence[0].article_source_id')=?
              AND json_extract(payload,'$.evidence[0].article_captured_at')=?
            ORDER BY updated_at DESC LIMIT 1""",(origin,source_id,stamp))
        if not rows:return {'job':None}
        row=rows[0]
        row['result']=safe_article_result(json.loads(row['result'])) if row['result'] else None
        row.update(article_origin=origin,article_source_id=source_id,article_captured_at=stamp)
        return {'job':row}
    def job(self,job_id):
        """Return one authenticated research job without exposing its queued prompt."""
        if not isinstance(job_id,str) or not re.fullmatch(r'[a-f0-9]{64}',job_id):raise ValueError('Invalid analysis job id')
        rows=self.store.rows('SELECT id,label,status,result,error,created_at,updated_at FROM research_jobs WHERE id=?',(job_id,))
        if not rows:raise ValueError('Analysis job not found')
        row=rows[0];row['result']=json.loads(row['result']) if row['result'] else None
        return row
    def event_jobs(self,limit=150):
        """Return compact event-brief status/results for the calendar's polling view."""
        limit=max(1,min(int(limit),300))
        rows=self.store.rows("SELECT id,label,status,result,error,created_at,updated_at FROM research_jobs WHERE id LIKE 'earnings-event:%' OR id LIKE 'company-event:%' ORDER BY updated_at DESC LIMIT ?",(limit,))
        for row in rows:
            result=json.loads(row['result']) if row['result'] else None
            if result:
                result['evidence']=[{key:item.get(key,'') for key in ('id','title','url','source')} for item in result.get('evidence',[]) if isinstance(item,dict)]
            row['result']=result
        return {'jobs':rows}
    def document_jobs(self,limit=200):
        """Return saved section reviews with their source document identifier."""
        limit=max(1,min(int(limit),300))
        rows=self.store.rows("SELECT id,label,status,result,error,created_at,updated_at,payload FROM research_jobs WHERE json_extract(payload,'$.evidence[0].id') GLOB 'doc:*:*' OR json_extract(result,'$.evidence[0].id') GLOB 'sec-document:*' ORDER BY updated_at DESC LIMIT ?",(limit,))
        for row in rows:
            payload=json.loads(row.pop('payload') or '{}')
            source_id=str((payload.get('evidence') or [{}])[0].get('id',''))
            row['result']=json.loads(row['result']) if row['result'] else None
            if not source_id.startswith('doc:') and row['result']:
                source_id=str((row['result'].get('evidence') or [{}])[0].get('id',''))
            row['document_id']=source_id.split(':',2)[1]
        return {'jobs':rows}
    def financial_analysis_jobs(self,symbol):
        """Return only recent financial-analysis jobs for one selected company."""
        if not isinstance(symbol,str) or not re.fullmatch(r'[A-Z0-9.-]{1,15}',symbol):
            raise ValueError('Choose a valid ticker')
        prefix='earnings-facts:'+symbol+':'
        rows=self.store.rows('''SELECT id,label,status,result,error,created_at,updated_at FROM research_jobs
            WHERE substr(id,1,length(?))=? ORDER BY created_at DESC LIMIT 100''',(prefix,prefix))
        for row in rows:row['result']=json.loads(row['result']) if row['result'] else None
        return {'jobs':rows}

    def earnings_jobs(self,limit=100):
        """Return recent quarterly reviews and their source facts, including pending jobs."""
        limit=max(1,min(int(limit),200))
        rows=self.store.rows("SELECT id,label,status,result,error,created_at,updated_at,payload FROM research_jobs WHERE id LIKE 'earnings-facts:%' ORDER BY created_at DESC LIMIT ?",(limit,))
        facts_by_symbol={}
        for row in rows:
            payload=json.loads(row.pop('payload') or '{}')
            match=re.fullmatch(r"earnings-facts:([A-Z0-9.-]+):(\d{4}-\d{2}-\d{2}):(\d{4}-\d{2}-\d{2})",row['id'])
            row['comparison_evidence']=[]
            if match:
                symbol,period,filed=match.groups()
                if symbol not in facts_by_symbol:facts_by_symbol[symbol]=self.store.financial_facts(symbol)
                row['comparison_evidence']=quarter_comparison_evidence(symbol,period,filed,facts_by_symbol[symbol])
            row['reported_evidence']=[{key:item.get(key,'') for key in ('id','title','text','url','source','published_at','symbol')} for item in payload.get('evidence',[]) if isinstance(item,dict) and str(item.get('id','')).startswith('sec-fact:')]
            row['result']=json.loads(row['result']) if row['result'] else None
        return {'jobs':rows}
    def startup_briefing(self,moment=None):
        """Refresh the Overview briefing once daily when saved source evidence is stale."""
        moment=moment or dt.datetime.now(UTC)
        with self.startup_briefing_lock:
            config=self.config()
            if not config['enabled'] or not config['auto_analyze']:
                return {'created':False,'reason':'ai-disabled'}
            latest=self.store.rows("SELECT * FROM report_runs WHERE schedule_id='briefing' ORDER BY created_at DESC LIMIT 1")
            latest_id=latest[0]['id'] if latest else None
            latest_created=parse_time(latest[0]['created_at']) if latest else dt.datetime.min.replace(tzinfo=UTC)
            if latest and moment-latest_created<dt.timedelta(hours=4):
                return {'created':False,'reason':'briefing-fresh','run_id':latest_id}
            if latest:
                body=json.loads(latest[0]['body'])
                job_id=body.get('analysis_job')
                if job_id:
                    jobs=self.store.rows('SELECT status FROM research_jobs WHERE id=?',(job_id,))
                    if jobs and jobs[0]['status'] in ('queued','running'):
                        return {'created':False,'reason':'briefing-running','run_id':latest_id}
            fresh_source=False
            from .evidence_history import records as evidence_records
            for row in evidence_records(self.store,limit=500,kinds=('news','macro','policy')):
                item=row['item']
                try:
                    changed_at=parse_time(row['imported_at'])
                    if row['content_updated_at']:
                        changed_at=max(changed_at,parse_time(row['content_updated_at']))
                    if latest and changed_at<=latest_created:continue
                    age=moment-parse_time(item.get('activity_at') or item.get('published_at',''))
                except (ValueError,TypeError):continue
                max_age=dt.timedelta(days=7) if str(item.get('id','')).startswith('treasury:yield-curve:') else dt.timedelta(hours=24)
                if dt.timedelta(0)<=age<=max_age and has_substantive_excerpt(item):
                    fresh_source=True;break
            if not fresh_source:
                return {'created':False,'reason':'no-new-source-evidence','run_id':latest_id}
            timezone=self.store.settings()['timezone']
            slot='startup:'+moment.astimezone(ZoneInfo(timezone)).date().isoformat()
            run_id=digest(['briefing',slot])
            already=self.store.rows('SELECT id FROM report_runs WHERE id=?',(run_id,))
            if already:return {'created':False,'reason':'already-refreshed-today','run_id':run_id}
            run_id=self.make_report('briefing',slot,moment)
            self.wake.set()
            return {'created':True,'reason':'new-source-evidence','run_id':run_id}
    def save_config(self,p):
        old=self.config();new={**old,**{k:v for k,v in p.items() if k in DEFAULT}}
        for k in ['enabled','auto_analyze','auto_read_leads','auto_filings','auto_events','auto_moves','auto_technicals']:
            if not isinstance(new[k],bool):raise ValueError('Invalid AI switch')
        if not isinstance(new['model'],str) or len(new['model'])>150:raise ValueError('Invalid model')
        if new['node'] not in ai.nodes():raise ValueError('Unknown AI worker')
        if new['delivery'] not in ['both','folio']:raise ValueError('Invalid report delivery')
        if new['chat_url']:
            u=__import__('urllib.parse',fromlist=['urlsplit']).urlsplit(new['chat_url'])
            if u.scheme!='https' or u.hostname!='chatgpt.com' or not re.fullmatch(r'/(?:g/[^/]+/)?c/[a-zA-Z0-9-]+',u.path) or u.query or u.fragment:raise ValueError('Use the original chatgpt.com conversation link')
        if new['enabled'] and not new['model']:raise ValueError('Choose an installed model before enabling AI')
        with self.store.db() as c:
            c.execute('UPDATE research_config SET body=? WHERE id=1',(json.dumps(new),))
            reads=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_discovery_article_reads'").fetchone()
            if reads and old.get('auto_read_leads',True) and not new['auto_read_leads']:
                c.execute("""UPDATE web_discovery_article_reads SET status='cancelled',message=?,next_attempt_at=NULL
                    WHERE status='queued'""",('Automatic reading was turned off in Research settings.',))
            elif reads and not old.get('auto_read_leads',True) and new['auto_read_leads']:
                c.execute("""UPDATE web_discovery_article_reads SET status='queued',message=?,next_attempt_at=NULL
                    WHERE status='cancelled' AND lead_id IN (
                        SELECT l.id FROM web_discovery_leads l JOIN web_discovery_lead_reviews r ON r.lead_id=l.id
                        WHERE r.status='useful' AND julianday(r.reviewed_at)>=julianday('now','-7 days')
                          AND julianday(l.last_seen_at)>=julianday('now','-30 days'))""",
                    ('Queued after automatic page reading was turned on. Publisher rules and pacing apply.',))
        return new
    def probe(self):
        runtime=getattr(self,'local_runtime',None)
        config=self.config()
        if config['enabled'] and config['node']=='local' and runtime:
            state=runtime.status()
            if state['managed'] and state['status']!='ready':
                self.model_status={'status':'offline','message':state['message'],'models':[]}
                return self.model_status
        try:
            models=ai.model_names(self.config()['node']);self.model_status={'status':'ready' if models else 'setup','message':'Local models available. Choose one and enable analysis.' if models else 'The local runtime is reachable; install a model first.','models':models}
        except Exception:self.model_status={'status':'offline','message':'AI worker unavailable. Start Ollama or the portable runtime on the selected computer. Remote PC/Mac workers require the private HTTPS worker setup.','models':[]}
        return self.model_status
    def update_schedule(self,p):
        schedule=next((s for s in self.schedules() if s['id']==p.get('id')),None)
        if not schedule:raise ValueError('Unknown report')
        enabled=p.get('enabled',schedule['enabled']);times=p.get('times',schedule['times']);day=p.get('day',schedule['day'])
        # [0-9], not \d: Arabic-Indic digits would make a second slot key for the same time
        if not isinstance(enabled,bool) or not isinstance(times,list) or len(times)>3 or any(not isinstance(t,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',t) for t in times):raise ValueError('Use valid report times')
        if enabled and not times:raise ValueError('Choose a time before scheduling')
        if day is not None and (isinstance(day,bool) or not isinstance(day,int) or not 1<=day<=28):raise ValueError('Choose a day from 1 to 28')
        if schedule['id']=='season' and enabled and day is None:raise ValueError('Choose a quarterly recap day')
        if 'day' in p and schedule['id']!='season' and (day is None)!=(schedule['day'] is None):raise ValueError('This report needs a day of the month' if day is None else 'This report does not use a day of the month')
        schedule.update(enabled=enabled,times=sorted(set(times)),day=day);schedule.pop('activated_at',None)
        with self.store.db() as c:c.execute('UPDATE report_schedules SET body=?,activated_at=? WHERE id=?',(json.dumps(schedule),now(),schedule['id']))
        return schedule
    def enqueue(self,label,evidence,task,fetch_url=None,job_id=None):
        config=self.config()
        if not config['enabled']:raise ValueError('Enable a local AI model in Research setup first')
        bounded,scope_note=bound_model_evidence(evidence)
        if not bounded:raise ValueError('No source text fits the local model analysis limit')
        bounded_task=clean(task,MODEL_TASK_MAX_CHARS)
        task_limited=len(str(task or ''))>MODEL_TASK_MAX_CHARS
        if task_limited:
            extra='The task instructions were shortened to fit the local model context.'
            scope_note=join_scope_notes(scope_note,extra)
        payload=dict(model=config['model'],node=config['node'],evidence=bounded,task=bounded_task,scope_note=scope_note)
        if fetch_url:payload.update(fetch_url=fetch_url,filing_analysis_version=2)
        id=job_id or digest(payload)
        with self.store.db() as c:c.execute('INSERT OR IGNORE INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(id,clean(label,300),'queued',json.dumps(payload),None,None,now(),now(),))
        self.wake.set();return id
    def queue_page(self, query='', status='all', offset=0, limit=30):
        """Search saved waiting or failed reviews without returning their payloads."""
        if not isinstance(query,str) or len(query)>120:raise ValueError('Search text must be at most 120 characters')
        if status not in ('all','queued','running','error','cancelled'):raise ValueError('Choose a valid queue status')
        if isinstance(offset,bool) or not isinstance(offset,int) or not 0<=offset<=10000:raise ValueError('Invalid queue page')
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=50:raise ValueError('Choose up to 50 reviews per page')
        where=["j.status IN ('queued','running','error','cancelled')" if status=='cancelled' else "j.status IN ('queued','running','error')"];params=[]
        if status!='all':where.append('j.status=?');params.append(status)
        if query.strip():
            needle=query.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
            where.append("j.label LIKE ? ESCAPE '\\'");params.append('%'+needle+'%')
        predicate=' AND '.join(where)
        with self.store.db() as c:
            total=int(c.execute('SELECT COUNT(*) FROM research_jobs j WHERE '+predicate,tuple(params)).fetchone()[0])
            rows=[dict(row) for row in c.execute("SELECT j.id,j.label,j.status,j.error,j.created_at,CASE WHEN p.job_id IS NULL THEN 0 ELSE 1 END AS priority FROM research_jobs j LEFT JOIN research_priority p ON p.job_id=j.id WHERE "+predicate+" ORDER BY CASE j.status WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,"+JOB_QUEUE_ORDER_SQL+",j.id LIMIT ? OFFSET ?",tuple([*params,limit,offset]))]
        return {'items':rows,'total':total,'offset':offset,'limit':limit,'has_more':offset+len(rows)<total}

    def prioritize_requested_jobs(self,ids):
        # An explicit request can move queued stories ahead of background work.
        # Existing ready/error jobs are not silently rerun, and active work is not interrupted.
        with self.store.db() as c:
            for id in dict.fromkeys(ids):
                c.execute("INSERT OR IGNORE INTO research_priority SELECT id,? FROM research_jobs WHERE id=? AND status='queued'",(now(),id))
        self.wake.set()

    def analyze_recent_moves(self,moment,limit=4,requested_symbols=None,job_suffix='',requested_day=None,refresh_reason=''):
        """Queue source-grounded explanations for fresh, rule-triggered daily moves."""
        active={i['symbol']:i for i in self.store.instruments() if i['verified'] and i['status']=='watching'}
        live_quotes=self.store.live_quotes()
        timezone=self.store.settings()['timezone'];local_today=moment.astimezone(ZoneInfo(timezone)).date()
        since=(moment-dt.timedelta(hours=24)).isoformat()
        alerts=self.store.rows("SELECT * FROM alerts WHERE kind IN ('daily_move','volume','high52','low52') AND created_at>=? ORDER BY created_at DESC LIMIT 300",(since,))
        candidates={}
        for alert in alerts:
            symbol=alert['symbol']
            if requested_symbols and symbol not in requested_symbols:continue
            if symbol not in active:continue
            if alert['body'].startswith(('Price snapshot','Alpaca price snapshot','Live IEX last-trade snapshot')):
                try:
                    day=alert['id'].rsplit(':',1)[-1];quote=live_quotes[symbol]
                    stamp=parse_time(quote['timestamp'])
                    local_day=stamp.astimezone(ZoneInfo(self.store.settings()['timezone'])).date().isoformat()
                    if day!=local_day or local_day!=local_today.isoformat() or not dt.timedelta(0)<=moment-stamp<=dt.timedelta(minutes=price_feed(quote.get('feed'))['freshness_minutes']) or not quote['previous_close'] or quote['previous_close']<=0:continue
                    latest={'date':day,'close':quote['close'],'updated_at':quote['timestamp']}
                    previous={'date':day,'close':quote['previous_close']}
                except (KeyError,ValueError,TypeError):continue
                key=(symbol,day)
                if key not in candidates or not candidates[key].get('intraday_at'):
                    prior_alerts=candidates[key]['alerts'] if key in candidates else []
                    candidates[key]={'instrument':active[symbol],'latest':latest,'previous':previous,'alerts':prior_alerts,'market_quote':quote,'intraday_at':quote['timestamp']}
                candidates[key]['alerts'].append(alert['title'])
                continue
            bars=self.store.bars(symbol)
            if len(bars)<2:continue
            latest,previous=bars[-1],bars[-2]
            if not previous['close'] or previous['close']<=0:continue
            day=dt.date.fromisoformat(latest['date'])
            if not 0<=(local_today-day).days<=4:continue
            key=(symbol,latest['date'])
            if key not in candidates:candidates[key]={'instrument':active[symbol],'latest':latest,'previous':previous,'alerts':[]}
            candidates[key]['alerts'].append(alert['title'])
        # A meaningful move should receive an explanation even when the user
        # has not created a matching notification rule. Keep this review
        # bounded by the same 5% threshold used by the notable-moves report.
        for symbol,instrument in active.items():
            if requested_symbols and symbol not in requested_symbols:continue
            quote=live_quotes.get(symbol)
            if quote and quote.get('previous_close') and quote.get('previous_close')>0:
                try:
                    stamp=parse_time(quote['timestamp'])
                    local_day=stamp.astimezone(ZoneInfo(timezone)).date().isoformat()
                    move=abs(quote['close']/quote['previous_close']-1)
                    if local_day==moment.astimezone(ZoneInfo(timezone)).date().isoformat() and dt.timedelta(0)<=moment-stamp<=dt.timedelta(minutes=15) and (move>=0.05 or requested_symbols and symbol in requested_symbols):
                        key=(symbol,local_day)
                        if key not in candidates or not candidates[key].get('intraday_at'):
                            prior_alerts=candidates[key]['alerts'] if key in candidates else []
                            candidates[key]={'instrument':instrument,'latest':{'date':local_day,'close':quote['close'],'updated_at':quote['timestamp']},'previous':{'date':local_day,'close':quote['previous_close']},'market_quote':quote,'alerts':prior_alerts,'intraday_at':quote['timestamp']}
                except (KeyError,ValueError,TypeError):pass
            bars=self.store.bars(symbol)
            if len(bars)<2:continue
            latest,previous=bars[-1],bars[-2]
            try:
                bar_day=dt.date.fromisoformat(latest['date'])
                move=abs(latest['close']/previous['close']-1) if previous['close'] else 0
            except (KeyError,ValueError,TypeError,ZeroDivisionError):continue
            if not 0<=(local_today-bar_day).days<=4 or (move<0.05 and not (requested_symbols and symbol in requested_symbols)):continue
            key=(symbol,latest['date'])
            if key not in candidates:candidates[key]={'instrument':instrument,'latest':latest,'previous':previous,'alerts':[]}
        def priority(item):
            role=(item[1]['instrument'].get('tracking') or {}).get('role')
            rank=0 if role=='reported_core' else 1 if role=='reported_tactical' else 2
            change=abs(item[1]['latest']['close']/item[1]['previous']['close']-1)
            return rank,-change,item[0]
        queued=0
        for (symbol,day),item in sorted(candidates.items(),key=priority):
            if queued>=limit:break
            if requested_day and day!=requested_day:continue
            job_id=f'auto-move:{symbol}:{day}{job_suffix}'
            if self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(job_id,)):continue
            instrument=item['instrument'];latest=item['latest'];previous=item['previous']
            change=(latest['close']/previous['close']-1)*100
            tracking=instrument.get('tracking') or {}
            is_live=bool(item.get('intraday_at'))
            quote_feed=(item.get('market_quote') or {}).get('feed','iex')
            feed_description=price_feed(quote_feed)['description']
            alert_context=(f"Triggered alert(s): {', '.join(dict.fromkeys(item['alerts']))}. " if item['alerts'] else 'Automatic follow-up to a significant move. ' if refresh_reason else 'User-requested move review; no alert rule is required. ' if requested_symbols else 'Automatic significant-move review using the 5% threshold; no alert rule is required. ')
            scope=(f"{instrument['name']} ({symbol}), {feed_description} snapshot at {item['intraday_at']}: prior close {previous['close']:.4f} to observed price {latest['close']:.4f}, {change:+.2f}%. This is an intraday reading, not a completed daily close. " if is_live else f"{instrument['name']} ({symbol}), daily close for {day}: {previous['close']:.4f} on {previous['date']} to {latest['close']:.4f}, {change:+.2f}%. ")+alert_context+"This records the move and review context; prices alone do not establish cause."
            if refresh_reason:scope+=f' Automatic review was refreshed because {refresh_reason}; this scheduling condition does not establish a cause.'
            if not is_live:scope+=' Source timing uses an assumed 4:00 p.m. Eastern regular close; early-close sessions can make that cutoff too late.'
            if tracking.get('underlying'):scope+=f" This instrument tracks {tracking['underlying']}; issuer-specific news is not necessarily fund-specific."
            price_id=f'price:{symbol}:{day}:live' if is_live else f'price:{symbol}:{day}'
            price_label=f'{symbol} {price_feed(quote_feed)["alert_label"]} move · {day}' if is_live else f'{symbol} end-of-day move · {day}'
            evidence=[source_item(price_id,price_label,scope,'',f'{feed_description} price snapshot' if is_live else 'Saved daily price history',latest.get('updated_at',''),symbol)]
            # Give the move review a deterministic technical backdrop as a
            # separate cited evidence item. For a live move, recompute against
            # the saved history plus the selected provisional snapshot; for a daily
            # move, use the completed bars only.
            bars=self.store.bars(symbol)
            intraday_quote={**item.get('market_quote',{}),'close':latest['close'],'previous_close':previous['close']} if is_live else None
            technical=calculate_intraday(bars,intraday_quote,day) if is_live else calculate(bars)
            technical_keys=('rsi14','macd','macd_signal','macd_histogram','sma20','sma50','sma252','vs_sma252_pct','range52_pct','volume_ratio','drawdown20','return5_pct','return21_pct','return63_pct','volatility20_pct','atr14_pct','bb_upper20','bb_middle20','bb_lower20','bb_pct_b20','bb_width20_pct','adx14','di_plus14','di_minus14')
            technical_values={key:technical.get(key) for key in technical_keys if technical.get(key) is not None}
            if is_live:
                # Partial-session volume is not comparable to completed
                # daily volume, especially across different data providers.
                technical_values.pop('volume_ratio',None)
            if technical_values:
                timing=f'provisional intraday context combining saved daily bars with the supplied {feed_description} snapshot' if is_live else 'completed daily-bar context'
                technical_text=(f"Folio-calculated technical readings for {symbol} using {timing}, observed for {day}. "
                    +json.dumps(technical_values,sort_keys=True)
                    +" Values are historical price and volume indicators, not issuer news, fundamentals, proof of cause, or a forecast. RSI, MACD, moving averages, Bollinger %B and width, Wilder ADX and directional indicators, returns, range position, volatility, ATR, drawdown, and volume ratio use Folio's saved daily OHLCV history.")
                evidence.append(source_item(f'technicals:{symbol}:{day}:{"live" if is_live else "daily"}',f'{symbol} technical context · {day}',technical_text,'','Folio calculated indicators',latest.get('updated_at',''),symbol))
            # Add a same-session peer comparison so the model can distinguish
            # a broadly shared watchlist move from a comparatively unusual one.
            # ETFs and ETNs are excluded because their leverage or structure
            # makes them poor peers for operating companies.
            peer_comparisons=[]
            target_stamp=parse_time(item['intraday_at']) if is_live else None
            for group_name in instrument.get('groups',[]):
                peer_returns=[]
                for peer_symbol,peer_instrument in active.items():
                    if peer_symbol==symbol or group_name not in peer_instrument.get('groups',[]):continue
                    peer_kind=(peer_instrument.get('tracking') or {}).get('kind')
                    if peer_kind in ('etf','etn'):continue
                    if is_live:
                        peer_quote=live_quotes.get(peer_symbol)
                        if not peer_quote or not peer_quote.get('previous_close') or peer_quote['previous_close']<=0:continue
                        try:
                            peer_stamp=parse_time(peer_quote['timestamp'])
                            if peer_stamp.astimezone(ZoneInfo(timezone)).date().isoformat()!=day or abs((peer_stamp-target_stamp).total_seconds())>1800:continue
                            peer_change=(peer_quote['close']/peer_quote['previous_close']-1)*100
                        except (KeyError,ValueError,TypeError,ZeroDivisionError):continue
                    else:
                        peer_bars=self.store.bars(peer_symbol)
                        peer_index=next((index for index in range(len(peer_bars)-1,0,-1) if peer_bars[index].get('date')==day),None)
                        if peer_index is None or not peer_bars[peer_index-1].get('close'):continue
                        peer_change=(peer_bars[peer_index]['close']/peer_bars[peer_index-1]['close']-1)*100
                    peer_returns.append(peer_change)
                if peer_returns:
                    peer_comparisons.append((len(peer_returns),group_name,peer_returns))
            if peer_comparisons:
                peer_count,peer_group,peer_returns=max(peer_comparisons,key=lambda row:(row[0],row[1]))
                peer_average=sum(peer_returns)/peer_count
                relative=change-peer_average
                peer_kind=f'same-session {feed_description} snapshots timestamped within 30 minutes of the subject snapshot' if is_live else f'completed daily closes for {day}'
                peer_text=(f"Descriptive comparison for {symbol}: its observed move was {change:+.2f}%. "
                    f"The equal-weighted average for {peer_count} other tracked operating companies in the shared watchlist group '{peer_group}' was {peer_average:+.2f}%, "
                    f"so {symbol} moved {relative:+.2f} percentage points relative to those peers. "
                    f"Peer readings use {peer_kind}; missing peers are excluded. This measures relative price action only and does not explain or cause the subject move.")
                evidence.append(source_item(f'peer-context:{symbol}:{day}:{"live" if is_live else "daily"}',f'{symbol} tracked-peer comparison · {day}',peer_text,'','Folio calculated peer comparison',latest.get('updated_at',''),symbol))
            close_time=parse_time(item['intraday_at']) if is_live else dt.datetime.combine(dt.date.fromisoformat(day),dt.time(16),ZoneInfo('America/New_York')).astimezone(UTC)
            # Compare with news available between the prior saved session's
            # close and this observation. In particular, Monday's move can
            # incorporate Friday-after-close and weekend news. Never include a
            # story published after the snapshot being explained.
            try:
                prior_day=dt.date.fromisoformat(previous['date']) if not is_live else max(dt.date.fromisoformat(bar['date']) for bar in bars if bar['date']<day)
                if prior_day>=dt.date.fromisoformat(day):raise ValueError('prior bar is not earlier')
                window_start=dt.datetime.combine(prior_day,dt.time(16),ZoneInfo('America/New_York')).astimezone(UTC)
            except (IndexError,KeyError,TypeError,ValueError):
                window_start=close_time-dt.timedelta(hours=72 if dt.date.fromisoformat(day).weekday()==0 else 24)
            window_end=min(moment,close_time)
            for event in self.store.rows("SELECT * FROM events WHERE symbol=? AND kind IN ('news','company','filing','earnings') ORDER BY published_at DESC LIMIT 100",(symbol,)):
                published=parse_time(event['published_at'])
                if window_start<=published<=window_end:evidence.append(self.event_evidence(event))
                if len(evidence)>=6:break
            seen={item['id'] for item in evidence}
            for source in self.nearby_publisher_news(symbol,window_start,window_end,limit=3):
                if source['id'] not in seen:evidence.append(source);seen.add(source['id'])
            underlying=tracking.get('underlying')
            if underlying and underlying!=symbol:
                seen_urls={source.get('url') for source in evidence if source.get('url')}
                for source in self.nearby_publisher_news(underlying,window_start,window_end,limit=2):
                    if source['id'] in seen or source.get('url') in seen_urls:continue
                    source['text']=f'Underlying-company coverage for {underlying}; this is not a fund-specific announcement for {symbol}.\n'+source['text']
                    evidence.append(source);seen.add(source['id']);seen_urls.add(source.get('url'))
            context=[]
            for row in self.store.rows("SELECT * FROM research_evidence WHERE kind IN ('macro','policy','geopolitics') ORDER BY imported_at DESC LIMIT 250"):
                source=json.loads(row['body']);published=parse_time(source['published_at'])
                if window_start<=published<=window_end:context.append(source)
                if len(context)>=3:break
            for source in context:
                evidence.append(source_item(source['id'],'Market context · '+source['title'],'Broad-market source context; it is not specific to '+symbol+'.\n'+source['text'],source['url'],source['source'],source['published_at'],''))
            task=(f'Explain the observed intraday {feed_description} price move from the prior close using only the supplied price reading and dated source excerpts. This snapshot can change before the close. ' if is_live else 'Explain the observed daily close-to-close move using only the supplied price reading and dated source excerpts. ')+(
                  'Separate exact source facts from cautious inference. Say when these excerpts do not support a plausible explanation. '
                  'When Folio-calculated technical readings are supplied, discuss them as a separate price-history backdrop, state their observation window, and distinguish trend or volume context from company-news explanations. Do not say technical readings caused the move. '
                  'When a Folio-calculated tracked-peer comparison is supplied, report it only as a descriptive same-session relative move; it is not a sector index, catalyst, or cause. '
                  'If a supplied company or earnings calendar item only confirms a scheduled event, identify it as a schedule or date announcement; do not describe it as completed results, guidance, or a catalyst. '
                  'Distinguish company-specific items from broad market context. Timing does not establish causation; do not claim that news caused the move. '
                  'State source timing, freshness and missing coverage. No buy, sell, hold, price target or trade recommendation.')
            self.enqueue(f'{symbol} daily move · {day}',evidence,task,job_id=job_id);queued+=1
        return queued

    def auto_refresh_significant_moves(self,moment,limit=2):
        """Bound refreshes to fresh significant live moves with materially changed evidence."""
        pending=self.store.rows("SELECT COUNT(*) AS count FROM research_jobs WHERE id LIKE 'auto-move:%' AND status IN ('queued','running')")[0]['count']
        limit=min(limit,max(0,4-pending))
        if limit<=0:return 0
        zone=ZoneInfo(self.store.settings()['timezone']);today=moment.astimezone(zone).date().isoformat()
        active={i['symbol'] for i in self.store.instruments() if i['verified'] and i['status']=='watching'}
        candidates=[]
        for symbol,quote in self.store.live_quotes().items():
            if symbol not in active:continue
            try:
                stamp=parse_time(quote['timestamp']);previous=float(quote['previous_close']);close=float(quote['close'])
                if previous<=0 or stamp.astimezone(zone).date().isoformat()!=today or not dt.timedelta(0)<=moment-stamp<=dt.timedelta(minutes=price_feed(quote.get('feed'))['freshness_minutes']):continue
                change=(close/previous-1)*100
                if abs(change)<5:continue
            except (KeyError,ValueError,TypeError,ZeroDivisionError):continue
            base=f'auto-move:{symbol}:{today}';prefix=base+':refresh:'
            rows=self.store.rows('SELECT id,status,payload,created_at FROM research_jobs WHERE id=? OR substr(id,1,?)=? ORDER BY created_at DESC',(base,len(prefix),prefix))
            if not rows or any(row['status'] in ('queued','running') for row in rows):continue
            latest=rows[0]
            try:
                last_created=parse_time(latest['created_at'])
                if latest['status']!='ready' or moment-last_created<dt.timedelta(hours=4):continue
                payload=json.loads(latest['payload']);items=payload.get('evidence',[])
                old=next((item for item in items if item.get('id')==f'price:{symbol}:{today}:live'),None)
                match=re.search(r'(?:last trade|observed price)\s+[0-9.]+,\s*([+-]?[0-9.]+)%',old.get('text','')) if old else None
                price_changed=bool(match and abs(change-float(match.group(1)))>=2)
            except (ValueError,TypeError,AttributeError):continue
            new_source=False
            for event in self.store.rows("SELECT * FROM events WHERE symbol=? AND kind IN ('news','company','filing') AND published_at>? ORDER BY published_at DESC LIMIT 40",(symbol,last_created.isoformat())):
                try:published=parse_time(event['published_at'])
                except (ValueError,TypeError):continue
                if last_created<published<=moment and has_substantive_excerpt(self.event_evidence(event)):
                    new_source=True;break
            if not new_source:
                for row in self.store.rows("SELECT body FROM research_evidence WHERE kind='news' AND imported_at>? ORDER BY imported_at DESC LIMIT 500",(last_created.isoformat(),)):
                    try:
                        item=json.loads(row['body']);published=parse_time(item.get('published_at',''))
                        symbols=[value.strip() for value in str(item.get('symbol') or '').split(',')]
                        if symbol in symbols and dt.timedelta(0)<=moment-published<=dt.timedelta(hours=24) and has_substantive_excerpt(item):new_source=True;break
                    except (ValueError,TypeError,AttributeError):continue
            if price_changed or new_source:
                reason='the live move changed by at least two percentage points' if price_changed else 'a new company source was saved'
                candidates.append((abs(change),symbol,reason))
        queued=0
        for _,symbol,reason in sorted(candidates,reverse=True):
            if queued>=limit:break
            queued+=self.analyze_recent_moves(moment,limit=1,requested_symbols={symbol},job_suffix=':refresh:'+secrets.token_hex(8),requested_day=today,refresh_reason=reason)
        return queued

    def iex_move_contexts(self,p):
        """Match saved company and topic evidence to exact persisted IEX check windows."""
        items=p.get('items')
        if not isinstance(items,list) or not 1<=len(items)<=100 or any(not isinstance(item,dict) for item in items):
            raise ValueError('Choose between one and one hundred IEX move windows')
        from .evidence_history import records as evidence_records
        from ..news_matching import explicit_tracked_mentions
        from ..source_url_identity import source_url_identity
        moment=dt.datetime.now(UTC);instruments=self.store.instruments();by_symbol={item['symbol']:item for item in instruments}
        saved=evidence_records(self.store,1200,('news','macro','policy','geopolitics'))
        result=[];seen=set()
        for requested in items:
            symbol=clean(requested.get('symbol'),32).upper()
            if symbol in seen:continue
            seen.add(symbol)
            try:
                if not re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,31}',symbol):raise ValueError('Choose a valid ticker')
                instrument=by_symbol.get(symbol)
                if not instrument or not instrument['verified'] or instrument['status']!='watching':raise ValueError('IEX move context is available for confirmed, active instruments only')
                start=parse_time(clean(requested.get('from_at'),80)).astimezone(UTC)
                end=parse_time(clean(requested.get('to_at'),80)).astimezone(UTC)
                if start>=end or end>moment+dt.timedelta(minutes=1) or end-start>dt.timedelta(hours=24) or end<moment-dt.timedelta(days=2):
                    raise ValueError('The IEX comparison needs an increasing, recent window under 24 hours')
                price_window=None;from_checked=requested.get('from_checked_at');to_checked=requested.get('to_checked_at')
                if from_checked is not None or to_checked is not None:
                    if not isinstance(from_checked,str) or not isinstance(to_checked,str):raise ValueError('Both saved monitor-check timestamps are required')
                    pair=self.store.iex_trade_pair(symbol,from_checked,to_checked)
                    if pair and parse_time(pair['previous_traded_at']).astimezone(UTC)==start and parse_time(pair['current_traded_at']).astimezone(UTC)==end:
                        price_window=pair
                market_context=[];group_context=None
                if price_window:
                    check_start=parse_time(price_window['previous_checked_at']).astimezone(UTC)
                    check_end=parse_time(price_window['current_checked_at']).astimezone(UTC)
                    for benchmark,label in MARKET_BENCHMARKS.items():
                        benchmark_pair=self.store.iex_trade_pair(benchmark,price_window['previous_checked_at'],price_window['current_checked_at'])
                        if benchmark_pair and check_start<=parse_time(benchmark_pair['current_traded_at']).astimezone(UTC)<=check_end:
                            market_context.append({'symbol':benchmark,'label':label,'available':True,
                                'change_pct':benchmark_pair['change_pct'],
                                'relative_change_pp':round(price_window['change_pct']-benchmark_pair['change_pct'],2),
                                'previous_traded_at':benchmark_pair['previous_traded_at'],'current_traded_at':benchmark_pair['current_traded_at'],
                                'coverage_note':'Calculated from the exact same two saved monitor checks as the target. Benchmark trade timestamps may differ from the target trade timestamps.'})
                        else:
                            market_context.append({'symbol':benchmark,'label':label,'available':False,'change_pct':None,'relative_change_pp':None,
                                'previous_traded_at':None,'current_traded_at':None,
                                'coverage_note':'Two newer saved IEX trades for this benchmark are not available for the same monitor-check window.'})
                    excluded={'Researched · Ownership unconfirmed','Research stage','Hedge counterweight','Sold · October 14','Needs verification','Leveraged · Tactical'}
                    instrument_groups={group for group in instrument.get('groups',[]) if isinstance(group,str)}
                    groups=[] if instrument_groups&excluded else sorted(instrument_groups)
                    comparators=[]
                    if groups:
                        for peer in instruments:
                            peer_groups={group for group in peer.get('groups',[]) if isinstance(group,str)}
                            if peer['symbol']==symbol or not peer['verified'] or peer['status']!='watching' or peer_groups&excluded or not set(groups).intersection(peer_groups-excluded):continue
                            peer_pair=self.store.iex_trade_pair(peer['symbol'],price_window['previous_checked_at'],price_window['current_checked_at'])
                            if not peer_pair:continue
                            peer_trade=parse_time(peer_pair['current_traded_at']).astimezone(UTC)
                            if not check_start<=peer_trade<=check_end:continue
                            change=peer_pair['change_pct']
                            if not isinstance(change,(int,float)) or not math.isfinite(change):continue
                            comparators.append({'symbol':peer['symbol'],'change_pct':change,'current_traded_at':peer_pair['current_traded_at']})
                    comparators.sort(key=lambda item:item['symbol']);changes=sorted(item['change_pct'] for item in comparators);median=None
                    if len(changes)>=2:
                        count=len(changes);median=round(changes[count//2] if count%2 else (changes[count//2-1]+changes[count//2])/2,2)
                    group_context={'groups':groups,'matched_count':len(comparators),'up_count':sum(item['change_pct']>0 for item in comparators),
                        'down_count':sum(item['change_pct']<0 for item in comparators),'flat_count':sum(item['change_pct']==0 for item in comparators),
                        'median_change_pct':median,'target_vs_median_pp':round(price_window['change_pct']-median,2) if median is not None else None,
                        'comparators':comparators[:12],'available':median is not None,
                        'coverage_note':'Uses the same two saved monitor checks and confirmed active names in a shared saved group. Groups are user-maintained context, not official sector classifications or proof of peer status; this comparison does not establish cause.' if median is not None else 'At least two confirmed active names in a shared saved group need trades in this same monitor-check interval before a group median can be shown. This is not a cause determination.' if groups else 'No eligible saved comparison group is available for this instrument.'}
                candidates=[];seen_urls=set();company_count=0;context_count=0
                events=self.store.rows("SELECT * FROM events WHERE symbol=? AND occurs_at IS NULL AND kind IN ('news','company','filing','earnings') ORDER BY julianday(published_at) DESC LIMIT 250",(symbol,))
                event_ids=[event['id'] for event in events]
                changed_by_id={}
                if event_ids:
                    placeholders=','.join('?' for _ in event_ids)
                    changes=self.store.rows(f"SELECT event_id,MAX(observed_at) AS changed FROM event_versions WHERE event_id IN ({placeholders}) AND revision>1 AND change_kind='content' GROUP BY event_id",tuple(event_ids))
                    changed_by_id={row['event_id']:row['changed'] for row in changes if row.get('changed')}
                for event in events:
                    try:
                        activity=parse_time(event['published_at']).astimezone(UTC)
                        changed=changed_by_id.get(event['id'])
                        if changed:activity=max(activity,parse_time(changed).astimezone(UTC))
                    except (ValueError,TypeError,KeyError):continue
                    if not start<activity<=end:continue
                    evidence=self.event_evidence(event,include_article=True)
                    identity=source_url_identity(evidence.get('url','')) or evidence.get('url','')
                    if identity and identity in seen_urls:continue
                    evidence.update(evidence_kind='company_source',time_relation='published or content-updated between the two IEX trades',activity_at=activity.isoformat(),relevance_note='saved '+event['kind']+' record already attributed to '+symbol)
                    candidates.append(evidence);company_count+=1
                    if identity:seen_urls.add(identity)
                    if company_count>=4:break
                for record in saved:
                    row=record['item'];url=row.get('url') or '';identity=source_url_identity(url) or url
                    if identity and identity in seen_urls:continue
                    try:activity=parse_time(row.get('activity_at') or row['published_at']).astimezone(UTC)
                    except (ValueError,TypeError,KeyError):continue
                    if not start<activity<=end:continue
                    title=row.get('title') or '';text=row.get('article_text') or row.get('text') or ''
                    searchable=title+' '+text
                    company_match=next((match for match in explicit_tracked_mentions(title,text,'',[instrument]) if match.get('symbol')==symbol),None)
                    direct=company_match is not None
                    topic_kind,matched=context_topic_match(searchable,instrument,symbol)
                    if not direct and not matched:continue
                    if context_count>=4:continue
                    evidence_kind='market_context' if record['kind'] in ('macro','policy','geopolitics') or topic_kind=='market' else 'sector_context'
                    note=('underlying company match: '+str(company_match.get('matched_symbol')) if company_match and company_match.get('relationship')=='underlying' else 'tracked company/ticker match') if direct else ('market-topic match: ' if topic_kind=='market' else 'saved group topic match: ')+matched
                    evidence=source_item(row.get('id',''),title,text,url,row.get('source',''),row.get('published_at',''),row.get('symbol',''))
                    evidence.update(evidence_kind=evidence_kind,time_relation='published or content-updated between the two IEX trades',activity_at=activity.isoformat(),relevance_note=note)
                    candidates.append(evidence);context_count+=1
                    if identity:seen_urls.add(identity)
                candidates.sort(key=lambda item:(item.get('activity_at',''),item.get('id','')),reverse=True)
                sources=[]
                for evidence in candidates[:6]:
                    text=' '.join(str(evidence.get('text') or '').split())
                    sources.append({'id':evidence['id'],'title':evidence['title'],'source':evidence['source'],'url':evidence['url'],'published_at':evidence['published_at'],
                        'excerpt':text[:357].rstrip()+'...' if len(text)>360 else text,'evidence_kind':evidence['evidence_kind'],'time_relation':evidence['time_relation'],
                        'activity_at':evidence.get('activity_at'),'relevance_note':evidence.get('relevance_note')})
                result.append({'symbol':symbol,'window_start':start.isoformat(),'window_end':end.isoformat(),'price_window':price_window,'market_context':market_context,'group_context':group_context,
                    'sources':sources,'cause_unconfirmed':True,'coverage_note':'This saved-source scan cannot confirm what caused the price move. Listed records were published or first changed between observed IEX trades; matching topics and timing are possible context, not proof of relevance or cause. Folio’s archive may be incomplete.'})
            except (ValueError,TypeError,KeyError,OverflowError) as error:result.append({'symbol':symbol,'error':str(error)})
        return {'items':result,'ai_requested':False}

    def analyze_iex_move(self,p):
        """Queue an explicitly requested local review from one saved IEX pair and matched sources."""
        result=self.iex_move_contexts({'items':[p]})['items'][0]
        if result.get('error'):raise ValueError(result['error'])
        pair=result.get('price_window')
        if not pair:raise ValueError('Two distinct saved IEX checks are required before analysis')
        sources=result['sources']
        if not sources:raise ValueError('No saved company or industry news matched this interval; local analysis needs cited source evidence')
        symbol=result['symbol'];instrument=self.store.instrument(symbol)
        price_text=(f"Persisted IEX trade changed from {pair['previous_price']:.4f} USD at {pair['previous_traded_at']} "
            f"to {pair['current_price']:.4f} USD at {pair['current_traded_at']}; observed change {pair['change_pct']:+.2f}% "
            f"over {pair['elapsed_hours']:.2f} hours. The monitor checks occurred at {pair['previous_checked_at']} and {pair['current_checked_at']}. "
            "These are one-exchange observations, not consolidated-market prices; coincident sources do not establish a cause.")
        evidence=[source_item(f"iex-price:{symbol}:{pair['current_checked_at']}",f'{symbol} persisted IEX check-to-check price facts',price_text,'','Folio IEX monitor',pair['current_traded_at'],symbol)]
        for source in sources:
            item=source_item(source['id'],source['title'],source.get('excerpt',''),source.get('url',''),source.get('source',''),source.get('published_at',''),symbol)
            item.update(evidence_kind=source.get('evidence_kind'),time_relation=source.get('time_relation'),relevance_note=source.get('relevance_note'))
            evidence.append(item)
        task=(f"Tracked company: {instrument['name']} ({symbol}). User-maintained groups are organizational labels only. "
            'Explain this IEX check-to-check move using only the persisted price facts and saved, time-matched source excerpts. '
            'Evidence-kind, time-relation, and relevance-note fields are Folio retrieval metadata, not publisher claims; they do not prove industry exposure or causation. '
            'Use publisher excerpts for source-stated facts. Separate observed facts from possible explanations. Cite every explanation to supplied source IDs. '
            'A source inside the interval is only possible context; timing does not establish causation. Do not assign causal impact percentages, infer unsupported market consensus, '
            'or give buy, sell, hold, target-price, or position advice. If the evidence does not support a reason, say the cause remains unconfirmed. End with the main evidence gaps.')
        job_id=self.enqueue(f'{symbol} · IEX interval analysis',evidence,task)
        self.prioritize_requested_jobs([job_id])
        return {'job_id':job_id,'symbol':symbol,'source_count':len(sources),'price_window':pair}

    def analyze_move_now(self,symbol,refresh=False,moment=None):
        symbol=clean(symbol,16).upper()
        if not isinstance(refresh,bool):raise ValueError('Invalid move-review refresh setting')
        instrument=next((i for i in self.store.instruments() if i['symbol']==symbol and i['verified'] and i['status']=='watching'),None)
        if not instrument:raise ValueError('Choose a verified, actively tracked company')
        config=self.config()
        if not config['enabled']:raise ValueError('Enable a local AI worker in Research setup before analyzing a move')
        moment=moment or dt.datetime.now(UTC);timezone=ZoneInfo(self.store.settings()['timezone']);day=None
        quote=self.store.live_quotes().get(symbol)
        if quote and quote.get('previous_close') and quote['previous_close']>0:
            try:
                stamp=parse_time(quote['timestamp'])
                local_day=stamp.astimezone(timezone).date().isoformat()
                if local_day==moment.astimezone(timezone).date().isoformat() and dt.timedelta(0)<=moment-stamp<=dt.timedelta(minutes=15):day=local_day
            except (KeyError,ValueError,TypeError):pass
        if day is None:
            bars=self.store.bars(symbol)
            if len(bars)>=2:
                latest=bars[-1]
                try:
                    latest_day=dt.date.fromisoformat(latest['date'])
                    if 0<=(moment.astimezone(timezone).date()-latest_day).days<=4:day=latest['date']
                except (KeyError,ValueError,TypeError):pass
        if day is None:raise ValueError('No current price reading or recent daily price history is available for this company')
        job_id=f'auto-move:{symbol}:{day}'
        suffix=''
        if refresh:
            prefix=job_id+':refresh:'
            active=self.store.rows("SELECT id FROM research_jobs WHERE (id=? OR substr(id,1,?)=?) AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 1",(job_id,len(prefix),prefix))
            if active:
                self.prioritize_requested_jobs([active[0]['id']])
                return {'job_id':active[0]['id']}
            suffix=':refresh:'+secrets.token_hex(8)
            job_id+=suffix
        if not self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(job_id,)):
            self.analyze_recent_moves(moment,limit=1,requested_symbols={symbol},job_suffix=suffix,requested_day=day)
        if not self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(job_id,)):
            raise ValueError('Folio could not create a move review from the current price data')
        self.prioritize_requested_jobs([job_id])
        return {'job_id':job_id}
    def analyze_recent_technical_alerts(self,moment,limit=4):
        """Explain fresh indicator alerts using their calculated reading and nearby evidence."""
        kinds={'rsi_below','rsi_above','high52','low52','drawdown','sma20_cross','sma50_cross','sma252_cross','macd_bullish_cross','macd_bearish_cross','bb_upper_cross','bb_lower_cross'}
        active={i['symbol']:i for i in self.store.instruments() if i['verified'] and i['status']=='watching'}
        since=(moment-dt.timedelta(hours=24)).isoformat();queued=0
        alerts=self.store.rows("SELECT * FROM alerts WHERE kind IN ("+','.join('?' for _ in kinds)+") AND created_at>=? ORDER BY created_at DESC LIMIT 300",(*sorted(kinds),since))
        for alert in alerts:
            symbol=alert['symbol'];instrument=active.get(symbol)
            if not instrument:continue
            job_id=f"auto-technical:{alert['id']}"
            if self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(job_id,)):continue
            published=parse_time(alert['created_at']);window_start=published-dt.timedelta(hours=24);window_end=published+dt.timedelta(hours=4)
            evidence=[source_item(f"indicator:{alert['id']}",alert['title'],
                f"Folio calculated technical alert for {instrument['name']} ({symbol}). {alert['body']} This is a rule-triggered daily-bar reading, not a forecast or proof of price direction.",
                alert['url'],'Folio technical indicators',published.isoformat(),symbol)]
            for event in self.store.rows("SELECT * FROM events WHERE symbol=? AND kind IN ('news','company','filing') ORDER BY published_at DESC LIMIT 100",(symbol,)):
                try:event_time=parse_time(event['published_at'])
                except (ValueError,TypeError):continue
                if window_start<=event_time<=window_end:evidence.append(self.event_evidence(event))
                if len(evidence)>=5:break
            seen={item['id'] for item in evidence}
            for source in self.nearby_publisher_news(symbol,window_start,window_end,limit=3):
                if source['id'] not in seen:evidence.append(source);seen.add(source['id'])
            context=[]
            for row in self.store.rows("SELECT * FROM research_evidence WHERE kind IN ('macro','policy','geopolitics') ORDER BY imported_at DESC LIMIT 250"):
                source=json.loads(row['body'])
                try:source_time=parse_time(source['published_at'])
                except (KeyError,ValueError,TypeError):continue
                if window_start<=source_time<=window_end:context.append(source)
                if len(context)>=3:break
            for source in context:
                evidence.append(source_item(source['id'],'Broad-market context · '+source['title'],
                    'This source is broad market context, not specific to '+symbol+'.\n'+source['text'],source['url'],source['source'],source['published_at'],''))
            task=(f"Explain this {alert['kind'].replace('_',' ')} technical signal for {symbol} using only the supplied calculated alert and dated excerpts. "
                  "Briefly state what the indicator measures, what crossed and when, and what that reading can and cannot establish. Separate the deterministic signal from any possible inference. "
                  "Nearby headlines are context only; timing does not prove cause. Say when supplied sources do not explain the signal or price action. Note missing coverage and data freshness. "
                  "Do not forecast price direction or give buy, sell, hold, price-target, or trade advice.")
            self.enqueue(f"{symbol} · technical signal · {alert['title']}",evidence,task,job_id=job_id);queued+=1
            if queued>=limit:break
        return queued
    def auto_analyze_recent_earnings(self,moment,limit=2):
        active={i['symbol'] for i in self.store.instruments() if i['verified'] and i['status']=='watching' and i['cik'] and (i.get('tracking') or {}).get('sec_eligible') is not False}
        if not active:return 0
        since=(moment-dt.timedelta(days=3)).isoformat();queued=0
        filings=self.store.rows("SELECT * FROM events WHERE kind='filing' AND published_at>=? AND (title LIKE '%filed 10-Q%' OR title LIKE '%filed 10-K%') ORDER BY published_at DESC LIMIT 100",(since,))
        for event in filings:
            symbol=event['symbol']
            if symbol not in active:continue
            filed_day=parse_time(event['published_at']).date()
            fresh=[f for f in self.store.financial_facts(symbol) if f['period_type']=='quarter' and abs((dt.date.fromisoformat(f['filed'])-filed_day).days)<=2]
            if not fresh:continue
            period=max(f['period_end'] for f in fresh)
            job_id=f"earnings-facts:{symbol}:{period}:{filed_day.isoformat()}"
            if self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(job_id,)):continue
            try:self.analyze_earnings_facts(symbol,job_id=job_id)
            except ValueError:continue
            queued+=1
            if queued>=limit:break
        return queued
    def auto_analyze_upcoming_events(self,moment,limit=2,requested_id=None):
        """Prepare source-linked briefs for confirmed near-term company events."""
        active={i['symbol']:i for i in self.store.instruments() if i['verified'] and i['status']=='watching'}
        if requested_id:
            events=self.store.rows("SELECT * FROM events WHERE id=? AND kind IN ('earnings','company') AND occurs_at IS NOT NULL",(requested_id,))
            if not events:raise ValueError('Choose a confirmed upcoming earnings or company event')
        else:
            events=self.store.rows("SELECT * FROM events WHERE kind IN ('earnings','company') AND occurs_at IS NOT NULL AND julianday(occurs_at) BETWEEN julianday(?) AND julianday(?) ORDER BY occurs_at LIMIT 500",((moment-dt.timedelta(days=2)).isoformat(),(moment+dt.timedelta(days=9)).isoformat()))
        zone=self.store.settings()['timezone'];today=moment.astimezone(ZoneInfo(zone)).date()
        queued=0
        for event in events:
            symbol=event['symbol'];instrument=active.get(symbol)
            if not instrument:
                if requested_id:raise ValueError('Confirm this company and keep it on your watchlist before preparing an event brief')
                continue
            try:occurs=parse_time(event['occurs_at'])
            except (ValueError,TypeError):
                if requested_id:raise ValueError('This event has an invalid scheduled date')
                continue
            if is_date_only_event(event):
                day=date_only_event_day(event,zone)
                if requested_id:
                    if not today<=day<=today+dt.timedelta(days=90):raise ValueError('Choose an event scheduled within the next 90 days')
                elif not today<=day<=today+dt.timedelta(days=7):continue
            elif requested_id:
                if not moment<=occurs<=moment+dt.timedelta(days=90):raise ValueError('Choose an event scheduled within the next 90 days')
            elif not moment<=occurs<=moment+dt.timedelta(days=7):continue
            is_earnings=event['kind']=='earnings'
            job_id=f"earnings-event:{event['id']}" if is_earnings else f"company-event:{event['id']}"
            if self.store.rows('SELECT 1 FROM research_jobs WHERE id=?',(job_id,)):continue
            evidence=[self.event_evidence(event)]
            facts=self._comparable_quarterly_facts(symbol) if is_earnings else []
            fact_labels={'revenue':'Revenue','operating_income':'Operating income','net_income':'Net income',
                         'diluted_eps':'Diluted EPS','operating_cash_flow':'Operating cash flow',
                         'capital_expenditures':'Capital expenditures'}
            for fact in facts:
                metric=fact_labels[fact['metric']]
                text=(f"SEC standardized reported fact for {symbol}: {metric} = {float(fact['value']):.15g} {fact['unit']} "
                      f"for reporting period ending {fact['period_end']}; form {fact['form']}, filed {fact['filed']}; "
                      f"XBRL tag {fact['tag']}. This is not an analyst estimate or guidance.")
                evidence.append(source_item(f"sec-fact:{symbol}:{fact['metric']}:{fact['period_end']}",
                    f"{symbol} reported {metric} · {fact['period_end']}",text,fact['source_url'],
                    f"SEC CompanyFacts ({fact['form']})",fact['filed']+'T00:00:00+00:00',symbol))
            cutoff=moment-dt.timedelta(days=45)
            news_added=0
            for item in self.store.rows("SELECT * FROM events WHERE symbol=? AND kind IN ('news','company','filing') AND id<>? ORDER BY published_at DESC LIMIT 100",(symbol,event['id'])):
                published=parse_time(item['published_at'])
                if cutoff<=published<=moment:
                    evidence.append(self.event_evidence(item));news_added+=1
                if news_added>=6:break
            # Reserve early prompt positions for recent company and publisher
            # coverage; otherwise a long SEC fact list can crowd all news out
            # of the bounded local-model prompt. Keep remaining facts and news
            # in the saved ledger for review.
            company_news=evidence[1+len(facts):]
            fact_evidence=evidence[1:1+len(facts)]
            publisher=self.nearby_publisher_news(symbol,moment-dt.timedelta(days=14),moment,limit=2)
            seen_urls={item.get('url') for item in evidence if item.get('url')}
            publisher=[item for item in publisher if item.get('url') not in seen_urls]
            evidence=[evidence[0],*company_news[:2],*publisher,*fact_evidence,*company_news[2:]]
            event_date=(day.isoformat()+" (date only; no event time supplied)" if is_date_only_event(event) else occurs.isoformat())
            event_description=(f"confirmed earnings date {event_date}" if is_earnings else f"confirmed company event {event['title']} on {event_date}")
            task=(f"Prepare a source-grounded pre-event evidence brief for {instrument['name']} ({symbol}) ahead of the {event_description}. "
                  "Use only the supplied event, dated news and SEC-reported facts. Summarize the most recent comparable reported periods where evidence supports it. "
                  +("Compare the same metric across at least two explicitly dated reporting periods before describing a trend. A single reported value is a fact, not an implication; do not restate it as reasoning. If the supplied periods do not support a meaningful comparison, say that no trend can be assessed from this excerpt set. " if is_earnings else "Describe the event's confirmed scope and summarize only relevant dated company evidence; do not imply outcomes from unrelated financial facts. ")+
                  "Separate company statements, reported facts, and cautious inference. No analyst consensus, earnings surprise, forward guidance, or market reaction is supplied unless explicitly present in these sources; say when unavailable. "
                  +("Do not predict the result or stock reaction" if is_earnings else "Do not predict the event outcome or stock reaction")+
                  ", and do not claim that prior news explains a future outcome. Cite every factual claim to its supplied source. No buy, sell, hold, or price-target advice.")
            label='earnings date preparation' if is_earnings else 'company event preparation'
            self.enqueue(f"{symbol} · {label}",evidence,task,job_id=job_id);queued+=1
            if queued>=limit:break
        return queued
    def prepare_event_now(self,event_id):
        """Queue a user's explicit brief request for a confirmed event within 90 days."""
        if not self.config()['enabled']:
            raise ValueError('Enable a local AI worker in Research setup before preparing an event brief')
        event_id=clean(str(event_id or ''),160)
        rows=self.store.rows("SELECT * FROM events WHERE id=? AND kind IN ('earnings','company') AND occurs_at IS NOT NULL",(event_id,))
        if not rows:raise ValueError('Choose a confirmed upcoming earnings or company event')
        event=rows[0]
        job_id=f"{'earnings-event' if event['kind']=='earnings' else 'company-event'}:{event_id}"
        existing=self.store.rows('SELECT status FROM research_jobs WHERE id=?',(job_id,))
        if existing:
            if existing[0]['status']=='error':
                with self.store.db() as c:c.execute("UPDATE research_jobs SET status='queued',error=NULL,updated_at=? WHERE id=?",(now(),job_id))
            self.prioritize_requested_jobs([job_id]);self.wake.set();return job_id
        queued=self.auto_analyze_upcoming_events(dt.datetime.now(UTC),limit=1,requested_id=event_id)
        if not queued:raise ValueError('Folio could not prepare this event brief')
        self.prioritize_requested_jobs([job_id]);self.wake.set();return job_id
    def _comparable_quarterly_facts(self,symbol,max_periods=4,max_facts=12):
        """Return dated, SEC-linked quarterly facts that can support like-for-like comparisons."""
        labels={'revenue':'Revenue','operating_income':'Operating income','net_income':'Net income',
                'diluted_eps':'Diluted EPS','operating_cash_flow':'Operating cash flow',
                'capital_expenditures':'Capital expenditures'}
        facts=[f for f in self.store.financial_facts(symbol)
               if f['period_type']=='quarter' and f['metric'] in labels
               and f['source_url'].startswith('https://www.sec.gov/Archives/edgar/data/')]
        periods=sorted({f['period_end'] for f in facts},reverse=True)[:max_periods]
        selected=[]
        for metric in labels:
            rows=[f for f in facts if f['metric']==metric and f['period_end'] in periods]
            # A comparison is meaningful only when the metric and unit match.
            units={f['unit'] for f in rows}
            if len(units)!=1:continue
            rows.sort(key=lambda f:f['period_end'],reverse=True)
            if len({f['period_end'] for f in rows})>=2:selected.extend(rows)
        selected.sort(key=lambda f:(f['period_end'],f['metric']),reverse=True)
        return selected[:max_facts]
    def auto_analyze_upcoming_earnings(self,moment,limit=2):
        """Backward-compatible name for the shared upcoming-event analyzer."""
        return self.auto_analyze_upcoming_events(moment,limit)
    def analyze_earnings_facts(self,symbol,job_id=None):
        symbol=clean(symbol,32).upper();instrument=self.store.instrument(symbol)
        if (not instrument or not instrument['verified'] or instrument['status']!='watching' or not instrument['cik']
                or ((instrument.get('tracking') or {}).get('sec_eligible') is False)):
            raise ValueError('Choose an active, SEC-mapped public company')
        facts=self.store.financial_facts(symbol)
        metrics={'revenue':'Revenue','operating_income':'Operating income','net_income':'Net income',
                 'diluted_eps':'Diluted EPS','operating_cash_flow':'Operating cash flow',
                 'capital_expenditures':'Capital expenditures'}
        selected=self._comparable_quarterly_facts(symbol,max_facts=24)
        if not selected:raise ValueError('No quarterly SEC facts are stored yet. Refresh CompanyFacts first.')
        evidence=[]
        for f in sorted(selected,key=lambda x:(x['period_end'],x['metric']),reverse=True):
            if not f['source_url'].startswith('https://www.sec.gov/Archives/edgar/data/'):
                continue
            unit='USD per share' if 'shares' in f['unit'].lower() else f['unit']
            value=format(float(f['value']),'.15g')
            duration=f"from {f['period_start']} to {f['period_end']}" if f['period_start'] else f"at {f['period_end']}"
            text=(f"SEC CompanyFacts standardized value: {instrument['name']} ({symbol}), {metrics[f['metric']]} = {value} {unit}; "
                  f"quarterly reporting period {duration}; form {f['form']}, filed {f['filed']}; "
                  f"standard XBRL tag {f['tag']}. This is a normalized reported fact, not a consensus estimate.")
            evidence.append(source_item(f"sec-fact:{symbol}:{f['metric']}:{f['period_end']}",
                f"{symbol} · {metrics[f['metric']]} · quarter ended {f['period_end']}",text,
                f['source_url'],f"SEC CompanyFacts ({f['form']})",f"{f['filed']}T00:00:00+00:00",symbol))
        if not evidence:raise ValueError('No quarterly SEC facts with original filing links are stored for this company.')
        task=(f"Review only these SEC standardized quarterly facts for {instrument['name']} ({symbol}). "
              "Describe the most recent reported periods and compare only like metrics across explicitly dated periods. State a trend only when the same metric is available for at least two periods; distinguish sequential from year-over-year comparisons. "
              "A single reported value is a fact, not an implication. Do not turn it into a claim about business momentum or future performance. If the supplied facts do not support a meaningful trend, say so explicitly and keep the implications section empty or limited to that evidence gap. "
              "Do not assume the quarters are calendar quarters; use the supplied dates. Do not invent missing values, "
              "non-GAAP figures, analyst expectations, guidance, valuation, market reaction, or a complete earnings-call narrative. "
              "Explain whether any comparison is limited by missing facts or changed reporting periods. Clearly separate exact reported facts "
              "from tentative business implications. SEC XBRL selection is partial coverage, not a full financial-statement audit. "
              "Do not claim that these facts caused a stock move and do not give buy, sell, hold, or price-target advice. "
              "Use exact short quotes from the supplied fact statements and cite their SEC filing links.")
        return self.enqueue(f"{symbol} ? SEC quarterly earnings facts",evidence,task,job_id=job_id)
    def process_one(self):
        config=self.config()
        if not config['enabled']:return
        runtime=getattr(self,'local_runtime',None)
        if config['node']=='local' and runtime:
            state=runtime.status()
            if state['managed'] and state['status']!='ready':
                self.probe()
                return
        # Do not turn a temporary offline worker into a permanent failed job.
        # Probe periodically, then resume the durable queue when the chosen model is available.
        if time.monotonic()-self._last_model_probe>=30:
            self.probe();self._last_model_probe=time.monotonic()
        if self.model_status.get('status')!='ready' or config['model'] not in self.model_status.get('models',[]):return
        # Explicit requests stay first. Fresh automatic price and technical
        # signals lead, followed by any fresh source review so new coverage is
        # not buried under an older offline backlog. Older work remains queued.
        jobs=self.store.rows(f"SELECT j.* FROM research_jobs j LEFT JOIN research_priority p ON p.job_id=j.id WHERE j.status='queued' ORDER BY {JOB_QUEUE_ORDER_SQL} LIMIT 1")
        if not jobs:return
        job=jobs[0]
        try:queued_payload=json.loads(job['payload']);queued_evidence=queued_payload.get('evidence') or []
        except (TypeError,ValueError):queued_evidence=[]
        if len(queued_evidence)==1:
            previous=self.store.rows("SELECT id,status,payload,result FROM research_jobs WHERE id<>? AND status='ready' ORDER BY updated_at DESC",(job['id'],))
            reused_id=equivalent_story_job(previous,queued_evidence[0],statuses=('ready',))
            if reused_id:
                source=self.store.rows('SELECT result FROM research_jobs WHERE id=?',(reused_id,))
                if source and source[0]['result']:
                    copied=json.loads(source[0]['result'])
                    copied['scope_note']=join_scope_notes(copied.get('scope_note',''),'Reused a completed analysis of the identical source URL and excerpt; no second model review was run.')
                    if article_analysis_metadata(queued_payload):copied=safe_article_result(copied)
                    with self.store.db() as c:
                        changed=c.execute("UPDATE research_jobs SET status='ready',result=?,error=NULL,updated_at=? WHERE id=? AND status='queued'",(json.dumps(copied),now(),job['id'])).rowcount
                        if changed:c.execute('DELETE FROM research_priority WHERE job_id=?',(job['id'],))
                    return
        with self.store.db() as c:
            changed=c.execute("UPDATE research_jobs SET status='running',updated_at=? WHERE id=? AND status='queued'",(now(),job['id'])).rowcount
        if not changed:return
        try:
            p=json.loads(job['payload'])
            queued_model=p['model'];queued_node=p['node']
            # Pending work follows the selected worker/model. Completed results
            # retain their original model attribution and are never rewritten.
            p['model']=config['model'];p['node']=config['node']
            scope=p.get('scope_note') or 'Supplied source excerpts only.'
            if p.get('fetch_url'):
                from ..documents import sec_text,filing_excerpt
                text=sec_text(p['fetch_url'],self.store.settings()['sec_user_agent'])
                original=p['evidence'][0];doc_id=self.add_document({'title':original['title'],'symbol':original['symbol'],'text':text[:120000],'url':p['fetch_url']})
                p['evidence']=[{**original,'id':'sec-document:'+doc_id,'text':filing_excerpt(text)}]
                scope='Selected narrative paragraphs, up to 12,000 characters, preferring Management Discussion when available. Flattened numerical tables are excluded. Not a complete filing review or financial-table analysis. Saved document sections are available separately.'
                p['task']='Analyze this partial original SEC narrative excerpt. Use up to three short exact quotes and at most two distinct, evidence-supported implications that add something beyond those facts; never restate or paraphrase a fact as reasoning. If no implication is supported, return an empty reasoning array. Use uncertainties only for source-stated qualifications, unresolved questions, or a specific evidence gap that changes how this excerpt should be read; do not invent generic risks or hypothetical questions, and return an empty array if none apply. Keep reasoning qualitative and explicitly tentative. Never interpret financial table columns or restate numbers in reasoning. Preserve management attribution and reported periods. Do not infer a change relative to another period unless the source explicitly states that comparison. This is not the full filing.'
            bounded,limit_note=bound_model_evidence(p.get('evidence'))
            if limit_note:p['scope_note']=join_scope_notes(p.get('scope_note',''),limit_note)
            p['evidence']=bounded;p['task']=clean(p.get('task'),MODEL_TASK_MAX_CHARS)
            with self.store.db() as c:c.execute('UPDATE research_jobs SET payload=?,updated_at=? WHERE id=?',(json.dumps(p),now(),job['id']))
            # Keep any individually verified facts when some generated claims
            # fail provenance checks; ai.analyze adds an explicit omission note.
            result=ai.analyze(p['model'],p['evidence'],p['node'],p['task'],allow_partial=True)
            if ai.PARTIAL_REVIEW_NOTICE in result.get('uncertainties',[]):scope=join_scope_notes(scope,ai.PARTIAL_REVIEW_NOTICE)
            result['scope_note']=join_scope_notes(scope,p.get('scope_note',''))
            if article_analysis_metadata(p):result=safe_article_result(result)
            result.update(evidence=p['evidence'],model=p['model'],node=p['node'],generated_at=now())
            if queued_model!=p['model'] or queued_node!=p['node']:
                result.update(queued_model=queued_model,queued_node=queued_node)
            with self.store.db() as c:
                c.execute("UPDATE research_jobs SET status='ready',result=?,error=NULL,updated_at=? WHERE id=?",(json.dumps(result),now(),job['id']))
                c.execute('DELETE FROM research_priority WHERE job_id=?',(job['id'],))
        except Exception as error:
            # If the worker disappeared during a request, retain the job and
            # wait for a successful probe instead of requiring a manual retry.
            # Validation and HTTP responses remain failures, avoiding retry loops.
            transient=isinstance(error,(TimeoutError,ConnectionError,urllib.error.URLError)) and not isinstance(error,urllib.error.HTTPError)
            if transient:
                self.probe();self._last_model_probe=time.monotonic()
                if self.model_status.get('status')!='ready' or config['model'] not in self.model_status.get('models',[]):
                    with self.store.db() as c:
                        c.execute("UPDATE research_jobs SET status='queued',error=?,updated_at=? WHERE id=?",('Local AI disconnected during review; waiting to retry when the selected model is available.',now(),job['id']))
                    if runtime:runtime.retry()
                    return
            detail=analysis_failure_detail(error)
            with self.store.db() as c:
                c.execute("UPDATE research_jobs SET status='error',error=?,updated_at=? WHERE id=?",('Review not saved: '+detail+' No AI summary was saved. Retry the review or open the linked sources.',now(),job['id']))
                c.execute('DELETE FROM research_priority WHERE job_id=?',(job['id'],))
    def import_evidence(self,p,moment=None):
        moment=moment or dt.datetime.now(UTC);kind=p.get('kind')
        if kind=='x':items=x_posts(p,moment)
        else:
            if kind not in EXTERNAL:raise ValueError('Unknown evidence category')
            records=p.get('items')
            if not isinstance(records,list) or len(records)>100:raise ValueError('Import at most 100 evidence items')
            items=[]
            for row in records:
                if not isinstance(row,dict):raise ValueError('Invalid evidence item')
                title=clean(row.get('title'),300);text=clean(row.get('text'),12000);url=public_url(row.get('url',''));date=stamp(row.get('published_at'))
                if not title or not text or parse_time(date)>moment:raise ValueError('Provide a title, source text, and non-future publication time')
                # Specialized claims must carry the context needed to interpret them.
                required={'trends':['geography','window','comparison','current','previous'],'options':['strike','expiry','unusual_basis'],'13f':['period','deadline_confirmed','coverage'],'analysts':['firm','action','as_of'],'earnings':['period'],'expectations':['period','metric','consensus_as_of']}.get(kind,[])
                if any(key not in row or row[key] is None or row[key]=='' for key in required):raise ValueError('Required context: '+', '.join(required))
                if kind=='trends':
                    from ..indicators import finite
                    current=finite(row['current'],'current',0);previous=finite(row['previous'],'previous',0)
                    if current>100 or previous>100:raise ValueError('Trends indices must be between 0 and 100')
                    # Default alert threshold: at least 20 index points and 50% relative change.
                    if abs(current-previous)<20 or (previous>0 and abs(current-previous)/previous<.5):continue
                if kind=='13f' and row['deadline_confirmed'] is not True:raise ValueError('Confirm the applicable 13F deadline')
                if kind=='options':
                    import math
                    if not math.isfinite(float(row['strike'])) or float(row['strike'])<=0:raise ValueError('Invalid strike')
                    dt.date.fromisoformat(str(row['expiry']))
                context={k:row[k] for k in required}
                item=source_item(kind+':'+digest([url,text,date]),title,text+'\nContext: '+json.dumps(context),url,clean(row.get('source'),160) or 'Imported source',date,clean(row.get('symbol'),32).upper());items.append(item)
        with self.store.db() as c:
            count=0
            for item in items:count+=c.execute('INSERT OR IGNORE INTO research_evidence VALUES(?,?,?,?)',(item['id'],kind,json.dumps(item),now())).rowcount
        return {'added':count,'accepted':len(items),'note':'Manual import only; no live scan was performed.'}
    def add_document(self,p):
        title=clean(p.get('title'),300);text=clean(p.get('text'),120001);symbol=clean(p.get('symbol'),32).upper();url=public_url(p['url']) if p.get('url') else ''
        if not title or not text or len(text)>120000:raise ValueError('Provide a title and at most 120,000 characters of source text')
        id=digest([title,text,url])
        with self.store.db() as c:
            c.execute('INSERT OR IGNORE INTO research_documents VALUES(?,?,?,?,?,?)',(id,title,symbol,text,url,now()))
            if symbol:c.execute('UPDATE research_documents SET symbol=? WHERE id=? AND symbol!=?',(symbol,id,symbol))  # saving the same text again with a ticker keeps the newer ticker
        return id
    def analyze_document(self,id):
        records=self.store.rows('SELECT * FROM research_documents WHERE id=?',(id,))
        if not records:raise ValueError('Unknown document')
        d=records[0];text=d['body'];chunks=document_sections(text);jobs=[]
        for n,chunk in enumerate(chunks):jobs.append(self.enqueue(f"{d['title']} · section {n+1}/{len(chunks)}",[source_item(f'doc:{id}:{n}',d['title'],chunk,d['url'],'User-supplied document',d['created_at'],d['symbol'])],'Analyze this section only. Preserve accounting periods, units, guidance changes, risks and uncertainties. It may lack context from other sections. Do not imply a complete document synthesis.'))
        self.prioritize_requested_jobs(jobs)
        return jobs
    def add_diary(self,p):
        text=clean(p.get('body'),12000);symbol=clean(p.get('symbol'),32).upper()
        if not text:raise ValueError('Write an entry first')
        id=secrets.token_hex(12)
        with self.store.db() as c:c.execute('INSERT INTO diary VALUES(?,?,?,?)',(id,symbol,text,now()))
        return id
    def make_report(self,id,slot=None,moment=None):
        moment=moment or dt.datetime.now(UTC);schedule=next((s for s in self.schedules() if s['id']==id),None)
        if not schedule:raise ValueError('Unknown report')
        slot=slot or 'manual:'+secrets.token_hex(8);run_id=digest([id,slot]);old=self.store.rows('SELECT id FROM report_runs WHERE id=?',(run_id,))
        if old:return old[0]['id']
        window=dt.timedelta(days=100 if id=='season' else 100 if id=='ownership' else 32 if id=='diary' else 7 if id in ['recap','sec','sentiment'] else 1)
        since=moment-window;owned={x['symbol'] for x in self.store.rows('SELECT symbol FROM positions WHERE quantity>0')};core={i['symbol'] for i in self.store.instruments() if (i.get('tracking') or {}).get('role')=='reported_core'};active={i['symbol'] for i in self.store.instruments() if i['verified'] and i['status']=='watching'}
        evidence=[];observations=[];gaps=[];caps=self.capabilities()
        for need in schedule['needs']:
            if caps[need]['status']!='available':gaps.append(caps[need]['label']+': '+caps[need]['message'])
        if id=='xscan':
            observations=['No scan performed: no permitted live Following connection is configured. Imported posts do not count as a live scan.']
        else:
            if id in ['earnings','ahead']:
                # Query event dates, not publication order: old announcements can
                # still describe an upcoming date and must not be crowded out.
                events=self.store.rows("SELECT * FROM events WHERE occurs_at IS NOT NULL AND kind IN ('earnings','company','macro') AND julianday(occurs_at) BETWEEN julianday(?) AND julianday(?) ORDER BY occurs_at",((moment-dt.timedelta(days=3)).isoformat(),(moment+dt.timedelta(days=9)).isoformat()))
            else:events=self.store.rows('SELECT * FROM events ORDER BY published_at DESC LIMIT 5000')
            for e in events:
                if e['symbol'] not in active and not (id=='ahead' and e['symbol']=='MACRO' and e['kind']=='macro'):continue
                relevant=False
                if id in ['earnings','ahead']:
                    kind_ok=e['kind']=='earnings' if id=='earnings' else e['kind'] in ('earnings','company','macro')
                    if kind_ok and e['occurs_at']:
                        if is_date_only_event(e):
                            local_today=moment.astimezone(ZoneInfo(self.store.settings()['timezone'])).date()
                            event_day=date_only_event_day(e,self.store.settings()['timezone'])
                            relevant=(local_today-dt.timedelta(days=1) if id=='earnings' else local_today)<=event_day<=local_today+dt.timedelta(days=7 if id=='ahead' else 1)
                        else:
                            relevant=(moment-dt.timedelta(days=1) if id=='earnings' else moment)<=parse_time(e['occurs_at'])<=moment+dt.timedelta(days=7 if id=='ahead' else 1)
                elif id=='sec':relevant=e['symbol'] in (core|owned) and e['kind']=='filing' and re.search(r'filed (?:4|8-K|(?:SC |SCHEDULE )?13[DG])(?:/A)?$',e['title']) is not None and since<=parse_time(e['published_at'])<=moment
                elif id in ['briefing','notable','recap','season','sentiment']:relevant=(e['kind'] in ['news','company','earnings'] or (id!='sentiment' and e['kind']=='filing' and re.search(r'filed (?:8-K|10-Q|10-K|6-K|20-F)(?:/A)?$',e['title']) is not None)) and since<=parse_time(e['published_at'])<=moment
                if relevant:
                    item=self.event_evidence(e)
                    item=self.add_saved_issuer_excerpt(item,e,moment)
                    if e.get('occurs_at'):item['calendar_identity']=e['id']
                    evidence.append(item)
            if id in ['tracker','notable','recap']:
                for symbol in sorted(active):
                    bars=self.store.bars(symbol)
                    if len(bars)<2:continue
                    last,prev=bars[-1],bars[-2];change=(last['close']/prev['close']-1)*100
                    text=f"{symbol}: close {last['close']:.2f} USD on {last['date']}; daily change {change:+.2f}%."
                    if id=='recap':
                        earlier=[b for b in bars if b['date']<=since.astimezone(ZoneInfo(self.store.settings()['timezone'])).date().isoformat()]
                        if earlier:
                            baseline=earlier[-1];text+=f" Change from {baseline['date']} close to {last['date']}: {(last['close']/baseline['close']-1)*100:+.2f}%."
                        else:text+=' Weekly comparison unavailable: no baseline close is stored.'
                    if id=='notable' and abs(change)<5 and len(bars)<252:continue
                    extreme=''
                    if len(bars)>=252:
                        sample=bars[-252:]
                        if last['high']>=max(x['high'] for x in sample):extreme+=' New 252-session high.'
                        if last['low']<=min(x['low'] for x in sample):extreme+=' New 252-session low.'
                    else:text+=' Insufficient 252-session history for a 52-week comparison.'
                    if id=='notable' and abs(change)<5 and not extreme:continue
                    from ..indicators import calculate
                    text+=extreme+' Indicators: '+json.dumps(calculate(bars))+'. Price moves and news proximity do not prove causation.'
                    evidence.append(source_item('price:'+symbol+':'+last['date'],symbol+' daily prices',text,'',last.get('source') or 'Saved daily price history',last['updated_at'],symbol))
                    if moment.date()-dt.date.fromisoformat(last['date'])>dt.timedelta(days=4):gaps.append(symbol+' closing price is stale: '+last['date'])
            relevant_kinds={'briefing':['macro','news','policy'],'politics':['policy'],'geopolitics':['geopolitics'],'trends':['trends'],'ownership':['13f'],'notable':['options','analysts'],'season':['earnings','expectations','history'],'earnings':['earnings','expectations'],'ahead':['macro'],'xdigest':['x'],'sentiment':['x','news']}.get(id,[])
            from .evidence_history import records as evidence_records
            for record in evidence_records(self.store,limit=5000,kinds=tuple(relevant_kinds)):
                e=record['item']
                try:
                    published=parse_time(record['effective_published_at'])
                    activity=parse_time(e.get('activity_at') or e.get('published_at',''))
                except (ValueError,TypeError,KeyError):continue
                cutoff=moment-dt.timedelta(hours=20) if record['kind']=='x' else since
                if record['kind']=='macro' and id=='briefing' and str(e.get('id','')).startswith('treasury:yield-curve:'):
                    cutoff=moment-dt.timedelta(days=7)
                symbols={symbol.strip() for symbol in (e.get('symbol') or '').split(',') if symbol.strip()}
                if cutoff<=activity<=moment and published<=moment and (not symbols or bool(symbols & active)):
                    # A metadata-only retimestamp must not make an old article
                    # look current in a report. The evidence journal supplies
                    # its last substantive publication date and activity time.
                    e['published_at']=record['effective_published_at']
                    evidence.append(e)
            if id in ['diary','season']:
                entries=self.store.rows('SELECT * FROM diary WHERE created_at>=? ORDER BY created_at DESC',(since.isoformat(),))
                for entry in entries:evidence.append(source_item('diary:'+entry['id'],'Diary · '+entry['symbol'],entry['body'],'','Your diary',entry['created_at'],entry['symbol']))
                if id=='diary':observations.append('Log your current thesis, evidence that changed it, uncertainties, and what to revisit next month.')
            if id=='season':gaps.append('A source window is not a complete earnings season. Compare consistent fiscal periods; estimates, guidance, reactions and 1–2 year financial context require supplied evidence. No automated thesis judgment is asserted.')
            if id=='ownership':gaps.append('Monthly checks outside February/May/August/November are skipped by the calendar gate. Confirm holidays/extensions and the applicable filing deadline; a 16th-day run alone does not establish completeness.')
        previous=self.store.rows('SELECT body FROM report_runs WHERE schedule_id=? ORDER BY created_at DESC LIMIT 1',(id,))
        previous_body=json.loads(previous[0]['body']) if previous else {}
        evidence,new_evidence,updated_evidence,comparison_evidence=prepare_report_evidence(evidence,previous_body.get('evidence',[]))
        if not evidence and id!='xscan':observations.append('No matching evidence is stored for this report window. This does not establish that nothing notable happened.')
        if id in ['xdigest','sentiment']:gaps.append('X coverage is manual and limited to accepted Following exports within 20 hours. No videos, For You posts, or inferred full-timeline completeness.')
        body=dict(title=schedule['title'],scope=schedule['description'],window_start=since.isoformat(),window_end=moment.isoformat(),observations=observations,evidence=evidence,comparison_evidence=comparison_evidence,gaps=gaps,new_evidence=new_evidence,updated_evidence=updated_evidence,analysis_job=None,analysis_note='Source-only report; AI analysis is off or there is no evidence.',held_symbols=sorted(owned),core_snapshot_symbols=sorted(core),ownership_note='Core scope includes the user-reported October 10 list; quantities/current ownership are not inferred.',format='Facts/source assertions and reasoning only. No buy or sell calls.')
        if id=='sec':
            body['analysis_note']='Source-only SEC radar: most entries contain filing metadata; Form 4 entries may include structured transaction rows. Open the original filing for footnotes and context. Folio does not infer insider intent or market impact from a form label; selected original filing excerpts can still receive local AI analysis in News.'
        elif evidence and self.config()['enabled']:
            # Bound inference context explicitly; the full evidence ledger remains visible.
            comparisons={item.get('comparison_for'):item for item in comparison_evidence};chosen=[];size=0
            for e in evidence:
                pair=[e]+([comparisons[e['id']]] if e['id'] in comparisons else [])
                if size+sum(len(item['text']) for item in pair)>24000:continue
                chosen.extend(pair);size+=sum(len(item['text']) for item in pair)
                if len(chosen)>=24:break
            if chosen:
                comparison_task=('Compare each current excerpt with the adjacent earlier saved excerpt when both are supplied. Cite both source IDs; distinguish excerpt/content changes from metadata or expanded excerpt coverage. A saved excerpt change does not prove the underlying event changed. ' if comparison_evidence else '')
                body['analysis_job']=self.enqueue(schedule['title'],chosen,schedule['description']+' '+comparison_task+'Distinguish facts and possible reasoning. End with uncertainties; no trade calls.')
                body['analysis_note']=f'AI queued for {len(chosen)} current and comparison evidence items; {len(evidence)} current sources are saved. The source ledger is not an assurance of complete market coverage.'
        status='blocked' if id=='xscan' or (id=='ownership' and not evidence) else 'partial' if gaps else 'ready'
        deliverable=id!='xscan' and not (id in ['trends','ownership'] and not evidence)
        with self.store.db() as c:
            c.execute('INSERT OR IGNORE INTO report_runs VALUES(?,?,?,?,?,?)',(run_id,id,slot,moment.isoformat(),status,json.dumps(body)))
            if deliverable and self.config()['delivery']=='both':c.execute('INSERT OR IGNORE INTO report_outbox VALUES(?,?,?)',(run_id,'awaiting_bridge',now()))
        # Scheduled reports are available from Reports and may be placed in the
        # configured delivery outbox above. A per-run "sources saved" inbox alert
        # is not actionable and obscures material filing, event, and company alerts.
        return run_id
    def markdown(self,id):
        rows=self.store.rows('SELECT * FROM report_runs WHERE id=?',(id,))
        if not rows:raise ValueError('Unknown report')
        r=rows[0];b=json.loads(r['body']);lines=['# '+b['title'],'',r['created_at'],'',b['format'],'',b['scope'],'','Coverage: '+r['status'],'','Source changes since the previous report: '+str(b.get('new_evidence',0))+' new · '+str(b.get('updated_evidence',0))+' updated.','','## Observations','']+b['observations']+['','## Sources and factual assertions','']
        prior_by_current={item.get('comparison_for'):item for item in b.get('comparison_evidence',[])}
        for e in b['evidence']:
            lines+=['### '+e['title']+' · '+e['symbol'],e['source']+' · '+e['published_at'],'Change status: '+e.get('change_status','uncompared')+(' · '+e.get('change_kind','') if e.get('change_kind') else ''),e['url'],e['text'],'']
            prior=prior_by_current.get(e.get('id'))
            if prior:lines+=['#### Earlier stored excerpt','Excerpt update observed; compare this saved version with the current source before interpreting the change.',prior.get('text',''),'']
        if b['analysis_job']:
            jobs=self.store.rows('SELECT result FROM research_jobs WHERE id=?',(b['analysis_job'],))
            if jobs and jobs[0]['result']:
                a=json.loads(jobs[0]['result']);lines+=['## AI reasoning (inference; review against sources)','']
                for x in a['reasoning']:lines+=[x['text']+' [evidence: '+', '.join(x['source_ids'])+']']
                lines+=['','Uncertainties:']+a['uncertainties']
        lines+=['','## Coverage gaps','']+b['gaps'];return '\n'.join(lines)
    def compare_news(self,p):
        """Queue a local, source-cited comparison of saved coverage for one company."""
        ids=p.get('ids')
        if not isinstance(ids,list) or not 2<=len(ids)<=8 or any(not isinstance(x,str) or len(x)>200 for x in ids):
            raise ValueError('Select between two and eight company-news items to compare')
        ids=list(dict.fromkeys(ids))
        if len(ids)<2:raise ValueError('Select at least two distinct news items')
        from ..source_url_identity import source_url_identity
        events=[];seen_source_urls=set();moment=dt.datetime.now(UTC);cutoff=moment-dt.timedelta(days=30)
        for id in ids:
            rows=self.store.rows("SELECT * FROM events WHERE id=? AND occurs_at IS NULL AND kind IN ('news','company')",(id,))
            if not rows:raise ValueError('A selected saved story is no longer available')
            event=rows[0];instrument=self.store.instrument(event['symbol'])
            if not instrument or not instrument['verified'] or instrument['status']!='watching':
                raise ValueError('Compare only confirmed, active companies')
            try:published=parse_time(event.get('published_at')).astimezone(UTC)
            except (ValueError,TypeError,KeyError,AttributeError):raise ValueError('A selected source has no usable publication date') from None
            if published>moment or published<cutoff:raise ValueError('Compare stories published within the past 30 days')
            identity=source_url_identity(event.get('url') or '')
            if identity and identity in seen_source_urls:
                raise ValueError('Select distinct article URLs; the same canonical article link cannot count as multiple sources')
            if identity:seen_source_urls.add(identity)
            events.append((event,instrument))
        symbols={event['symbol'] for event,_ in events}
        if len(symbols)!=1:raise ValueError('Select stories about one company at a time')
        evidence=[];sources=[];domains=set()
        for event,instrument in events:
            evidence.append(self.event_evidence(event,include_article=True))
            host=urlsplit(event.get('url') or '').hostname
            if host:domains.add(host.lower().removeprefix('www.'))
            sources.append({'id':event['id'],'title':event['title'],'source':event['source'],
                            'url':event.get('url') or '', 'published_at':event['published_at'],'kind':event['kind']})
        symbol=next(iter(symbols))
        task=(f'Compare these recent saved source items about {symbol}. For each item, distinguish what that specific publisher or issuer states from what the other items state. '
              'Identify factual overlap, meaningful differences, and explicit disagreement. Different website domains do not prove independent reporting; flag signs of copied or syndicated wording and say independence is unknown when the supplied evidence cannot establish it. '
              'Explain cautious possible event context only where the supplied sources support it. A matching date, headline, or ticker is not proof of a market-price cause. Identify missing full text, excerpt limitations, and unresolved questions. '
              'Cite every factual comparison with the supplied source IDs. Do not estimate causal impact percentages, predict prices, or make buy, sell, hold, or trading recommendations.')
        job_id=self.enqueue(f'{symbol} · compare {len(events)} news sources',evidence,task)
        self.prioritize_requested_jobs([job_id])
        return {'job_id':job_id,'symbol':symbol,'item_count':len(events),'evidence_count':len(evidence),
                'linked_domain_count':len(domains),'sources':sources,
                'note':'Distinct link domains are a navigation fact, not proof that reporting is independent or corroborating.'}
    def post(self,path,p):
        if path=='cancel':
            job_id=p.get('id')
            if not isinstance(job_id,str) or not job_id or len(job_id)>300:raise ValueError('Choose a valid queued analysis')
            with self.store.db() as c:
                changed=c.execute("UPDATE research_jobs SET status='cancelled',error=NULL,updated_at=? WHERE id=? AND status='queued'",(now(),job_id)).rowcount
                row=c.execute('SELECT status FROM research_jobs WHERE id=?',(job_id,)).fetchone()
            if changed:self.wake.set()
            return {'cancelled':bool(changed),'status':row['status'] if row else 'missing'}
        if path=='report/note':
            run_id=p.get('id');body=p.get('body')
            if not isinstance(run_id,str) or not run_id or not isinstance(body,str) or len(body)>5000:raise ValueError('Choose a report and a note of at most 5,000 characters')
            with self.store.db() as c:
                if not c.execute('SELECT 1 FROM report_runs WHERE id=?',(run_id,)).fetchone():raise ValueError('Report not found')
                if body.strip():c.execute('INSERT INTO report_notes VALUES(?,?,?) ON CONFLICT(run_id) DO UPDATE SET body=excluded.body,updated_at=excluded.updated_at',(run_id,body,now()))
                else:c.execute('DELETE FROM report_notes WHERE run_id=?',(run_id,))
            return {'id':run_id,'body':body}
        if path=='report/pin':
            run_id=p.get('id');pinned=p.get('pinned')
            if not isinstance(run_id,str) or not run_id or not isinstance(pinned,bool):raise ValueError('Choose a report and pin state')
            with self.store.db() as c:
                if not c.execute('SELECT 1 FROM report_runs WHERE id=?',(run_id,)).fetchone():raise ValueError('Report not found')
                if pinned:
                    if c.execute('SELECT COUNT(*) FROM report_pins').fetchone()[0]>=100 and not c.execute('SELECT 1 FROM report_pins WHERE run_id=?',(run_id,)).fetchone():raise ValueError('Unpin a report before pinning more than 100')
                    c.execute('INSERT OR IGNORE INTO report_pins VALUES(?,?)',(run_id,now()))
                else:c.execute('DELETE FROM report_pins WHERE run_id=?',(run_id,))
            return {'id':run_id,'pinned':pinned}
        if path=='config':
            saved=self.save_config(p)
            runtime=getattr(self,'local_runtime',None)
            if runtime:runtime.retry()
            self.wake.set()
            return saved
        if path=='queue/prioritize':
            job_id=p.get('id')
            if not isinstance(job_id,str) or not job_id or len(job_id)>300:raise ValueError('Choose a queued review')
            with self.store.db() as c:
                row=c.execute('SELECT status FROM research_jobs WHERE id=?',(job_id,)).fetchone()
                if not row or row['status']!='queued':raise ValueError('This review is no longer waiting in the queue')
                c.execute('INSERT OR IGNORE INTO research_priority(job_id,requested_at) VALUES(?,?)',(job_id,now()))
            self.wake.set()
            return {'id':job_id,'prioritized':True}
        if path=='runtime/retry':
            runtime=getattr(self,'local_runtime',None)
            if not runtime or not runtime.status()['managed']:raise ValueError('This runtime is managed outside Folio')
            return runtime.retry()
        if path=='probe':return self.probe()
        if path=='startup-briefing':return self.startup_briefing()
        if path=='schedule':return self.update_schedule(p)
        if path=='run':return self.make_report(p.get('id'))
        if path=='import':return self.import_evidence(p)
        if path=='news/reading':return self.mark_news_reading(p)
        if path=='news/compare':return self.compare_news(p)
        if path=='article/read':
            result=self.read_saved_article(p)
            if result.get('status')=='available' and result.get('text'):
                quality=article_text_quality(result['text'],result.get('source'),result.get('truncated'))
                result['text_signals']={'signals':quality['signals'],'scope_note':quality['scope_note']}
            return result
        if path=='article/analyze':return self.analyze_saved_article(p)
        if path=='article/job':return self.saved_article_job(p)
        if path=='transcript/read':
            if set(p)-{'url','title'}:raise ValueError('Choose one public transcript source')
            url=p.get('url')
            if not isinstance(url,str) or not url.strip() or len(url)>2048:raise ValueError('Choose one valid transcript link')
            title=clean(p.get('title'),400)
            parts=urlsplit(url)
            if parts.path.lower().endswith('.pdf'):
                result=read_public_pdf(url,robots_cache=self.article_robots_cache)
                if result.get('status')!='available':return result
                try:
                    import io
                    from pypdf import PdfReader
                except ImportError:
                    return {'status':'unavailable','message':'PDF text extraction is not installed on this service. Use the existing PDF upload or paste flow.'}
                try:
                    reader=PdfReader(io.BytesIO(result['body']))
                    if reader.is_encrypted:return {'status':'unavailable','message':'This PDF is locked. Download an unlocked copy and use the existing upload flow.'}
                    if len(reader.pages)>100:return {'status':'unavailable','message':'This PDF has more than 100 pages. Split it into smaller sections before importing.'}
                    chunks=[];size=0
                    for number,page in enumerate(reader.pages):
                        text=page.extract_text() or '';size+=len(text)
                        if size>118000:return {'status':'unavailable','message':'The transcript exceeds Folio’s 118,000-character public-import limit. Split it into smaller sections.'}
                        chunks.append(f'Page {number+1}\n'+text)
                    text='\n\n'.join(chunks)
                    if size<30:return {'status':'unavailable','message':'This PDF has no readable text. Scanned pages need OCR before import.'}
                except Exception:
                    return {'status':'unavailable','message':'Folio could not extract readable text from this PDF.'}
                return {'status':'available','format':'pdf','url':result['url'],'text':text,'pages':len(reader.pages),'title':title}
            result=read_public_article(url,title,robots_cache=self.article_robots_cache)
            if result.get('status')!='available' or not result.get('text'):return result
            return {'status':'available','format':'page','url':result.get('url') or url,'text':result['text'],'title':title,'message':result.get('message',''),'truncated':bool(result.get('truncated'))}
        if path=='move/iex-contexts':return self.iex_move_contexts(p)
        if path=='move/iex-analyze':return self.analyze_iex_move(p)
        if path=='news/explain':return self.explain_news_event(p.get('id'))
        if path=='feed':
            kind=p.get('kind');label=clean(p.get('label'),160);url=public_url(p.get('url',''))
            if kind not in ['news','macro','policy','geopolitics'] or not label:raise ValueError('Choose a topic and source label')
            id=digest([url,kind])[:24]
            with self.store.db() as c:
                # Reconnecting a named preset replaces its prior URL, avoiding two
                # simultaneous copies of a whole-universe news query.
                c.execute('UPDATE research_feeds SET enabled=0 WHERE kind=? AND label=? AND url<>?',(kind,label,url))
                c.execute('INSERT INTO research_feeds VALUES(?,?,?,?,1) ON CONFLICT(url) DO UPDATE SET label=excluded.label,kind=excluded.kind,enabled=1',(id,label,kind,url))
                c.execute('DELETE FROM research_feed_suppressions WHERE kind=? AND url=?',(kind,url))
                c.execute('UPDATE feed_polling SET failures=0,next_attempt_at=NULL WHERE source_id=?',('researchfeed:'+id,))
            return id
        if path=='feed/delete':
            feed_id=p.get('id')
            if not isinstance(feed_id,str) or not feed_id or len(feed_id)>64:raise ValueError('Choose a saved research feed')
            with self.store.db() as c:
                feed=c.execute('SELECT kind,url FROM research_feeds WHERE id=?',(feed_id,)).fetchone()
                if not feed:return False
                c.execute('INSERT OR REPLACE INTO research_feed_suppressions VALUES(?,?,?)',(feed['kind'],feed['url'],now()))
                c.execute('DELETE FROM research_feeds WHERE id=?',(feed_id,))
                c.execute('DELETE FROM sources WHERE id=?',('researchfeed:'+feed_id,))
            return True
        if path=='feed/pause':
            with self.store.db() as c:c.execute('UPDATE research_feeds SET enabled=0 WHERE id=?',(p.get('id'),))
            return True
        if path=='feed/resume':
            with self.store.db() as c:
                feed_id=p.get('id')
                changed=c.execute('UPDATE research_feeds SET enabled=1 WHERE id=? AND enabled=0',(feed_id,)).rowcount
                if changed:
                    c.execute("UPDATE sources SET status='pending',message='Feed resumed; waiting for the next source check.' WHERE id=?",('researchfeed:'+feed_id,))
                    c.execute('UPDATE feed_polling SET failures=0,next_attempt_at=NULL WHERE source_id=?',('researchfeed:'+feed_id,))
            return bool(changed)
        if path=='event/analyze':return {'job_id':self.prepare_event_now(p.get('id'))}
        if path=='move/analyze':return self.analyze_move_now(p.get('symbol',''),p.get('refresh',False))
        if path=='financials/analyze':return {'job_id':self.analyze_earnings_facts(p.get('symbol',''))}
        if path=='document':return self.add_document(p)
        if path=='document/pdf':
            import base64
            import io
            try:
                from pypdf import PdfReader
            except ImportError:raise ValueError('Install the optional PDF dependency from requirements.txt on the main service')
            try:
                raw=base64.b64decode(p.get('content',''),validate=True)
                if len(raw)>5_000_000 or not raw.startswith(b'%PDF-'):raise ValueError('Use a valid PDF smaller than 5 MB')
                reader=PdfReader(io.BytesIO(raw))
                if reader.is_encrypted:raise ValueError('Use an unlocked PDF')
                if len(reader.pages)>100:raise ValueError('Split PDFs longer than 100 pages')
                chunks=[];size=0
                for n,page in enumerate(reader.pages):
                    text=page.extract_text() or '';size+=len(text)
                    if size>118000:raise ValueError('Split this report into smaller documents; text exceeds the analysis limit')
                    chunks.append(f'Page {n+1}\n'+text)
                text='\n\n'.join(chunks)
                if size<30:raise ValueError('No readable text found; scanned PDFs need OCR first')
                return self.add_document({**p,'text':text})
            except ValueError:raise
            except Exception:raise ValueError('Could not extract this PDF. Paste its readable text instead.')
        if path=='document/analyze':return self.analyze_document(clean(p.get('id'),64))
        if path=='diary':return self.add_diary(p)
        if path in ['market/visible','market/analyze']:
            automatic=path=='market/visible'
            config=self.config()
            if automatic and (not config['enabled'] or not config['auto_analyze']):raise ValueError('Automatic market analysis is paused in Research setup')
            if not config['enabled']:raise ValueError('Enable a local AI worker in Research setup before analyzing market sources')
            ids=p.get('ids')
            if not isinstance(ids,list) or not ids or len(ids)>4 or any(not isinstance(x,str) or len(x)>200 for x in ids):raise ValueError('Choose up to 4 recent market stories')
            jobs=[];queued=0
            for id in dict.fromkeys(ids):
                found=self.store.rows("SELECT id,kind,body FROM research_evidence WHERE id=? AND kind IN ('news','macro','policy','geopolitics')",(id,))
                if not found:continue
                if id.startswith('rss:'):
                    from .evidence_history import current as current_topic_evidence
                    topic_record=current_topic_evidence(self.store,id)
                    if not topic_record:continue
                    evidence=topic_record['item']
                else:evidence=json.loads(found[0]['body'])
                try:age=dt.datetime.now(UTC)-parse_time(evidence.get('activity_at') or evidence.get('published_at',''))
                except (ValueError,TypeError):continue
                if age<dt.timedelta(0) or age>market_evidence_max_age(evidence) or not has_substantive_excerpt(evidence):continue
                job_id=market_evidence_job_id(evidence)
                existing=self.store.rows('SELECT id FROM research_jobs WHERE id=?',(job_id,))
                if existing:
                    jobs.append(existing[0]['id'])
                    if not automatic:self.prioritize_requested_jobs([existing[0]['id']])
                    continue
                reused=equivalent_story_job(self.store.rows('SELECT id,status,payload FROM research_jobs ORDER BY created_at DESC'),evidence)
                if reused and not (id.startswith('rss:') and int(evidence.get('content_revision',1) or 1)>1):
                    jobs.append(reused)
                    if not automatic:self.prioritize_requested_jobs([reused])
                    continue
                new_job=self.enqueue(clean(evidence.get('title') or 'Market source',260),[evidence],market_evidence_task(evidence),job_id=job_id);jobs.append(new_job);queued+=1
                if not automatic:self.prioritize_requested_jobs([new_job])
            return {'jobs':jobs,'count':len(jobs),'queued':queued}
        if path in ['news/analyze','news/visible']:
            automatic=path=='news/visible'
            if automatic:
                config=self.config()
                if not config['enabled'] or not config['auto_analyze']:raise ValueError('Automatic news analysis is paused in Research setup')
            ids=p.get('ids')
            limit=4 if automatic else 12
            if not isinstance(ids,list) or not ids or len(ids)>limit or any(not isinstance(x,str) or len(x)>160 for x in ids):raise ValueError(f'Choose up to {limit} recent company-news stories')
            ids=list(dict.fromkeys(ids))
            rows=[]
            for id in ids:
                found=self.store.rows("SELECT * FROM events WHERE id=? AND kind IN ('news','company') AND occurs_at IS NULL",(id,))
                if found:
                    event=found[0];age=dt.datetime.now(UTC)-parse_time(event['published_at'])
                    if (not automatic or dt.timedelta(0)<=age<=dt.timedelta(hours=48)) and (event['summary'] or '').strip():rows.append(event)
            if not rows:raise ValueError('No eligible stories with source text are available in this view')
            profiles={i['symbol']:i for i in self.store.instruments() if i['verified'] and i['status']=='watching'}
            story_jobs=self.store.rows('SELECT id,status,payload FROM research_jobs ORDER BY created_at DESC')
            jobs=[]
            for event in rows:
                symbol=event['symbol'];item=profiles.get(symbol,{})
                if automatic and symbol not in profiles:continue
                # Startup polling and scroll discovery share one durable job per story.
                existing=equivalent_story_job(story_jobs,self.event_evidence(event))
                if existing:
                    jobs.append(existing)
                    if not automatic:self.prioritize_requested_jobs([existing])
                    continue
                role=(item.get('tracking') or {}).get('role','')
                groups=', '.join(item.get('groups') or [])
                category='core reported holding' if role=='reported_core' else 'tactical leveraged product; explain daily-reset, path and downside risks' if role=='reported_tactical' else 'AI/technology/power watchlist name'
                focus=f'{category}'+(f' in {groups}' if groups else '')
                evidence=self.event_evidence(event)
                if automatic and not has_substantive_excerpt(evidence):continue
                task=(f'Analyze only this source item about {symbol}, a {focus}. The investor follows AI compute, semiconductors, hyperscalers/software, optical networking, data-center power and nuclear, with a separate tactical leveraged-product sleeve. '
                      'State what this source explicitly says, then at most one cautious possible relevance to the named theme. Distinguish source assertion from inference. For leadership or personnel changes, allegations, investigations, and resignations, do not infer personal motive, internal conflict, wrongdoing, or cause unless the cited source states it; if no reason is supplied, leave the reason unknown. For leveraged products, mention daily-reset/path risk only if relevant; never suggest a trade. Do not infer revenue, earnings, margins, valuation, sentiment, or stock-price effects unless this excerpt explicitly states them. Do not claim causation or invent facts. Use an exact short quote and cite this item. If the excerpt is only a headline or too thin, say so and do not guess what the full article contains. No buy, sell, hold, price target, or strategy recommendation. This is one stored excerpt, not full-article or real-time coverage.')
                job_id=self.enqueue(f'{symbol} · {event["title"]}',[evidence],task);jobs.append(job_id)
                story_jobs.insert(0,{'id':job_id,'status':'queued','payload':json.dumps({'task':task,'evidence':[evidence]})})
            if not automatic:self.prioritize_requested_jobs(jobs)
            return {'jobs':jobs,'count':len(jobs),'queued':sum(1 for id in jobs if self.store.rows("SELECT 1 FROM research_jobs WHERE id=? AND status='queued'",(id,)))}
        if path in ['analyze','filing/analyze']:
            events=self.store.rows('SELECT * FROM events WHERE id=?',(p.get('id'),))
            if not events:raise ValueError('Unknown source')
            if path=='filing/analyze':
                if events[0]['kind']!='filing':raise ValueError('Choose an original SEC filing')
                job=self.enqueue(events[0]['title'],[self.event_evidence(events[0])],'Original SEC document analysis',events[0]['url'])
            else:
                event=events[0]
                if event['kind']=='company' and not (event.get('summary') or '').strip():
                    from ..issuer_articles import supported
                    if supported(event['symbol'],event['url']):
                        from .issuer_monitor import analyze_saved_issuer
                        return analyze_saved_issuer(self,event['id'])
                evidence=self.event_evidence(events[0],include_article=True)
                existing=equivalent_story_job(self.store.rows('SELECT id,status,payload FROM research_jobs ORDER BY created_at DESC'),evidence)
                has_feed_text='Publisher-supplied RSS/Atom text' in evidence.get('text','')
                task=('Explain what this saved publisher feed text reports and possible implications. The feed text may be an excerpt, not the complete article.' if has_feed_text
                      else 'Explain what this source reports and possible implications. This is a metadata excerpt, not the complete article or filing.')
                job=existing or self.enqueue(events[0]['title'],[evidence],task)
            self.prioritize_requested_jobs([job])
            return job
        if path=='retry':
            job_id=p.get('id')
            with self.store.db() as c:changed=c.execute("UPDATE research_jobs SET status='queued',error=NULL,updated_at=? WHERE id=? AND status IN ('error','cancelled')",(now(),job_id)).rowcount
            if changed:self.prioritize_requested_jobs([job_id])
            return bool(changed)
        if path=='outbox/copied':
            with self.store.db() as c:c.execute("UPDATE report_outbox SET status='copied_unconfirmed',updated_at=? WHERE run_id=?",(now(),p.get('id')))
            return True
        raise ValueError('Unknown research action')
