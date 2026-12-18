"""Batch 5 read-only views over saved news, filings, events, notes, diary, groups and report runs.

Every route only reads rows Folio already saved. Counts describe saved items, not market activity;
nothing here estimates, fills a gap or gives a buy/sell view.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

NEWS_KINDS = ('news', 'company')
DATE_ONLY = re.compile(r'\d{4}-\d{2}-\d{2}')
# Explicit ticker forms only: "$NVDA" or "(NASDAQ: NVDA)". Bare uppercase words are too ambiguous to offer.
CASHTAG = re.compile(r'(?<![A-Za-z0-9$])\$([A-Z]{1,5}(?:\.[A-Z])?)(?![A-Za-z0-9])')
EXCHANGE_TICKER = re.compile(r'\((?:NASDAQ|Nasdaq|NYSE|NYSE American|NYSE Arca|AMEX|Cboe|CBOE|OTC[A-Z]*|TSX|TSXV)\s*:\s*([A-Z]{1,5}(?:\.[A-Z])?)\)')


def _helpers():
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    return _args, _int


def _now(now):
    return now or dt.datetime.now(dt.timezone.utc)


def _parse(value):
    try:
        moment = dt.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def _zone(value):
    try:
        return ZoneInfo(value or 'America/New_York')
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError('Choose a valid time zone') from None


def _day(value, zone):
    """Calendar day of a saved timestamp in the reader's zone; a date-only value is already that day."""
    text = str(value or '').strip()
    if DATE_ONLY.fullmatch(text):
        return text
    moment = _parse(text)
    return moment.astimezone(zone).date().isoformat() if moment else None


