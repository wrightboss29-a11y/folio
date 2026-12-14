"""Read-only portfolio and alert summaries from data Folio already saves (GET /api/portfolio/b5, GET /api/alerts/b5).

Nothing here estimates a price or a dividend: a missing close, ledger row or timestamp is returned as null and shown as a dash."""
import datetime as dt
import statistics

from .store import UTC, now

DRIFT_DAYS = 30
ALERT_DAYS = 30
REPEAT_MIN = 3


def _cents(x):
    return None if x is None else round(x + 0.0, 2) + 0.0  # + 0.0 turns -0.0 into 0.0


def get_portfolio(store, query):
    from .insights import _args, market_today  # imported here: insights imports this module for its route table
    _args(query, set())
    month_now = market_today().isoformat()[:7]
    held = {r['symbol']: r for r in store.rows('SELECT symbol,quantity,avg_cost FROM positions WHERE quantity>0')}
    ledger = store.rows('SELECT a.symbol,a.action,a.fees,a.realized_pl,a.before_quantity,a.after_quantity,a.occurred_at,'
                        '(r.original_activity_id IS NOT NULL) AS reversed FROM portfolio_activity a '
                        'LEFT JOIN trade_reversals r ON r.original_activity_id=a.id ORDER BY a.occurred_at,a.rowid')
    history = store.rows('SELECT symbol,changed_at,before_quantity,after_quantity FROM position_change_history ORDER BY changed_at,id')
    symbols = sorted(set(held) | {r['symbol'] for r in ledger if r['realized_pl']})
    rows = {s: {'symbol': s, 'quantity': None, 'avg_cost': None, 'cost': None, 'last_close': None, 'last_date': None, 'value': None,
                'unrealized': None, 'realized': 0.0, 'fees': 0.0, 'buys': 0, 'sells': 0, 'first_held_at': None, 'first_held_source': None,
                'month_start_date': None, 'month_change': None, 'weight_now': None, 'weight_then': None} for s in symbols}
    for r in ledger:
        row = rows.get(r['symbol'])
        if not row:
            continue
        row['realized'] += r['realized_pl'] or 0.0  # a reversal row carries the negated realized P/L, so the sum nets it out
        if r['action'] in ('buy', 'sell') and not r['reversed']:
            row['fees'] += r['fees'] or 0.0
            row[r['action'] + 's'] += 1
        if r['symbol'] in held and r['before_quantity'] <= 0 < r['after_quantity']:
            row['first_held_at'], row['first_held_source'] = r['occurred_at'], 'ledger'
    for r in history:  # older holdings entered by hand before the ledger: fall back to the position change log
        row = rows.get(r['symbol'])
        if row and r['symbol'] in held and row['first_held_source'] != 'ledger' and not (r['before_quantity'] or 0) > 0 and (r['after_quantity'] or 0) > 0:
            row['first_held_at'], row['first_held_source'] = r['changed_at'], 'change_log'
    closes = {}
    if held:
        marks = ','.join('?' for _ in held)
        for r in store.rows(f'SELECT symbol,date,close FROM bars WHERE symbol IN ({marks}) AND close>0 ORDER BY date', tuple(held)):
            closes.setdefault(r['symbol'], {})[r['date']] = r['close']
    for s, p in held.items():
        row = rows[s]
        row.update(quantity=p['quantity'], avg_cost=p['avg_cost'], cost=_cents(p['quantity'] * p['avg_cost']))
        dates = sorted(closes.get(s, {}))
        if not dates:
            continue
        last = dates[-1]
        row.update(last_close=closes[s][last], last_date=last, value=_cents(p['quantity'] * closes[s][last]))
        row['unrealized'] = _cents(row['value'] - row['cost'])
        before = [d for d in dates if d < last[:7] + '-01']
        start = before[-1] if before else next(d for d in dates if d[:7] == last[:7])
        if start != last and last[:7] == month_now:  # only the current New York month; month of the holding's newest close, from the last close before it (or the first close in it)
            row['month_start_date'], row['month_change'] = start, _cents(p['quantity'] * (closes[s][last] - closes[s][start]))
    # Weight drift: today's quantities on the newest date every holding has a close, and on the first such date DRIFT_DAYS before it.
    complete = sorted(set.intersection(*(set(closes.get(s, {})) for s in held))) if held else []
    drift = {'days': DRIFT_DAYS, 'from': None, 'to': None}
    if len(complete) >= 2:
        to = complete[-1]
        floor = (dt.date.fromisoformat(to) - dt.timedelta(days=DRIFT_DAYS)).isoformat()
        frm = next(d for d in complete if d >= floor)
        if frm != to:
            drift.update({'from': frm, 'to': to})
            for key, d in (('weight_then', frm), ('weight_now', to)):
                total = sum(held[s]['quantity'] * closes[s][d] for s in held)
                for s in held:
                    rows[s][key] = held[s]['quantity'] * closes[s][d] / total * 100 if total > 0 else None
    for row in rows.values():
        row['realized'], row['fees'] = _cents(row['realized']), _cents(row['fees'])
    out = list(rows.values())
    priced = [r for r in out if r['value'] is not None]
    cash = store.rows('SELECT balance_after,occurred_at FROM portfolio_cash_activity ORDER BY rowid DESC LIMIT 1')
    return {'holdings': out, 'drift': drift,
            'totals': {'realized': _cents(sum(r['realized'] for r in out)), 'fees': _cents(sum(r['fees'] for r in out)),
                       'unrealized': _cents(sum(r['unrealized'] for r in priced)) if priced else None,
                       'value': _cents(sum(r['value'] for r in priced)) if priced else None,
                       'priced': len(priced), 'held': len(held),
                       'oldest_close': min((r['last_date'] for r in priced), default=None), 'newest_close': max((r['last_date'] for r in priced), default=None)},
            'cash': {'balance': _cents(cash[0]['balance_after']), 'as_of': cash[0]['occurred_at']} if cash else None,
            'note': 'Values use each holding\'s newest saved daily close, not a live quote. Realized P/L and fees come from trades recorded in Folio; '
                    'trades made before the ledger began are not counted. Dividends are not included.'}


