"""Read-only market tables built only from saved daily bars and saved minute bars (GET /api/b5/market, GET /api/b5/vwap).

Nothing is fetched, estimated or filled in: a measure without enough saved data is None, and the screen shows "—".
Counts are in saved sessions: a weekday with no saved bar is not filled in, so "21 sessions" means the last 21 saved closes."""
import datetime as dt
import math
from zoneinfo import ZoneInfo

from .market_price_feeds import PRICE_FEEDS, SECTOR_BENCHMARKS
from .portfolio_correlation import correlation, interval_returns
from .price_ranges import _range_pct

BENCHMARK = 'SPY'
HISTORY = 280  # saved sessions read per symbol: a 252-session range, a 200-session average and 20 sessions of crossings
CORR_SESSIONS = 60
GAP_LOOKBACK = 20
GAP_MIN_PCT = 1.0
CROSS_LOOKBACK = 20
MONTHS = 6
NY = ZoneInfo('America/New_York')


def _ok(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0


def _pct(a, b):
    return (a / b - 1) * 100 if _ok(a) and _ok(b) else None


def _ranged(b):
    return _range_pct(b) is not None


def _ret(bars, n):
    return _pct(bars[-1]['close'], bars[-1 - n]['close']) if len(bars) > n else None


def _sma(closes, n):
    return sum(closes[-n:]) / n if len(closes) >= n else None


def relative(bars, bench, n):
    """Company return over its last n saved sessions minus the benchmark's return between the same two dates (percentage points).
    None when the benchmark has no saved close on either date."""
    if len(bars) <= n:
        return None
    start, end = bars[-1 - n], bars[-1]
    s0, s1 = bench.get(start['date']), bench.get(end['date'])
    if s0 is None or s1 is None:
        return None
    return _pct(end['close'], start['close']) - _pct(s1, s0)


def atr_pct(bars, n=14):
    """Simple average of the last n true ranges, as % of the latest close. None when any of those bars has no recorded range."""
    if len(bars) < n + 1:
        return None
    trs = []
    for prev, b in zip(bars[-n - 1:-1], bars[-n:]):
        if not _ranged(b):
            return None
        trs.append(max(b['high'], prev['close']) - min(b['low'], prev['close']))
    return sum(trs) / n / bars[-1]['close'] * 100


def range_position(bars, n=252):
    """Where the latest close sits in the high-low range of the last n saved sessions (0 = low, 100 = high), and its distance from each end.
    Bars without a recorded range count with their close only."""
    if len(bars) < n:
        return None, None, None
    window = bars[-n:]
    hi = max(b['high'] if _ranged(b) else b['close'] for b in window)
    lo = min(b['low'] if _ranged(b) else b['close'] for b in window)
    close = bars[-1]['close']
    return ((close - lo) / (hi - lo) * 100 if hi > lo else None), _pct(close, hi), _pct(close, lo)


def day_shape(bars):
    """Close location in the latest session's range (0 = at the low, 100 = at the high) and whether it was an inside or outside day."""
    last = bars[-1]
    loc = (last['close'] - last['low']) / (last['high'] - last['low']) * 100 if _ranged(last) and last['high'] > last['low'] else None
    kind = None
    if len(bars) >= 2 and _ranged(last) and _ranged(bars[-2]):
        prev = bars[-2]
        kind = ('inside' if last['high'] < prev['high'] and last['low'] > prev['low']
                else 'outside' if last['high'] > prev['high'] and last['low'] < prev['low'] else 'neither')
    return loc, kind


def corr_beta(bars, bench_bars, n=CORR_SESSIONS):
    """Correlation and beta of daily returns against the benchmark over the last n saved sessions.
    Only intervals both series have between the same two saved dates count; fewer than 20 gives None."""
    mine = interval_returns(bars[-n - 1:])
    theirs = interval_returns(bench_bars)
    corr = correlation(mine, theirs, 20)
    keys = sorted(set(mine) & set(theirs))
    beta = None
    if corr['value'] is not None:
        x = [theirs[k] for k in keys]
        y = [mine[k] for k in keys]
        mx, my = sum(x) / len(x), sum(y) / len(y)
        var = sum((a - mx) ** 2 for a in x)
        beta = sum((a - mx) * (b - my) for a, b in zip(x, y)) / var if var > 0 else None
    return corr['value'], beta, corr['observations']


def gaps(bars, lookback=GAP_LOOKBACK, min_pct=GAP_MIN_PCT):
    """Opens at least min_pct away from the previous saved close in the last lookback sessions, and the first session
    (the gap day included) whose recorded range reached back to that close. filled_on None means not yet filled in saved bars."""
    out = []
    for i in range(max(1, len(bars) - lookback), len(bars)):
        prev, b = bars[i - 1], bars[i]
        if not _ranged(b):
            continue
        g = _pct(b['open'], prev['close'])
        if g is None or abs(g) < min_pct:
            continue
        filled = next((x['date'] for x in bars[i:] if _ranged(x) and (x['low'] <= prev['close'] if g > 0 else x['high'] >= prev['close'])), None)
        out.append({'date': b['date'], 'gap_pct': g, 'prev_close': prev['close'], 'open': b['open'], 'filled_on': filled})
    return out


def ma_cross(closes, dates, lookback=CROSS_LOOKBACK):
    """The most recent session in the last lookback where the 50-session average moved from one side of the 200-session average to the other."""
    if len(closes) < 201:
        return None
    for i in range(len(closes) - 1, max(200, len(closes) - lookback) - 1, -1):
        now = _sma(closes[:i + 1], 50) - _sma(closes[:i + 1], 200)
        before = _sma(closes[:i], 50) - _sma(closes[:i], 200)
        if now > 0 >= before or now < 0 <= before:
            return {'date': dates[i], 'direction': 'above' if now > 0 else 'below'}
    return None


def month_labels(as_of, months=MONTHS):
    y, m = int(as_of[:4]), int(as_of[5:7])
    out = []
    for _ in range(months):
        out.append(f'{y:04d}-{m:02d}')
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def monthly(bars, labels):
    """Return per calendar month: last saved close of the month against the last saved close of the month before. None when either is missing."""
    ends = {}
    for b in bars:
        ends[b['date'][:7]] = b['close']
    out = {}
    for label in labels:
        y, m = int(label[:4]), int(label[5:7])
        prev = f'{y:04d}-{m - 1:02d}' if m > 1 else f'{y - 1:04d}-12'
        out[label] = _pct(ends.get(label), ends.get(prev))
    return out


def _series(store, symbols):
    if not symbols:
        return {}
    rows = store.rows(f"SELECT symbol,date,open,high,low,close,volume FROM (SELECT *,ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) n FROM bars "
                      f"WHERE symbol IN ({','.join('?' for _ in symbols)}) AND close>0) WHERE n<=? ORDER BY symbol,date", (*symbols, HISTORY))
    out = {}
    for r in rows:
        if _ok(r['close']):
            out.setdefault(r['symbol'], []).append(r)
    return out


def get_market(store, query):
    from .insights import _args  # imported here: insights imports route modules for its route table
    _args(query, set())
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    series = _series(store, sorted({*names, BENCHMARK, *SECTOR_BENCHMARKS}))
    bench_bars = series.get(BENCHMARK, [])
    bench = {b['date']: b['close'] for b in bench_bars}
    as_of = max((series[s][-1]['date'] for s in names if s in series), default=None)
    labels = month_labels(as_of) if as_of else []
    out = {'as_of': as_of, 'benchmark': BENCHMARK, 'benchmark_date': bench_bars[-1]['date'] if bench_bars else None,
           'months': labels, 'rows': [], 'sectors': [], 'gaps': [], 'crosses': []}
    for symbol in sorted(names):
        bars = series.get(symbol)
        if not bars:
            continue
        closes = [b['close'] for b in bars]
        close = closes[-1]
        pos, from_high, from_low = range_position(bars)
        loc, kind = day_shape(bars)
        corr, beta, obs = corr_beta(bars, bench_bars) if symbol != BENCHMARK else (None, None, 0)
        ups = sum(1 for p, b in zip(closes[-21:-1], closes[-20:]) if b > p) if len(closes) > 20 else None
        out['rows'].append({
            'symbol': symbol, 'name': names[symbol], 'date': bars[-1]['date'], 'close': close,
            'rs21': relative(bars, bench, 21), 'rs63': relative(bars, bench, 63),
            'vs_sma20': _pct(close, _sma(closes, 20)), 'vs_sma50': _pct(close, _sma(closes, 50)), 'vs_sma200': _pct(close, _sma(closes, 200)),
            'range_pos': pos, 'from_high': from_high, 'from_low': from_low, 'atr_pct': atr_pct(bars),
            'corr60': corr, 'beta60': beta, 'corr_obs': obs, 'up_days': ups, 'close_location': loc, 'day_type': kind,
            'monthly': monthly(bars, labels),
        })
        out['gaps'] += [{'symbol': symbol, **g} for g in gaps(bars)]
        cross = ma_cross(closes, [b['date'] for b in bars])
        if cross:
            out['crosses'].append({'symbol': symbol, **cross})
    for symbol, sector in SECTOR_BENCHMARKS.items():
        bars = series.get(symbol, [])
        out['sectors'].append({'symbol': symbol, 'sector': sector, 'date': bars[-1]['date'] if bars else None,
                               'r5': _ret(bars, 5) if bars else None, 'r21': _ret(bars, 21) if bars else None, 'r63': _ret(bars, 63) if bars else None})
    out['gaps'].sort(key=lambda g: (g['date'], g['symbol']), reverse=True)
    out['crosses'].sort(key=lambda c: (c['date'], c['symbol']), reverse=True)
    return out


def session_vwap(bars):
    """Volume-weighted average of (high + low + close) / 3 over the newest saved regular session (9:30-16:00 New York) in bars.
    A bar estimate from saved minute bars, not trade-by-trade VWAP. Returns None when no usable regular-session bar is saved."""
    stamped = []
    for b in bars:
        try:
            t = dt.datetime.fromisoformat(str(b['date']).replace('Z', '+00:00')).astimezone(NY)
        except ValueError:
            continue
        if dt.time(9, 30) <= t.time() < dt.time(16) and all(_ok(b[k]) for k in ('high', 'low', 'close', 'volume')) and b['low'] <= b['close'] <= b['high']:
            stamped.append((t, b))
    if not stamped:
        return None
    day = max(t.date() for t, _ in stamped)
    session = [(t, b) for t, b in stamped if t.date() == day]
    volume = sum(b['volume'] for _, b in session)
    vwap = sum((b['high'] + b['low'] + b['close']) / 3 * b['volume'] for _, b in session) / volume
    last_t, last = max(session, key=lambda x: x[0])
    return {'session': day.isoformat(), 'as_of': str(last['date']), 'last': last['close'], 'vwap': vwap, 'vs_vwap_pct': _pct(last['close'], vwap), 'bars': len(session)}


def get_vwap(store, query):
    from .insights import _args
    _args(query, set())
    feed = store.settings().get('alpaca_price_feed', 'iex')
    feed = feed if feed in PRICE_FEEDS else 'iex'
    names = {r['symbol']: r['name'] for r in store.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching'")}
    rows = []
    for symbol in sorted(names):
        reading = session_vwap(store.intraday_bars(symbol, 2000, feed))
        if reading:
            rows.append({'symbol': symbol, 'name': names[symbol], **reading})
    return {'feed': feed, 'tracked': len(names), 'rows': rows}


GET_ROUTES = {'/api/b5/market': get_market, '/api/b5/vwap': get_vwap}
