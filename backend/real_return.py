"""Read-only: your own time-weighted and money-weighted return against SPY (GET /api/portfolio/real-return).

Built only from what Folio recorded itself: the trade log (portfolio_activity), the cash ledger (portfolio_cash_activity) and saved daily closes.
Value on a date = shares held at the end of that date x saved close + tracked cash. External money moves are deposits, withdrawals and
positions you opened (valued at that day's close); buys, sells, dividends, interest and fees stay inside the portfolio. A date where any held
name has no saved close is skipped and the sub-period spans it. Shares and cash are summed from each entry by its own date, and reversed manual
cash entries are left out. If a trade in the window has no matching cash entry, there is a manual adjustment, or cash goes negative, nothing is computed and the panel says why, because the figures would be wrong rather than rough."""
import datetime as dt

BENCHMARK = 'SPY'
EXTERNAL = {'deposit', 'withdrawal'}


def twr_pct(values, flows):
    """Chain-linked return. values: sorted [(date, end-of-day value incl. that day's flows)]; flows: {date: net money added, any date after the first}.
    A flow on a skipped date is added to the next valued date."""
    growth = 1.0
    for (d0, v0), (d1, v1) in zip(values, values[1:]):
        if v0 <= 0:
            return None
        growth *= (v1 - sum(f for fd, f in flows.items() if d0 < fd <= d1)) / v0
    return (growth - 1) * 100


def mwr_period_pct(values, flows):
    """Return over the whole span that matches the timing and size of your deposits and withdrawals (an internal rate of return, solved by bisection
    on the span's own rate). None when no sensible rate exists."""
    d0 = dt.date.fromisoformat(values[0][0])
    total = (dt.date.fromisoformat(values[-1][0]) - d0).days
    if total <= 0:
        return None
    t = lambda d: (dt.date.fromisoformat(d) - d0).days / total  # time as a share of the span, so the solved rate is already the span's return
    cfs = [(0.0, -values[0][1])] + [(t(d), -f) for d, f in sorted(flows.items()) if f] + [(1.0, values[-1][1])]
    npv = lambda r: sum(c / (1 + r) ** x for x, c in cfs)
    lo, hi = -0.99, 100.0  # a span return between -99% and +10000%
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if npv(lo) * npv(mid) > 0 else (lo, mid)
    return (lo + hi) / 2 * 100


def get_real_return(store, query):
    from .insights import _args  # imported here: insights imports route modules for its route table
    _args(query, set())
    out = {'start': None, 'end': None, 'sessions': 0, 'skipped_dates': 0, 'twr_pct': None, 'mwr_pct': None, 'spy_pct': None, 'deposits': 0.0, 'withdrawals': 0.0,
           'note': 'Time-weighted removes the effect of when you added or took out money; money-weighted includes it. Both use only entries recorded in Folio and saved closes, and are not advice.'}
    a, c = store.rows('SELECT started_at FROM portfolio_activity_state'), store.rows('SELECT started_at FROM portfolio_cash_state')
    if not a or not c:
        out['reason'] = 'no_ledger'
        return out
    begin = max(a[0]['started_at'], c[0]['started_at'])[:10]
    acts = store.rows('SELECT id,symbol,action,quantity,before_quantity,after_quantity,occurred_at,rowid FROM portfolio_activity ORDER BY occurred_at,rowid')
    cash = store.rows('SELECT id,kind,amount,related_activity_id,occurred_at,rowid FROM portfolio_cash_activity ORDER BY occurred_at,rowid')
    if not acts:
        out['reason'] = 'no_trades'
        return out
    linked = {x['related_activity_id'] for x in cash if x['related_activity_id']}
    undone = {r[k] for r in store.rows('SELECT original_id,reversal_id FROM portfolio_cash_reversals') for k in ('original_id', 'reversal_id')}
    cash = [x for x in cash if x['id'] not in undone]  # a reversed entry was a mistake: neither money in nor a loss
    if any(x['kind'] == 'adjustment' and not x['related_activity_id'] and x['occurred_at'][:10] >= begin for x in cash):
        out['reason'] = 'cash_adjustment_in_window'
        return out
    inside = [x for x in acts if x['occurred_at'][:10] >= begin]
    if any(x['action'] == 'adjustment' for x in inside):
        out['reason'] = 'adjustment_in_window'
        return out
    if any(x['action'] in ('buy', 'sell') and x['id'] not in linked for x in inside):
        out['reason'] = 'trade_without_cash'
        return out
    spy = {r['date']: r['close'] for r in store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0 AND date>=? ORDER BY date', (BENCHMARK, begin))}
    if len(spy) < 2:
        out['reason'] = 'no_benchmark'
        return out
    symbols = sorted({x['symbol'] for x in acts})
    close = {(r['symbol'], r['date']): r['close'] for r in store.rows(
        f"SELECT symbol,date,close FROM bars WHERE date>=? AND symbol IN ({','.join('?' for _ in symbols)})", (begin, *symbols))}
    flows = {}
    for x in cash:
        day = x['occurred_at'][:10]
        if x['kind'] in EXTERNAL and day >= begin:
            flows[day] = flows.get(day, 0.0) + x['amount']
            out['deposits' if x['amount'] > 0 else 'withdrawals'] += abs(x['amount'])
    values, skipped = [], 0
    for day in sorted(spy):
        qty = {}
        for x in acts:  # summed changes, so a backdated entry counts from its own date
            if x['occurred_at'][:10] <= day:
                qty[x['symbol']] = qty.get(x['symbol'], 0.0) + x['after_quantity'] - x['before_quantity']
        held = {s: q for s, q in qty.items() if q > 1e-9}
        balance = [x['amount'] for x in cash if x['occurred_at'][:10] <= day]
        if not balance and not held:
            continue
        if any((s, day) not in close for s in held):
            skipped += 1
            continue
        if sum(balance) < -0.005:
            out['reason'] = 'negative_cash'
            return out
        values.append((day, sum(q * close[s, day] for s, q in held.items()) + sum(balance)))
    while values and values[0][1] <= 0:
        values.pop(0)
    if len(values) < 2:
        out['reason'] = 'too_few_dates'
        return out
    first, last = values[0][0], values[-1][0]
    for x in inside:  # an opened position is money brought in on the first valued date at or after it
        opened = x['occurred_at'][:10]
        day = next((d for d, _ in values if d >= opened), None) if x['action'] == 'opening' else None
        if day is None or day == first:
            continue
        price = close.get((x['symbol'], day))
        if price is None:
            out['reason'] = 'opening_unpriced'
            return out
        flows[day] = flows.get(day, 0.0) + x['quantity'] * price
    flows = {d: f for d, f in flows.items() if first < d <= last and f}  # money in on the first date is already inside its value
    out.update(start=first, end=last, sessions=len(values), skipped_dates=skipped, twr_pct=twr_pct(values, flows), mwr_pct=mwr_period_pct(values, flows),
               spy_pct=(spy[last] / spy[first] - 1) * 100 if first in spy and last in spy else None)
    return out


GET_ROUTES = {'/api/portfolio/real-return': get_real_return}
