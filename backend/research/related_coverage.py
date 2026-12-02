"""Conservative matching of already-saved, ticker-specific news coverage.

Adapted from the user's supplied Folio side build. Similarity and timing are
discovery aids only; they do not establish that two sources describe the same
event or independently corroborate a claim.
"""
import re
import urllib.parse

from ..source_url_identity import source_url_identity
from ..store import UTC, parse_time

STOP_WORDS = frozenset({
    'about','after','amid','and','are','around','been','before','being','between','but','company','could',
    'from','have','into','its','more','new','news','over','says','said','share','shares','stock','stocks',
    'that','their','there','these','they','this','those','through','today','update','updates','was','were',
    'what','when','which','while','with','would','will','report','reports','announces','announce','announced',
    'plans','plan','seeks','seek','firm','firms','investor','investors','group','inc','corp','corporation',
})
WIRE_PATTERNS = (
    ('PR Newswire', re.compile(r'\b(?:PR\s*Newswire|PRNewswire|PRN)\b', re.I), re.compile(r'/pr-?newswire|/prnewswire', re.I)),
    ('Business Wire', re.compile(r'\b(?:Business\s*Wire|BusinessWire)\b', re.I), re.compile(r'/business-?wire|/businesswire', re.I)),
    ('GlobeNewswire', re.compile(r'\b(?:Globe\s*Newswire|GlobeNewswire)\b', re.I), re.compile(r'/globenewswire', re.I)),
    ('Newsfile', re.compile(r'\bNewsfile(?:\s+Corp)?\b', re.I), re.compile(r'/newsfile', re.I)),
    ('Accesswire', re.compile(r'\bAccesswire\b', re.I), re.compile(r'/accesswire', re.I)),
    ('Reuters', re.compile(r'\b(?:Reuters|Thomson\s+Reuters)\b', re.I), re.compile(r'/reuters', re.I)),
    ('Associated Press', re.compile(r'\b(?:Associated\s+Press|AP)\b', re.I), re.compile(r'/associated-press', re.I)),
    ('Bloomberg', re.compile(r'\bBloomberg(?:\s+News)?\b', re.I), re.compile(r'/bloomberg', re.I)),
)


def domain(url):
    try:
        parsed = urllib.parse.urlsplit(url or '')
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            return ''
        return parsed.hostname.lower().removeprefix('www.')
    except (TypeError, ValueError):
        return ''


def terms(item, company_name, symbol):
    excluded = set(STOP_WORDS) | {str(symbol or '').casefold()}
    excluded.update(token for token in re.findall(r'[a-z0-9]{3,}', str(company_name or '').casefold()))
    text = (str(item.get('title') or '') + ' ' + str(item.get('summary') or '')[:900]).casefold()
    return {token for token in re.findall(r'[a-z0-9]{3,}', text) if token not in excluded}


def detect_wire_services(item):
    combined = f"{item.get('title') or ''} {item.get('summary') or ''}"
    url = str(item.get('url') or '')
    return sorted(name for name, text_pattern, url_pattern in WIRE_PATTERNS
                  if text_pattern.search(combined) or url_pattern.search(url))


def phrase_overlap_pct(anchor, item, company_name, symbol):
    excluded = set(STOP_WORDS) | {str(symbol or '').casefold()}
    excluded.update(token for token in re.findall(r'[a-z0-9]{3,}', str(company_name or '').casefold()))

    def phrases(value):
        text = (str(value.get('title') or '') + ' ' + str(value.get('summary') or '')[:900]).casefold()
        words = [word for word in re.findall(r'[a-z0-9]{3,}', text) if word not in excluded]
        return set(zip(words, words[1:]))

    left, right = phrases(anchor), phrases(item)
    smaller = min(len(left), len(right))
    shared = len(left & right)
    if smaller < 8 or shared < 8:
        return None
    score = round(shared * 100 / smaller)
    return score if score >= 70 else None


