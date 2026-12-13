"""Read-only: each leveraged fund you watch against its stock over 1M, 3M and 1Y (GET /api/leveraged-drift).

The multiple (2X, 3X) comes from the fund's official name in tracking.FUND_NAMES and the stock from tracking.UNDERLYINGS; a fund with
no stated multiple or no mapped stock is not listed. Uses saved daily closes only. A span is measured between two sessions where
the fund and the stock both have a saved close, and is skipped with a reason when either has a saved session the other lacks, or
two consecutive shared sessions are more than 4 days apart. Nothing is filled in.
fund_pct is the fund's own change; simple_pct is the multiple times the stock's change over the span; model_pct compounds the multiple
times each shared session's stock change (an ideal daily-reset fund before fees and financing), so simple - model is path effect and
model - fund is what fees, financing and tracking took on top."""
import datetime as dt
import re

from .tracking import FUND_NAMES, UNDERLYINGS

WINDOWS = (('1M', 30), ('3M', 91), ('1Y', 365))
MAX_GAP_DAYS = 4


def leverage_of(symbol):
    """The stated multiple in the fund's name (2 for '2X' or '2x'), or None."""
    m = re.search(r'\b(\d)[xX]\b', FUND_NAMES.get(symbol, ''))
    return int(m.group(1)) if m and int(m.group(1)) > 1 else None


def drift(multiple, fund, stock, start, end):
    """fund and stock map date -> close. Returns the figures for start..end or {'reason': ...}."""
    f = sorted(d for d in fund if start <= d <= end)
    s = sorted(d for d in stock if start <= d <= end)
    if f != s:
        return {'reason': 'mismatched_sessions', 'fund_sessions': len(f), 'stock_sessions': len(s)}
    if len(f) < 3 or f[0] != start or f[-1] != end:
        return {'reason': 'too_few_sessions'}
    if any((dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days > MAX_GAP_DAYS for a, b in zip(f, f[1:])):
        return {'reason': 'gap_between_sessions'}
    model = 1.0
    for a, b in zip(s, s[1:]):
        model *= 1 + multiple * (stock[b] / stock[a] - 1)
    fund_pct, stock_pct = (fund[end] / fund[start] - 1) * 100, (stock[end] / stock[start] - 1) * 100
    return {'start': start, 'end': end, 'sessions': len(f), 'fund_pct': fund_pct, 'stock_pct': stock_pct, 'simple_pct': multiple * stock_pct,
            'model_pct': (model - 1) * 100, 'gap_pts': fund_pct - multiple * stock_pct}


def get_drift(store, query):
    from .insights import _args  # imported here: insights imports route modules for its route table
    _args(query, set())
    out = {'windows': [k for k, _ in WINDOWS], 'rows': [], 'note': (
        'Each fund against its stock over the same saved sessions. "Multiple x stock" is the multiple times the stock\'s change; '
        '"Daily-reset model" compounds the multiple times each session\'s stock change before fees and financing. Spans with a missing '
        'saved session are skipped, not filled in. Describes the past, not advice.')}
    funds = [r for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching' ORDER BY symbol")
             if r['symbol'] in UNDERLYINGS and leverage_of(r['symbol'])]
    for r in funds:
        sym, under, mult = r['symbol'], UNDERLYINGS[r['symbol']], leverage_of(r['symbol'])
        bars = {s: {b['date']: b['close'] for b in store.rows('SELECT date,close FROM bars WHERE symbol=? AND close>0 ORDER BY date', (s,))} for s in (sym, under)}
        row = {'symbol': sym, 'name': r['name'], 'underlying': under, 'multiple': mult, 'windows': {}}
        common = sorted(set(bars[sym]) & set(bars[under]))
        for key, days in WINDOWS:
            if not bars[under]:
                row['windows'][key] = {'reason': 'no_stock_prices'}
            elif not bars[sym]:
                row['windows'][key] = {'reason': 'no_fund_prices'}
            elif len(common) < 3:
                row['windows'][key] = {'reason': 'no_shared_sessions'}
            else:
                end = common[-1]
                cutoff = (dt.date.fromisoformat(end) - dt.timedelta(days=days)).isoformat()
                starts = [d for d in common if d <= cutoff]
                row['windows'][key] = drift(mult, bars[sym], bars[under], starts[-1], end) if starts else {'reason': 'not_enough_history'}
        out['rows'].append(row)
    return out


GET_ROUTES = {'/api/leveraged-drift': get_drift}
