"""Read-only opening gaps: the latest saved session's open against the previous saved close (GET /api/gaps)."""
import datetime as dt
import math
from itertools import groupby

from .price_volatility import one_session

STALE_DAYS = 4  # a series one session behind (symbols refresh one at a time) is still listed, with its own dates


def _ok(v):
    return isinstance(v, (int, float)) and math.isfinite(v) and v > 0


def get_gaps(store, query):
    """Per watched company, how far its latest saved session opened from the previous saved close, and how that session went from open to close."""
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    limit = _int(_args(query, {'limit'}).get('limit'), 'a limit', 10, 1, 50)
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    bars = store.rows('SELECT symbol,date,open,high,low,close,source FROM (SELECT *,ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) n FROM bars) WHERE n<=2 ORDER BY symbol,date DESC')
    bars = [b for b in bars if b['symbol'] in names]
    as_of = max((b['date'] for b in bars), default=None)
    # a gap across a missing session is not an opening gap: any symbol's saved date in between, or more than 4 days, rules it out
    sessions = [r['date'] for r in store.rows('SELECT DISTINCT date FROM bars WHERE date>=? ORDER BY date', ((dt.date.fromisoformat(as_of) - dt.timedelta(days=30)).isoformat(),))] if as_of else []
    out = []
    for symbol, rows in groupby(bars, key=lambda b: b['symbol']):
        rows = list(rows)
        if len(rows) < 2:
            continue
        last, prev = rows
        if (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(last['date'])).days > STALE_DAYS or not one_session(prev['date'], last['date'], sessions):
            continue
        o, c, pc = last['open'], last['close'], prev['close']
        if not (_ok(o) and _ok(c) and _ok(pc)):
            continue
        if o == c == last['high'] == last['low']:  # providers without an open save open=high=low=close: no real open recorded
            continue
        out.append({'symbol': symbol, 'name': names[symbol], 'gap_pct': (o / pc - 1) * 100, 'close_pct': (c / o - 1) * 100,
                    'prev_date': prev['date'], 'prev_close': pc, 'date': last['date'], 'open': o, 'close': c,
                    'source': last['source'] if last['source'] == prev['source'] else f"{prev['source']}, then {last['source']}"})  # e.g. Alpaca IEX-only vs full feed
    out.sort(key=lambda r: (-abs(r['gap_pct']), r['symbol']))
    return {'as_of': as_of, 'rows': out[:limit]}


GET_ROUTES = {'/api/gaps': get_gaps}
