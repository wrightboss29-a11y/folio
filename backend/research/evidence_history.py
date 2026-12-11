"""Revision history for publisher-provided topic RSS excerpts."""
import json
import re

from ..store import UTC, parse_time

TOPIC_KINDS = ('news', 'macro', 'policy', 'geopolitics')


def ensure_schema(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS research_evidence_versions(
        evidence_id TEXT NOT NULL REFERENCES research_evidence(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL CHECK(revision >= 1),
        observed_at TEXT,
        body TEXT NOT NULL,
        change_kind TEXT NOT NULL CHECK(change_kind IN ('initial','content','metadata')),
        PRIMARY KEY(evidence_id, revision))''')
    connection.execute('''CREATE INDEX IF NOT EXISTS research_evidence_versions_observed_idx
        ON research_evidence_versions(evidence_id, revision DESC)''')


def normalized(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def excerpt(item):
    return tuple(normalized(item.get(key)) for key in ('title', 'text', 'article_text'))


def _published(value):
    try:
        return parse_time(value).astimezone(UTC).isoformat()
    except (ValueError, TypeError, AttributeError):
        return normalized(value)


_RECORD_SELECT = '''
    WITH version_meta AS (
        SELECT evidence_id,
               MAX(revision) AS revision,
               MAX(CASE WHEN revision > 1 AND change_kind = 'content' THEN observed_at END) AS content_updated_at,
               MAX(CASE WHEN change_kind IN ('initial','content') THEN revision END) AS content_revision
        FROM research_evidence_versions GROUP BY evidence_id
    ), joined AS (
        SELECT e.id, e.kind, e.body, e.imported_at,
               COALESCE(v.revision, 0) AS stored_revision,
               COALESCE(v.content_revision, 0) AS stored_content_revision,
               v.content_updated_at,
               (SELECT last.change_kind FROM research_evidence_versions last
                  WHERE last.evidence_id=e.id ORDER BY last.revision DESC LIMIT 1) AS latest_change_kind,
               (SELECT source_body.body FROM research_evidence_versions source_body
                  WHERE source_body.evidence_id=e.id AND source_body.change_kind IN ('initial','content')
                  ORDER BY source_body.revision DESC LIMIT 1) AS content_body,
               CASE WHEN json_valid(e.body) THEN json_extract(e.body,'$.published_at') END AS published_at
        FROM research_evidence e
        LEFT JOIN version_meta v ON v.evidence_id=e.id
        {where}
    ), dated AS (
        SELECT *,
            CASE
              WHEN latest_change_kind='metadata' AND content_body IS NOT NULL
                   AND json_valid(content_body)
                   AND json_extract(content_body,'$.published_at') IS NOT NULL
                   AND published_at IS NOT NULL
              THEN CASE WHEN julianday(published_at) < julianday(json_extract(content_body,'$.published_at'))
                        THEN published_at ELSE json_extract(content_body,'$.published_at') END
              ELSE published_at
            END AS effective_published_at
        FROM joined
    )
    SELECT * FROM dated
'''


def _decode_record(row):
    try:
        item = json.loads(row['body']) if isinstance(row['body'], str) else row['body']
        if not isinstance(item, dict):
            return None
        published = parse_time(item['published_at']).astimezone(UTC)
        if row['latest_change_kind'] == 'metadata' and row['content_body']:
            original = json.loads(row['content_body'])
            if isinstance(original, dict) and original.get('published_at'):
                published = min(published, parse_time(original['published_at']).astimezone(UTC))
        updated = parse_time(row['content_updated_at']).astimezone(UTC) if row['content_updated_at'] else None
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None

    revision = int(row['stored_revision'] or 0) or 1
    content_revision = int(row['stored_content_revision'] or 0) or 1
    sources = item.get('observed_sources')
    if isinstance(sources, list):
        sources = list(dict.fromkeys(value.strip() for value in sources
                                     if isinstance(value, str) and value.strip()))[:25]
    else:
        sources = []
    if not sources and isinstance(item.get('source'), str) and item['source'].strip():
        sources = [item['source'].strip()]
    activity = max(published, updated) if updated else published
    item['revision'] = revision
    item['content_revision'] = content_revision
    item['content_updated_at'] = row['content_updated_at']
    item['activity_at'] = activity.isoformat()
    item['observed_sources'] = sources
    return {
        'id': row['id'], 'kind': row['kind'], 'imported_at': row['imported_at'],
        'revision': revision, 'content_revision': content_revision,
        'content_updated_at': row['content_updated_at'],
        'latest_change_kind': row['latest_change_kind'] or 'baseline',
        'effective_published_at': published.isoformat(), 'item': item,
    }


def current(store, evidence_id):
    """Return one saved record with its revision and activity fields, if valid."""
    with store.db() as connection:
        ensure_schema(connection)
        row = connection.execute(_RECORD_SELECT.format(where='WHERE e.id=?'), (evidence_id,)).fetchone()
        return _decode_record(row) if row else None


def records(store, limit=500, kinds=None, not_after=None):
    """Return valid current records ordered by substantive source activity.

    With ``not_after``, records dated after that moment are skipped before the
    limit is applied, so future-dated items cannot crowd out current ones.
    """
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 15000:
        raise ValueError('Choose a record limit from 1 to 15000')
    if kinds is not None and (not isinstance(kinds, (list, tuple)) or
                              any(kind not in TOPIC_KINDS and kind not in ('x', 'prices', 'earnings', 'trends', 'options', 'analysts', '13f', 'expectations', 'history') for kind in kinds)):
        raise ValueError('Invalid evidence kinds')
    where = ''
    args = []
    if kinds is not None:
        if not kinds:
            return []
        where = 'WHERE e.kind IN (' + ','.join('?' for _ in kinds) + ')'
        args.extend(kinds)
    query = _RECORD_SELECT.format(where=where) + '''
        ORDER BY MAX(COALESCE(julianday(effective_published_at),-1),
                     COALESCE(julianday(content_updated_at),-1)) DESC,
                 imported_at DESC, id
    '''
    batch = min(1000, max(100, limit * 2))
    result = []
    offset = 0
    with store.db() as connection:
        ensure_schema(connection)
        while len(result) < limit:
            rows = connection.execute(query + ' LIMIT ? OFFSET ?', (*args, batch, offset)).fetchall()
            if not rows:
                break
            for row in rows:
                item = _decode_record(row)
                if item is not None and not_after is not None and _dated_after(item['item'], not_after):
                    continue
                if item is not None:
                    result.append(item)
                    if len(result) >= limit:
                        break
            offset += len(rows)
            if len(rows) < batch:
                break
    return result


def _dated_after(item, moment):
    """True when the item's publish or activity time is after moment, or unreadable."""
    try:
        return any(parse_time(item[key]) > moment for key in ('published_at', 'activity_at'))
    except (ValueError, KeyError, TypeError):
        return True


def ingest(connection, rows, observed_at):
    """Save topic-feed evidence and journal source changes in the caller's transaction."""
    ensure_schema(connection)
    for evidence_id, kind, raw in rows:
        if (not isinstance(evidence_id, str) or not evidence_id.startswith('rss:') or len(evidence_id) > 200
                or kind not in TOPIC_KINDS):
            raise ValueError('Invalid topic-feed evidence identity')
        item = json.loads(raw)
        if not isinstance(item, dict):
            raise ValueError('Invalid topic-feed evidence body')
        item['id'] = evidence_id
        old = connection.execute('SELECT body FROM research_evidence WHERE id=?', (evidence_id,)).fetchone()
        if old is None:
            saved = json.dumps(item, ensure_ascii=False)
            connection.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',
                               (evidence_id, kind, saved, observed_at))
            connection.execute('INSERT INTO research_evidence_versions VALUES(?,?,?,?,?)',
                               (evidence_id, 1, observed_at, saved, 'initial'))
            continue

        previous = json.loads(old['body'])
        if not isinstance(previous, dict):
            raise ValueError('Invalid prior topic-feed evidence')
        seen = previous.get('observed_sources')
        if not isinstance(seen, list):
            seen = [previous.get('source', '')]
        seen = [value.strip() for value in seen if isinstance(value, str) and value.strip()]
        incoming_source = item.get('source') if isinstance(item.get('source'), str) else ''
        original_source = previous.get('source') if isinstance(previous.get('source'), str) else ''
        if incoming_source and incoming_source != original_source:
            seen = list(dict.fromkeys([original_source, *seen, incoming_source]))[:25]
            if original_source:
                item['source'] = original_source
        if seen:
            item['observed_sources'] = list(dict.fromkeys(seen))[:25]

        content_changed = excerpt(previous) != excerpt(item)
        metadata_changed = (
            _published(previous.get('published_at')) != _published(item.get('published_at'))
            or previous.get('source_date_kind') != item.get('source_date_kind')
        )
        saved = json.dumps(item, ensure_ascii=False)
        if content_changed or metadata_changed:
            latest = connection.execute(
                'SELECT MAX(revision) FROM research_evidence_versions WHERE evidence_id=?', (evidence_id,)
            ).fetchone()[0]
            if latest is None:
                connection.execute('INSERT INTO research_evidence_versions VALUES(?,?,?,?,?)',
                                   (evidence_id, 1, None, old['body'], 'initial'))
                latest = 1
            change = 'content' if content_changed else 'metadata'
            connection.execute('INSERT INTO research_evidence_versions VALUES(?,?,?,?,?)',
                               (evidence_id, latest + 1, observed_at, saved, change))
        connection.execute('UPDATE research_evidence SET body=? WHERE id=?', (saved, evidence_id))


def history(store, evidence_id, offset=0, limit=10, head=None):
    """Return a bounded, stable page of source observations for one RSS item."""
    if not isinstance(evidence_id, str) or not evidence_id.startswith('rss:') or len(evidence_id) > 200:
        raise ValueError('Choose a saved topic-feed item')
    if (isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= 1_000_000
            or isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50):
        raise ValueError('Invalid history page')
    if head is not None and (isinstance(head, bool) or not isinstance(head, int) or not 1 <= head <= 1_000_000):
        raise ValueError('Invalid history snapshot')
    with store.db() as connection:
        ensure_schema(connection)
        row = connection.execute('SELECT kind,body FROM research_evidence WHERE id=?', (evidence_id,)).fetchone()
        if not row or row['kind'] not in TOPIC_KINDS:
            raise ValueError('Unknown saved topic-feed item')
        latest = connection.execute('SELECT MAX(revision) FROM research_evidence_versions WHERE evidence_id=?',
                                    (evidence_id,)).fetchone()[0]
        latest = int(latest) if latest is not None else None
        if head is not None and head > (latest or 1):
            raise ValueError('Invalid history snapshot')
        selected_head = head if head is not None else latest or 1
        if latest is None:
            total = 1
            versions = ([{'revision': 1, 'observed_at': None, 'body': row['body'], 'change_kind': 'baseline'}]
                        if offset == 0 else [])
        else:
            total = int(connection.execute(
                'SELECT COUNT(*) FROM research_evidence_versions WHERE evidence_id=? AND revision<=?',
                (evidence_id, selected_head)).fetchone()[0])
            versions = [dict(version) for version in connection.execute(
                '''SELECT revision,observed_at,body,change_kind FROM research_evidence_versions
                   WHERE evidence_id=? AND revision<=? ORDER BY revision DESC LIMIT ? OFFSET ?''',
                (evidence_id, selected_head, limit, offset)).fetchall()]
        meta = connection.execute(
            '''SELECT MAX(CASE WHEN change_kind IN ('initial','content') THEN revision END) AS content_revision,
                      MAX(CASE WHEN revision>1 AND change_kind='content' THEN observed_at END) AS content_updated_at
               FROM research_evidence_versions WHERE evidence_id=?''', (evidence_id,)).fetchone()

    decoded = []
    for version in versions:
        try:
            version['body'] = json.loads(version['body']) if isinstance(version['body'], str) else version['body']
            if not isinstance(version['body'], dict):
                continue
        except (ValueError, TypeError):
            continue
        decoded.append(version)
    for index in range(len(decoded) - 1):
        newer, older = decoded[index], decoded[index + 1]
        before, after = older['body'], newer['body']
        diffs = []
        if before.get('title') != after.get('title'):
            diffs.append({'field': 'title', 'label': 'Headline changed'})
        old_text = before.get('summary') or before.get('text') or ''
        new_text = after.get('summary') or after.get('text') or ''
        if old_text != new_text:
            diffs.append({'field': 'text', 'label': 'Excerpt text revised'})
        if before.get('article_text') != after.get('article_text'):
            diffs.append({'field': 'article_text', 'label': 'Publisher-supplied article text revised'})
        if before.get('published_at') != after.get('published_at'):
            diffs.append({'field': 'published_at', 'label': 'Publication date changed'})
        newer['diff'] = diffs or None
    return {
        'id': evidence_id, 'total_count': total, 'offset': offset, 'limit': limit,
        'head': selected_head, 'content_revision': int(meta['content_revision'] or 1),
        'content_updated_at': meta['content_updated_at'], 'versions': decoded,
    }
