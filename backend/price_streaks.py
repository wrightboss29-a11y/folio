"""Read-only runs of consecutive higher or lower daily closes (GET /api/streaks)."""
import datetime as dt
import math
from itertools import groupby

STALE_DAYS = 4


def get_streaks(store, query):
    """Per watched company, how many sessions in a row ended with a higher (or lower) close than the one before, up to its newest saved bar.
    A company whose newest bar is more than a long weekend older than the newest of all is left out; each row says the date its streak ends."""
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    limit = _int(_args(query, {'limit'}).get('limit'), 'a limit', 10, 1, 50)
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    # shortcut: a year of bars is read, far longer than any real streak; widen it only if streaks must be counted beyond that.
    bars = store.rows("SELECT symbol,date,close FROM bars WHERE date>=date((SELECT MAX(date) FROM bars),'-1 year') ORDER BY symbol,date DESC")
    bars = [b for b in bars if b['symbol'] in names]
    as_of = max((b['date'] for b in bars), default=None)
    found = {'up': [], 'down': []}
    for symbol, rows in groupby(bars, key=lambda b: b['symbol']):
        rows = list(rows)
        if (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(rows[0]['date'])).days > STALE_DAYS:  # refreshed one session behind is fine; older is not current
            continue
        closes = []
        for r in rows:  # newest first; a missing or unusable close ends the run rather than being skipped over
            c = r['close']
            if not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
                break
            # More than 4 calendar days between saved bars (a long weekend is 4) means sessions are missing: the run ends there.
            if closes and (dt.date.fromisoformat(prev) - dt.date.fromisoformat(r['date'])).days > 4:
                break
            prev = r['date']
            closes.append(c)
        direction = 0
        length = 0
        for newer, older in zip(closes, closes[1:]):
            step = (newer > older) - (newer < older)
            if step == 0 or (direction and step != direction):
                break
            direction, length = step, length + 1
        if length >= 2:
            found['up' if direction > 0 else 'down'].append({
                'symbol': symbol, 'name': names[symbol], 'length': length, 'last_date': rows[0]['date'],
                'from_close': closes[length], 'to_close': closes[0], 'pct': (closes[0] / closes[length] - 1) * 100})
    for side in found.values():
        side.sort(key=lambda s: (-s['length'], s['symbol']))
    return {'as_of': as_of, 'up': found['up'][:limit], 'down': found['down'][:limit]}


GET_ROUTES = {'/api/streaks': get_streaks}
