"""Read-only: watched companies whose latest saved close is the highest or lowest of their recent saved closes (GET /api/extremes).

Counts saved sessions only: a session with no saved close is not filled in, so "highest in 60 sessions" means the highest of the last 60 saved closes."""
import datetime as dt
import math

WINDOWS = (250, 60, 20)  # longest first: each company is listed once, under the longest window its close tops
STALE_DAYS = 4  # a series one session behind (symbols refresh one at a time) is still listed, with its own date


def extreme(closes):
    """(kind, window, previous extreme, its date) for the latest of closes [(date, close)] oldest first, or None.
    The latest close must be strictly above (or below) every other close in the window."""
    *earlier, (_, last) = closes
    for n in WINDOWS:
        if len(earlier) < n - 1:
            continue
        window = earlier[-(n - 1):]
        hi = max(reversed(window), key=lambda x: x[1])  # ties: the latest date
        lo = min(reversed(window), key=lambda x: x[1])
        if last > hi[1]:
            return 'high', n, hi[1], hi[0]
        if last < lo[1]:
            return 'low', n, lo[1], lo[0]
    return None


def get_extremes(store, query):
    from .insights import _args, _int  # imported here: insights imports route modules for its route table
    limit = _int(_args(query, {'limit'}).get('limit'), 'a limit', 20, 1, 50)
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    out = {'as_of': None, 'windows': list(WINDOWS), 'rows': []}
    if not names:
        return out
    bars = store.rows(f"SELECT symbol,date,close FROM (SELECT symbol,date,close,ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) n FROM bars "
                      f"WHERE symbol IN ({','.join('?' for _ in names)}) AND close>0) WHERE n<=? ORDER BY symbol,date", (*names, WINDOWS[0]))
    series = {}
    for b in bars:
        if isinstance(b['close'], (int, float)) and math.isfinite(b['close']):
            series.setdefault(b['symbol'], []).append((b['date'], b['close']))
    out['as_of'] = as_of = max((s[-1][0] for s in series.values()), default=None)
    for symbol, closes in series.items():
        if len(closes) < WINDOWS[-1] or (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(closes[-1][0])).days > STALE_DAYS:
            continue
        hit = extreme(closes)
        if hit:
            kind, n, prev, prev_date = hit
            out['rows'].append({'symbol': symbol, 'name': names[symbol], 'date': closes[-1][0], 'close': closes[-1][1], 'kind': kind,
                                'sessions': n, 'prev_extreme': prev, 'prev_date': prev_date, 'first_date': closes[-n][0]})
    rows = sorted(out['rows'], key=lambda r: (-r['sessions'], r['symbol']))
    out['rows'] = [r for r in rows if r['kind'] == 'high'][:limit] + [r for r in rows if r['kind'] == 'low'][:limit]  # limit each, so lows are never crowded out
    return out


GET_ROUTES = {'/api/extremes': get_extremes}
