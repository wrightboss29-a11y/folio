"""Read-only: change in value of today's holdings and of SPY for each calendar month, on shared saved closes (GET /api/portfolio/monthly)."""
BENCHMARK = 'SPY'


def get_monthly(store, query):
    """Each month runs from the last shared close of the previous month (or, when there is none, the first shared close in the month: partial)
    to the last shared close in the month. Shared = the portfolio has a value (every holding has a close) and SPY has a close > 0."""
    from .insights import _args, _int, portfolio_history  # imported here: insights imports this module for its route table
    months = _int(_args(query, {'months'}).get('months'), 'a number of months', 12, 1, 24)
    note = ("Uses saved daily closes as your price source adjusts them (Alpaca adjusts for dividends and splits; Massive for splits only), with the quantities "
            "held now, so it is not a record of past performance. Dates missing a close for any holding or for SPY are skipped.")
    history = portfolio_history(store, f'days={months * 31 + 31}')
    values = {p['date']: p['value'] for p in history['points'] if p['value'] is not None}
    spy = {r['date']: r['close'] for r in store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0', (BENCHMARK,))}
    dates = sorted(d for d in values if d in spy and values[d] > 0)
    by_month = {}
    for d in dates:
        by_month.setdefault(d[:7], []).append(d)
    rows, prev_end = [], None
    for month in sorted(by_month):
        days = by_month[month]
        start, end, partial = (prev_end, days[-1], False) if prev_end else (days[0], days[-1], True)
        prev_end = days[-1]
        if start == end:
            continue  # a single close and no anchor before it: no change to show
        rows.append({'month': month, 'start': start, 'end': end, 'partial': partial,
                     'portfolio_pct': (values[end] / values[start] - 1) * 100, 'benchmark_pct': (spy[end] / spy[start] - 1) * 100})
    out = {'months': months, 'benchmark': BENCHMARK, 'rows': rows[::-1][:months], 'note': note}
    if not rows:
        held = store.rows('SELECT 1 FROM positions WHERE quantity>0 LIMIT 1')
        out['reason'] = 'no_holdings' if not held else 'no_prices' if not history['points'] else 'no_benchmark' if not spy else 'too_few_dates'
    return out


GET_ROUTES = {'/api/portfolio/monthly': get_monthly}