def get_alerts(store, query):
    from .insights import _args
    _args(query, set())
    cutoff = (dt.datetime.now(UTC) - dt.timedelta(days=ALERT_DAYS)).isoformat()
    created = [r['created_at'] for r in store.rows('SELECT created_at FROM alerts WHERE created_at>=? ORDER BY created_at DESC LIMIT 5000', (cutoff,))]
    repeats = store.rows('SELECT symbol,kind,COUNT(*) AS count,MAX(created_at) AS latest_at FROM alerts WHERE created_at>=? AND symbol IS NOT NULL AND symbol<>\'\' '
                         'GROUP BY symbol,kind HAVING COUNT(*)>=? ORDER BY count DESC,latest_at DESC LIMIT 10', (cutoff, REPEAT_MIN))
    unread = store.rows('SELECT COUNT(*) AS count,MIN(created_at) AS oldest_at FROM alerts WHERE read_at IS NULL AND (snoozed_until IS NULL OR snoozed_until<=?)', (now(),))[0]
    minutes = []
    for r in store.rows('SELECT created_at,read_at FROM alerts WHERE read_at IS NOT NULL AND created_at>=?', (cutoff,)):
        try:
            gap = (dt.datetime.fromisoformat(r['read_at']) - dt.datetime.fromisoformat(r['created_at'])).total_seconds() / 60
        except (TypeError, ValueError):
            continue  # an unreadable timestamp is left out, not guessed
        if gap >= 0:
            minutes.append(gap)
    fired = {r['rule_id'] for r in store.rows('SELECT DISTINCT s.rule_id FROM alert_sources s JOIN alerts a ON a.id=s.alert_id WHERE a.created_at>=?', (cutoff,))}
    linked = bool(store.rows('SELECT 1 FROM alert_sources LIMIT 1'))
    quiet = [{'id': r['id'], 'text': store.rule_text(r)} for r in store.rows('SELECT * FROM rules WHERE enabled=1 ORDER BY kind,target') if r['id'] not in fired] if linked else None
    return {'days': ALERT_DAYS, 'created': created, 'repeats': repeats, 'unread': unread,
            'read_minutes': {'count': len(minutes), 'median': statistics.median(minutes) if minutes else None},
            'quiet_rules': quiet,
            'note': 'Counts saved alerts only. A rule shows as quiet when none of its alerts in the period were linked to it; '
                    'alerts raised before Folio recorded which rule fired are not linked.'}


GET_ROUTES = {'/api/portfolio/b5': get_portfolio, '/api/alerts/b5': get_alerts}
