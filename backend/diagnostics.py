"""Small, redacted status export intended for local troubleshooting."""
from __future__ import annotations

import datetime as dt
import os
import shutil
from .store import UTC, now, parse_time

VERSION = '0.3.0'
SAFE_SOURCE_STATES = ('ok', 'partial', 'error', 'setup', 'paused', 'waiting', 'failed')
SOURCE_GROUPS = (
    ('Search discovery', ('search:',)),
    ('SEC filings and financials', ('sec', 'filing:', 'financial:', 'facts:')),
    ('Company feeds', ('feed:',)),
    ('Research and topic feeds', ('researchfeed:', 'research:')),
    ('Prices and market data', ('market-prices', 'massive', 'alpaca', 'iex')),
    ('Calendar and macro data', ('calendar:', 'treasury-yields')),
)
PIPELINE_STATES = {
    'article_reads': ('queued', 'reading', 'available', 'blocked', 'unavailable', 'error', 'cancelled'),
    'research_jobs': ('queued', 'running', 'ready', 'error'),
}


def _age_seconds(current, value):
    if current is None or not value:
        return None
    try:
        return max(0, int((current - parse_time(value).astimezone(UTC)).total_seconds()))
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


def _pipeline_metrics(connection, key, existing, current):
    """Return aggregate queue timing and recent throughput without exposing job data."""
    table = 'research_jobs' if key == 'research_jobs' else 'web_discovery_article_reads'
    metrics = {
        'oldest_queued_seconds': None,
        'oldest_running_seconds': None,
        'completed_last_hour': 0,
        'completed_last_24h': 0,
        'errors_last_24h': 0,
        'blocked_last_24h': 0,
        'unavailable_last_24h': 0,
    }
    if table not in existing:
        return metrics

    columns = {row['name'] for row in connection.execute(f'PRAGMA table_info("{table}")')}
    if 'status' not in columns:
        return metrics

    if key == 'research_jobs':
        if 'updated_at' in columns:
            queued = connection.execute(
                "SELECT MIN(updated_at) FROM research_jobs WHERE status='queued'").fetchone()[0]
            running = connection.execute(
                "SELECT MIN(updated_at) FROM research_jobs WHERE status='running'").fetchone()[0]
            metrics['oldest_queued_seconds'] = _age_seconds(current, queued)
            metrics['oldest_running_seconds'] = _age_seconds(current, running)
            if current is not None:
                day_ago = (current - dt.timedelta(hours=24)).isoformat()
                hour_ago = (current - dt.timedelta(hours=1)).isoformat()
                recent = connection.execute('''SELECT
                    SUM(CASE WHEN status='ready' AND julianday(updated_at)>=julianday(?) THEN 1 ELSE 0 END) AS ready_hour,
                    SUM(CASE WHEN status='ready' AND julianday(updated_at)>=julianday(?) THEN 1 ELSE 0 END) AS ready_day,
                    SUM(CASE WHEN status='error' AND julianday(updated_at)>=julianday(?) THEN 1 ELSE 0 END) AS error_day
                    FROM research_jobs''', (hour_ago, day_ago, day_ago)).fetchone()
                metrics['completed_last_hour'] = int(recent['ready_hour'] or 0)
                metrics['completed_last_24h'] = int(recent['ready_day'] or 0)
                metrics['errors_last_24h'] = int(recent['error_day'] or 0)
        return metrics

    # Article reads do not carry a created timestamp. Use last attempt for active
    # work; report throughput only from an explicit successful fetch timestamp.
    if 'last_attempt_at' in columns:
        reading = connection.execute(
            "SELECT MIN(last_attempt_at) FROM web_discovery_article_reads WHERE status='reading'").fetchone()[0]
        metrics['oldest_running_seconds'] = _age_seconds(current, reading)
        if 'first_seen_at' in columns:
            queued = connection.execute(
                "SELECT MIN(first_seen_at) FROM web_discovery_article_reads WHERE status='queued'").fetchone()[0]
        elif 'web_discovery_leads' in existing:
            lead_columns = {row['name'] for row in connection.execute('PRAGMA table_info("web_discovery_leads")')}
            queued = connection.execute('''SELECT MIN(l.first_seen_at)
                FROM web_discovery_article_reads r JOIN web_discovery_leads l ON l.id=r.lead_id
                WHERE r.status='queued' ''').fetchone()[0] if 'first_seen_at' in lead_columns else None
        else:
            queued = None
        metrics['oldest_queued_seconds'] = _age_seconds(current, queued)
    if 'fetched_at' in columns and current is not None:
        day_ago = (current - dt.timedelta(hours=24)).isoformat()
        hour_ago = (current - dt.timedelta(hours=1)).isoformat()
        if 'last_attempt_at' in columns:
            recent = connection.execute('''SELECT
                SUM(CASE WHEN status='available' AND julianday(fetched_at)>=julianday(?) THEN 1 ELSE 0 END) AS available_hour,
                SUM(CASE WHEN status='available' AND julianday(fetched_at)>=julianday(?) THEN 1 ELSE 0 END) AS available_day,
                SUM(CASE WHEN status='blocked' AND julianday(last_attempt_at)>=julianday(?) THEN 1 ELSE 0 END) AS blocked_day,
                SUM(CASE WHEN status='unavailable' AND julianday(last_attempt_at)>=julianday(?) THEN 1 ELSE 0 END) AS unavailable_day,
                SUM(CASE WHEN status='error' AND julianday(last_attempt_at)>=julianday(?) THEN 1 ELSE 0 END) AS error_day
                FROM web_discovery_article_reads''', (hour_ago, day_ago, day_ago, day_ago, day_ago)).fetchone()
        else:
            recent = connection.execute('''SELECT
                SUM(CASE WHEN status='available' AND julianday(fetched_at)>=julianday(?) THEN 1 ELSE 0 END) AS available_hour,
                SUM(CASE WHEN status='available' AND julianday(fetched_at)>=julianday(?) THEN 1 ELSE 0 END) AS available_day
                FROM web_discovery_article_reads''', (hour_ago, day_ago)).fetchone()
        metrics['completed_last_hour'] = int(recent['available_hour'] or 0)
        metrics['completed_last_24h'] = int(recent['available_day'] or 0)
        metrics['blocked_last_24h'] = int(recent['blocked_day'] or 0)
        metrics['unavailable_last_24h'] = int(recent['unavailable_day'] or 0)
        metrics['errors_last_24h'] = int(recent['error_day'] or 0)
    return metrics


