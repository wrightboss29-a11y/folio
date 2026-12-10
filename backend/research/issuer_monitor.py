"""Low-rate, source-bounded history for supported official issuer releases."""
from __future__ import annotations

import datetime as dt
import email.utils
import json

from ..issuer_articles import issuer_excerpt, supported
from ..store import UTC, now, parse_time
from .engine import digest, source_item

INTERVAL = dt.timedelta(hours=6)
WINDOW = dt.timedelta(hours=24)
QUEUE_LIMIT = 24


def _enabled_source(c, event):
    return c.execute("""SELECT 1 FROM feeds f WHERE f.symbol=? AND f.enabled=1
        AND (f.label=? OR substr(?,1,length(f.label)+3)=f.label||' · ') LIMIT 1""",
        (event['symbol'], event['source'], event['source'])).fetchone() is not None


def refresh_one(research, moment=None):
    """Check no more than one due page; persist excerpts separately from feed data."""
    moment = moment or dt.datetime.now(UTC)
    store = research.store
    candidates = store.rows("""SELECT e.*,p.signature AS check_signature,p.next_attempt_at
        FROM events e JOIN instruments i ON i.symbol=e.symbol AND i.verified=1 AND i.status='watching'
        LEFT JOIN issuer_page_checks p ON p.event_id=e.id
        WHERE e.kind='company' AND e.occurs_at IS NULL AND trim(COALESCE(e.summary,''))=''
          AND e.symbol IN ('AMD','INTC')
          AND julianday(e.published_at)>julianday(?) AND julianday(e.published_at)<=julianday(?)
          AND EXISTS(SELECT 1 FROM feeds f WHERE f.symbol=e.symbol AND f.enabled=1
             AND (e.source=f.label OR substr(e.source,1,length(f.label)+3)=f.label||' · '))
        ORDER BY COALESCE(p.next_attempt_at,''),e.published_at DESC,e.id""",
        ((moment-WINDOW).isoformat(), moment.isoformat()))
    for event in candidates:
        if not supported(event['symbol'], event['url']):
            continue
        base = research.event_evidence(event)
        signature = digest(base)
        if event['check_signature'] == signature and event['next_attempt_at']:
            try:
                if parse_time(event['next_attempt_at']) > moment:
                    continue
            except (TypeError, ValueError):
                pass
        next_attempt = (moment+INTERVAL).isoformat()
        with store.db() as c:
            claimed = c.execute("""INSERT INTO issuer_page_checks
                (event_id,signature,last_attempt,next_attempt_at,status,last_success,completed_at)
                VALUES(?,?,?,?,?,NULL,NULL) ON CONFLICT(event_id) DO UPDATE SET
                signature=excluded.signature,
                last_success=CASE WHEN issuer_page_checks.signature<>excluded.signature THEN NULL ELSE issuer_page_checks.last_success END,
                last_attempt=excluded.last_attempt,next_attempt_at=excluded.next_attempt_at,
                status=excluded.status,completed_at=NULL
                WHERE issuer_page_checks.signature<>excluded.signature
                   OR issuer_page_checks.next_attempt_at IS NULL
                   OR julianday(issuer_page_checks.next_attempt_at)<=julianday(excluded.last_attempt)""",
                (event['id'],signature,moment.isoformat(),next_attempt,'checking')).rowcount
        if not claimed:
            continue
        try:
            text = issuer_excerpt(event['symbol'], event['url'], event['title'], research.article_robots_cache)
            observed = now()
            with store.db() as c:
                lease = c.execute("""SELECT 1 FROM issuer_page_checks WHERE event_id=? AND signature=?
                    AND last_attempt=? AND next_attempt_at=? AND status='checking'""",
                    (event['id'],signature,moment.isoformat(),next_attempt)).fetchone()
                current = c.execute("""SELECT e.* FROM events e JOIN instruments i ON i.symbol=e.symbol
                    WHERE e.id=? AND e.kind='company' AND e.occurs_at IS NULL
                      AND i.verified=1 AND i.status='watching' AND trim(COALESCE(e.summary,''))=''
                      AND EXISTS(SELECT 1 FROM feeds f WHERE f.symbol=e.symbol AND f.enabled=1
                        AND (e.source=f.label OR substr(e.source,1,length(f.label)+3)=f.label||' · '))""",
                    (event['id'],)).fetchone()
                if not lease:
                    return True
                if not current or digest(research.event_evidence(dict(current))) != signature:
                    c.execute("UPDATE issuer_page_checks SET status='superseded',completed_at=? WHERE event_id=? AND signature=?",
                              (observed,event['id'],signature))
                    return True
                latest = c.execute("""SELECT revision,text FROM issuer_page_observations
                    WHERE event_id=? AND signature=? ORDER BY revision DESC LIMIT 1""",
                    (event['id'],signature)).fetchone()
                if not latest or latest['text'] != text:
                    revision = int(latest['revision'])+1 if latest else 1
                    c.execute('INSERT INTO issuer_page_observations VALUES(?,?,?,?,?,?)',
                              (event['id'],signature,revision,observed,json.dumps(base,ensure_ascii=False),text))
                    c.execute('INSERT OR IGNORE INTO issuer_page_analysis_pending VALUES(?,?,?)',
                              (event['id'],signature,revision))
                c.execute("UPDATE issuer_page_checks SET last_success=?,status='ok',completed_at=? WHERE event_id=? AND signature=?",
                          (observed,observed,event['id'],signature))
            store.source('issuer-page-history','Official issuer page history','ok',
                         'An official issuer page was checked and its saved observation is available.',True)
        except Exception as error:
            # Persist a safe status only; never save response bodies or exception text.
            code=getattr(error,'status',None)
            status='HTTP '+str(code) if isinstance(code,int) and 100<=code<=599 else 'unavailable'
            completed = now()
            retry=parse_time(completed)+INTERVAL
            if code in (401,403):retry=max(retry,parse_time(completed)+dt.timedelta(days=30))
            if code in (429,503):
                value=next((v for k,v in getattr(error,'headers',{}).items() if str(k).lower()=='retry-after'),'')
                try:
                    try:requested=parse_time(completed)+dt.timedelta(seconds=max(0,int(value)))
                    except (ValueError,TypeError,OverflowError):requested=email.utils.parsedate_to_datetime(value)
                    if requested.tzinfo is not None:retry=max(retry,requested.astimezone(UTC))
                except (ValueError,TypeError,OverflowError):pass
            with store.db() as c:
                c.execute("""UPDATE issuer_page_checks SET status=?,next_attempt_at=?,completed_at=?
                    WHERE event_id=? AND signature=? AND last_attempt=? AND status='checking'""",
                    (status,retry.isoformat(),completed,event['id'],signature,moment.isoformat()))
            store.source('issuer-page-history','Official issuer page history','partial',
                         'An issuer page could not be checked ('+status+'); saved observations remain available and retry follows the source schedule.')
        return True
    return False


