"""Cross-sectional, time-aligned intraday volume context from saved minute bars."""
import datetime as dt
import math
from statistics import fmean, median
from zoneinfo import ZoneInfo

from .market_calendar import market_session_status
from .market_price_feeds import PRICE_FEEDS
from .store import UTC, parse_time

EASTERN = ZoneInfo('America/New_York')
SESSION_OPEN_MINUTE = 9 * 60 + 30
SESSION_CLOSE_MINUTE = 16 * 60
BUCKET_MINUTES = 15
BUCKET_COUNT = (SESSION_CLOSE_MINUTE - SESSION_OPEN_MINUTE) // BUCKET_MINUTES
LOOKBACK_SESSIONS = 5
MIN_BASELINE_SESSIONS = 3


def symbol_intraday_volume_pace(store, symbol, moment, feed):
    """Return a completed same-time volume bucket against up to five prior sessions.

    This is deliberately scoped to one symbol and one provider feed. It fails closed
    when the exchange calendar, a fresh current-session minute bar, or enough
    same-time history is unavailable.
    """
    if feed not in PRICE_FEEDS or not isinstance(moment, dt.datetime) or moment.tzinfo is None:
        return None
    moment = moment.astimezone(UTC)
    local_moment = moment.astimezone(EASTERN)
    session_info = market_session_status(moment)
    if session_info.get('state') != 'open' or session_info.get('session_date') != local_moment.date().isoformat():
        return None

    session_open = dt.datetime.combine(local_moment.date(), dt.time(9, 30), tzinfo=EASTERN)
    open_utc = session_open.astimezone(UTC)
    latest_rows = store.rows(
        '''SELECT timestamp FROM intraday_bars
           WHERE symbol=? AND feed=? AND timestamp>=? AND timestamp<=?
           ORDER BY timestamp DESC LIMIT 1''',
        (symbol, feed, open_utc.isoformat(), moment.isoformat()))
    if not latest_rows:
        return None
    try:
        latest_bar = parse_time(latest_rows[0]['timestamp']).astimezone(UTC)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if latest_bar > moment or moment - latest_bar > dt.timedelta(minutes=3):
        return None

    observed_end = min(moment, latest_bar + dt.timedelta(minutes=1))
    elapsed_minutes = int((observed_end - open_utc).total_seconds() // 60)
    completed_buckets = max(0, elapsed_minutes // BUCKET_MINUTES)
    bucket_index = completed_buckets - 1
    if bucket_index < 0:
        return None

    try:
        session_close = parse_time(session_info['close_at']).astimezone(UTC)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    bucket_start = session_open + dt.timedelta(minutes=bucket_index * BUCKET_MINUTES)
    bucket_end = bucket_start + dt.timedelta(minutes=BUCKET_MINUTES)
    if bucket_end.astimezone(UTC) > session_close:
        return None

    current_day = local_moment.date()
    sample_days = [current_day - dt.timedelta(days=offset) for offset in range(8, -1, -1)]
    ranges = []
    parameters = [symbol, feed]
    for sample_day in sample_days:
        if sample_day.weekday() >= 5:
            continue
        start = dt.datetime.combine(sample_day, dt.time(9, 30), tzinfo=EASTERN)
        start += dt.timedelta(minutes=bucket_index * BUCKET_MINUTES)
        end = start + dt.timedelta(minutes=BUCKET_MINUTES)
        ranges.append('(timestamp>=? AND timestamp<?)')
        parameters.extend((start.astimezone(UTC).isoformat(), end.astimezone(UTC).isoformat()))
    if not ranges:
        return None
    rows = store.rows(
        'SELECT timestamp,volume FROM intraday_bars WHERE symbol=? AND feed=? AND ('
        + ' OR '.join(ranges) + ') ORDER BY timestamp',
        parameters)

    volume_by_day = {}
    for row in rows:
        try:
            stamp = parse_time(row['timestamp']).astimezone(UTC)
            volume = float(row['volume'])
            if not math.isfinite(volume) or volume < 0 or stamp > moment:
                continue
            day = stamp.astimezone(EASTERN).date()
            volume_by_day[day] = volume_by_day.get(day, 0.0) + volume
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            continue

    current_volume = volume_by_day.get(current_day)
    prior_days = sorted(day for day in volume_by_day if day < current_day)[-LOOKBACK_SESSIONS:]
    if current_volume is None or len(prior_days) < MIN_BASELINE_SESSIONS:
        return None
    prior_volumes = [volume_by_day[day] for day in prior_days]
    average_volume = fmean(prior_volumes)
    if average_volume <= 0:
        return None
    return {
        'ratio': current_volume / average_volume,
        'current_volume': current_volume,
        'average_volume': average_volume,
        'baseline_sessions': len(prior_days),
        'bucket_start': bucket_start.strftime('%H:%M'),
        'bucket_end': bucket_end.strftime('%H:%M'),
        'session': current_day.isoformat(),
        'as_of': latest_bar.isoformat(),
        'feed': feed,
    }


def time_of_day_volume_profile(store, moment=None):
    """Compare each tracked stock's 15-minute volume to its own recent same-time average."""
    moment = moment or dt.datetime.now(UTC)
    if moment.tzinfo is None:
        raise ValueError('Include a timezone in the market profile time')
    moment = moment.astimezone(UTC)
    local_now = moment.astimezone(EASTERN)
    feed = store.settings().get('alpaca_price_feed', 'iex')
    if feed not in PRICE_FEEDS:
        feed = 'iex'
    symbols = sorted({item['symbol'] for item in store.instruments()
                      if item.get('verified') and item.get('status') == 'watching'})
    empty = {
        'feed': feed, 'session': None, 'as_of': None, 'is_live': False,
        'symbols_total': len(symbols), 'symbols_current': 0, 'symbols_with_baseline': 0,
        'lookback_sessions': 0, 'bucket_minutes': BUCKET_MINUTES,
        'buckets': [],
        'note': 'Each point is the median per-stock volume ratio for the same clock-time bucket. '
                'A stock needs at least three of the previous five saved sessions; missing bars are omitted.'
    }
    if not symbols:
        return empty

    cutoff = (moment - dt.timedelta(days=8)).isoformat()
    placeholders = ','.join('?' for _ in symbols)
    bars = store.rows(
        f'''SELECT symbol,timestamp,volume FROM intraday_bars
            WHERE feed=? AND timestamp>=? AND symbol IN ({placeholders})
            ORDER BY timestamp''',
        (feed, cutoff, *symbols))

    by_symbol_day = {}
    latest_by_symbol = {}
    sessions = set()
    for row in bars:
        try:
            stamp = parse_time(row['timestamp']).astimezone(UTC)
            volume = float(row['volume'])
            if not math.isfinite(volume) or volume < 0 or stamp > moment:
                continue
            local = stamp.astimezone(EASTERN)
            if local.weekday() >= 5:
                continue
            minute = local.hour * 60 + local.minute
            if not SESSION_OPEN_MINUTE <= minute < SESSION_CLOSE_MINUTE:
                continue
            bucket = (minute - SESSION_OPEN_MINUTE) // BUCKET_MINUTES
            day = local.date()
            sessions.add(day)
            values = by_symbol_day.setdefault(row['symbol'], {}).setdefault(day, {})
            values[bucket] = values.get(bucket, 0.0) + volume
            if day not in latest_by_symbol.setdefault(row['symbol'], {}) or stamp > latest_by_symbol[row['symbol']][day]:
                latest_by_symbol[row['symbol']][day] = stamp
        except (KeyError, TypeError, ValueError, OverflowError):
            continue

    if not sessions:
        return empty
    session = max(sessions)
    previous_sessions = sorted(day for day in sessions if day < session)[-LOOKBACK_SESSIONS:]
    is_live = (session == local_now.date()
               and SESSION_OPEN_MINUTE <= local_now.hour * 60 + local_now.minute < SESSION_CLOSE_MINUTE)
    latest_candidates = [stamps[session] for symbol, stamps in latest_by_symbol.items()
                         if session in stamps]
    if is_live:
        max_age = dt.timedelta(minutes=max(15, PRICE_FEEDS[feed]['freshness_minutes'] + 5))
        valid_symbols = {
            symbol for symbol, stamps in latest_by_symbol.items()
            if session in stamps and dt.timedelta(0) <= moment - stamps[session] <= max_age
        }
        current_latest = max((latest_by_symbol[symbol][session] for symbol in valid_symbols), default=None)
        observed_end = min(moment, current_latest + dt.timedelta(minutes=1)) if current_latest else None
    else:
        valid_symbols = {symbol for symbol in latest_by_symbol if session in latest_by_symbol[symbol]}
        current_latest = max(latest_candidates, default=None)
        observed_end = current_latest + dt.timedelta(minutes=1) if current_latest else None

    complete_buckets = 0
    if observed_end:
        local_end = observed_end.astimezone(EASTERN)
        elapsed = local_end.hour * 60 + local_end.minute - SESSION_OPEN_MINUTE
        complete_buckets = max(0, min(BUCKET_COUNT, elapsed // BUCKET_MINUTES))

    buckets = []
    symbols_with_baseline = set()
    for index in range(BUCKET_COUNT):
        ratios = []
        baseline_counts = []
        if index < complete_buckets:
            for symbol in valid_symbols:
                current = by_symbol_day.get(symbol, {}).get(session, {}).get(index)
                if current is None:
                    continue
                history = [by_symbol_day.get(symbol, {}).get(day, {}).get(index)
                           for day in previous_sessions]
                history = [value for value in history if value is not None]
                if len(history) < MIN_BASELINE_SESSIONS:
                    continue
                average = fmean(history)
                if average <= 0:
                    continue
                ratios.append(current / average)
                baseline_counts.append(len(history))
                symbols_with_baseline.add(symbol)
        offset = index * BUCKET_MINUTES
        start_minute = SESSION_OPEN_MINUTE + offset
        end_minute = start_minute + BUCKET_MINUTES
        buckets.append({
            'start': f'{start_minute // 60:02d}:{start_minute % 60:02d}',
            'end': f'{end_minute // 60:02d}:{end_minute % 60:02d}',
            'ratio': median(ratios) if ratios else None,
            'symbols': len(ratios),
            'baseline_sessions': median(baseline_counts) if baseline_counts else 0,
        })

    return {
        'feed': feed,
        'session': session.isoformat(),
        'as_of': current_latest.isoformat() if current_latest else None,
        'is_live': is_live,
        'symbols_total': len(symbols),
        'symbols_current': len(valid_symbols),
        'symbols_with_baseline': len(symbols_with_baseline),
        'lookback_sessions': len(previous_sessions),
        'bucket_minutes': BUCKET_MINUTES,
        'buckets': buckets,
        'note': 'Each point is the median per-stock volume ratio for the same clock-time bucket. '
                'A stock needs at least three of the previous five saved sessions; missing bars are omitted. '
                'This describes saved trade activity, not price direction or market-wide volume.',
    }
