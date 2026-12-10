"""Conservative, source-aware clustering for the saved News archive.

Clusters are navigation and coverage aids. They do not establish independent
reporting, a shared cause, or factual agreement between publishers.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from urllib.parse import urlsplit

from ..source_url_identity import source_url_identity
from .news_wire_signals import detect_syndication

_STOP = frozenset({
    "about", "after", "amid", "also", "and", "are", "around", "been", "before", "being",
    "between", "but", "company", "could", "from", "have", "into", "its", "more", "new",
    "news", "over", "says", "said", "share", "shares", "stock", "stocks", "that", "their",
    "there", "these", "they", "this", "those", "through", "today", "update", "updates",
    "was", "were", "what", "when", "which", "while", "with", "would", "will", "report",
    "reports", "announces", "announce", "announced", "plans", "plan", "seeks", "seek", "the",
    "for", "with", "its", "from", "has", "had", "not", "into", "over", "under", "than",
})
_TOKEN = re.compile(r"[a-z0-9]{3,}")
_WINDOW_SECONDS = 72 * 60 * 60


def _tokens(item):
    text = f"{item.get('title') or ''} {item.get('text') or ''}"
    return {token for token in _TOKEN.findall(text.casefold()) if token not in _STOP}


def _symbols(item):
    raw = item.get("symbol") or ""
    return {part.strip().upper() for part in raw.split(",") if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,31}", part.strip().upper())}


def _themes(item):
    value = item.get("industry_themes") or []
    return {theme for theme in value if isinstance(theme, str) and theme.strip()}


def _timestamp(item):
    for key in ("published_at", "activity_at"):
        value = _epoch(item.get(key))
        if value is not None:
            return value
    return 0.0


def _epoch(value):
    from ..store import parse_time

    try:
        return parse_time(value).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def _domain(url):
    try:
        parsed = urlsplit(url or "")
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return ""
        return parsed.hostname.lower().removeprefix("www.")
    except (TypeError, ValueError):
        return ""


def _story_key(item):
    url = item.get("url") or ""
    return source_url_identity(url) or url or str(item.get("id") or "")


def unique_article_count(items):
    return len({_story_key(item) for item in items if isinstance(item, dict) and _story_key(item)})


def _can_join(left_key, right_key, left_tokens, right_tokens, left_time, right_time,
              left_symbols, right_symbols, left_themes, right_themes):
    if left_key and left_key == right_key:
        return True
    if not left_key or not right_key or left_key == right_key:
        return False
    if abs(left_time - right_time) > _WINDOW_SECONDS:
        return False
    shared = left_tokens & right_tokens
    if len(shared) < 3:
        return False
    smaller = min(len(left_tokens), len(right_tokens))
    larger = max(len(left_tokens), len(right_tokens))
    overlap = len(shared) / smaller if smaller else 0
    jaccard = len(shared) / len(left_tokens | right_tokens) if left_tokens or right_tokens else 0
    shared_symbols = left_symbols & right_symbols
    shared_themes = left_themes & right_themes
    if not shared_symbols and not shared_themes:
        return False
    # Broader industry coverage can have different named companies. Require a
    # stronger text match there so one generic sector tag does not join stories.
    threshold = 0.84 if not shared_symbols else 0.70
    return overlap >= threshold and jaccard >= (0.64 if not shared_symbols else 0.48) and larger <= max(8, smaller * 2.5)


def cluster_headlines(items):
    """Group similar saved articles into auditable, bounded storylines.

    The caller supplies items in the archive's frozen snapshot. Each source URL
    appears at most once in a cluster. A token index keeps comparison bounded
    while this endpoint's collector imposes a separate archive-item cap.
    """
    clean_items = [item for item in items if isinstance(item, dict) and item.get("title") and item.get("url")]
    parent = list(range(len(clean_items)))
    timestamps = [_timestamp(item) for item in clean_items]
    starts, ends = timestamps[:], timestamps[:]

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            start, end = min(starts[ra], starts[rb]), max(ends[ra], ends[rb])
            if end - start > _WINDOW_SECONDS:
                return
            parent[max(ra, rb)] = min(ra, rb)
            root = min(ra, rb)
            starts[root], ends[root] = start, end

    tokens = [_tokens(item) for item in clean_items]
    keys = [_story_key(item) for item in clean_items]
    symbols = [_symbols(item) for item in clean_items]
    themes = [_themes(item) for item in clean_items]
    by_token = defaultdict(list)
    by_url = defaultdict(list)
    for index, item in enumerate(clean_items):
        key = keys[index]
        candidates = set(by_url.get(key, ())) if key else set()
        shared_token_counts = Counter()
        for token in tokens[index]:
            shared_token_counts.update(by_token[token])
        # Different URLs need at least three common tokens in _can_join.
        # Exact URL matches remain eligible even when their text is sparse.
        candidates.update(previous for previous, count in shared_token_counts.items() if count >= 3)
        for previous in sorted(candidates):
            if _can_join(keys[previous], key, tokens[previous], tokens[index], timestamps[previous], timestamps[index],
                         symbols[previous], symbols[index], themes[previous], themes[index]):
                union(previous, index)
        if key:
            by_url[key].append(index)
        for token in tokens[index]:
            by_token[token].append(index)

    groups = defaultdict(list)
    for index, item in enumerate(clean_items):
        groups[find(index)].append(item)

    result = []
    for members in groups.values():
        # Canonical duplicate rows are already deduplicated by the archive, but
        # this also protects imports and old records from inflating source counts.
        unique = {}
        for item in members:
            key = _story_key(item)
            current = unique.get(key)
            if current is None:
                unique[key] = dict(item)
                continue
            symbols = _symbols(current) | _symbols(item)
            sources = {source for entry in (current, item) for source in
                       ([entry.get("source")] + list(entry.get("observed_sources") or []))
                       if isinstance(source, str) and source.strip()}
            if len(str(item.get("text") or "")) > len(str(current.get("text") or "")):
                current = dict(item)
            current["symbol"] = ", ".join(sorted(symbols))
            current["observed_sources"] = sorted(sources)
            unique[key] = current
        members = list(unique.values())
        if len(members) < 2:
            continue
        members.sort(key=lambda item: (_timestamp(item), str(item.get("id") or "")), reverse=True)
        domains = sorted({host for item in members if (host := _domain(item.get("url")))})
        sources = sorted({source for item in members for source in ([item.get("source")] + list(item.get("observed_sources") or [])) if isinstance(source, str) and source.strip()})
        symbols = sorted({symbol for item in members for symbol in _symbols(item)})
        themes = sorted({theme for item in members for theme in _themes(item)})
        wire_names = sorted({wire for item in members for wire in detect_syndication(f"{item.get('source') or ''} {' '.join(item.get('observed_sources') or [])} {item.get('text') or ''}", str(item.get('title') or ''), str(item.get('url') or ''))})
        published = sorted((_timestamp(item), item.get("published_at")) for item in members if item.get("published_at"))
        updated = [item.get("content_updated_at") for item in members if item.get("content_updated_at") and _epoch(item.get("content_updated_at")) is not None]
        member_tokens = [_tokens(item) for item in members]
        fingerprint_terms = sorted(set.intersection(*member_tokens)) if member_tokens else []
        time_span = sorted(_timestamp(item) for item in members)
        seed_parts = fingerprint_terms[:8] + symbols + themes + [f"{int(time_span[0] // 86400)}:{int(time_span[-1] // 86400)}"]
        # Include actual source identities: two unrelated stories can share the
        # same common terms, tickers, themes and day window.
        seed = "|".join(seed_parts + sorted(_story_key(item) for item in members))
        cluster_id = "story:" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]
        if wire_names:
            coverage_note = "A saved source mentions a wire or syndication service. Check original attribution; this does not establish who independently reported the event."
        elif len(domains) > 1:
            coverage_note = f"Saved links span {len(domains)} publisher domains. Domain count alone does not establish independent reporting or factual agreement."
        else:
            coverage_note = "These saved links resolve to one publisher domain; repeated pages are not independent confirmation."
        result.append({
            "id": cluster_id,
            "title": members[0].get("title") or "Saved coverage",
            "story_count": len(members),
            "feed_label_count": len(sources),
            "publisher_domains": domains,
            "publisher_domain_count": len(domains),
            "source_labels": sources,
            "symbols": symbols,
            "themes": themes,
            "first_published_at": published[0][1] if published else None,
            "latest_published_at": published[-1][1] if published else None,
            "latest_content_update_at": max(updated, key=_epoch) if updated else None,
            "syndication_services": wire_names,
            "coverage_note": coverage_note,
            "items": members,
        })
    result.sort(key=lambda cluster: (_timestamp(cluster["items"][0]), cluster["story_count"], cluster["title"]), reverse=True)
    return result
