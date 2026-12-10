"""Read-only: how each held position's saved daily closes split into up and down sessions over a window (GET /api/portfolio/up-down)."""
import datetime as dt
import math

from .price_volatility import one_session


def split(closes, sessions):
    """Counts and average % moves between back-to-back sessions. closes: [(date, close)] oldest first; sessions: sorted saved dates of all symbols."""
    ups, downs, flat = [], [], 0
    best = worst = None
    for (p, a), (d, b) in zip(closes, closes[1:]):
        if not one_session(p, d, sessions):
            continue
        pct = (b / a - 1) * 100
        if pct > 0:
            ups.append(pct)
        elif pct < 0:
            downs.append(pct)
        else:
            flat += 1
        if best is None or pct > best[0]:
            best = (pct, d)
        if worst is None or pct < worst[0]:
            worst = (pct, d)
    avg = lambda xs: sum(xs) / len(xs) if xs else None
    return {'up': len(ups), 'down': len(downs), 'flat': flat, 'avg_up_pct': avg(ups), 'avg_down_pct': avg(downs),
            'best_pct': best and best[0], 'best_date': best and best[1], 'worst_pct': worst and worst[0], 'worst_date': worst and worst[1]}


def get_up_down(store, query):
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    days = _int(_args(query, {'days'}).get('days'), 'a number of days', 365, 30, 730)
    note = ("Counts changes between back-to-back saved sessions only (no other saved session date in between, at most 4 calendar days apart); "
            "a change across a missing close is skipped, nothing is filled in. Closes are as your price source adjusted them. It describes the past only.")
    out = {'days': days, 'as_of': None, 'rows': [], 'note': note}
    held = store.rows('SELECT p.symbol, COALESCE(i.name, p.symbol) AS name FROM positions p LEFT JOIN instruments i ON i.symbol=p.symbol WHERE p.quantity>0')
    if not held:
        out['reason'] = 'no_holdings'
        return out
    as_of = store.rows('SELECT MAX(date) AS d FROM bars')[0]['d']
    if not as_of:
        out['reason'] = 'no_prices'
        return out
    start = (dt.date.fromisoformat(as_of) - dt.timedelta(days=days)).isoformat()
    sessions = [r['date'] for r in store.rows('SELECT DISTINCT date FROM bars WHERE date>=? ORDER BY date', (start,))]
    symbols = [r['symbol'] for r in held]
    closes = {s: [] for s in symbols}
    for r in store.rows(f"SELECT symbol,date,close FROM bars WHERE date>=? AND symbol IN ({','.join('?' for _ in symbols)}) ORDER BY symbol,date", (start, *symbols)):
        if isinstance(r['close'], (int, float)) and math.isfinite(r['close']) and r['close'] > 0:
            closes[r['symbol']].append((r['date'], r['close']))
    out['as_of'] = as_of
    for r in held:
        row = split(closes[r['symbol']], sessions)
        own = closes[r['symbol']]
        out['rows'].append({'symbol': r['symbol'], 'name': r['name'], 'last_date': own[-1][0] if own else None, **row})
    out['rows'].sort(key=lambda r: r['symbol'])
    return out


GET_ROUTES = {'/api/portfolio/up-down': get_up_down}
