"""Read-only: how each held position's saved daily closes moved with SPY's (GET /api/portfolio/sensitivity)."""
import datetime as dt
import math
import statistics

from .price_volatility import one_session

BENCHMARK = 'SPY'
MIN_PAIRS = 60


def _prev(closes):
    """date -> (previous saved date, return since it), oldest first."""
    dates = sorted(closes)
    return {d: (p, closes[d] / closes[p] - 1) for p, d in zip(dates, dates[1:])}


def pairs(holding, spy, sessions=None):
    """Daily returns on dates where both moved from the same earlier saved date, one session back (sessions: sorted saved dates of all symbols)."""
    sessions = sessions if sessions is not None else sorted(spy.keys() | holding.keys())
    h, s = _prev(holding), _prev(spy)
    out = []
    for d in sorted(h.keys() & s.keys()):
        p = h[d][0]
        if p == s[d][0] and one_session(p, d, sessions):
            out.append((h[d][1], s[d][1]))
    return out


def beta_corr(rets):
    """(beta, correlation) from (holding, SPY) return pairs; None when there are too few or either side never moves."""
    if len(rets) < MIN_PAIRS:
        return None, None
    x, y = [r[0] for r in rets], [r[1] for r in rets]
    vy = statistics.variance(y)
    if vy == 0:
        return None, None
    beta = statistics.covariance(x, y) / vy
    return beta, statistics.correlation(x, y) if statistics.variance(x) > 0 else None


def get_sensitivity(store, query):
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    days = _int(_args(query, {'days'}).get('days'), 'a number of days', 365, 60, 730)
    note = ("Closes are as your price source adjusted them (Alpaca adjusts for dividends and splits; Massive for splits only). Returns are taken only between "
            "consecutive sessions where both the holding and SPY have a saved close, and pairs more than 4 calendar days apart, or with another saved session date in between, are skipped. Beta is how much "
            "the holding's daily close moved, in %, on average for each 1% move in SPY over these sessions. It describes the past only; it is not a forecast.")
    out = {'benchmark': BENCHMARK, 'days': days, 'as_of': None, 'rows': [], 'note': note}
    held = store.rows('SELECT p.symbol, COALESCE(i.name, p.symbol) AS name FROM positions p LEFT JOIN instruments i ON i.symbol=p.symbol WHERE p.quantity>0')
    if not held:
        out['reason'] = 'no_holdings'
        return out
    as_of = store.rows('SELECT MAX(date) AS d FROM bars WHERE symbol=? AND close>0', (BENCHMARK,))[0]['d']
    if not as_of:
        out['reason'] = 'no_benchmark'
        return out
    start = (dt.date.fromisoformat(as_of) - dt.timedelta(days=days)).isoformat()
    symbols = [BENCHMARK] + [r['symbol'] for r in held]
    closes = {s: {} for s in symbols}
    for r in store.rows(f"SELECT symbol,date,close FROM bars WHERE date>=? AND symbol IN ({','.join('?' for _ in symbols)})", (start, *symbols)):
        if isinstance(r['close'], (int, float)) and math.isfinite(r['close']) and r['close'] > 0:
            closes[r['symbol']][r['date']] = r['close']
    out['as_of'] = as_of
    sessions = [r['date'] for r in store.rows('SELECT DISTINCT date FROM bars WHERE date>=? ORDER BY date', (start,))]
    for r in held:
        own = closes[r['symbol']]
        rets = pairs(own, closes[BENCHMARK], sessions)
        beta, corr = beta_corr(rets)
        out['rows'].append({'symbol': r['symbol'], 'name': r['name'], 'pairs': len(rets), 'beta': beta, 'correlation': corr,
                            'first_date': min(own) if own else None, 'last_date': max(own) if own else None})
    out['rows'].sort(key=lambda r: (r['beta'] is None, -(r['beta'] or 0), r['symbol']))
    return out


GET_ROUTES = {'/api/portfolio/sensitivity': get_sensitivity}
