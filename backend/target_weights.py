"""Target weights and how far your holdings sit from them (GET/POST /api/portfolio/target-weights).

Your own target share of the stock holdings you entered in Folio, per ticker, in a table separate from the maximum-weight alerts
(portfolio_weight_limits, untouched). The panel only reports where each weight is against its target, in percentage points. It never
works out what to do about it: no amounts, no actions. Cash, options and assets not entered in Folio are outside the weights."""
import math

TABLE = '''CREATE TABLE IF NOT EXISTS portfolio_target_weights(symbol TEXT PRIMARY KEY REFERENCES instruments(symbol),target_pct REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)'''
TOTAL_TOLERANCE = 0.01


def ensure_table(store):
    with store.db() as c:
        c.execute(TABLE)


def save(store, data):
    from .store import finite, now
    if not isinstance(data, dict) or set(data) - {'symbol', 'target_pct', 'note'}:
        raise ValueError('Use a ticker, a target weight and an optional note')
    symbol = str(data.get('symbol') or '').strip().upper()
    target = finite(data.get('target_pct'), 'target weight', 0.1)
    if target > 100:
        raise ValueError('A target weight cannot exceed 100 percent')
    note = data.get('note', '')
    if not isinstance(note, str) or len(note) > 300:
        raise ValueError('The note must be under 300 characters')
    ensure_table(store)
    stamp = now()
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        inst = c.execute('SELECT verified,status FROM instruments WHERE symbol=?', (symbol,)).fetchone()
        if not inst or not inst['verified'] or inst['status'] != 'watching':
            raise ValueError('Choose a confirmed active company')
        others = c.execute('SELECT COALESCE(SUM(target_pct),0) s FROM portfolio_target_weights WHERE symbol!=?', (symbol,)).fetchone()['s']
        if others + target > 100 + TOTAL_TOLERANCE:
            raise ValueError(f'Your targets would add up to {others + target:.1f}%, which is more than 100%')
        c.execute('''INSERT INTO portfolio_target_weights(symbol,target_pct,note,created_at,updated_at) VALUES(?,?,?,?,?)
            ON CONFLICT(symbol) DO UPDATE SET target_pct=excluded.target_pct,note=excluded.note,updated_at=excluded.updated_at''', (symbol, target, note.strip(), stamp, stamp))
    return symbol


def delete(store, symbol):
    ensure_table(store)
    with store.db() as c:
        c.execute('DELETE FROM portfolio_target_weights WHERE symbol=?', (str(symbol or '').strip().upper(),))


def get_drift(store, query):
    from .insights import _args
    _args(query, set())
    ensure_table(store)
    targets = {r['symbol']: r for r in store.rows('SELECT symbol,target_pct,note FROM portfolio_target_weights')}
    out = {'targets_total': sum(t['target_pct'] for t in targets.values()), 'rows': [], 'price_dates': [], 'targets': [dict(t) for t in targets.values()],
           'note': 'Weights are each holding\'s share of the value of the stock holdings you entered, at its newest saved close. Cash, options and anything not entered in Folio are left out. This shows distance from your own targets, not what to do about it.'}
    held = {r['symbol']: r['quantity'] for r in store.rows('SELECT p.symbol,p.quantity FROM positions p JOIN instruments i ON i.symbol=p.symbol WHERE p.quantity>0 AND i.verified=1 AND i.status=?', ('watching',))}
    if not targets:
        out['reason'] = 'no_targets'
        return out
    if not held:
        out['reason'] = 'no_positions'
        return out
    latest = {}
    for s in held:
        r = store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0 ORDER BY date DESC LIMIT 1', (s,))
        if not r:
            out['reason'] = 'incomplete_prices'
            out['missing'] = sorted(x for x in held if not store.rows('SELECT 1 FROM bars WHERE symbol=? AND close>0 LIMIT 1', (x,)))
            return out
        latest[s] = r[0]
    values = {s: held[s] * latest[s]['close'] for s in held}
    total = sum(values.values())
    if not math.isfinite(total) or total <= 0:
        out['reason'] = 'invalid_valuation'
        return out
    out['price_dates'] = sorted({v['date'] for v in latest.values()})
    for s in sorted(set(held) | set(targets)):
        w = values.get(s, 0.0) / total * 100
        t = targets[s]['target_pct'] if s in targets else None
        out['rows'].append({'symbol': s, 'weight_pct': w, 'target_pct': t, 'drift_pts': None if t is None else w - t, 'held': s in held})
    out['rows'].sort(key=lambda r: (r['drift_pts'] is None, -abs(r['drift_pts'] or 0), r['symbol']))
    return out


GET_ROUTES = {'/api/portfolio/target-weights': get_drift}
