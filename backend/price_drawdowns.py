"""Read-only deepest peak-to-trough falls over the last year of saved daily closes (GET /api/drawdowns)."""
import math
from itertools import groupby

MIN_BARS = 60  # a short series says little about a year


def get_drawdowns(store, query):
    """Per watched company, the largest fall from a saved close to a later, lower one in the last year, plus where it stands against the year's high.
    Only companies whose newest bar is the newest bar of all are listed, so a stale series is never shown as current."""
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    limit = _int(_args(query, {'limit'}).get('limit'), 'a limit', 10, 1, 50)
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    bars = store.rows("SELECT symbol,date,close FROM bars WHERE date>=date((SELECT MAX(date) FROM bars),'-1 year') ORDER BY symbol,date")
    bars = [b for b in bars if b['symbol'] in names]
    as_of = max((b['date'] for b in bars), default=None)
    out = []
    for symbol, rows in groupby(bars, key=lambda b: b['symbol']):
        rows = [r for r in rows if isinstance(r['close'], (int, float)) and math.isfinite(r['close']) and r['close'] > 0]
        if len(rows) < MIN_BARS or rows[-1]['date'] != as_of:
            continue
        peak = rows[0]
        worst = (0.0, rows[0], rows[0])  # (fall as a fraction, peak bar, trough bar)
        for r in rows:
            if r['close'] > peak['close']:
                peak = r
            fall = r['close'] / peak['close'] - 1
            if fall < worst[0]:
                worst = (fall, peak, r)
        high = max(r['close'] for r in rows)
        fall, p, t = worst
        out.append({'symbol': symbol, 'name': names[symbol], 'max_pct': fall * 100, 'peak_date': p['date'], 'peak_close': p['close'],
                    'trough_date': t['date'], 'trough_close': t['close'], 'from_high_pct': (rows[-1]['close'] / high - 1) * 100, 'bars': len(rows)})
    out.sort(key=lambda r: (r['max_pct'], r['symbol']))
    return {'as_of': as_of, 'rows': out[:limit]}


GET_ROUTES = {'/api/drawdowns': get_drawdowns}
