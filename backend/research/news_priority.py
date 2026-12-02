"""Transparent, deterministic review ordering for saved news; never a forecast."""
import datetime as dt
import json
import re
from urllib.parse import urlsplit

from ..store import UTC, parse_time

HEADLINE_SIGNALS = (
    ('Earnings / guidance terms', 26, r'\b(?:earnings|guidance|quarterly results|financial results|revenue outlook|profit warning)\b'),
    ('Legal / security / distress terms', 26, r'\b(?:lawsuit|investigation|sanctions?|data breach|security breach|recall|bankruptcy|debt default)\b'),
    ('Financing terms', 24, r'\b(?:public offering|private placement|capital raise|convertible notes|debt offering|dilution)\b'),
    ('Macro / monetary-policy terms', 24, r'\b(?:federal reserve|FOMC|interest rates?|inflation|payrolls|consumer price index|GDP|treasury auction)\b'),
    ('Corporate action terms', 22, r'\b(?:merger|acquisition|acquires?|divestiture|tender offer|stock split|dividend)\b'),
    ('Leadership terms', 18, r'\b(?:CEO|CFO|chief executive|chief financial|resigns?|resignation)\b'),
    ('AI / infrastructure / policy terms', 10, r'\b(?:export controls?|semiconductors?|data cent(?:er|re)|nuclear|power grid|AI accelerators?|advanced packaging)\b'),
)
COMPILED_SIGNALS = [(label, points, re.compile(pattern, re.I)) for label, points, pattern in HEADLINE_SIGNALS]


def source_activity(event):
    """Use publication time or a confirmed content change, not metadata-only edits."""
    published = parse_time(event['published_at'])
    if event.get('latest_change_kind') == 'metadata':
        raw = event.get('content_body')
        if not raw:
            return None, None, 'Source date unavailable'
        body = json.loads(raw) if isinstance(raw, str) else raw
        published = min(published, parse_time(body['published_at']))
    updated = parse_time(event['content_updated_at']) if event.get('content_updated_at') else None
    changed = bool(updated and updated > published)
    return published, (updated if changed else published), ('Stored excerpt changed' if changed else 'Source date')


def activity_for_sql(published, updated, change, body):
    try:
        _, activity, _ = source_activity(dict(published_at=published, content_updated_at=updated,
                                              latest_change_kind=change, content_body=body))
        return activity.astimezone(UTC).isoformat() if activity else None
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None


def describe(event, instrument=None, owned=False, moment=None, activity_override=None):
    moment = moment or dt.datetime.now(UTC)
    instrument = instrument or {}
    reasons = []
    role = (instrument.get('tracking') or {}).get('role', '')
    if owned:
        reasons.append({'label': 'Entered current holding', 'points': 18})
    elif role in ('reported_core', 'reported_tactical'):
        reasons.append({'label': 'Core / tactical snapshot, ownership not confirmed', 'points': 10})
    else:
        reasons.append({'label': 'Tracked research name', 'points': 0})

    try:
        _, freshness, label = source_activity(event)
        if activity_override is not None:
            freshness = parse_time(activity_override)
            updated = parse_time(event['content_updated_at']) if event.get('content_updated_at') else None
            label = 'Stored excerpt changed' if updated and freshness == updated else 'Source date'
        hours = (moment - freshness).total_seconds() / 3600 if freshness and freshness <= moment else None
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        hours = None
    if hours is not None and 0 <= hours <= 6:
        reasons.append({'label': label + ' within 6 hours', 'points': 32})
    elif hours is not None and 0 <= hours <= 24:
        reasons.append({'label': label + ' within 24 hours', 'points': 24})
    elif hours is not None and 0 <= hours <= 72:
        reasons.append({'label': label + ' within 3 days', 'points': 12})
    elif hours is not None and 0 <= hours <= 168:
        reasons.append({'label': label + ' within 7 days', 'points': 4})

    title = str(event.get('title') or '')
    signals = [(label, points) for label, points, pattern in COMPILED_SIGNALS if pattern.search(title)]
    if event.get('kind') == 'filing':
        form = re.search(r'\bfiled (10-K|10-Q|8-K|6-K|20-F|SC 13D|SC 13G|4)(?:/A)?$', title, re.I)
        if form:
            name = form.group(1).upper()
            points = 26 if name in ('10-K', '10-Q', '20-F') else 22 if name in ('8-K', '6-K', 'SC 13D') else 10
            signals.append((f'Form {name} metadata; contents not assessed', points))
    if signals:
        label, points = max(signals, key=lambda value: value[1])
        reasons.append({'label': label, 'points': points})

    try:
        parsed = urlsplit(str(event.get('url') or ''))
    except ValueError:
        parsed = urlsplit('')
    official_sec = (event.get('kind') == 'filing' and parsed.scheme == 'https'
                    and parsed.hostname in ('sec.gov', 'www.sec.gov')
                    and parsed.path.startswith('/Archives/edgar/data/'))
    if official_sec:
        provenance = 'SEC original filing link'
        reasons.append({'label': 'Original SEC document link', 'points': 6})
    elif event.get('kind') == 'company':
        provenance = 'Company feed item'
    else:
        provenance = 'Publisher / research excerpt'
    return {
        'score': sum(reason['points'] for reason in reasons),
        'reasons': reasons,
        'topics': [label for label, _ in signals],
        'provenance': provenance,
        'note': 'Review order from tracking, source date and metadata/headline rules. Not verified materiality, sentiment, reliability or a price prediction.',
    }
