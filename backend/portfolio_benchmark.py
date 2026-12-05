"""Read-only: today's holdings vs SPY over the same saved closes (GET /api/portfolio/vs-benchmark). Price only."""
BENCHMARK = 'SPY'


def get_vs_benchmark(store, query):
    """Price change of today's quantities and of SPY between the first and last dates in the window where both have saved closes.
    Dividends are not included, and past buys and sells are not known, so this is not a record of past performance."""
    from .insights import _args, _int, portfolio_history  # imported here: insights imports this module for its route table
    days = _int(_args(query, {'days'}).get('days'), 'a number of days', 90, 1, 730)
    note = ("Price only: dividends are not included. Uses the quantities held now at each saved close, so it is not a record of past performance. "
            "Both numbers cover the same dates.")
    history = portfolio_history(store, f'days={days}')
    values = {p['date']: p['value'] for p in history['points'] if p['value'] is not None}
    spy = {r['date']: r['close'] for r in store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0', (BENCHMARK,))}
    dates = sorted(d for d in values if d in spy)
    out = {'days': days, 'benchmark': BENCHMARK, 'start': None, 'end': None, 'sessions': len(dates), 'portfolio_pct': None, 'benchmark_pct': None, 'note': note}
    if len(dates) < 2 or values[dates[0]] <= 0:
        out['reason'] = 'no_holdings' if not history['points'] else 'no_benchmark' if not spy else 'too_few_dates'
        return out
    first, last = dates[0], dates[-1]
    out.update(start=first, end=last, portfolio_pct=(values[last] / values[first] - 1) * 100, benchmark_pct=(spy[last] / spy[first] - 1) * 100)
    return out


GET_ROUTES = {'/api/portfolio/vs-benchmark': get_vs_benchmark}
