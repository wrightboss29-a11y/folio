"""Read-only: how jumpy each watched company's saved daily closes are now against its own past year (GET /api/volatility).

The typical daily move is the standard deviation of the last 20 unbroken daily close-to-close changes. A change counts only between back-to-back
saved sessions; nothing is filled in."""
import bisect
import datetime as dt
import math
import statistics

WINDOW = 20  # daily changes per reading
MAX_GAP_DAYS = 4
STALE_DAYS = 4  # a series one session behind (symbols refresh one at a time) is still listed, with its own date
YEAR_DAYS = 365
MIN_READINGS = 120  # past-year readings needed for a fair comparison


def one_session(p, d, sessions):
    """True when d is the next session after p: at most MAX_GAP_DAYS apart and no saved session date (any symbol's) in between.
    sessions: sorted saved dates. shortcut: a weekday with no saved bar for any symbol can't be told from a holiday, so it is not seen as missing."""
    if (dt.date.fromisoformat(d) - dt.date.fromisoformat(p)).days > MAX_GAP_DAYS:
        return False
    return bisect.bisect_left(sessions, d) - bisect.bisect_right(sessions, p) == 0


def readings(closes, sessions=None):
    """[(date, typical daily move in %)] for each saved date that ends WINDOW unbroken daily changes: a gap restarts the window.
    closes: [(date, close)] oldest first; sessions: sorted saved dates of all symbols (defaults to these closes' own dates)."""
    sessions = sessions if sessions is not None else [d for d, _ in closes]
    out, run = [], []
    for (p, a), (d, b) in zip(closes, closes[1:]):
        if not one_session(p, d, sessions):
            run = []
            continue
        run.append(b / a - 1)
        if len(run) >= WINDOW:
            out.append((d, statistics.stdev(run[-WINDOW:]) * 100))
    return out


def get_volatility(store, query):
    from .insights import _args, _int  # imported here: insights imports route modules for its route table
    limit = _int(_args(query, {'limit'}).get('limit'), 'a limit', 15, 1, 50)
    note = ("Typical daily move is how much the saved close usually changed from one session to the next over the last 20 changes (standard deviation, in %). "
            "It is compared with the same reading on each session of the past year. Closes are as your price source adjusted them; "
            "a change is used only between back-to-back sessions (no other saved session date in between, at most 4 calendar days apart), and a gap starts the 20 changes over. It describes the past only.")
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    as_of = store.rows('SELECT MAX(date) AS d FROM bars')[0]['d']
    out = {'as_of': as_of, 'rows': [], 'note': note}
    if not names or not as_of:
        return out
    start = (dt.date.fromisoformat(as_of) - dt.timedelta(days=YEAR_DAYS + 60)).isoformat()
    closes = {s: [] for s in names}
    for r in store.rows(f"SELECT symbol,date,close FROM bars WHERE date>=? AND symbol IN ({','.join('?' for _ in names)}) ORDER BY symbol,date", (start, *names)):
        if isinstance(r['close'], (int, float)) and math.isfinite(r['close']) and r['close'] > 0:
            closes[r['symbol']].append((r['date'], r['close']))
    sessions = [r['date'] for r in store.rows('SELECT DISTINCT date FROM bars WHERE date>=? ORDER BY date', (start,))]
    cutoff = (dt.date.fromisoformat(as_of) - dt.timedelta(days=YEAR_DAYS)).isoformat()
    for symbol, series in closes.items():
        if not series or (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(series[-1][0])).days > STALE_DAYS:
            continue
        all_readings = readings(series, sessions)
        year = [v for d, v in all_readings if d > cutoff]
        if len(year) < MIN_READINGS or all_readings[-1][0] != series[-1][0]:
            continue  # too little history, or the latest close does not end a full window of changes
        now = year[-1]
        out['rows'].append({'symbol': symbol, 'name': names[symbol], 'date': series[-1][0], 'now_pct': now, 'low_pct': min(year),
                            'median_pct': statistics.median(year), 'high_pct': max(year), 'readings': len(year),
                            'rank_pct': sum(v < now for v in year) / len(year) * 100})
    out['rows'].sort(key=lambda r: (-r['rank_pct'], -r['now_pct'], r['symbol']))
    out['rows'] = out['rows'][:limit]
    return out


GET_ROUTES = {'/api/volatility': get_volatility}