def _candidate_match(anchor, item, company_name, moment, window_hours):
    if item.get('symbol') != anchor.get('symbol') or item.get('id') == anchor.get('id') or item.get('occurs_at') is not None:
        return None
    item_domain = domain(item.get('url'))
    if not item_domain:
        return None
    try:
        anchor_time = parse_time(anchor['published_at']).astimezone(UTC)
        item_time = parse_time(item['published_at']).astimezone(UTC)
        moment = moment.astimezone(UTC)
    except (KeyError, ValueError, TypeError):
        return None
    delta = abs((item_time - anchor_time).total_seconds())
    if item_time > moment or delta > window_hours * 3600:
        return None
    anchor_terms = terms(anchor, company_name, anchor['symbol'])
    item_terms = terms(item, company_name, anchor['symbol'])
    shared = sorted(anchor_terms & item_terms)
    smaller = min(len(anchor_terms), len(item_terms))
    if len(shared) < 2 or not smaller or len(shared) / smaller < 0.30:
        return None
    anchor_wires = detect_wire_services(anchor)
    item_wires = detect_wire_services(item)
    shared_wires = sorted(set(anchor_wires) & set(item_wires))
    all_wires = sorted(set(anchor_wires) | set(item_wires))
    phrase_score = phrase_overlap_pct(anchor, item, company_name, anchor['symbol'])
    clue = None
    if shared_wires:
        clue = f"Both items mention {', '.join(shared_wires)}; different publisher domains do not establish independent reporting."
    elif phrase_score is not None:
        clue = f"High wording overlap ({phrase_score}% of the smaller phrase set); check for copied or syndicated wording at the original sources."
    elif all_wires:
        clue = f"Wire-service wording detected ({', '.join(all_wires)}); confirm the original attribution."
    return {
        'id': item['id'], 'symbol': item['symbol'], 'kind': item['kind'], 'title': item['title'],
        'url': item['url'], 'source': item['source'], 'published_at': item['published_at'],
        'source_domain': item_domain, 'shared_terms': shared,
        'match_percent': round(len(shared) * 100 / smaller),
        'phrase_overlap_pct': phrase_score, 'hours_apart': round(delta / 3600, 1),
        'syndication_clue': clue, 'wire_services': all_wires,
        '_sort': (len(shared), len(shared) / smaller, delta),
    }


def find_related(anchor, candidates, company_name, moment, limit=5, window_hours=72, saved_page_urls=()):
    """Rank saved, same-ticker items on distinct domains by text and time."""
    anchor_domain = domain(anchor.get('url'))
    if not anchor_domain:
        return []
    matches = []
    for item in candidates:
        if domain(item.get('url')) == anchor_domain:
            continue
        row = _candidate_match(anchor, item, company_name, moment, window_hours)
        if row:
            row['publisher_page_saved'] = item['kind'] in ('news','company') and str(item.get('url') or '').strip() in saved_page_urls
            matches.append(row)
    matches.sort(key=lambda row: (not row['publisher_page_saved'], -row['_sort'][0], -row['_sort'][1], row['_sort'][2],
                                  str(row.get('source') or '').casefold(), str(row['id'])))
    result, seen_domains = [], set()
    for item in matches:
        item_domain = item['source_domain']
        if item_domain in seen_domains:
            continue
        seen_domains.add(item_domain)
        item.pop('_sort', None)
        result.append(item)
        if len(result) >= limit:
            break
    return result


def find_timeline(anchor, candidates, company_name, moment, limit=12, window_hours=72):
    """Show the stored, text-matched chronology, including same-domain items."""
    anchor_domain = domain(anchor.get('url'))
    if not anchor_domain:
        return []
    try:
        anchor_time = parse_time(anchor['published_at']).astimezone(UTC)
    except (KeyError, ValueError, TypeError):
        return []
    anchor_wires = detect_wire_services(anchor)
    rows = [{
        'id': anchor['id'], 'symbol': anchor['symbol'], 'kind': anchor['kind'], 'title': anchor['title'],
        'url': anchor['url'], 'source': anchor['source'], 'source_domain': anchor_domain,
        'published_at': anchor['published_at'], 'shared_terms': [], 'hours_apart': 0,
        'is_anchor': True, 'domain_relation': 'selected source', 'syndication_clue': None,
        'wire_services': anchor_wires,
    }]
    candidates_found = []
    for item in candidates:
        match = _candidate_match(anchor, item, company_name, moment, window_hours)
        if not match:
            continue
        match['is_anchor'] = False
        match['domain_relation'] = 'same publisher domain' if match['source_domain'] == anchor_domain else 'other publisher domain'
        candidates_found.append(match)
    candidates_found.sort(key=lambda row: (-row['_sort'][0], -row['_sort'][1], row['_sort'][2],
                                           str(row.get('source') or '').casefold(), str(row['id'])))
    seen_urls = {source_url_identity(anchor.get('url')) or anchor.get('url')}
    distinct = []
    for item in candidates_found:
        identity = source_url_identity(item.get('url')) or item.get('url')
        if identity and identity in seen_urls:
            continue
        if identity:
            seen_urls.add(identity)
        item.pop('_sort', None)
        distinct.append(item)
        if len(distinct) >= max(0, limit - 1):
            break
    rows.extend(distinct)
    rows.sort(key=lambda row: (parse_time(row['published_at']).astimezone(UTC), not row['is_anchor'], row['id']))
    return rows[:limit]
