"""Find related saved news with local embeddings or a bounded keyword fallback."""
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import threading
import urllib.error
import urllib.request
import uuid
from collections import Counter
from pathlib import Path
from .providers import public_url
from .publisher_reader import ARTICLE_TEXT_VERSION
from .source_url_identity import source_url_identity

COLLECTION = 'folio_news_v1'
EMBEDDING_MODEL = 'text-embedding-nomic-embed-text-v1.5'
DOCUMENT_PREFIX = 'search_document: '
QUERY_PREFIX = 'search_query: '
VECTOR_SIZE = 768
INDEX_LIMIT = 160
BATCH_SIZE = 8
DISK_RESERVE = 1024 ** 3
UTC = dt.timezone.utc
KEYWORD_STOP_WORDS = frozenset({
    'about','after','also','amid','and','are','around','because','been','before','being','between','but','can',
    'company','companies','could','did','does','during','each','for','from','have','into','its','market','markets',
    'more','most','new','news','over','plan','plans','report','reports','said','says','share','shares','stock','stocks',
    'that','their','there','these','they','this','those','through','today','update','updates','was','were','what','when',
    'which','while','with','would','will','according','investor','investors','business','announced','announce',
})


class LocalSemanticNews:
    """Use the existing loopback LM Studio and Qdrant services; never use a cloud API."""

    def __init__(self, store, stop_event):
        self.store = store
        self.stop = stop_event
        self._lock = threading.RLock()
        self._status = {
            'status': 'starting', 'message': 'Checking local embeddings and vector search on this PC.',
            'indexed': 0, 'target': INDEX_LIMIT, 'updated_at': None,
        }
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with self.store.db() as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS semantic_news_index(
                point_id TEXT PRIMARY KEY, source_kind TEXT NOT NULL, source_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL, indexed_at TEXT NOT NULL,
                UNIQUE(source_kind,source_id))''')
            self._status['indexed'] = min(connection.execute(
                'SELECT COUNT(*) FROM semantic_news_index').fetchone()[0], INDEX_LIMIT)

    def start(self):
        self.thread=threading.Thread(target=self.run, daemon=True, name='folio-local-semantic-news');self.thread.start()

    def status(self):
        with self._lock:
            return dict(self._status)

    def _set_status(self, status, message, *, indexed=None, updated_at=None):
        with self._lock:
            self._status.update(status=status, message=message)
            if indexed is not None:
                self._status['indexed'] = indexed
            if updated_at is not None:
                self._status['updated_at'] = updated_at

    def _request(self, base, path, payload=None, method=None, timeout=5):
        data = None if payload is None else json.dumps(payload, allow_nan=False).encode('utf-8')
        request = urllib.request.Request(
            base + path, data=data,
            headers={'Content-Type': 'application/json'} if data is not None else {},
            method=method or ('POST' if data is not None else 'GET'))
        with self._opener.open(request, timeout=timeout) as response:
            return json.loads(response.read(2_000_000))

    def _space_available(self):
        try:
            data_drive = Path(self.store.path).resolve().anchor
            if not data_drive or shutil.disk_usage(data_drive).free < DISK_RESERVE:
                return False
            if os.name == 'nt' and (not Path('D:/').exists() or shutil.disk_usage('D:/').free < DISK_RESERVE):
                return False
            return True
        except OSError:
            return False

    def _embeddings(self, texts):
        response = self._request(
            'http://127.0.0.1:1234', '/v1/embeddings',
            {'model': EMBEDDING_MODEL, 'input': texts}, timeout=25)
        rows = response.get('data') if isinstance(response, dict) else None
        if not isinstance(rows, list) or len(rows) != len(texts):
            raise ValueError('Embedding service returned an incomplete batch')
        ordered = sorted(rows, key=lambda row: row.get('index', 0))
        vectors = [row.get('embedding') for row in ordered]
        if any(not isinstance(vector, list) or len(vector) != VECTOR_SIZE for vector in vectors):
            raise ValueError('Embedding model dimension does not match the local index')
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
               for vector in vectors for value in vector):
            raise ValueError('Embedding service returned an invalid vector')
        return vectors

    def _ensure_collection(self):
        try:
            response = self._request('http://127.0.0.1:6333', '/collections/' + COLLECTION)
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            self._embeddings(['Folio local semantic index capability check.'])
            self._request('http://127.0.0.1:6333', '/collections/' + COLLECTION,
                          {'vectors': {'size': VECTOR_SIZE, 'distance': 'Cosine'}}, method='PUT')
            return
        result = response.get('result', {}) if isinstance(response, dict) else {}
        vectors = result.get('config', {}).get('params', {}).get('vectors', {})
        if not isinstance(vectors, dict) or vectors.get('size') != VECTOR_SIZE:
            raise ValueError('The existing Folio vector collection has an incompatible dimension')

    @staticmethod
    def _substantive(title, text):
        words = [word for word in str(text or '').casefold().split()
                 if word not in set(str(title or '').casefold().split())]
        return len(words) >= 8 and len(' '.join(words)) >= 45

    def _cached_article_maps(self, event_ids=(), moment=None):
        moment = moment or dt.datetime.now(UTC)
        feed_text = {}
        event_ids = list(dict.fromkeys(str(value) for value in event_ids if value))
        if event_ids:
            placeholders = ','.join('?' for _ in event_ids)
            rows = self.store.rows(
                'SELECT event_id,article_text FROM event_article_content WHERE event_id IN (' + placeholders + ')',
                tuple(event_ids))
            feed_text = {row['event_id']: row['article_text'] for row in rows if row.get('article_text')}
        cutoff = (moment - dt.timedelta(days=7)).isoformat()
        pages = self.store.rows(
            "SELECT origin,source_id,source_url,article_text FROM publisher_article_reads "
            "WHERE origin IN ('company','market') AND extractor_version=? AND julianday(fetched_at)>=julianday(?) "
            'AND julianday(fetched_at)<=julianday(?)', (ARTICLE_TEXT_VERSION,cutoff, moment.isoformat()))
        page_text = {(row['origin'], row['source_id'], row['source_url']): row['article_text']
                     for row in pages if row.get('article_text')}
        return feed_text, page_text

    @staticmethod
    def _with_saved_article(item, origin, source_id, feed_text, page_text):
        text = str(item.get('text') or '')
        article = feed_text.get(str(source_id)) if origin == 'company' else None
        article = article or page_text.get((origin, str(source_id), str(item.get('url') or '')))
        article = str(article or '').strip()
        if article and article not in text:
            item = dict(item)
            item['text'] = (text + '\n' + article).strip()[:12000]
        return item

    def _documents(self):
        items = []
        events = self.store.rows(
                "SELECT id,title,summary AS text,url,source,published_at,symbol "
                "FROM events WHERE kind IN ('news','company') ORDER BY published_at DESC LIMIT 140")
        feed_text, page_text = self._cached_article_maps((row['id'] for row in events))
        for row in events:
            row = self._with_saved_article(row, 'company', row['id'], feed_text, page_text)
            if not self._substantive(row['title'], row['text']):
                continue
            row.update(source_kind='event', origin='company')
            items.append(row)
        for row in self.store.rows(
                "SELECT id,body FROM research_evidence WHERE kind IN ('news','macro','policy','geopolitics') "
                "ORDER BY imported_at DESC LIMIT 80"):
            try:
                item = json.loads(row['body'])
            except (TypeError, ValueError):
                continue
            if not isinstance(item, dict):
                continue
            item = self._with_saved_article(item, 'market', row['id'], feed_text, page_text)
            if not self._substantive(item.get('title'), item.get('text')):
                continue
            items.append({key: item.get(key, '') for key in
                          ('id', 'title', 'text', 'url', 'source', 'published_at', 'symbol')} |
                         {'source_kind': 'evidence', 'origin': 'market'})
        items.sort(key=lambda item: str(item.get('published_at') or ''), reverse=True)
        return items[:INDEX_LIMIT]

    @staticmethod
    def _point_id(kind, source_id):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, 'folio-news:' + kind + ':' + source_id))

    @staticmethod
    def _fingerprint(item):
        text = DOCUMENT_PREFIX + str(item.get('title') or '') + '\n' + str(item.get('text') or '')[:1800]
        return hashlib.sha256((EMBEDDING_MODEL + '\n' + text).encode('utf-8')).hexdigest()

    def _indexed(self):
        rows = self.store.rows('SELECT point_id,source_kind,source_id,fingerprint FROM semantic_news_index')
        return {(row['source_kind'], row['source_id']): row for row in rows}

    def _prune(self, documents, indexed):
        active = {(item['source_kind'], str(item['id'])) for item in documents}
        stale = [row for key, row in indexed.items() if key not in active][:200]
        if not stale:
            return False
        point_ids = [row['point_id'] for row in stale]
        self._request('http://127.0.0.1:6333', '/collections/' + COLLECTION + '/points/delete?wait=true',
                      {'points': point_ids}, method='POST', timeout=15)
        placeholders = ','.join('?' for _ in point_ids)
        with self.store.db() as connection:
            connection.execute('DELETE FROM semantic_news_index WHERE point_id IN (' + placeholders + ')', tuple(point_ids))
        self._set_status('indexing', 'Keeping only the newest substantive saved source excerpts in the local index.',
                         indexed=max(0, len(indexed) - len(stale)))
        return True

    def _index_batch(self):
        documents = self._documents()
        indexed = self._indexed()
        if self._prune(documents, indexed):
            return True
        pending = [item for item in documents
                   if indexed.get((item['source_kind'], str(item['id'])), {}).get('fingerprint') != self._fingerprint(item)]
        if not pending:
            self._set_status('ready', 'Local semantic coverage is current; matches open their original saved sources.',
                             indexed=min(len(indexed), INDEX_LIMIT))
            return False
        batch = pending[:BATCH_SIZE]
        texts = [(DOCUMENT_PREFIX + str(item.get('title') or '') + '\n' + str(item.get('text') or '')[:1800])[:2000]
                 for item in batch]
        vectors = self._embeddings(texts)
        points = []
        stamp = dt.datetime.now(UTC).isoformat()
        for item, vector in zip(batch, vectors):
            kind, source_id = item['source_kind'], str(item['id'])
            point_id = self._point_id(kind, source_id)
            points.append({'id': point_id, 'vector': vector,
                           'payload': {'origin': item['origin'], 'published_at': str(item.get('published_at') or '')}})
        self._request('http://127.0.0.1:6333', '/collections/' + COLLECTION + '/points?wait=true',
                      {'points': points}, method='PUT', timeout=20)
        with self.store.db() as connection:
            for item, point in zip(batch, points):
                connection.execute('''INSERT INTO semantic_news_index
                    (point_id,source_kind,source_id,fingerprint,indexed_at) VALUES(?,?,?,?,?)
                    ON CONFLICT(source_kind,source_id) DO UPDATE SET point_id=excluded.point_id,
                    fingerprint=excluded.fingerprint,indexed_at=excluded.indexed_at''',
                    (point['id'], item['source_kind'], str(item['id']), self._fingerprint(item), stamp))
        self._set_status('indexing', 'Building a bounded local index of saved news excerpts.',
                         indexed=min(len(indexed) + len(batch), INDEX_LIMIT), updated_at=stamp)
        return True

    def run(self):
        while not self.stop.is_set():
            wait = 180
            try:
                if not self._space_available():
                    self._set_status('paused_disk', 'Paused to preserve the 1 GiB free-space floor on the configured data drives.')
                else:
                    pending = self.store.rows("SELECT COUNT(*) AS n FROM research_jobs WHERE status IN ('queued','running')")[0]['n']
                    if pending > 20:
                        self._set_status('paused_ai_queue', 'Paused while Folio’s local AI review queue is busy.')
                    else:
                        self._ensure_collection()
                        if self._index_batch():
                            wait = 20
            except Exception:
                self._set_status('unavailable', 'Local embeddings or Qdrant is unavailable; saved news and AI reviews remain available.')
            self.stop.wait(wait)

    def _source(self, source_id, origin):
        if origin == 'company':
            rows = self.store.rows("SELECT id,title,summary AS text,url,source,published_at,symbol FROM events "
                                   "WHERE id=? AND kind IN ('news','company')", (source_id,))
            if not rows:
                raise ValueError('Saved company story was not found')
            return rows[0], 'event'
        if origin == 'market':
            rows = self.store.rows("SELECT id,kind,body FROM research_evidence WHERE id=? "
                                   "AND kind IN ('news','macro','policy','geopolitics')", (source_id,))
            if not rows:
                raise ValueError('Saved market source was not found')
            item = json.loads(rows[0]['body'])
            return item, 'evidence'
        raise ValueError('Choose a saved news source')

    def _related_text(self, text, *, exclude_point_id=None, exclude_key=None, no_match_message=''):
        if self.status().get('status') in ('unavailable', 'paused_disk', 'paused_ai_queue'):
            return self._keyword_fallback(text, exclude_key=exclude_key, no_match_message=no_match_message)
        try:
            vector = self._embeddings([text])[0]
            result = self._request('http://127.0.0.1:6333', '/collections/' + COLLECTION + '/points/query',
                                   {'query': vector, 'limit': 10, 'with_payload': True, 'score_threshold': 0.58},
                                   timeout=8).get('result', {})
        except (OSError, urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError):
            return self._keyword_fallback(text, exclude_key=exclude_key, no_match_message=no_match_message)
        points = result.get('points', []) if isinstance(result, dict) else []
        point_ids = [point.get('id') for point in points if isinstance(point, dict)
                     and point.get('id') != exclude_point_id]
        if not point_ids:
            return {'items': [], 'status': self.status(),
                    'method': 'vector',
                    'message': no_match_message or 'The local index is warming up; related source matches will appear as saved excerpts are indexed.'}
        placeholders = ','.join('?' for _ in point_ids)
        indexed = self.store.rows('SELECT point_id,source_kind,source_id FROM semantic_news_index WHERE point_id IN (' + placeholders + ')', tuple(point_ids))
        indexed_by_point = {row['point_id']: row for row in indexed}
        matches, seen = [], set()
        for point in points:
            row = indexed_by_point.get(str(point.get('id')))
            if not row:
                continue
            key = (row['source_kind'], row['source_id'])
            if key in seen or key == exclude_key:
                continue
            seen.add(key)
            try:
                candidate, _ = self._source(row['source_id'], 'company' if row['source_kind'] == 'event' else 'market')
            except (ValueError, KeyError, TypeError):
                continue
            if not candidate.get('url') or not str(candidate['url']).startswith('https://'):
                continue
            matches.append({key: candidate.get(key, '') for key in
                            ('id', 'title', 'url', 'source', 'published_at', 'symbol')} |
                           {'origin': 'company' if row['source_kind'] == 'event' else 'market'})
            if len(matches) >= 6:
                break
        message = ('Local embedding matches are candidates for comparison, not duplicate or independent-confirmation labels. '
                   + no_match_message) if matches else (no_match_message or 'No matching saved sources were found in the local index.')
        return {'items': matches, 'status': self.status(), 'method': 'vector', 'message': message}

    @staticmethod
    def _keyword_terms(text):
        return Counter(token for token in re.findall(r'[a-z][a-z0-9-]{2,}', str(text or '').casefold())
                       if token not in KEYWORD_STOP_WORDS)

    def _keyword_fallback(self, text, *, exclude_key=None, no_match_message=''):
        """Rank bounded, locally saved source text when local vector search is unavailable."""
        try:
            documents = self._documents()
        except Exception:
            return {'items': [], 'status': self.status(), 'method': 'keyword', 'candidate_count': 0,
                    'message': 'Local keyword search could not read saved coverage; no source records were changed.'}
        query_terms = self._keyword_terms(text)
        if not query_terms or len(documents) == 0:
            return {'items': [], 'status': self.status(), 'method': 'keyword', 'candidate_count': len(documents),
                    'message': 'No substantive saved sources are available for local keyword matching.'}

        candidates = []
        document_frequency = Counter()
        lengths = []
        for item in documents:
            key = (item.get('source_kind'), str(item.get('id') or ''))
            if exclude_key and key == exclude_key:
                continue
            terms = self._keyword_terms(str(item.get('title') or '') + '\n' + str(item.get('text') or '')[:1800])
            document_frequency.update(terms.keys())
            lengths.append(sum(terms.values()))
            shared = set(query_terms) & set(terms)
            if len(shared) < 3:
                continue
            candidates.append((item, terms, shared))

        if not candidates:
            return {'items': [], 'status': self.status(), 'method': 'keyword', 'candidate_count': len(documents),
                    'message': 'No strong keyword overlaps were found in Folio’s saved sources. ' + no_match_message}

        count = max(1, len(lengths))
        average_length = max(1.0, sum(lengths) / count)
        ranked = []
        for item, terms, shared in candidates:
            length = sum(terms.values())
            score = 0.0
            for term in shared:
                frequency = terms[term]
                inverse = math.log(1 + (count - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5))
                score += inverse * (frequency * 2.2) / (frequency + 1.2 * (0.25 + 0.75 * length / average_length))
            ranked.append((score, item, shared))
        ranked.sort(key=lambda row: (row[0], str(row[1].get('published_at') or ''), str(row[1].get('id') or '')), reverse=True)

        matches, seen = [], set()
        for _, item, shared in ranked:
            try:
                href = public_url(item.get('url') or '')
            except (TypeError, ValueError):
                continue
            identity = source_url_identity(href) or href
            if identity in seen:
                continue
            seen.add(identity)
            matches.append({
                key: item.get(key, '') for key in ('id', 'title', 'url', 'source', 'published_at', 'symbol', 'origin')
            } | {
                'shared_terms': sorted(shared)[:8],
            })
            if len(matches) >= 6:
                break

        if not matches:
            return {'items': [], 'status': self.status(), 'method': 'keyword', 'candidate_count': len(documents),
                    'message': 'No safe public source links were available for the keyword matches. ' + no_match_message}
        message = ('Local vector search is unavailable. These keyword-overlap matches come only from Folio’s saved sources; '
                   'they are discovery cues and do not establish the same event or independent confirmation. '
                   + no_match_message)
        return {'items': matches, 'status': self.status(), 'method': 'keyword', 'candidate_count': len(documents),
                'message': message}

    def related(self, source_id, origin):
        source_id = str(source_id or '')
        if not 1 <= len(source_id) <= 220:
            raise ValueError('Invalid saved source identifier')
        item, source_kind = self._source(source_id, origin)
        feed_text, page_text = self._cached_article_maps([source_id] if origin == 'company' else ())
        item = self._with_saved_article(item, origin, source_id, feed_text, page_text)
        text = (QUERY_PREFIX + str(item.get('title') or '') + '\n' + str(item.get('text') or '')[:1800])[:2000]
        if not self._substantive(item.get('title'), item.get('text')):
            return {'items': [], 'status': self.status(), 'message': 'This source has too little saved detail for a semantic match.'}
        return self._related_text(text, exclude_point_id=self._point_id(source_kind, source_id),
                                  exclude_key=(source_kind, source_id))

    def related_lead(self, lead_id):
        """Compare an unverified local search preview with saved Folio coverage only."""
        lead_id = str(lead_id or '')
        if not 1 <= len(lead_id) <= 80:
            raise ValueError('Invalid discovery lead identifier')
        rows = self.store.rows('SELECT title,snippet FROM web_discovery_leads WHERE id=?', (lead_id,))
        if not rows:
            raise ValueError('Discovery lead was not found')
        title, snippet = str(rows[0]['title'] or ''), str(rows[0]['snippet'] or '')
        content = (title + '\n' + snippet[:1800]).strip()
        if len(content) < 40 or len(content.split()) < 6:
            return {'items': [], 'status': self.status(),
                    'message': 'This search preview has too little text for a useful semantic comparison. It remains an unverified lead.'}
        no_match_message = ('This comparison uses the search title and excerpt against Folio’s locally saved source coverage. '
                            'It does not verify the lead or establish independent reporting.')
        return self._related_text((QUERY_PREFIX + content)[:2000], no_match_message=no_match_message)
