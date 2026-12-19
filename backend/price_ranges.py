"""Read-only wide sessions: the latest saved session's high-to-low range against the company's own recent average (GET /api/ranges).

Ranges come from saved daily highs and lows as the source recorded them; bars without a real recorded range are skipped, nothing is filled in."""
import datetime as dt
import math
from itertools import groupby

STALE_DAYS = 4  # a series one session behind (symbols refresh one at a time) is still listed, with its own date
LOOKBACK = 20  # earlier sessions the average is taken over
MIN_EARLIER = 15  # valid earlier sessions needed for a fair average


def _range_pct(b):
    """(high - low) / close * 100, or None when the bar has no real recorded range."""
    h, lo, c, o = b['high'], b['low'], b['close'], b['open']
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in (h, lo, c)) or h < lo:
        return None
    if o == h == lo == c:  # put_bars fills a missing open/high/low with close: no intraday range recorded
        return None
    return (h - lo) / c * 100


def get_ranges(store, query):
    """Per watched company, how wide its latest saved session was (high to low, % of close) compared with its average over up to 20 earlier saved sessions."""
    from .insights import _args, _int  # imported here: insights imports route modules for its route table
    limit = _int(_args(query, {'limit'}).get('limit'), 'a limit', 10, 1, 50)
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    bars = store.rows('SELECT symbol,date,open,high,low,close FROM (SELECT *,ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) n FROM bars) WHERE n<=? ORDER BY symbol,date DESC', (LOOKBACK + 1,))
    bars = [b for b in bars if b['symbol'] in names]
    as_of = max((b['date'] for b in bars), default=None)
    out = []
    for symbol, rows in groupby(bars, key=lambda b: b['symbol']):
        last, *earlier = rows
        if (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(last['date'])).days > STALE_DAYS:
            continue
        now = _range_pct(last)
        past = [p for p in map(_range_pct, earlier) if p is not None]
        if now is None or len(past) < MIN_EARLIER:
            continue
        avg = sum(past) / len(past)
        if avg == 0 or now <= avg:
            continue  # only sessions wider than their own average are listed
        out.append({'symbol': symbol, 'name': names[symbol], 'date': last['date'], 'range_pct': now, 'avg_range_pct': avg,
                    'ratio': now / avg, 'sessions': len(past), 'high': last['high'], 'low': last['low'], 'close': last['close']})
    out.sort(key=lambda r: (-r['ratio'], r['symbol']))
    return {'as_of': as_of, 'rows': out[:limit]}


GET_ROUTES = {'/api/ranges': get_ranges}
