"""Read-only: the biggest day-to-day changes in the value of today's holdings over saved closes (GET /api/portfolio/big-days)."""
import datetime as dt

BENCHMARK = 'SPY'
MAX_GAP_DAYS = 4  # a longer gap between saved sessions is not one day's move
COUNT = 5


def day_moves(points, spy):
    """Moves between consecutive listed dates where both values are known and at most MAX_GAP_DAYS apart. A gap (value None) is never bridged."""
    out = []
    for p, d in zip(points, points[1:]):
        if p['value'] is None or d['value'] is None or p['value'] <= 0:
            continue
        if (dt.date.fromisoformat(d['date']) - dt.date.fromisoformat(p['date'])).days > MAX_GAP_DAYS:
            continue
        s0, s1 = spy.get(p['date']), spy.get(d['date'])
        out.append({'date': d['date'], 'from': p['date'], 'pct': (d['value'] / p['value'] - 1) * 100,
                    'spy_pct': (s1 / s0 - 1) * 100 if s0 and s1 else None})
    return out


def get_big_days(store, query):
    from .insights import _args, _int, portfolio_history  # imported here: insights imports this module for its route table
    days = _int(_args(query, {'days'}).get('days'), 'a number of days', 365, 30, 730)
    note = ("Uses the quantities held now with each date's saved daily close, as your price source adjusted it, so it is not a record of past performance. "
            "A change counts only between consecutive saved sessions where every holding has a close, at most 4 calendar days apart. "
            "SPY is shown for the same two dates when both of its closes are saved.")
    history = portfolio_history(store, f'days={days}')
    spy = {r['date']: r['close'] for r in store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0', (BENCHMARK,))}
    moves = day_moves(history['points'], spy)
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
