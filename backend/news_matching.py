"""Explain saved news links using the same conservative rules as ingestion."""
import html
import re

# Conservative entity rules adapted from the user's supplied Folio side build.
# They add navigation hints only; name matches never assert exposure or impact.
ENTITY_NAMES = {
    'AI': ('C3.ai',),
    'AMZN': ('Amazon',), 'GOOGL': ('Alphabet', 'Google'), 'RKLB': ('Rocket Lab',),
    'SHOP': ('Shopify',), 'TEM': ('Tempus AI',), 'TSM': ('TSMC',),
    'AMD': ('Advanced Micro Devices',), 'MRVL': ('Marvell',), 'HIMS': ('Hims & Hers',),
}
CONTEXTUAL_ALIASES = {
    'META': ('Meta', r'\b(?:shares?|stock|earnings|zuckerberg|llama|facebook|instagram|platforms|reality labs)\b'),
    'ARM': ('Arm', r'\b(?:shares?|stock|earnings|holdings|softbank|chip designer|chip design|licensing)\b'),
    'AMD': ('AMD', r'\b(?:shares?|stock|earnings|chips?|semiconductors?|ryzen|epyc|radeon|gpu|processors?)\b'),
}
AMBIGUOUS_NAMES = {
    'micron': r'\b(?:shares?|stock|earnings|memory|hbm|dram|nand|semiconductors?|chips?)\b',
    'rumble': r'\b(?:shares?|stock|earnings|video platform|streaming platform|cloud business)\b',
}
AMBIGUOUS_BARE_TICKERS = {'META', 'LITE', 'TRUE', 'OPEN', 'EVER', 'FUND', 'CASH'}


def _normalize_news_entity(text):
    return re.sub(r'[^a-z0-9]+', ' ', html.unescape(str(text or '')).lower()).strip()


def _phrase_in_normalized(phrase, text):
    phrase = _normalize_news_entity(phrase)
    if not phrase:
        return False
    pattern = r'(?<![a-z0-9])' + re.escape(phrase).replace(r'\ ', r'\s+') + r'(?![a-z0-9])'
    return re.search(pattern, text) is not None


def _match_news_entity(symbol, names, raw, normalized):
    escaped = re.escape(symbol)
    if re.search(r'(?<![A-Za-z0-9$])\$' + escaped + r'(?![A-Za-z0-9]|[.\-][A-Za-z0-9])', raw):
        return {'basis': 'explicit cashtag', 'matched_text': '$' + symbol}
    if re.search(r'(?i:\b(?:NASDAQ|NYSE|NYSEARCA|AMEX)\s*[:\-]\s*)' + escaped + r'(?![A-Za-z0-9]|[.\-][A-Za-z0-9])', raw):
        return {'basis': 'exchange-qualified ticker', 'matched_text': symbol}
    for name in names:
        normalized_name = _normalize_news_entity(name)
        if len(normalized_name) < 4 or not _phrase_in_normalized(name, normalized):
            continue
        if normalized_name == symbol.lower() and (len(symbol) <= 3 or symbol in AMBIGUOUS_BARE_TICKERS):
            continue
        context = AMBIGUOUS_NAMES.get(normalized_name)
        if context and not re.search(context, normalized, re.I):
            continue
        return {'basis': 'company-name text', 'matched_text': name}
    alias = CONTEXTUAL_ALIASES.get(symbol)
    if alias:
        name, context = alias
        spelling = '(?:' + re.escape(name) + '|' + re.escape(name.upper()) + ')'
        if (re.search(r'(?<![A-Za-z0-9])' + spelling + r'(?![A-Za-z0-9]|[- ](?i:analysis)\b)', raw)
                and re.search(context, normalized, re.I)):
            return {'basis': 'contextual company name', 'matched_text': name}
    if (len(symbol) >= 4 and symbol not in AMBIGUOUS_BARE_TICKERS
            and re.search(r'(?<![A-Za-z0-9])' + escaped + r'(?![A-Za-z0-9]|[.\-][A-Za-z0-9])', raw)):
        return {'basis': 'uppercase ticker text', 'matched_text': symbol}
    return None


