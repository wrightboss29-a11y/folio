"""Read-only round-2 summaries: watchlist movers, week calendar, diagnostics, backup check."""
import datetime as dt
import os
import platform
import sqlite3
import sys
import urllib.parse
from pathlib import Path
from zoneinfo import ZoneInfo

from .event_dates import date_only_event_day, is_date_only_event
from .rounds import LISTED_RE, _as_of, _latest_day, day_pct, list_backups
from .rounds3 import base_close, dated_events
from .store import parse_time

APP_VERSION = '0.3.0'  # same literal as /api/health
BARS_BACK = {'5d': 5, '1m': 21}  # bar counts must have a MAX_SPAN entry in rounds3


def _recent_closes(store, symbols, count):
    """The newest `count` non-null closes per ticker in one read, instead of every saved bar of every ticker one query at a time."""
    out = {s: [] for s in symbols}
    if symbols:
        for r in store.rows('SELECT symbol,date,close FROM (SELECT symbol,date,close,ROW_NUMBER() OVER(PARTITION BY symbol ORDER BY date DESC) AS k '
                            'FROM bars WHERE close IS NOT NULL AND symbol IN (%s)) WHERE k<=? ORDER BY symbol,date' % ','.join('?' * len(symbols)), (*symbols, count)):
            out[r['symbol']].append(r)
    return out


def movers(store, window='1d'):
    if window not in ('1d', *BARS_BACK):raise ValueError('Choose a window of 1d, 5d or 1m')
    items = [i for i in store.snapshot()['instruments'] if i['status'] == 'watching']
    rows, unpriced, as_of, ends = [], 0, '', {}
    day = _latest_day(items)
    history = _recent_closes(store, [i['symbol'] for i in items], BARS_BACK[window] + 1) if window != '1d' else {}
    for i in items:
        pct = last = None
        if window == '1d':
            pct = day_pct(i, day)
            last = i['quote']['close'] if i.get('quote') else None
        else:
            closes = history[i['symbol']]
            base = base_close(closes, BARS_BACK[window])
            if base:
                last = closes[-1]['close'];pct = (last / base - 1) * 100;ends[i['symbol']] = closes[-1]['date']
                as_of = max(as_of, closes[-1]['date'])
        if pct is None or last is None:unpriced += 1;continue
        rows.append({'symbol': i['symbol'], 'name': i['name'], 'change_pct': pct, 'last': last})
    if window != '1d':  # a ticker whose saved history stopped before the newest session is not a current mover
        stale = {r['symbol'] for r in rows if ends[r['symbol']] != as_of}
        rows = [r for r in rows if r['symbol'] not in stale];unpriced += len(stale)
    if window == '1d':as_of = _as_of(items)
    rows.sort(key=lambda r: -abs(r['change_pct']))
    up, down = [r for r in rows if r['change_pct'] > 0], [r for r in rows if r['change_pct'] < 0]
    return {'window': window, 'as_of': as_of or None, 'gainers': up[:5], 'losers': down[:5],
            'gainers_total': len(up), 'losers_total': len(down), 'unpriced': unpriced}


def calendar_week(store, today=None):
    zone = ZoneInfo(store.settings()['timezone'])
    start = today or dt.datetime.now(zone).date()
    days = {(start + dt.timedelta(n)).isoformat(): [] for n in range(7)}
    for e in dated_events(store, start, start + dt.timedelta(days=6)):
        try:
            day = date_only_event_day(e, zone.key) if is_date_only_event(e) else parse_time(e['occurs_at']).astimezone(zone).date()
        except (ValueError, TypeError, KeyError):continue
        if day.isoformat() in days:days[day.isoformat()].append({'symbol': e['symbol'], 'title': e['title'], 'kind': e['kind']})
    out = [{'date': d, 'weekday': dt.date.fromisoformat(d).strftime('%A'), 'events': ev} for d, ev in days.items()]
    return {'from': out[0]['date'], 'to': out[-1]['date'], 'days': out, 'total': sum(len(d['events']) for d in out)}


def diagnostics(app):
    """Counts and facts only: no settings values, keys, URLs, notes or full paths."""
    store = app.store
    count = lambda table: store.rows(f'SELECT COUNT(*) AS n FROM {table}')[0]['n']
    try:db_bytes = Path(store.path).stat().st_size
    except OSError:db_bytes = None
    collector = app.collector
    provider = 'alpaca' if collector.alpaca_key and collector.alpaca_secret else 'massive' if collector.key else None
    status = {r['status']: r['n'] for r in store.rows('SELECT status,COUNT(*) AS n FROM sources GROUP BY status')}
    return {'app_version': APP_VERSION, 'python': platform.python_version(), 'platform': sys.platform,
            'data_dir_name': app.directory.name, 'db_bytes': db_bytes,
            'counts': {'instruments': count('instruments'), 'holdings': count('positions'), 'alerts': count('alerts'),
                       'events': count('events'), 'feeds': count('feeds')},
            'price_feed': {'configured': provider is not None, 'provider': provider},
            'sources': {'ok': status.get('ok', 0), 'problem': status.get('error', 0) + status.get('partial', 0)},
            'backups': len(list_backups(app.directory)), 'generated_at': dt.datetime.now(dt.timezone.utc).isoformat()}


def check_backup(directory, name):
    """None for a name that is not a listed backup name or has no file; never writes to the snapshot."""
    if not LISTED_RE.fullmatch(name):return None
    path = os.path.join(directory, 'backups', name)
    if not os.path.isfile(path):return None
    out = {'name': name, 'ok': False, 'message': '', 'instruments': None}
    try:
        c = sqlite3.connect('file:' + urllib.parse.quote(path) + '?mode=ro&immutable=1', uri=True, timeout=2)
        try:
            c.execute('PRAGMA query_only=ON')
            result = c.execute('PRAGMA quick_check').fetchone()[0]
            out['instruments'] = c.execute('SELECT COUNT(*) FROM instruments').fetchone()[0]
        finally:c.close()
        out['ok'] = result == 'ok'
        out['message'] = 'Snapshot passed the integrity check.' if out['ok'] else 'Integrity check reported a problem.'
    except sqlite3.Error as e:
        out['message'] = 'Snapshot could not be checked: ' + type(e).__name__
        out['instruments'] = None
    return out
