"""Canonical equity price-feed labels and freshness limits."""

MARKET_BENCHMARKS = {
    'SPY': 'Broad U.S. market',
    'QQQ': 'Nasdaq-100',
    'SMH': 'Semiconductors',
}

# Sector ETFs for the Market Breakdown view. Kept apart from MARKET_BENCHMARKS, which also drives the Backdrop strip.
SECTOR_BENCHMARKS = {
    'XLK': 'Technology',
    'XLC': 'Communication services',
    'XLY': 'Consumer discretionary',
    'XLF': 'Financials',
    'XLV': 'Health care',
    'XLI': 'Industrials',
    'XLE': 'Energy',
    'XLP': 'Consumer staples',
    'XLU': 'Utilities',
    'XLB': 'Materials',
    'XLRE': 'Real estate',
}
REFERENCE_SYMBOLS = {**MARKET_BENCHMARKS, **SECTOR_BENCHMARKS}

PRICE_FEEDS = {
    'iex': {
        'name': 'real-time IEX (one exchange)',
        'description': 'real-time IEX on one U.S. exchange',
        'market_label': 'Alpaca live IEX prices',
        'bar_source': 'Alpaca IEX · real-time, one exchange',
        'alert_label': 'IEX',
        'freshness_minutes': 15,
    },
    'delayed_sip': {
        'name': 'Historical SIP one-minute bars (at least 16 minutes delayed)',
        'description': 'consolidated SIP history for accounts with SIP-history access, requested at least 16 minutes behind current time; Paper Only accounts are IEX-only',
        'market_label': 'Alpaca delayed consolidated SIP prices',
        'bar_source': 'Alpaca SIP · delayed 16+ minutes, consolidated',
        'alert_label': '16+ minute delayed consolidated SIP',
        'freshness_minutes': 20,
    },
    'massive_delayed': {
        'name': 'Massive consolidated snapshots (15-minute delayed)',
        'description': '15-minute delayed consolidated U.S. stock-market snapshots from Massive',
        'market_label': 'Massive delayed stock prices',
        'bar_source': 'Massive · 15-minute delayed, consolidated',
        'alert_label': '15-minute delayed Massive',
        'freshness_minutes': 20,
    },
    'sip': {
        'name': 'real-time SIP (all U.S. exchanges)',
        'description': 'real-time consolidated SIP across U.S. exchanges',
        'market_label': 'Alpaca live SIP prices',
        'bar_source': 'Alpaca SIP · real-time, all U.S. exchanges',
        'alert_label': 'real-time SIP',
        'freshness_minutes': 15,
    },
}


def price_feed(feed):
    """Return canonical feed metadata; unknown stored values safely use IEX."""
    return PRICE_FEEDS.get(feed, PRICE_FEEDS['iex'])
