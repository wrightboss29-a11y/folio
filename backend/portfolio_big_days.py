"""Read-only: the biggest day-to-day changes in the value of today's holdings over saved closes (GET /api/portfolio/big-days)."""
from .price_volatility import one_session

BENCHMARK = 'SPY'
COUNT = 5


def day_moves(points, spy, sessions):
    """Moves between back-to-back sessions where both values are known. A gap (value None, or a saved session date missing in between) is never bridged."""
    out = []
    for p, d in zip(points, points[1:]):
        if p['value'] is None or d['value'] is None or p['value'] <= 0:
            continue
        if not one_session(p['date'], d['date'], sessions):
            continue
        s0, s1 = spy.get(p['date']), spy.get(d['date'])
        out.append({'date': d['date'], 'from': p['date'], 'pct': (d['value'] / p['value'] - 1) * 100,
                    'spy_pct': (s1 / s0 - 1) * 100 if s0 and s1 else None})
    return out


def get_big_days(store, query):
    from .insights import _args, _int, portfolio_history  # imported here: insights imports this module for its route table
    days = _int(_args(query, {'days'}).get('days'), 'a number of days', 365, 30, 730)
    note = ("Uses the quantities held now with each date's saved daily close, as your price source adjusted it, so it is not a record of past performance. "
            "A change counts only between back-to-back sessions (no other saved session date in between, at most 4 calendar days apart) where every holding has a close. "
            "SPY is shown for the same two dates when both of its closes are saved.")
    history = portfolio_history(store, f'days={days}')
    spy = {r['date']: r['close'] for r in store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0', (BENCHMARK,))}
    sessions = [r['date'] for r in store.rows('SELECT DISTINCT date FROM bars ORDER BY date')]
    moves = day_moves(history['points'], spy, sessions)
    out = {'days': days, 'benchmark': BENCHMARK, 'sessions': len(moves), 'start': moves[0]['from'] if moves else None,
           'end': moves[-1]['date'] if moves else None, 'rises': [], 'falls': [], 'note': note}
    if not moves:
        held = store.rows('SELECT 1 FROM positions WHERE quantity>0 LIMIT 1')
        out['reason'] = 'no_holdings' if not held else 'too_few_dates'
        return out
    out['rises'] = sorted((m for m in moves if m['pct'] > 0), key=lambda m: (-m['pct'], m['date']))[:COUNT]
    out['falls'] = sorted((m for m in moves if m['pct'] < 0), key=lambda m: (m['pct'], m['date']))[:COUNT]
    return out


GET_ROUTES = {'/api/portfolio/big-days': get_big_days}