def build(store, network, started_at, connections=None, moment=None):
    """Return operational counts and booleans; never include source text or identities."""
    at = moment or now()
    current = None
    try:
        current = parse_time(at).astimezone(UTC)
    except (ValueError, TypeError, AttributeError):
        pass
    try:
        started = parse_time(started_at).astimezone(UTC)
        current = current or parse_time(at).astimezone(UTC)
        uptime = max(0, int((current - started).total_seconds()))
    except (ValueError, TypeError, AttributeError):
        started_at = None
        uptime = None
    counts = {}
    with store.db() as connection:
        existing = {row['name'] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name, table in (
            ('instruments', 'instruments'), ('positions', 'positions'), ('daily_bars', 'bars'),
            ('saved_events', 'events'), ('alerts', 'alerts'), ('sources', 'sources'),
            ('company_feeds', 'feeds'), ('research_jobs', 'research_jobs'), ('report_runs', 'report_runs'),
        ):
            if table in existing:
                counts[name] = connection.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
            else:
                counts[name] = 0
        states = {state: 0 for state in SAFE_SOURCE_STATES}
        for row in connection.execute('SELECT status,count(*) AS n FROM sources GROUP BY status'):
            state = row['status'] if row['status'] in states else None
            if state: states[state] = int(row['n'])
            else: states['failed'] += int(row['n'])
        groups = {label: {'label':label,'total':0,'ok':0,'attention':0,'other':0}
                  for label,_ in SOURCE_GROUPS}
        for row in connection.execute('SELECT id,status FROM sources'):
            source_id = row['id'] or ''
            group = next((groups[label] for label,prefixes in SOURCE_GROUPS
                          if source_id.startswith(prefixes)), None)
            if group is None: continue
            group['total'] += 1
            if row['status']=='ok': group['ok'] += 1
            elif row['status'] in ('partial','error','paused','failed'): group['attention'] += 1
            else: group['other'] += 1
        pipeline = {}
        for key, table in (('article_reads', 'web_discovery_article_reads'), ('research_jobs', 'research_jobs')):
            states_for_queue = {state: 0 for state in PIPELINE_STATES[key]}
            if table in existing:
                for row in connection.execute(f'SELECT status,count(*) AS n FROM "{table}" GROUP BY status'):
                    if row['status'] in states_for_queue:
                        states_for_queue[row['status']] = row['n']
            pipeline[key] = {
                'available': table in existing,
                'counts': states_for_queue,
                'metrics': _pipeline_metrics(connection, key, existing, current),
            }
    safe_connections = {str(key): bool(value) for key, value in (connections or {}).items()
                        if key in {'daily_prices', 'sec_contact', 'iex_paper', 'hosted_ai', 'article_reader', 'web_push'}}
    return {
        'format': 'folio-redacted-diagnostics-v1',
        'generated_at': at,
        'version': VERSION,
        'network_monitoring_enabled': bool(network),
        'started_at': started_at,
        'uptime_seconds': uptime,
        'connections_configured': safe_connections,
        'record_counts': counts,
        'source_status_counts': states,
        'source_groups': list(groups.values()),
        'pipeline': pipeline,
        'privacy': 'No ticker symbols, company names, source URLs, story text, alerts, settings values, session tokens, API keys, filesystem paths, or account contact details are included.',
    }


def worker_status(app):
    """Show thread liveness and cycle timing without exposing worker data."""
    collector=app.collector
    specs=[('Company and SEC monitor',getattr(collector,'thread',None)),
           ('Market price checks',getattr(collector,'live_thread',None)),
           ('Reports and research',getattr(app.research,'thread',None)),
           ('Local news similarity',getattr(app.research.semantic_news,'thread',None)),
           ('Notification delivery',getattr(app.push,'thread',None))]
    searches=getattr(collector,'discovery_threads',{})
    specs.extend((label,searches.get(key)) for key,label in (
        ('search:searxng','SearXNG discovery'),('search:gdelt','GDELT discovery'),
        ('search:google-news-rss','Google News discovery')))
    heartbeats={'Company and SEC monitor':(getattr(collector,'heartbeat',None),900),
                'Reports and research':(getattr(app.research,'heartbeat',None),900),
                'Notification delivery':(getattr(app.push,'heartbeat',None),600)}
    discovery_heartbeats=getattr(collector,'discovery_heartbeats',{})
    for source_id,label in (('search:searxng','SearXNG discovery'),('search:gdelt','GDELT discovery'),
                            ('search:google-news-rss','Google News discovery')):
        heartbeats[label]=(discovery_heartbeats.get(source_id),180)
    result=[]
    for label,thread in specs:
        state='paused' if not app.network else 'running' if thread and thread.is_alive() else 'stopped'
        heartbeat,threshold=heartbeats.get(label,(None,0))
        detail=heartbeat.snapshot(threshold) if heartbeat else None
        if state=='running' and detail and detail['stalled']:state='stalled'
        elif state=='running' and detail and detail['consecutive_failures']>=3:state='failing'
        result.append({'label':label,'state':state,'cycle':detail})
    return result


def storage_status(directory, platform=None, usage=None):
    """Read available space without exporting filesystem paths or changing files."""
    platform=platform or os.name;usage=usage or shutil.disk_usage
    paths=[('Folio data drive',directory)]
    if platform=='nt':paths.append(('External D drive','D:/'))
    results=[]
    for label,path in paths:
        try:
            free=int(usage(path).free)
            results.append({'label':label,'free_bytes':free,'state':'low' if free<1024**3 else 'ok'})
        except (OSError,ValueError):
            results.append({'label':label,'free_bytes':None,'state':'unavailable'})
    return results
