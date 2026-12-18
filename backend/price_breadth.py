"""Read-only watchlist breadth: how many watched companies closed up or down, sit above their own 50-session average,
or are at a 20-session high or low on their latest saved session (GET /api/breadth).

Closes are as the price source saved them. A company without enough saved closes for a measure is counted as such; nothing is filled in."""
import datetime as dt

from .price_volatility import one_session

STALE_DAYS = 4  # a series one session behind (symbols refresh one at a time) is still counted, with its own latest close
AVG_SESSIONS = 50
EXTREME_SESSIONS = 20


def get_breadth(store, query):
    from .insights import _args  # imported here: insights imports route modules for its route table
    _args(query, set())  # no options; anything given is a client mistake
    names = {r['symbol'] for r in store.rows("SELECT symbol FROM instruments WHERE verified=1 AND status='watching'")}
    closes = {}  # symbol -> [(date, close)] newest first, up to AVG_SESSIONS
    for r in store.rows('SELECT symbol,date,close FROM (SELECT *,ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) n FROM bars WHERE close>0) '
                        'WHERE n<=? ORDER BY symbol,date DESC', (AVG_SESSIONS,)):
        if r['symbol'] in names:
            closes.setdefault(r['symbol'], []).append((r['date'], r['close']))
    as_of = max((c[0][0] for c in closes.values()), default=None)
    day = {'up': [], 'down': [], 'unchanged': [], 'no_back_to_back': []}
    avg = {'above': [], 'not_above': [], 'not_enough_history': []}
    ext = {'highs': [], 'lows': [], 'not_enough_history': []}
    out = {'as_of': as_of, 'counted': 0, 'stale': [], 'behind': {}, 'day': day, 'average': avg, 'extremes': ext}
    if not as_of:
        return out
    last = dt.date.fromisoformat(as_of)
    # Back-to-back needs every saved date (any symbol's) between the latest two closes; those sit within 2 * STALE_DAYS of as_of.
    sessions = [r['date'] for r in store.rows('SELECT DISTINCT date FROM bars WHERE date>=? ORDER BY date', ((last - dt.timedelta(days=4 * STALE_DAYS)).isoformat(),))]
    for symbol in sorted(closes):
        c = closes[symbol]
        if (last - dt.date.fromisoformat(c[0][0])).days > STALE_DAYS:
            out['stale'].append(symbol)
            continue
        out['counted'] += 1
        if c[0][0] != as_of:
            out['behind'][symbol] = c[0][0]  # counted with its own latest close, which is older than as_of
        now = c[0][1]
        if len(c) < 2 or not one_session(c[1][0], c[0][0], sessions):
            day['no_back_to_back'].append(symbol)
        else:
            day['up' if now > c[1][1] else 'down' if now < c[1][1] else 'unchanged'].append(symbol)
        if len(c) < AVG_SESSIONS:
            avg['not_enough_history'].append(symbol)
        else:
            avg['above' if now > sum(v for _, v in c) / len(c) else 'not_above'].append(symbol)
        if len(c) < EXTREME_SESSIONS:
            ext['not_enough_history'].append(symbol)
        else:
            prior = [v for _, v in c[1:EXTREME_SESSIONS]]
            if now > max(prior):
                ext['highs'].append(symbol)
            elif now < min(prior):
                ext['lows'].append(symbol)
    out['counts'] = {k: {g: len(v) for g, v in sec.items()} for k, sec in (('day', day), ('average', avg), ('extremes', ext))}
    out['measured'] = {'day': out['counted'] - len(day['no_back_to_back']), 'average': out['counted'] - len(avg['not_enough_history']),
                       'extremes': out['counted'] - len(ext['not_enough_history'])}
    return out


GET_ROUTES = {'/api/breadth': get_breadth}
