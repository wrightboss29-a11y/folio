"""Estimated market-cap tiles from filed SEC shares and Folio's saved prices."""
import datetime as dt
import math
from zoneinfo import ZoneInfo

from .market_price_feeds import PRICE_FEEDS
from .store import UTC, parse_time

MAX_SYMBOLS = 200
MAX_SHARE_AGE_DAYS = 180
MAX_PRICE_AGE_DAYS = 7
MARKET_ZONE = ZoneInfo('America/New_York')


def _positive(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _shares_by_symbol(store, symbols, today):
    if not symbols:
        return {}
    marks = ','.join('?' for _ in symbols)
    rows = store.rows(
        f'''SELECT symbol,period_end,filed,form,value,unit,tag,source_url,updated_at
            FROM financial_facts
            WHERE metric='shares_outstanding' AND period_type='instant'
              AND symbol IN ({marks})''',
        tuple(symbols))
    latest = {}
    for row in rows:
        shares = _positive(row.get('value'))
        if not shares or str(row.get('unit', '')).lower() != 'shares':
            continue
        try:
            as_of = dt.date.fromisoformat(row['period_end'])
            filed = dt.date.fromisoformat(row['filed'])
        except (KeyError, TypeError, ValueError):
            continue
        if as_of > today or filed > today + dt.timedelta(days=1):
            continue
        rank = (as_of, filed, str(row.get('updated_at') or ''))
        if row['symbol'] not in latest or rank > latest[row['symbol']]['rank']:
            latest[row['symbol']] = {'rank': rank, 'shares': shares, 'as_of': as_of,
                'filed': filed, 'form': str(row.get('form') or ''),
                'source_url': str(row.get('source_url') or '')}
    return latest


def market_cap_treemap(store, moment=None):
    """Build a bounded estimate; never substitute missing shares or prices."""
    moment = moment or dt.datetime.now(UTC)
    if moment.tzinfo is None:
        raise ValueError('Include a timezone in the treemap time')
    moment = moment.astimezone(UTC)
    today = moment.astimezone(MARKET_ZONE).date()
    feed = store.settings().get('alpaca_price_feed', 'iex')
    if feed not in PRICE_FEEDS:
        feed = 'iex'

    active = [item for item in store.instruments()
              if item.get('verified') and item.get('status') == 'watching']
    eligible = []
    for item in active:
        tracking = item.get('tracking') or {}
        if item.get('cik') and tracking.get('sec_eligible', True):
            eligible.append(item)
    eligible = sorted(eligible, key=lambda item: item['symbol'])[:MAX_SYMBOLS]
    symbols = [item['symbol'] for item in eligible]
    shares = _shares_by_symbol(store, symbols, today)
    bars_by_symbol = {symbol: [] for symbol in symbols}
    if symbols:
        marks = ','.join('?' for _ in symbols)
        recent_bars = store.rows(
            f'''WITH ranked AS (
                   SELECT symbol,date,close,source,
                          ROW_NUMBER() OVER(PARTITION BY symbol ORDER BY date DESC) AS rank
                   FROM bars WHERE symbol IN ({marks}))
                SELECT symbol,date,close,source FROM ranked WHERE rank<=2
                ORDER BY symbol,date''', tuple(symbols))
        for bar in recent_bars:
            bars_by_symbol[bar['symbol']].append(bar)
    quotes = ({row['symbol']: row for row in store.rows(
        f"SELECT * FROM live_quotes WHERE symbol IN ({','.join('?' for _ in symbols)})", tuple(symbols))}
        if symbols else {})

    included = []
    excluded = {'no_reported_shares': 0, 'stale_shares': 0,
                'no_recent_price': 0, 'invalid_estimate': 0}
    for item in eligible:
        symbol = item['symbol']
        share = shares.get(symbol)
        if not share:
            excluded['no_reported_shares'] += 1
            continue
        shares_age = (today - share['as_of']).days
        if shares_age > MAX_SHARE_AGE_DAYS:
            excluded['stale_shares'] += 1
            continue

        bars = bars_by_symbol.get(symbol, [])
        bars = [bar for bar in bars if _positive(bar.get('close'))]
        latest_bar = bars[-1] if bars else None
        prior_bar = bars[-2] if len(bars) > 1 else None
        quote = quotes.get(symbol)
        if quote and quote.get('feed') != feed:
            quote = None

        quote_time = None
        if quote:
            try:
                quote_time = parse_time(quote['timestamp']).astimezone(UTC)
                if quote_time > moment + dt.timedelta(minutes=3):
                    quote = None
                    quote_time = None
            except (KeyError, TypeError, ValueError, AttributeError):
                quote = None
                quote_time = None

        daily_date = None
        if latest_bar:
            try:
                daily_date = dt.date.fromisoformat(str(latest_bar['date'])[:10])
            except (KeyError, TypeError, ValueError):
                latest_bar = None

        price = None
        price_as_of = None
        price_source = ''
        price_basis = ''
        change_pct = None
        if quote and quote_time and (daily_date is None or quote_time.astimezone(MARKET_ZONE).date() >= daily_date):
            price = _positive(quote.get('close'))
            price_as_of = quote_time.isoformat()
            price_source = str(quote.get('feed') or feed)
            price_basis = 'saved quote'
            previous = _positive(quote.get('previous_close'))
            if not previous and daily_date and quote_time.astimezone(MARKET_ZONE).date() == daily_date and prior_bar:
                previous = _positive(prior_bar.get('close'))
            elif not previous and latest_bar and daily_date and quote_time.astimezone(MARKET_ZONE).date() > daily_date:
                previous = _positive(latest_bar.get('close'))
            if price and previous:
                change_pct = (price / previous - 1) * 100
        elif latest_bar and daily_date:
            price = _positive(latest_bar.get('close'))
            price_as_of = daily_date.isoformat()
            price_source = str(latest_bar.get('source') or 'saved daily bar')
            price_basis = 'daily close'
            previous = _positive(prior_bar.get('close')) if prior_bar else None
            if price and previous:
                change_pct = (price / previous - 1) * 100

        if not price or not price_as_of:
            excluded['no_recent_price'] += 1
            continue
        try:
            price_date = (parse_time(price_as_of).astimezone(MARKET_ZONE).date()
                          if 'T' in price_as_of else dt.date.fromisoformat(price_as_of))
        except (TypeError, ValueError, AttributeError):
            excluded['no_recent_price'] += 1
            continue
        price_age_days = (today - price_date).days
        if price_age_days < 0 or price_age_days > MAX_PRICE_AGE_DAYS:
            excluded['no_recent_price'] += 1
            continue

        cap = share['shares'] * price
        if not math.isfinite(cap) or cap <= 0 or cap > 1e18:
            excluded['invalid_estimate'] += 1
            continue
        if change_pct is not None and not math.isfinite(change_pct):
            change_pct = None
        quote_age_minutes = None
        quote_fresh = False
        if price_basis == 'saved quote' and quote_time:
            quote_age_minutes = max(0, (moment - quote_time).total_seconds() / 60)
            quote_fresh = quote_age_minutes <= PRICE_FEEDS[feed]['freshness_minutes']

        included.append({
            'symbol': symbol, 'name': item['name'], 'groups': item.get('groups') or [],
            'market_cap_estimate': cap, 'shares_outstanding': share['shares'],
            'shares_as_of': share['as_of'].isoformat(), 'shares_filed': share['filed'].isoformat(),
            'shares_form': share['form'], 'shares_age_days': shares_age,
            'shares_source_url': share['source_url'], 'price': price,
            'price_as_of': price_as_of, 'price_source': price_source,
            'price_basis': price_basis, 'price_age_days': price_age_days,
            'quote_age_minutes': round(quote_age_minutes, 1) if quote_age_minutes is not None else None,
            'quote_fresh': quote_fresh, 'daily_change_pct': round(change_pct, 4) if change_pct is not None else None,
        })

    included.sort(key=lambda row: (-row['market_cap_estimate'], row['symbol']))
    return {
        'as_of': moment.isoformat(), 'feed': feed,
        'tracked_verified': len(active), 'eligible_issuers': len(eligible),
        'included': len(included), 'max_symbols': MAX_SYMBOLS,
        'max_share_age_days': MAX_SHARE_AGE_DAYS, 'max_price_age_days': MAX_PRICE_AGE_DAYS,
        'excluded': excluded, 'items': included,
        'note': ('Tile area is an estimate calculated from the latest eligible SEC-reported '
                 'common shares outstanding multiplied by Folio\'s latest saved price. '
                 'It is not an official real-time market-cap feed. Share counts and prices '
                 'are dated; missing, stale, fund, and unresolved instruments are excluded. '
                 'Issuer-level SEC facts may not provide an unambiguous count for every share class.'),
    }
