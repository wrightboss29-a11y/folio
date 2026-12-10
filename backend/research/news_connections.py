"""Show tracked tickers that share an exact canonical saved article URL."""

from ..news_matching import explain_event_match
from ..source_url_identity import source_url_identity


def canonical_source_ticker_links(connection, items, snapshot, as_of, instruments, feeds, limit=12):
    """Map each archive item ID to other active tickers saved against its URL.

    Only Folio's existing URL normalization is used. This is a saved-source
    navigation aid; it does not infer that the companies are related or that
    the article describes both companies.
    """
    identities = {
        item['url']: source_url_identity(item['url']) or item['url']
        for item in items
        if isinstance(item.get('url'), str) and item['url']
    }
    keys = sorted(set(identities.values()))
    if not keys:
        return {}

    by_key = {key: {} for key in keys}
    for offset in range(0, len(keys), 300):
        chunk = keys[offset:offset + 300]
        marks = ','.join('?' for _ in chunk)
        rows = connection.execute(f'''
            SELECT e.id,u.identity,e.symbol,e.kind,e.title,e.summary,e.url,e.source,e.published_at,i.name
            FROM event_url_identities u
            JOIN events e ON e.id=u.event_id
            JOIN instruments i ON i.symbol=e.symbol
            WHERE u.identity IN ({marks}) AND e.rowid<=? AND e.occurs_at IS NULL
              AND e.kind IN ('news','company','filing')
              AND i.verified=1 AND i.status='watching'
              AND julianday(e.published_at)<=julianday(?)
            ORDER BY u.identity,e.symbol,e.published_at,e.id
        ''', chunk + [snapshot, as_of])
        for row in rows:
            attribution = explain_event_match(dict(row), instruments, feeds)
            relationship = attribution.get('relationship') if attribution else 'direct'
            matched_symbol = attribution.get('matched_symbol') if attribution else row['symbol']
            candidate = {
                'symbol': row['symbol'],
                'name': row['name'],
                'matched_symbol': matched_symbol,
                'relationship': relationship if relationship in ('direct', 'underlying') else 'direct',
            }
            current = by_key[row['identity']].get(row['symbol'])
            if current is None or current['relationship'] == 'underlying' and candidate['relationship'] == 'direct':
                by_key[row['identity']][row['symbol']] = candidate

    result = {}
    for item in items:
        symbol_map = by_key.get(identities.get(item.get('url')), {})
        other = [entry for symbol, entry in sorted(symbol_map.items()) if symbol != item.get('symbol')]
        if other:
            result[item['id']] = {'items': other[:limit], 'total_count': len(other)}
    return result
