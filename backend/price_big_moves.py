"""Read-only biggest single-session moves over the last year of saved daily closes (GET /api/big-moves)."""
import datetime as dt
import math
from itertools import groupby

MAX_GAP_DAYS = 4  # Friday to Tuesday over a holiday weekend is one session; a move across missing sessions is not one session's move


def get_big_moves(store, query):
    """Largest close-to-close rises and falls between consecutive saved sessions, across all watched companies.
    Closes are as the provider adjusted them: a split the provider has not adjusted shows as a large move.
    Pairs more than five calendar days apart are skipped. A company may appear more than once."""
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    limit = _int(_args(query, {'limit'}).get('limit'), 'a limit', 10, 1, 50)
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    bars = store.rows("SELECT symbol,date,close FROM bars WHERE date>=date((SELECT MAX(date) FROM bars),'-1 year') ORDER BY symbol,date")
    bars = [b for b in bars if b['symbol'] in names]
    moves = []
    for symbol, rows in groupby(bars, key=lambda b: b['symbol']):
        rows = [r for r in rows if isinstance(r['close'], (int, float)) and math.isfinite(r['close']) and r['close'] > 0]
        for a, b in zip(rows, rows[1:]):
            if (dt.date.fromisoformat(b['date']) - dt.date.fromisoformat(a['date'])).days > MAX_GAP_DAYS:
                continue
            moves.append({'symbol': symbol, 'name': names[symbol], 'date': b['date'], 'prev_date': a['date'],
                          'prev_close': a['close'], 'close': b['close'], 'pct': (b['close'] / a['close'] - 1) * 100})
    up = sorted((m for m in moves if m['pct'] > 0), key=lambda m: (-m['pct'], m['symbol'], m['date']))
    down = sorted((m for m in moves if m['pct'] < 0), key=lambda m: (m['pct'], m['symbol'], m['date']))
    return {'as_of': max((b['date'] for b in bars), default=None), 'up': up[:limit], 'down': down[:limit]}


GET_ROUTES = {'/api/big-moves': get_big_moves}