def explicit_tracked_mentions(title, summary, current_symbol, instruments):
    """Find exact tracked-name/ticker mentions for navigation; never infer relationships."""
    raw = html.unescape(str(title or '') + '\n' + str(summary or ''))
    normalized = _normalize_news_entity(raw)
    active = [item for item in instruments if item.get('verified') and item.get('status') == 'watching']
    entities = {}
    for item in active:
        symbol = str(item.get('symbol') or '').upper()
        if not symbol:
            continue
        entities.setdefault(symbol, set()).add(str(item.get('name') or ''))
        underlying = (item.get('tracking') or {}).get('underlying')
        if underlying:
            entities.setdefault(str(underlying).upper(), set())
    matched = {}
    for symbol, names in entities.items():
        names.update(ENTITY_NAMES.get(symbol, ()))
        match = _match_news_entity(symbol, sorted((name for name in names if name), key=lambda value: (-len(value), value)), raw, normalized)
        if match:
            matched[symbol] = match
    by_symbol = {str(item.get('symbol') or '').upper(): item for item in active}
    result = []
    current = str(current_symbol or '').strip().upper()
    for item in active:
        symbol = str(item.get('symbol') or '').upper()
        if not symbol or symbol == current:
            continue
        underlying = str((item.get('tracking') or {}).get('underlying') or '').upper()
        entity = symbol if symbol in matched else underlying if underlying in matched else None
        if not entity:
            continue
        result.append({
            'symbol': symbol,
            'name': str(item.get('name') or symbol),
            'matched_symbol': entity,
            'relationship': 'direct' if entity == symbol else 'underlying',
            **matched[entity],
        })
    return sorted(result, key=lambda item: item['symbol'])


def _visible_text_match(event, instrument):
    """Mirror providers.publisher_mentions_instrument and return its evidence basis."""
    raw = html.unescape(str(event.get('title') or '') + ' ' + str(event.get('summary') or ''))
    normalized = re.sub(r'[^a-z0-9]+', ' ', raw.lower()).strip()
    name = re.sub(r'[^a-z0-9]+', ' ', str(instrument.get('name') or '').lower()).strip()
    if len(name) >= 5:
        pattern = r'(?<![a-z0-9])' + re.escape(name).replace(r'\ ', r'\s+') + r'(?![a-z0-9])'
        if re.search(pattern, normalized):
            return {'basis': 'company-name text', 'matched_text': instrument['name']}

    symbol = str(instrument.get('symbol') or '')
    ticker_match = len(symbol) >= 4 and re.search(
        r'(?<![A-Za-z0-9])' + re.escape(symbol) + r'(?![A-Za-z0-9])', raw) is not None
    if symbol == 'MULL' and ticker_match:
        ticker_match = re.search(
            r'(?:\$MULL\b|\b(?:NASDAQ|NYSE|NYSEARCA)\s*:\s*MULL\b|\(MULL\)|\bMULL\s+(?:ETF|fund|shares|stock)\b)',
            raw) is not None
    if ticker_match:
        return {'basis': 'uppercase ticker text', 'matched_text': symbol}
    return None


def explain_event_match(event, instruments, feeds):
    """Return an explanation only when the saved ticker link has a known basis."""
    symbol = str(event.get('symbol') or '').strip().upper()
    instrument = next((item for item in instruments if item['symbol'] == symbol), None)
    if not instrument or not instrument.get('verified') or instrument.get('status') != 'watching':
        return None

    if event.get('kind') == 'company' and any(
            feed.get('enabled') and feed.get('symbol') == symbol and feed.get('label') == event.get('source')
            for feed in feeds):
        return {'symbol': symbol, 'matched_symbol': symbol, 'relationship': 'direct',
                'basis': 'configured source feed'}

    if event.get('kind') != 'news':
        return None
    match = _visible_text_match(event, instrument)
    if not match:
        return None
    return {'symbol': symbol, 'matched_symbol': symbol, 'relationship': 'direct', **match}