def queue_one(research):
    """Queue a local comparison only when enabled, opted into auto analysis and under cap."""
    config = research.config()
    store = research.store
    if not config.get('enabled') or not config.get('auto_analyze'):
        return False
    if store.rows("SELECT count(*) AS n FROM research_jobs WHERE status IN ('queued','running')")[0]['n'] >= QUEUE_LIMIT:
        return False
    pending = store.rows("""SELECT p.event_id,p.signature,p.revision,e.*
        FROM issuer_page_analysis_pending p JOIN events e ON e.id=p.event_id
        JOIN instruments i ON i.symbol=e.symbol AND i.verified=1 AND i.status='watching'
        WHERE e.kind='company' AND e.occurs_at IS NULL AND trim(COALESCE(e.summary,''))=''
          AND EXISTS(SELECT 1 FROM feeds f WHERE f.symbol=e.symbol AND f.enabled=1
            AND (e.source=f.label OR substr(e.source,1,length(f.label)+3)=f.label||' · '))
        ORDER BY p.revision DESC,p.event_id""")
    for row in pending:
        base = research.event_evidence(row)
        if not supported(row['symbol'],row['url']) or digest(base) != row['signature']:
            continue
        versions = store.rows("""SELECT revision,observed_at,text FROM issuer_page_observations
            WHERE event_id=? AND signature=? AND revision<=? ORDER BY revision DESC LIMIT 2""",
            (row['event_id'],row['signature'],row['revision']))
        if not versions or versions[0]['revision'] != row['revision']:
            continue
        current=versions[0]
        evidence=[source_item(row['event_id'],row['title'],current['text'],row['url'],
                              row['source']+' · official issuer page',current['observed_at'],row['symbol'])]
        if len(versions)>1:
            previous=versions[1]
            evidence.append(source_item(f"issuer-page:{row['event_id']}:{previous['revision']}",
                                        'Earlier observed issuer excerpt · '+row['title'],previous['text'],row['url'],
                                        row['source']+' · official issuer page',previous['observed_at'],row['symbol']))
            task=('Compare only the current and earlier saved excerpts from this same official issuer announcement. '
                  'The first evidence item is current and the item beginning issuer-page: is earlier. Describe exact '
                  'text that changed and what each excerpt says. Distinguish text differences from a change in the '
                  'company event; page edits do not establish a new event. Use short exact quotes with citations. '
                  'Both excerpts come from one issuer page, not independent confirmation. Do not add outside facts, '
                  'infer market impact, or give trading advice.')
        else:
            evidence[0].update(article_origin='company',article_source_id=row['event_id'],article_captured_at=current['observed_at'])
            task=('Analyze only this saved, partial excerpt from the official issuer page linked to the headline. '
                  'Use short exact quotes with citations. Do not assume the excerpt is the full announcement or current '
                  'beyond its saved retrieval time. Do not add outside facts, infer market impact, or give trading advice.')
        job_id = 'issuer-page-analysis:'+digest({'id':row['event_id'],'signature':row['signature'],'revision':row['revision']})[:40]
        try:
            research.enqueue(row['title'],evidence,task,job_id=job_id)
        except ValueError:
            return False
        research.prioritize_requested_jobs([job_id])
        with store.db() as c:
            c.execute('DELETE FROM issuer_page_analysis_pending WHERE event_id=? AND signature=? AND revision<=?',
                      (row['event_id'],row['signature'],row['revision']))
        return True
    return False


