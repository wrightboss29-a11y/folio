"""Read-only: today's holdings vs SPY over the same saved closes (GET /api/portfolio/vs-benchmark)."""
BENCHMARK = 'SPY'


def max_fall(series):
    """Largest peak-to-trough fall in percent (0 or negative) across the given closes, in order. Only these closes count: a fall inside a gap is not seen."""
    peak, worst = series[0], 0.0
    for v in series:
        peak = max(peak, v)
        worst = min(worst, (v / peak - 1) * 100)
    return worst


def get_vs_benchmark(store, query):
    """Price change of today's quantities and of SPY between the first and last dates in the window where both have saved closes.
    Closes are as the provider adjusted them, and past buys and sells are not known, so this is not a record of past performance."""
    from .insights import _args, _int, portfolio_history  # imported here: insights imports this module for its route table
    days = _int(_args(query, {'days'}).get('days'), 'a number of days', 90, 1, 730)
    note = ("Uses saved daily closes as your price source adjusts them (Alpaca adjusts for dividends and splits; Massive for splits only), with the quantities "
            "held now, so it is not a record of past performance. Every figure here covers the same dates.")
    history = portfolio_history(store, f'days={days}')
    values = {p['date']: p['value'] for p in history['points'] if p['value'] is not None}
    spy = {r['date']: r['close'] for r in store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0', (BENCHMARK,))}
    dates = sorted(d for d in values if d in spy)
    out = {'days': days, 'benchmark': BENCHMARK, 'start': None, 'end': None, 'sessions': len(dates), 'portfolio_pct': None, 'benchmark_pct': None,
           'portfolio_max_fall_pct': None, 'benchmark_max_fall_pct': None, 'note': note}
    if len(dates) < 2 or values[dates[0]] <= 0:
        held = store.rows('SELECT 1 FROM positions WHERE quantity>0 LIMIT 1')
        out['reason'] = 'no_holdings' if not held else 'no_prices' if not history['points'] else 'no_benchmark' if not spy else 'too_few_dates'
        return out
    first, last = dates[0], dates[-1]
    out.update(start=first, end=last, portfolio_pct=(values[last] / values[first] - 1) * 100, benchmark_pct=(spy[last] / spy[first] - 1) * 100,
               portfolio_max_fall_pct=max_fall([values[d] for d in dates]), benchmark_max_fall_pct=max_fall([spy[d] for d in dates]))
    # Every holding has a saved close on both dates (a date counts in values only then), so each row covers the same window.
    qty = {r['symbol']: r['quantity'] for r in store.rows('SELECT symbol,quantity FROM positions WHERE quantity>0')}
    held = list(qty)
    closes = {(r['symbol'], r['date']): r['close'] for r in store.rows(
        f"SELECT symbol,date,close FROM bars WHERE date IN (?,?) AND symbol IN ({','.join('?' for _ in held)})", (first, last, *held))}
    # points: this holding's share of the portfolio's change (its value change over the portfolio's first value), so the rows add up to portfolio_pct.
    rows = [{'symbol': s, 'pct': (closes[s, last] / closes[s, first] - 1) * 100 if closes[s, first] > 0 else None,  # shortcut: saved closes are always > 0 (put_bars refuses others)
             'points': qty[s] * (closes[s, last] - closes[s, first]) / values[first] * 100} for s in held if (s, first) in closes and (s, last) in closes]
    out['holdings'] = sorted(rows, key=lambda r: (-r['points'], r['symbol']))
    return out


GET_ROUTES = {'/api/portfolio/vs-benchmark': get_vs_benchmark}
