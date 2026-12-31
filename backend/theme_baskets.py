"""Read-only: each of your own groups as an equal-weight basket against SPY and SMH (GET /api/theme-baskets).

Baskets are your current groups (Settings / group editor): a group with at least two watched, verified companies is a basket, so your
edits always win and nothing is seeded here. Every figure uses saved daily closes only, between two session dates that SPY has:
the newest one, and the newest one at least 7, 30, 91 or 365 days earlier. A member without a saved close on both dates is listed as
skipped, never filled in. Equal weight means each member's own change is averaged; it is not a fund and ignores rebalancing costs."""
import datetime as dt
import json

WINDOWS = (('1W', 7), ('1M', 30), ('3M', 91), ('1Y', 365))
BENCHMARKS = ('SPY', 'SMH')
MIN_USED = 2
MAX_BASKETS = 25
CONTRIBUTORS = 3


def _pct(a, b):
    return (b / a - 1) * 100 if a and a > 0 and b and b > 0 else None


def basket_window(members, start, end, closes):
    """Return one basket's figures for start..end. closes maps (symbol, date) -> close."""
    used, skipped = [], []
    for s in members:
        p = _pct(closes.get((s, start)), closes.get((s, end)))
        (used.append({'symbol': s, 'pct': p}) if p is not None else skipped.append(s))
    if len(used) < MIN_USED:
        return {'reason': 'too_few_priced', 'used': len(used), 'skipped': skipped}
    n = len(used)
    for u in used:
        u['points'] = u['pct'] / n  # this member's share of the basket's change, so the points add up to it
    ranked = sorted(used, key=lambda u: (-u['pct'], u['symbol']))
    k = min(CONTRIBUTORS, n // 2)  # top and bottom never share a name; with an odd count the middle one is in neither
    return {'pct': sum(u['pct'] for u in used) / n, 'used': n, 'skipped': skipped, 'top': ranked[:max(k, 1)], 'bottom': ranked[::-1][:k]}


def window_dates(spy_dates):
    """(label, start, end) per window from SPY's sorted session dates; start is None when SPY history does not reach back far enough."""
    end = spy_dates[-1]
    out = []
    for label, days in WINDOWS:
        cutoff = (dt.date.fromisoformat(end) - dt.timedelta(days=days)).isoformat()
        starts = [d for d in spy_dates if d <= cutoff]
        out.append((label, starts[-1] if starts else None, end))
    return out


def get_theme_baskets(store, query):
    from .insights import _args  # imported here: insights imports route modules for its route table
    _args(query, set())
    out = {'as_of': None, 'windows': [], 'benchmarks': {}, 'baskets': [],
           'note': 'Equal-weight change of each group between two saved session dates that SPY also has. Names without a saved close on both dates are skipped, not filled in. Describes the past, not advice.'}
    spy = [r['date'] for r in store.rows('SELECT date FROM bars WHERE symbol=? AND close>0 ORDER BY date', ('SPY',))]
    if not spy:
        out['reason'] = 'no_spy'
        return out
    windows = window_dates(spy)
    out['as_of'] = spy[-1]
    out['windows'] = [{'key': k, 'start': s, 'end': e} for k, s, e in windows]
    groups = {}
    for r in store.rows("SELECT symbol,groups_json FROM instruments WHERE verified=1 AND status='watching' ORDER BY symbol"):
        for g in json.loads(r['groups_json']):
            groups.setdefault(g, []).append(r['symbol'])
    groups = {g: m for g, m in groups.items() if len(m) >= MIN_USED}
    symbols = sorted({s for m in groups.values() for s in m} | set(BENCHMARKS))
    dates = sorted({d for _, s, e in windows for d in (s, e) if d})
    closes = {(r['symbol'], r['date']): r['close'] for r in store.rows(
        f"SELECT symbol,date,close FROM bars WHERE close>0 AND date IN ({','.join('?' for _ in dates)}) AND symbol IN ({','.join('?' for _ in symbols)})", (*dates, *symbols))}
    for b in BENCHMARKS:
        out['benchmarks'][b] = {k: _pct(closes.get((b, s)), closes.get((b, e))) if s else None for k, s, e in windows}
    for name in sorted(groups)[:MAX_BASKETS]:
        out['baskets'].append({'name': name, 'members': len(groups[name]),
                               'windows': {k: basket_window(groups[name], s, e, closes) if s else {'reason': 'not_enough_history'} for k, s, e in windows}})
    return out


GET_ROUTES = {'/api/theme-baskets': get_theme_baskets}