def analyze_saved_issuer(research,event_id):
    """Analyze the newest safe saved release excerpt, fetching only when absent."""
    if not isinstance(event_id,str) or not event_id or len(event_id)>300:
        raise ValueError('Choose a saved company story')
    if not research.config().get('enabled'):
        raise ValueError('Enable a local AI model in Research setup before analyzing this source')
    rows=research.store.rows("SELECT * FROM events WHERE id=? AND kind='company' AND occurs_at IS NULL",(event_id,))
    if not rows:raise ValueError('Choose a saved company story')
    event=rows[0]
    if (event.get('summary') or '').strip() or not supported(event['symbol'],event['url']):
        raise ValueError('This story does not have a supported headline-only issuer page')
    base=research.event_evidence(event);signature=digest(base)
    versions=research.store.rows("""SELECT revision,observed_at,text,base FROM issuer_page_observations
        WHERE event_id=? AND signature=? ORDER BY revision DESC LIMIT 1""",(event_id,signature))
    if versions:
        version=versions[0]
        try:
            if (json.loads(version['base'])!=base or not isinstance(version['text'],str)
                    or not 1<=len(version['text'])<=4800 or parse_time(version['observed_at'])>dt.datetime.now(UTC)):
                versions=[]
        except (ValueError,TypeError,KeyError):versions=[]
    if not versions:
        with research.store.db() as c:
            check=c.execute('SELECT next_attempt_at,status FROM issuer_page_checks WHERE event_id=? AND signature=?',(event_id,signature)).fetchone()
            current=c.execute("""SELECT 1 FROM feeds f WHERE f.symbol=? AND f.enabled=1
                AND (f.label=? OR substr(?,1,length(f.label)+3)=f.label||' · ') LIMIT 1""",
                (event['symbol'],event['source'],event['source'])).fetchone()
        if not current:
            raise ValueError('This source feed is paused and Folio has no saved issuer-page excerpt to analyze')
        if check:
            try:
                if parse_time(check['next_attempt_at'])>dt.datetime.now(UTC):
                    raise ValueError(f'Issuer page access is limited; Folio will retry after {check["next_attempt_at"]}')
            except (TypeError,ValueError) as error:
                if isinstance(error,ValueError) and str(error).startswith('Issuer page access is limited;'):raise
        try:text=issuer_excerpt(event['symbol'],event['url'],event['title'],research.article_robots_cache)
        except ValueError:raise
        except Exception:raise ValueError('Folio could not safely retrieve the issuer page. Open the original link and retry later.') from None
        observed=now()
        with research.store.db() as c:
            latest=c.execute('SELECT revision,text FROM issuer_page_observations WHERE event_id=? AND signature=? ORDER BY revision DESC LIMIT 1',(event_id,signature)).fetchone()
            fresh=c.execute("""SELECT * FROM events WHERE id=? AND kind='company' AND occurs_at IS NULL
                AND trim(COALESCE(summary,''))=''""",(event_id,)).fetchone()
            if not fresh or digest(research.event_evidence(dict(fresh)))!=signature:
                raise ValueError('The saved story changed during the page read. Refresh it and try again.')
            revision=int(latest['revision']) if latest and latest['text']==text else (int(latest['revision'])+1 if latest else 1)
            if not latest or latest['text']!=text:
                c.execute('INSERT INTO issuer_page_observations VALUES(?,?,?,?,?,?)',(event_id,signature,revision,observed,json.dumps(base,ensure_ascii=False),text))
                c.execute('INSERT OR IGNORE INTO issuer_page_analysis_pending VALUES(?,?,?)',(event_id,signature,revision))
            c.execute("""INSERT INTO issuer_page_checks(event_id,signature,last_attempt,next_attempt_at,status,last_success,completed_at)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET signature=excluded.signature,
                last_attempt=excluded.last_attempt,next_attempt_at=excluded.next_attempt_at,status='ok',
                last_success=excluded.last_success,completed_at=excluded.completed_at""",
                (event_id,signature,observed,(parse_time(observed)+INTERVAL).isoformat(),'ok',observed,observed))
        versions=[{'revision':revision,'observed_at':observed,'text':text,'base':json.dumps(base,ensure_ascii=False)}]
    version=versions[0]
    evidence=source_item(event_id,event['title'],version['text'],event['url'],
                         event['source']+' · official issuer page',version['observed_at'],event['symbol'])
    evidence.update(article_origin='company',article_source_id=event_id,article_captured_at=version['observed_at'])
    task=('Analyze only this saved, partial excerpt from the official issuer page linked to the company-news headline. '
          'Use exact short quotes with citations. The page excerpt is incomplete and was retrieved at the saved time; '
          'do not treat that time as the event date. Do not add outside facts, infer market impact, or give trading advice.')
    job_id='issuer-page-analysis:'+digest({'id':event_id,'signature':signature,'revision':version['revision']})[:40]
    job=research.enqueue(event['title'],[evidence],task,job_id=job_id)
    research.prioritize_requested_jobs([job])
    with research.store.db() as c:
        c.execute('DELETE FROM issuer_page_analysis_pending WHERE event_id=? AND signature=? AND revision<=?',(event_id,signature,version['revision']))
    return job
