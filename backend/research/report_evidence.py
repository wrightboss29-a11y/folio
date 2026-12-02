"""Stable source identity and saved excerpt comparisons for report runs."""
import hashlib
import json
import re

from ..source_url_identity import source_url_identity
from ..store import UTC, parse_time


RECORD_PREFIXES = ('price:', 'diary:', 'diary-source:', 'doc:')


def identity(item):
    """Use canonical article URLs, but keep calculated/private records distinct."""
    forced = item.get('calendar_identity')
    if isinstance(forced, str) and forced:
        return 'calendar:' + forced
    item_id = str(item.get('id') or '')
    # Previous Folio report bodies kept calendar dates only in the excerpt text.
    # Recover that identity so the first upgraded run does not call them new.
    if re.search(r'\n(?:Source-reported event date:|Scheduled event time:)', str(item.get('text') or '')):
        return 'calendar:' + item_id
    if item_id.startswith(RECORD_PREFIXES):
        return 'record:' + item_id
    canonical = source_url_identity(item.get('url') or '')
    return 'url:' + canonical if canonical else 'record:' + item_id


def _timestamp(value):
    try:
        return parse_time(value).astimezone(UTC).isoformat()
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return str(value or '')


def _text(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def fingerprint(item):
    """Ignore tracking URLs and capture-time noise; retain source/content changes."""
    fields = {
        key: _text(item.get(key))
        for key in ('title', 'text', 'source', 'kind', 'source_date_kind', 'excerpt_origin')
    }
    fields['published_at'] = _timestamp(item.get('published_at'))
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def same_excerpt(left, right):
    return all(_text(left.get(key)) == _text(right.get(key)) for key in ('title', 'text'))


def _observed(item):
    return _timestamp(item.get('activity_at') or item.get('content_updated_at') or item.get('published_at'))


def prepare(items, previous):
    """Deduplicate current evidence and annotate new/updated/unchanged sources.

    Symbols are merged across the same canonical article. Price, diary and document
    records remain separate even when they share a provider or source URL.
    """
    grouped = {}
    for original in items:
        item = dict(original)
        key = identity(item)
        if key not in grouped:
            grouped[key] = item
            continue
        current = grouped[key]
        symbols = list(dict.fromkeys(
            symbol.strip()
            for symbol in (str(current.get('symbol') or '') + ', ' + str(item.get('symbol') or '')).split(',')
            if symbol.strip()
        ))
        if (_observed(item), len(_text(item.get('text')))) > (_observed(current), len(_text(current.get('text')))):
            grouped[key] = item
        grouped[key]['symbol'] = ', '.join(symbols)

    old_by_identity = {identity(item): item for item in previous}
    current_items = []
    comparison_items = []
    new_count = updated_count = 0
    for key, item in grouped.items():
        old = old_by_identity.get(key)
        status = 'new' if old is None else 'updated' if fingerprint(item) != fingerprint(old) else 'unchanged'
        item['change_status'] = status
        if status == 'new':
            item['change_kind'] = 'new'
            new_count += 1
        elif status == 'updated':
            updated_count += 1
            if bool(item.get('excerpt_origin') == 'issuer_page') != bool(old.get('excerpt_origin') == 'issuer_page'):
                item['change_kind'] = 'coverage'
            elif same_excerpt(item, old):
                item['change_kind'] = 'metadata'
            else:
                item['change_kind'] = 'content'
            prior = dict(old)
            prior['id'] = 'report-previous:' + str(item.get('id') or key)
            prior['comparison_for'] = item.get('id')
            prior['change_status'] = 'earlier'
            prior['change_kind'] = item['change_kind']
            comparison_items.append(prior)
        else:
            item['change_kind'] = 'unchanged'
        current_items.append(item)
    return current_items, new_count, updated_count, comparison_items
