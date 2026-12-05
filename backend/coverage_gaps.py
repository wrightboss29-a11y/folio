"""Coverage gaps: tracked companies with no recent saved news or filings. A gap list, not a signal."""
from __future__ import annotations

import datetime as dt

# Saved news, issuer releases (occurs_at NULL) and SEC filings. Calendar rows (earnings, macro) are excluded.
ITEM_KINDS = ('news', 'company', 'filing')
DAY = 86400


def _parse(value):
    try:
        moment = dt.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def get_quiet(store, query, now=None):
    raw = (query or {}).get('days', ['14'])
    if len(raw) != 1 or not str(raw[0]).strip().isdigit() or not 1 <= int(raw[0]) <= 365:
        raise ValueError('Invalid coverage window')
    days = int(raw[0])
    now = now or dt.datetime.now(dt.timezone.utc)
    newest = {}
    # shortcut: newest is found in Python because published_at mixes dates and ISO times; move to SQL if events grow large.
    marks = ','.join('?' * len(ITEM_KINDS))
    for row in store.rows(f"SELECT symbol,published_at FROM events WHERE kind IN ({marks}) AND occurs_at IS NULL", ITEM_KINDS):
        moment = _parse(row['published_at'])
        if moment and (row['symbol'] not in newest or moment > newest[row['symbol']]):
            newest[row['symbol']] = moment
    companies = []
    # Active alert mutes are not applied: a quiet feed is a coverage gap whether or not alerts are muted.
    for item in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'"):
        last = newest.get(item['symbol'])
        elapsed = (now - last).total_seconds() if last else None
        if last and elapsed <= days * DAY:
            continue
        companies.append({'symbol': item['symbol'], 'name': item['name'],
                          'last_at': last.isoformat() if last else None,
                          'days_since': max(0, int(elapsed // DAY)) if last else None})
    companies.sort(key=lambda c: (c['last_at'] is not None, c['last_at'] or '', c['symbol']))
    return {'days': days, 'companies': companies}


GET_ROUTES = {'/api/coverage/quiet': get_quiet}