def _has_table(store, name):
    return bool(store.rows("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)))


def _news_rows(store, since_day):
    marks = ','.join('?' * len(NEWS_KINDS))
    # published_at is ISO text (date or timestamp); a one-day margin keeps zone edges, exact filtering happens per row.
    margin = (dt.date.fromisoformat(since_day) - dt.timedelta(days=1)).isoformat()
    return store.rows(f'SELECT id,symbol,kind,title,url,published_at,source,summary FROM events '
                      f'WHERE kind IN ({marks}) AND occurs_at IS NULL AND published_at>=? ORDER BY published_at DESC', (*NEWS_KINDS, margin))


def get_news_daily(store, query, now=None):
    """Saved news items per company per day, for sparklines and week-over-week counts."""
    _args, _int = _helpers()
    a = _args(query, {'days', 'tz'})
    days = _int(a.get('days'), 'a window', 30, 7, 90)
    zone = _zone(a.get('tz'))
    today = _now(now).astimezone(zone).date()
    start = today - dt.timedelta(days=days - 1)
    keys = [(start + dt.timedelta(days=n)).isoformat() for n in range(days)]
    index = {key: n for n, key in enumerate(keys)}
    counts = {}
    for row in _news_rows(store, keys[0]):
        day = _day(row['published_at'], zone)
        if day in index and row['symbol'] != 'MACRO':
            counts.setdefault(row['symbol'], [0] * days)[index[day]] += 1
    names = {r['symbol']: r['name'] for r in store.rows('SELECT symbol,name FROM instruments')}
    symbols = [{'symbol': s, 'name': names.get(s, ''), 'counts': c, 'total': sum(c)} for s, c in counts.items()]
    symbols.sort(key=lambda r: (-r['total'], r['symbol']))
    return {'days': days, 'start': keys[0], 'end': keys[-1], 'symbols': symbols[:200]}


def get_news_hours(store, query, now=None):
    """Saved news items by hour of day in the reader's zone. Date-only items have no hour and are counted apart."""
    _args, _int = _helpers()
    a = _args(query, {'days', 'tz'})
    days = _int(a.get('days'), 'a window', 30, 1, 365)
    zone = _zone(a.get('tz'))
    end = _now(now)
    start = end - dt.timedelta(days=days)
    hours, date_only = [0] * 24, 0
    for row in _news_rows(store, start.astimezone(zone).date().isoformat()):
        text = str(row['published_at']).strip()
        if DATE_ONLY.fullmatch(text):
            date_only += text >= start.astimezone(zone).date().isoformat()
            continue
        moment = _parse(text)
        if moment and start <= moment <= end:
            hours[moment.astimezone(zone).hour] += 1
    return {'days': days, 'hours': hours, 'date_only': date_only}


def get_headlines(store, query, now=None):
    """Saved headlines whose title contains the search text (case-insensitive), newest first."""
    _args, _int = _helpers()
    a = _args(query, {'q', 'days', 'limit'})
    q = a.get('q', '').strip()
    if not 2 <= len(q) <= 100:
        raise ValueError('Search for 2 to 100 characters')
    days = _int(a.get('days'), 'a window', 30, 1, 365)
    limit = _int(a.get('limit'), 'a limit', 50, 1, 200)
    since = (_now(now) - dt.timedelta(days=days)).date().isoformat()
    marks = ','.join('?' * len(NEWS_KINDS))
    rows = store.rows(f'SELECT id,symbol,kind,title,url,published_at,source FROM events WHERE kind IN ({marks}) AND occurs_at IS NULL '
                      f'AND published_at>=? AND instr(folio_casefold(title),?) ORDER BY published_at DESC LIMIT ?',
                      (*NEWS_KINDS, since, q.casefold(), limit + 1))
    return {'query': q, 'days': days, 'items': rows[:limit], 'has_more': len(rows) > limit}


def get_filings(store, query, now=None):
    """Saved SEC filings with the form type read from the saved title ("NVDA filed 8-K")."""
    _args, _int = _helpers()
    a = _args(query, {'days'})
    days = _int(a.get('days'), 'a window', 90, 1, 365)
    since = (_now(now) - dt.timedelta(days=days)).date().isoformat()
    items = []
    for row in store.rows("SELECT id,symbol,title,url,published_at,source FROM events WHERE kind='filing' AND published_at>=? ORDER BY published_at DESC LIMIT 2000", (since,)):
        match = re.search(r'\bfiled\s+(\S.*)$', row['title'])
        items.append({**row, 'form': match.group(1).strip()[:40] if match else 'Other'})
    forms = {}
    for item in items:
        forms[item['form']] = forms.get(item['form'], 0) + 1
    return {'days': days, 'items': items, 'forms': [{'form': f, 'count': n} for f, n in sorted(forms.items(), key=lambda p: (-p[1], p[0]))]}


def get_report_runs(store, query):
    _args, _int = _helpers()
    a = _args(query, {'limit'})
    limit = _int(a.get('limit'), 'a limit', 60, 1, 200)
    if not _has_table(store, 'report_runs'):
        return {'runs': []}
    runs = []
    for row in store.rows('SELECT id,schedule_id,created_at,status,body FROM report_runs ORDER BY created_at DESC LIMIT ?', (limit,)):
        body = _body(row['body'])
        runs.append({'id': row['id'], 'schedule_id': row['schedule_id'], 'created_at': row['created_at'], 'status': row['status'],
                     'title': str(body.get('title') or row['schedule_id']), 'evidence_count': len(body.get('evidence') or [])})
    return {'runs': runs}


def _body(text):
    try:
        body = json.loads(text)
    except (TypeError, ValueError):
        return {}
    return body if isinstance(body, dict) else {}


def _evidence_map(body):
    out = {}
    for item in body.get('evidence') or []:
        if isinstance(item, dict) and item.get('id'):
            out[str(item['id'])] = {'id': str(item['id']), 'title': str(item.get('title') or ''), 'source': str(item.get('source') or ''),
                                     'url': str(item.get('url') or ''), 'symbol': str(item.get('symbol') or '')}
    return out


def _text_list(body, key):
    return [str(x) for x in body.get(key) or [] if isinstance(x, (str, int, float))]


def diff_runs(older, newer):
    """What changed between two saved report bodies: sources added/removed, observation and gap lines added/removed."""
    old_ev, new_ev = _evidence_map(older), _evidence_map(newer)
    result = {'added_sources': [new_ev[k] for k in new_ev if k not in old_ev],
              'removed_sources': [old_ev[k] for k in old_ev if k not in new_ev],
              'kept_sources': sum(1 for k in new_ev if k in old_ev)}
    for key in ('observations', 'gaps'):
        before, after = _text_list(older, key), _text_list(newer, key)
        result[key] = {'added': [x for x in after if x not in before], 'removed': [x for x in before if x not in after]}
    return result


def get_report_diff(store, query):
    _args, _ = _helpers()
    a = _args(query, {'a', 'b'})
    ids = [a.get('a', '').strip(), a.get('b', '').strip()]
    if not all(0 < len(i) <= 200 for i in ids) or ids[0] == ids[1]:
        raise ValueError('Choose two different saved reports')
    if not _has_table(store, 'report_runs'):
        raise ValueError('That saved report was not found')
    rows = {r['id']: r for r in store.rows('SELECT id,created_at,body FROM report_runs WHERE id IN (?,?)', ids)}
    if len(rows) != 2:
        raise ValueError('That saved report was not found')
    older, newer = sorted(rows.values(), key=lambda r: r['created_at'])
    return {'older': {'id': older['id'], 'created_at': older['created_at']}, 'newer': {'id': newer['id'], 'created_at': newer['created_at']},
            **diff_runs(_body(older['body']), _body(newer['body']))}


def mentioned_tickers(text):
    return {m.group(1) for pattern in (CASHTAG, EXCHANGE_TICKER) for m in pattern.finditer(text or '')}


def get_untracked_tickers(store, query, now=None):
    """Explicit tickers ($ABC or "(NYSE: ABC)") in saved news that are not in the company list at all."""
    _args, _int = _helpers()
    a = _args(query, {'days'})
    days = _int(a.get('days'), 'a window', 14, 1, 90)
    since = (_now(now) - dt.timedelta(days=days)).date().isoformat()
    known = {r['symbol'] for r in store.rows('SELECT symbol FROM instruments')}
    found = {}
    for row in _news_rows(store, since):
        if str(row['published_at']) < since:
            continue
        for symbol in mentioned_tickers(row['title'] + ' ' + (row['summary'] or '')):
            if symbol in known:
                continue
            hit = found.setdefault(symbol, {'symbol': symbol, 'count': 0, 'example': row['title'], 'example_url': row['url'], 'published_at': row['published_at']})
            hit['count'] += 1
    tickers = sorted(found.values(), key=lambda r: (-r['count'], r['symbol']))
    return {'days': days, 'tickers': tickers[:50]}


def get_groups(store, query):
    """Watchlist groups with their active companies; companies in no group are listed apart."""
    _helpers()[0](query, set())
    groups, ungrouped = {}, []
    for row in store.rows("SELECT symbol,name,groups_json FROM instruments WHERE status='watching' ORDER BY symbol"):
        try:
            names = [g for g in json.loads(row['groups_json'] or '[]') if isinstance(g, str) and g.strip()]
        except ValueError:
            names = []
        if not names:
            ungrouped.append(row['symbol'])
        for g in names:
            groups.setdefault(g, []).append(row['symbol'])
    return {'groups': [{'name': g, 'symbols': s} for g, s in sorted(groups.items(), key=lambda p: (-len(p[1]), p[0].casefold()))],
            'ungrouped': ungrouped}


def get_notes_coverage(store, query):
    """Confirmed active companies with no saved Folio note, held positions first."""
    _helpers()[0](query, set())
    noted = {r['symbol'] for r in store.rows("SELECT symbol FROM ticker_notes WHERE trim(note)!='' OR tags_json!='[]'")} if _has_table(store, 'ticker_notes') else set()
    held = {r['symbol'] for r in store.rows('SELECT symbol FROM positions WHERE quantity>0')}
    rows = store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching' ORDER BY symbol")
    missing = [{'symbol': r['symbol'], 'name': r['name'], 'held': r['symbol'] in held} for r in rows if r['symbol'] not in noted]
    missing.sort(key=lambda r: (not r['held'], r['symbol']))
    return {'watched': len(rows), 'missing': missing}


def get_diary(store, query):
    _helpers()[0](query, set())
    if not _has_table(store, 'diary'):
        return {'entries': []}
    return {'entries': store.rows('SELECT id,symbol,body,created_at FROM diary ORDER BY created_at DESC LIMIT 1000')}


def get_upcoming(store, query, now=None):
    """Saved dated events (earnings, macro, company dates) from yesterday through the window."""
    _args, _int = _helpers()
    a = _args(query, {'days'})
    days = _int(a.get('days'), 'a window', 14, 1, 120)
    moment = _now(now)
    start = (moment - dt.timedelta(days=1)).date().isoformat()
    end = (moment + dt.timedelta(days=days + 1)).date().isoformat()
    held = {r['symbol'] for r in store.rows('SELECT symbol FROM positions WHERE quantity>0')}
    rows = store.rows('SELECT id,symbol,kind,title,url,published_at,occurs_at,source,summary FROM events WHERE occurs_at IS NOT NULL '
                      'AND occurs_at>=? AND occurs_at<? ORDER BY occurs_at LIMIT 1000', (start, end))
    return {'days': days, 'events': [{**r, 'held': r['symbol'] in held} for r in rows]}


def get_earnings(store, query, now=None):
    """Saved earnings dates for held and watched companies: the next upcoming one and up to eight past ones each."""
    _helpers()[0](query, set())
    today = _now(now).date().isoformat()
    held = {r['symbol'] for r in store.rows('SELECT symbol FROM positions WHERE quantity>0')}
    watched = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE status='watching'")}
    by_symbol = {}
    for row in store.rows("SELECT id,symbol,title,url,occurs_at,source FROM events WHERE kind='earnings' AND occurs_at IS NOT NULL ORDER BY occurs_at"):
        if row['symbol'] in watched:
            by_symbol.setdefault(row['symbol'], []).append(row)
    companies = []
    for symbol, rows in by_symbol.items():
        # Compare by date prefix so a date-only row for today still counts as upcoming.
        upcoming = [r for r in rows if r['occurs_at'][:10] >= today]
        past = [r for r in rows if r['occurs_at'][:10] < today]
        companies.append({'symbol': symbol, 'name': watched[symbol], 'held': symbol in held,
                          'next': upcoming[0] if upcoming else None, 'past': list(reversed(past))[:8]})
    companies.sort(key=lambda c: (not c['held'], c['next'] is None, (c['next'] or {}).get('occurs_at') or '', c['symbol']))
    return {'companies': companies, 'without_dates': sorted(s for s in held if s in watched and s not in by_symbol)}


GET_ROUTES = {
    '/api/b5/news-daily': get_news_daily,
    '/api/b5/news-hours': get_news_hours,
    '/api/b5/headlines': get_headlines,
    '/api/b5/filings': get_filings,
    '/api/b5/report-runs': get_report_runs,
    '/api/b5/report-diff': get_report_diff,
    '/api/b5/untracked-tickers': get_untracked_tickers,
    '/api/b5/groups': get_groups,
    '/api/b5/notes-coverage': get_notes_coverage,
    '/api/b5/diary': get_diary,
    '/api/b5/upcoming': get_upcoming,
    '/api/b5/earnings': get_earnings,
}
