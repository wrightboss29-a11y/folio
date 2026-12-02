"""Calculate intraday changes from saved bars and current feed snapshots."""
import datetime as dt
import math
from bisect import bisect_right
from zoneinfo import ZoneInfo

from .market_price_feeds import price_feed
from .store import parse_time


def hourly_moves(store, moment=None):
    moment = moment or dt.datetime.now(dt.timezone.utc)
    feed = store.settings().get('alpaca_price_feed', 'iex')
    max_age = dt.timedelta(minutes=price_feed(feed).get('freshness_minutes', 15))
    with store.db() as connection:
        quotes = connection.execute("""SELECT q.symbol,q.close,q.timestamp FROM live_quotes q
            JOIN instruments i ON i.symbol=q.symbol
            WHERE q.feed=? AND i.verified=1 AND i.status='watching'""", (feed,)).fetchall()
        cutoff = (moment - dt.timedelta(hours=3, minutes=30)).isoformat()
        bars = connection.execute("""SELECT b.symbol,b.timestamp,b.close FROM instruments i
            CROSS JOIN intraday_bars b ON b.symbol=i.symbol
            WHERE b.feed=? AND b.timestamp>=? AND i.verified=1 AND i.status='watching'
            ORDER BY b.symbol,b.timestamp""", (feed, cutoff)).fetchall()
    by_symbol = {}
    for row in bars:
        try:
            close = row['close']
            if math.isfinite(close) and close > 0:
                stamp = parse_time(row['timestamp']).astimezone(dt.timezone.utc)
                by_symbol.setdefault(row['symbol'], []).append((stamp, close))
        except (ValueError, TypeError, OverflowError):
            continue
    result = []
    fresh_count = 0
    zone = ZoneInfo('America/New_York')
    for quote in quotes:
        try:
            end = parse_time(quote['timestamp']).astimezone(dt.timezone.utc)
            session = end.astimezone(zone).date()
            if (not dt.timedelta(0) <= moment-end <= max_age or not math.isfinite(quote['close'])
                    or not quote['close'] > 0 or session != moment.astimezone(zone).date()):
                continue
            fresh_count += 1
            samples = sorted(by_symbol.get(quote['symbol'], []))
            moves = {}
            for hours in (1, 2):
                target = end - dt.timedelta(hours=hours)
                index = bisect_right(samples, (target, math.inf)) - 1
                if index >= 0:
                    stamp, baseline = samples[index]
                    if stamp < target-dt.timedelta(minutes=10) or stamp.astimezone(zone).date() != session:
                        continue
                    moves[str(hours)] = {'percent': (quote['close']/baseline-1)*100,
                                         'baseline_at': stamp.isoformat(), 'observed_at': end.isoformat()}
            if moves:
                result.append({'symbol': quote['symbol'], 'feed': feed, 'moves': moves})
        except (ValueError, TypeError, OverflowError):
            continue
    return {'items': result, 'feed': feed, 'checked_at': moment.isoformat(), 'fresh_quote_count': fresh_count}
