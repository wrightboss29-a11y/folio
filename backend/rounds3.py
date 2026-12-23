"""Read-only round-3 summaries: per-symbol returns, normalized comparison, upcoming holding events."""
import datetime as dt
from zoneinfo import ZoneInfo

from .event_dates import date_only_event_day, is_date_only_event
from .store import parse_time

BARS_BACK = {'1w': 5, '1m': 21, '3m': 63, '1y': 252}
# Calendar days the base bar may lie behind the last one; a gap in saved history beyond this means not enough history.
MAX_SPAN = {5: 10, 21: 35, 63: 100, 252: 380}


def _pct(last, base):
    return (last / base - 1) * 100 if base else None


def base_close(closes, n):
    """Close n bars before the last, or None when there are too few bars or a gap makes the window span too long."""
    if len(closes) <= n:return None
    base = closes[-1 - n]
    if dt.date.fromisoformat(closes[-1]['date'][:10]) - dt.date.fromisoformat(base['date'][:10]) > dt.timedelta(days=MAX_SPAN[n]):return None
    return base['close']


def _closes(store, symbol):
    return [b for b in store.bars(symbol) if b['close'] is not None]


def returns(store, symbol):
    """Percentage points from saved daily closes; any window without enough saved bars is null."""
    closes = _closes(store, symbol)
    out = {'symbol': symbol, 'as_of': None, 'last': None, 'returns': dict.fromkeys(['1w', '1m', '3m', 'ytd', '1y'])}
    if not closes:return out
    last = closes[-1]
    out['as_of'], out['last'] = last['date'], last['close']
    for key, n in BARS_BACK.items():
        out['returns'][key] = _pct(last['close'], base_close(closes, n))
    prior = [b for b in closes if b['date'][:4] < last['date'][:4]]
    if prior and prior[-1]['date'] >= f"{int(last['date'][:4]) - 1}-12-15":  # base must be a late-December close
        out['returns']['ytd'] = _pct(last['close'], prior[-1]['close'])
    return out


def compare(store, symbols, days):
    """Each symbol indexed to 100 at its own first saved close in the window; gaps stay gaps."""
    data = {s: _closes(store, s) for s in symbols}
    ends = [c[-1]['date'] for c in data.values() if c]
    # Window ends at the newest saved bar among the symbols, so a stale feed still lines up.
    start = (dt.date.fromisoformat(max(ends)) - dt.timedelta(days=days)).isoformat() if ends else ''
    series = []
    for s, closes in data.items():
        window = [b for b in closes if b['date'] > start]
        base = window[0]['close'] if window else None
        series.append({'symbol': s, 'points': [{'date': b['date'], 'value': b['close'] / base * 100} for b in window] if base else []})
    return {'days': days, 'series': series}


def dated_events(store, first, last, symbols=None):
    """Dated events whose stored occurs_at text falls within two days of [first, last].
    The stored offset can be anything from -14h to +14h, so the margin keeps every event the caller's own time-zone check may accept,
    while the indexed range read skips the years of past events."""
    low, high = (first - dt.timedelta(days=2)).isoformat(), (last + dt.timedelta(days=3)).isoformat()
    sql, args = 'SELECT * FROM events WHERE occurs_at>=? AND occurs_at<?', [low, high]
    if symbols is not None:
        if not symbols:return []
        sql += ' AND symbol IN (%s)' % ','.join('?' * len(symbols));args += list(symbols)
    return store.rows(sql + ' ORDER BY occurs_at,id', args)


def upcoming(store, days, today=None):
    """Saved events for current holdings from today through today+days-1, in the settings timezone."""
    zone = ZoneInfo(store.settings()['timezone'])
    start = today or dt.datetime.now(zone).date()
    end = start + dt.timedelta(days=days - 1)
    held = {r['symbol'] for r in store.rows('SELECT symbol FROM positions WHERE quantity>0')}
    items = []
    for e in dated_events(store, start, end, sorted(held)):
        try:
            day = date_only_event_day(e, zone.key) if is_date_only_event(e) else parse_time(e['occurs_at']).astimezone(zone).date()
        except (ValueError, TypeError, KeyError):continue
        if start <= day <= end:items.append({'date': day.isoformat(), 'symbol': e['symbol'], 'title': e['title'], 'kind': e['kind']})
    items.sort(key=lambda i: i['date'])
    return {'days': days, 'items': items}
