"""Bounded, source-labeled discovery through the existing local SearXNG service."""
from datetime import datetime, timedelta, timezone
import email.utils
from html.parser import HTMLParser
import hashlib
import html
import ipaddress
import json
import re
import sqlite3
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .providers import NoRedirect as _PublicNoRedirect, public_url
from .source_url_identity import source_url_identity

SEARXNG_SEARCH_URL = 'http://127.0.0.1:8080/search'
GDELT_DOC_URL = 'https://api.gdeltproject.org/api/v2/doc/doc'
GOOGLE_NEWS_RSS_URL = 'https://news.google.com/rss/search'
MAX_RESPONSE_BYTES = 2_000_000
MAX_QUERY_CHARS = 180
MAX_RESULTS = 8
BACKGROUND_INTERVAL = timedelta(minutes=15)
GDELT_BACKGROUND_INTERVAL = timedelta(minutes=15)
GOOGLE_NEWS_BACKGROUND_INTERVAL = timedelta(minutes=15)
LEAD_LIMIT = 25000
USEFUL_LEAD_LIMIT = 1000
LEAD_PAGE_LIMIT = 500
LEAD_RETENTION = timedelta(days=90)
UTC = timezone.utc
DISCOVERY_THEMES = (
    ('AI chips and semiconductor supply', 'AI chips semiconductor supply chain company news'),
    ('AI infrastructure and cloud', 'AI data center servers networking cloud infrastructure company news'),
    ('Optical networking', 'data center optical transceivers photonics networking company news'),
    ('Power and nuclear', 'data center power nuclear reactor uranium energy company news'),
    ('Battery and solar', 'battery storage solar grid utility company news'),
    ('Drones and robotics', 'drone unmanned aircraft humanoid robotics company news'),
    ('Space and satellites', 'space satellite launch vehicle company news'),
    ('Economy, policy and geopolitics', 'US economy technology export controls tariffs company news'),
)
GDELT_THEME_QUERIES = {
    'AI chips and semiconductor supply': '("AI chip" OR semiconductor OR GPU OR "chip supply")',
    'AI infrastructure and cloud': '("AI data center" OR hyperscale OR "cloud infrastructure")',
    'Optical networking': '(transceiver OR photonics OR "optical networking")',
    'Power and nuclear': '(nuclear OR uranium OR "data center power" OR SMR)',
    'Battery and solar': '("battery storage" OR solar OR grid)',
    'Drones and robotics': '(drone OR robotics OR humanoid)',
    'Space and satellites': '(space OR satellite OR rocket OR launch)',
    'Economy, policy and geopolitics': '(economy OR tariff OR geopolitics OR "export controls" OR sanctions)',
}
DISCOVERY_TRACKING_PARAMS = {'fbclid', 'gclid', 'ref', 'source'}
LEAD_REVIEW_STATUSES = {'useful', 'wrong_match', 'duplicate', 'stale'}


def _string_values(value, limit=40, max_chars=80):
    """Normalize stored/search-engine labels without retaining nested arrays."""
    pending = list(value) if isinstance(value, (list, tuple)) else [value]
    values = []
    while pending and len(values) < limit:
        item = pending.pop(0)
        if isinstance(item, (list, tuple)):
            pending[0:0] = list(item)
            continue
        if not isinstance(item, str):
            continue
        cleaned = ' '.join(item.split())[:max_chars]
        if cleaned and cleaned not in values:
            values.append(cleaned)
    return values


def _decoded_values(value, limit=40, max_chars=80):
    try:
        decoded = json.loads(value)
    except (TypeError, ValueError):
        decoded = []
    return _string_values(decoded, limit, max_chars)


def _iso(moment=None):
    moment = moment or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat()


def _parse_time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except (TypeError, ValueError):
        return None


def _scheduled_time_from_message(value):
    match = re.search(
        r'(?:Next automatic attempt|Next query due)\s*:?\s*'
        r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2}))',
        str(value or ''), re.I)
    return _parse_time(match.group(1)) if match else None


def _canonical_url(value):
    value = public_url(value)
    identity = source_url_identity(value, DISCOVERY_TRACKING_PARAMS)
    if identity is None:
        raise ValueError('Search result did not have a valid public URL identity')
    return identity


def _transport_failure(provider, error):
    """Explain a connection failure without exposing URLs or request details."""
    cause = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(cause, socket.gaierror):
        return f'{provider} DNS lookup failed; check the internet connection or DNS settings.'
    if isinstance(cause, (TimeoutError, socket.timeout)):
        return f'{provider} request timed out; it will retry on its saved schedule.'
    if isinstance(cause, ssl.SSLError):
        return f'{provider} secure connection failed; check system time, certificates, and network inspection settings.'
    if isinstance(cause, (PermissionError,)) or getattr(cause, 'winerror', None) == 10013:
        return f'{provider} connection was denied by the local system; check firewall or local network permissions.'
    if isinstance(cause, ConnectionRefusedError):
        return f'{provider} connection was refused by the remote service.'
    return f'{provider} network request failed ({type(cause).__name__}); it will retry on its saved schedule.'


class _ResultParser(HTMLParser):
    """Extract only title links, text excerpts, source engines, and explicit dates."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results = []
        self.current = None
        self.mode = ''
        self.parts = []
        self.engines = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set(attrs.get('class', '').split())
        if tag == 'article' and 'result' in classes:
            self.current = {'url': '', 'title': '', 'snippet': '', 'engines': [],
                            'published_at': '', 'published_label': ''}
            self.mode = ''
            self.parts = []
            self.engines = []
            return
        if self.current is None:
            return
        if tag == 'h3':
            self.mode = 'title'
            self.parts = []
        elif tag == 'a' and self.mode == 'title':
            self.current['url'] = attrs.get('href', '')
        elif tag == 'p' and 'content' in classes:
            self.mode = 'snippet'
            self.parts = []
        elif tag == 'div' and 'engines' in classes:
            self.mode = 'engines'
            self.parts = []
        elif tag == 'span' and self.mode == 'engines':
            self.parts = []
        elif tag == 'time':
            self.mode = 'published'
            self.parts = []
            self.current['published_at'] = attrs.get('datetime', '')[:80]
        elif tag == 'span' and classes.intersection({'published_date', 'pubdate', 'published'}):
            self.mode = 'published'
            self.parts = []

    def handle_endtag(self, tag):
        if self.current is None:
            return
        if tag == 'h3' and self.mode == 'title':
            self.current['title'] = ' '.join(' '.join(self.parts).split())[:300]
            self.mode = ''
        elif tag == 'p' and self.mode == 'snippet':
            self.current['snippet'] = ' '.join(' '.join(self.parts).split())[:1200]
            self.mode = ''
        elif tag == 'span' and self.mode == 'engines':
            engine = ' '.join(' '.join(self.parts).split())[:80]
            if engine and engine not in self.engines:
                self.engines.append(engine)
            self.parts = []
        elif tag == 'div' and self.mode == 'engines':
            self.current['engines'] = self.engines[:3]
            self.mode = ''
        elif tag in ('time', 'span') and self.mode == 'published':
            self.current['published_label'] = ' '.join(' '.join(self.parts).split())[:100]
            self.mode = ''
        elif tag == 'article':
            item = self.current
            self.current = None
            self.mode = ''
            try:
                item['url'] = public_url(item['url'])
            except (ValueError, TypeError):
                return
            if item['published_at']:
                explicit = _parse_time(item['published_at'])
                item['published_at'] = explicit.isoformat() if explicit else ''
            if item['title']:
                self.results.append(item)

    def handle_data(self, data):
        if self.current is not None and self.mode in ('title', 'snippet', 'engines', 'published'):
            self.parts.append(data)


class LocalWebDiscovery:
    """Use local search and bounded public discovery feeds; retain leads apart from news evidence."""

    def __init__(self, store=None):
        self.store = store
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self._public_opener = urllib.request.build_opener(_PublicNoRedirect())
        self._lock = threading.Lock()
        self._last_request = 0.0
        self._busy = False
        self._last_local_probe = 0.0
        self._last_google_request = 0.0
        self._google_busy = False
        if store:
            with store.db() as connection:
                connection.executescript('''
                    CREATE TABLE IF NOT EXISTS web_discovery_state(
                        id INTEGER PRIMARY KEY CHECK(id=1), cursor INTEGER NOT NULL DEFAULT 0,
                        next_run_at TEXT, failures INTEGER NOT NULL DEFAULT 0,
                        last_query TEXT NOT NULL DEFAULT '', last_result_count INTEGER NOT NULL DEFAULT 0);
                    INSERT OR IGNORE INTO web_discovery_state(id) VALUES(1);
                    CREATE TABLE IF NOT EXISTS gdelt_discovery_state(
                        id INTEGER PRIMARY KEY CHECK(id=1), cursor INTEGER NOT NULL DEFAULT 0,
                        next_run_at TEXT, failures INTEGER NOT NULL DEFAULT 0,
                        last_query TEXT NOT NULL DEFAULT '', last_result_count INTEGER NOT NULL DEFAULT 0);
                    INSERT OR IGNORE INTO gdelt_discovery_state(id) VALUES(1);
                    CREATE TABLE IF NOT EXISTS google_news_discovery_state(
                        id INTEGER PRIMARY KEY CHECK(id=1), cursor INTEGER NOT NULL DEFAULT 0,
                        next_run_at TEXT, failures INTEGER NOT NULL DEFAULT 0,
                        last_query TEXT NOT NULL DEFAULT '', last_result_count INTEGER NOT NULL DEFAULT 0);
                    INSERT OR IGNORE INTO google_news_discovery_state(id) VALUES(1);
                    CREATE TABLE IF NOT EXISTS web_discovery_leads(
                        id TEXT PRIMARY KEY, canonical_url TEXT NOT NULL UNIQUE,
                        original_urls TEXT NOT NULL, title TEXT NOT NULL, snippet TEXT NOT NULL,
                        site TEXT NOT NULL, engines TEXT NOT NULL, queries TEXT NOT NULL,
                        symbols TEXT NOT NULL, themes TEXT NOT NULL, published_at TEXT,
                        published_label TEXT NOT NULL, source_type TEXT NOT NULL,
                        first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL);
                    CREATE INDEX IF NOT EXISTS web_discovery_seen_idx
                        ON web_discovery_leads(last_seen_at DESC);
                    CREATE INDEX IF NOT EXISTS web_discovery_seen_id_idx
                        ON web_discovery_leads(last_seen_at DESC,id DESC);
                    CREATE TABLE IF NOT EXISTS web_discovery_lead_reviews(
                        lead_id TEXT PRIMARY KEY REFERENCES web_discovery_leads(id) ON DELETE CASCADE,
                        status TEXT NOT NULL CHECK(status IN ('useful','wrong_match','duplicate','stale')),
                        reviewed_at TEXT NOT NULL);
                    CREATE INDEX IF NOT EXISTS web_discovery_review_status_idx
                        ON web_discovery_lead_reviews(status,reviewed_at DESC);
                    CREATE TABLE IF NOT EXISTS web_discovery_article_reads(
                        lead_id TEXT PRIMARY KEY REFERENCES web_discovery_leads(id) ON DELETE CASCADE,
                        status TEXT NOT NULL CHECK(status IN ('queued','reading','available','blocked','unavailable','error','cancelled')),
                        message TEXT NOT NULL DEFAULT '',last_attempt_at TEXT,next_attempt_at TEXT,fetched_at TEXT);
                    CREATE INDEX IF NOT EXISTS web_discovery_article_reads_due_idx
                        ON web_discovery_article_reads(status,next_attempt_at);
                ''')
                # Older builds wrote GDELT scheduling fields into the SearXNG
                # row. Restore the recorded provider-specific retry times from
                # source health before either background scheduler runs again.
                gdelt_state = connection.execute(
                    'SELECT next_run_at FROM gdelt_discovery_state WHERE id=1').fetchone()
                gdelt_source = connection.execute(
                    "SELECT status,message FROM sources WHERE id='search:gdelt'").fetchone()
                gdelt_retry = _scheduled_time_from_message(gdelt_source['message']) if gdelt_source else None
                if (gdelt_state and not gdelt_state['next_run_at'] and gdelt_source and
                        gdelt_source['status'] in ('error', 'paused') and gdelt_retry):
                    connection.execute('''UPDATE gdelt_discovery_state
                        SET next_run_at=?,failures=MAX(failures,1) WHERE id=1''',
                        (gdelt_retry.isoformat(),))
                    searx_source = connection.execute(
                        "SELECT message FROM sources WHERE id='search:searxng'").fetchone()
                    searx_retry = _scheduled_time_from_message(searx_source['message']) if searx_source else None
                    searx_state = connection.execute(
                        'SELECT next_run_at FROM web_discovery_state WHERE id=1').fetchone()
                    if (searx_retry and searx_state and
                            _parse_time(searx_state['next_run_at']) == gdelt_retry):
                        connection.execute(
                            'UPDATE web_discovery_state SET next_run_at=? WHERE id=1',
                            (searx_retry.isoformat(),))

    def search(self, query, *, allow_fallback=True):
        query = ' '.join(str(query or '').split())
        if not query or len(query) > MAX_QUERY_CHARS or any(ord(ch) < 32 for ch in query):
            return {'available': False, 'query': query[:MAX_QUERY_CHARS], 'items': [],
                    'message': f'Enter a search phrase of 1–{MAX_QUERY_CHARS} characters.'}
        with self._lock:
            if self._busy:
                return {'available': False, 'query': query, 'items': [],
                        'message': 'A local SearXNG request is already running; wait before searching again.'}
            if time.monotonic() - self._last_request < 2.0:
                return {'available': False, 'query': query, 'items': [],
                        'message': 'Please wait a moment before starting another local search.'}
            self._busy = True
            self._last_request = time.monotonic()
        try:
            local = self._request_search(query)
            if allow_fallback and local.get('available') and local.get('items') and self.store:
                # A successful manual search proves the local service recovered.
                # Bring forward only an ordinary-error retry; never alter paused
                # 403/429 schedules or the independently scheduled providers.
                due = _iso(datetime.now(UTC) + timedelta(seconds=5))
                try:
                    with self.store.db() as connection:
                        connection.execute('''UPDATE web_discovery_state SET next_run_at=?
                            WHERE id=1 AND next_run_at>? AND EXISTS
                            (SELECT 1 FROM sources WHERE id='search:searxng' AND status='error')''',
                            (due, due))
                except (sqlite3.Error, OSError):
                    # Do not lose useful manual results if the local schedule is busy.
                    pass
            if (not allow_fallback or local.get('error_code') in (403, 429) or
                    (local.get('available') and local.get('items'))):
                return local
            public = self._request_google_news_search(query)
            if public.get('available'):
                public['fallback_from'] = 'SearXNG'
                fallback_reason = ('SearXNG returned no eligible public links.' if local.get('available')
                                   else 'Local SearXNG is unavailable.')
                public['message'] = (
                    fallback_reason + ' This fallback uses Google News RSS. '
                    'Results are headline leads, not verified news. Google restricts this RSS feed to '
                    'personal, non-commercial feed readers; open the publisher to confirm details.')
                if self.store:
                    self.store.source('search:google-news-rss', 'Google News RSS discovery', 'ok',
                                      f'Manual search fallback returned {len(public.get("items", []))} headline leads. '
                                      'Personal, non-commercial feed reading only; no article pages were fetched.', True)
                return public
            self._schedule_google_retry(public)
            return {**local, 'message': f"{local.get('message', 'Local search is unavailable')} Google News RSS fallback also failed: {public.get('message', 'no results')}"}
        finally:
            with self._lock:
                self._busy = False

    def _request_search(self, query):
        params = urllib.parse.urlencode({'q': query, 'format': 'html', 'categories': 'general',
                                         'language': 'en-US', 'pageno': '1'})
        request = urllib.request.Request(
            SEARXNG_SEARCH_URL + '?' + params,
            headers={'Accept': 'text/html', 'User-Agent': 'FolioLocalDiscovery/0.3'})
        try:
            with self._opener.open(request, timeout=10) as response:
                if response.headers.get_content_type() != 'text/html':
                    return {'available': False, 'query': query, 'items': [],
                            'message': 'Local SearXNG did not return a web results page.'}
                body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                return {'available': False, 'query': query, 'items': [],
                        'message': 'Local SearXNG returned a page above Folio’s 2 MB limit.'}
            document = body.decode('utf-8', errors='replace')
            title = re.search(r'<title[^>]*>([^<]{0,200})</title>', document, re.I)
            if title and re.search(r'captcha|verify you are human|access denied', title.group(1), re.I):
                return {'available': False, 'query': query, 'items': [], 'error_code': 403,
                        'message': 'Local SearXNG presented an access challenge; scheduled search is paused. Folio did not try to bypass it.'}
            parser = _ResultParser()
            parser.feed(document)
        except urllib.error.HTTPError as error:
            if error.code == 403:
                detail = 'Local SearXNG denied this request (HTTP 403); Folio did not try another format or bypass the denial.'
            elif error.code == 429:
                detail = 'Local SearXNG rate-limited this request (HTTP 429); scheduled search will slow down.'
            else:
                detail = f'Local SearXNG returned HTTP {error.code}.'
            return {'available': False, 'query': query, 'items': [], 'error_code': error.code,
                    'message': detail}
        except OSError as error:
            reason = error.reason if isinstance(error, urllib.error.URLError) else error
            if isinstance(reason, ConnectionRefusedError):
                detail = 'The local SearXNG service is not accepting connections on port 8080.'
            elif isinstance(reason, TimeoutError):
                detail = 'The local SearXNG service did not respond before the request timed out.'
            else:
                detail = 'Folio could not connect to the local SearXNG service on port 8080.'
            return {'available': False, 'query': query, 'items': [],
                    'message': detail}
        except (UnicodeError, ValueError):
            return {'available': False, 'query': query, 'items': [],
                    'message': 'Folio could not read the local SearXNG results page.'}

        unique = []
        seen = set()
        for item in parser.results:
            identity = _canonical_url(item['url'])
            if identity in seen:
                continue
            seen.add(identity)
            parts = urllib.parse.urlsplit(item['url'])
            unique.append({**item, 'canonical_url': identity, 'site': parts.hostname or '',
                           'engines': ', '.join(item['engines'])})
            if len(unique) >= MAX_RESULTS:
                break
        return {'available': True, 'query': query, 'items': unique,
                'provider': 'searxng',
                'checked_at': _iso(),
                'message': ('Search previews are discovery leads, not verified news or saved evidence. '
                            'Open the original page to confirm its date and details.') if unique else
                           'SearXNG is available, but returned no eligible public HTTPS results.'}

    @staticmethod
    def _rss_child(element, name):
        return next((child for child in list(element)
                     if str(child.tag).rsplit('}', 1)[-1].lower() == name.lower()), None)

    @classmethod
    def _rss_text(cls, element, name):
        child = cls._rss_child(element, name)
        return ''.join(child.itertext()).strip() if child is not None else ''

    def _request_google_news_search(self, query):
        """Read a bounded Google News RSS query for personal, non-commercial use only."""
        if self.store:
            source = self.store.rows("SELECT status FROM sources WHERE id='search:google-news-rss'")
            state = self.store.rows('SELECT next_run_at FROM google_news_discovery_state WHERE id=1')
            retry_at = _parse_time(state[0]['next_run_at']) if state else None
            if source and source[0]['status'] in ('paused', 'error') and retry_at and retry_at > datetime.now(UTC):
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': f'Google News RSS is backing off until {retry_at.isoformat()} after its prior response.'}
        with self._lock:
            if self._google_busy:
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'A Google News RSS request is already running; wait before searching again.'}
            if time.monotonic() - self._last_google_request < 5.0:
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS was queried just now; wait a few seconds before retrying.'}
            self._google_busy = True
            self._last_google_request = time.monotonic()
        try:
            params = urllib.parse.urlencode({'q': query, 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
            url = f'{GOOGLE_NEWS_RSS_URL}?{params}'
            request = urllib.request.Request(
                url,
                headers={'Accept': 'application/rss+xml, application/xml;q=0.9, text/xml;q=0.8',
                         'User-Agent': 'FolioPersonalFeedReader/0.3'})
            try:
                with self._public_opener.open(request, timeout=10) as response:
                    content_type = response.headers.get_content_type()
                    body = response.read(MAX_RESPONSE_BYTES + 1)
            except urllib.error.HTTPError as error:
                detail = (f'Google News RSS denied the request (HTTP {error.code}); Folio will not try '
                          'another format or bypass the denial.' if error.code in (403, 429)
                          else f'Google News RSS returned HTTP {error.code}.')
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'error_code': error.code, 'message': detail}
            except (OSError, urllib.error.URLError, TimeoutError, ValueError):
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS could not be reached; Folio did not fetch any article pages.'}
            if len(body) > MAX_RESPONSE_BYTES:
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS returned a response above Folio’s 2 MB limit.'}
            if content_type not in ('application/rss+xml', 'application/xml', 'text/xml'):
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS did not return an XML feed.'}
            if re.search(rb'<!\s*(?:DOCTYPE|ENTITY)\b', body, re.I):
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS returned an unsupported XML declaration.'}
            try:
                root = ET.fromstring(body)
            except (ET.ParseError, ValueError):
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS returned unreadable XML.'}
            if str(root.tag).rsplit('}', 1)[-1].lower() != 'rss':
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS returned an unexpected feed format.'}
            channel = self._rss_child(root, 'channel')
            if channel is None:
                return {'available': False, 'query': query, 'items': [], 'provider': 'google_news_rss',
                        'message': 'Google News RSS did not include a result channel.'}
            items = []
            seen = set()
            for node in list(channel):
                if str(node.tag).rsplit('}', 1)[-1].lower() != 'item':
                    continue
                title = ' '.join(html.unescape(self._rss_text(node, 'title')).split())[:300]
                raw_url = self._rss_text(node, 'link')
                try:
                    url = public_url(raw_url)
                    canonical = _canonical_url(url)
                except (TypeError, ValueError):
                    continue
                if not title or canonical in seen:
                    continue
                seen.add(canonical)
                source_node = self._rss_child(node, 'source')
                site = ' '.join(html.unescape(''.join(source_node.itertext()) if source_node is not None else '').split())[:180]
                source_description = html.unescape(self._rss_text(node, 'description'))
                snippet = ' '.join(re.sub(r'<[^>]*>', ' ', source_description).split())[:600]
                published = self._rss_text(node, 'pubDate')
                try:
                    parsed = email.utils.parsedate_to_datetime(published)
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=UTC)
                    published_at = parsed.astimezone(UTC).isoformat()
                except (TypeError, ValueError, OverflowError):
                    published_at = ''
                host = urllib.parse.urlsplit(url).hostname or 'Google News'
                items.append({'url': url, 'canonical_url': canonical, 'title': title,
                              'snippet': snippet, 'site': site or host,
                              'engines': 'Google News RSS', 'published_at': published_at,
                              'published_label': 'Google News feed date; publisher page not checked'})
                if len(items) >= MAX_RESULTS:
                    break
            return {'available': True, 'query': query, 'items': items, 'provider': 'google_news_rss',
                    'checked_at': _iso(),
                    'message': ('Google News RSS results are public headline leads, not verified facts. '
                                'Google restricts this feed to personal, non-commercial feed readers; '
                                'open the publisher page to confirm.') if items else
                               'Google News RSS returned no eligible public HTTPS results.'}
        finally:
            with self._lock:
                self._google_busy = False

    def _schedule_google_retry(self, result, moment=None):
        """Persist provider-specific backoff; never retry a denial on the next cycle."""
        message = str(result.get('message') or '')
        if (not self.store or 'wait a few seconds' in message.lower() or
                'already running' in message.lower() or 'backing off until' in message.lower()):
            return None
        moment = moment or datetime.now(UTC)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        moment = moment.astimezone(UTC)
        state = self.store.rows('SELECT failures FROM google_news_discovery_state WHERE id=1')[0]
        failures = int(state['failures'] or 0) + 1
        if result.get('error_code') == 403:
            delay, status = timedelta(hours=24), 'paused'
        elif result.get('error_code') == 429:
            delay, status = timedelta(hours=min(24, 1 * (2 ** min(failures - 1, 4)))), 'paused'
        else:
            delay, status = timedelta(minutes=min(360, 15 * (2 ** min(failures - 1, 4)))), 'error'
        retry_at = moment + delay
        self._update_state_for('google_news_discovery_state', next_run_at=retry_at, failures=failures)
        self.store.source('search:google-news-rss', 'Google News RSS discovery', status,
                          message + f' Next automatic attempt: {retry_at.isoformat()}.')
        return retry_at

    def _request_gdelt_search(self, query):
        """Read a small set of candidate links from GDELT; never fetch article pages."""
        params = urllib.parse.urlencode({'query': query, 'mode': 'ArtList', 'format': 'json',
                                         'maxrecords': str(MAX_RESULTS), 'sort': 'DateDesc',
                                         'timespan': '3d'})
        request = urllib.request.Request(
            GDELT_DOC_URL + '?' + params,
            headers={'Accept': 'application/json', 'User-Agent': 'FolioPublicDiscovery/0.3'})
        try:
            with self._public_opener.open(request, timeout=10) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                return {'available': False, 'query': query, 'items': [],
                        'message': 'GDELT returned a response above Folio’s 2 MB limit.'}
            payload = json.loads(body.decode('utf-8'))
            articles = payload.get('articles') if isinstance(payload, dict) else None
            if not isinstance(articles, list):
                return {'available': False, 'query': query, 'items': [],
                        'message': 'GDELT did not return an article list.'}
        except urllib.error.HTTPError as error:
            if error.code == 403:
                detail = 'GDELT denied the request (HTTP 403); Folio will not try alternate formats or bypass the denial.'
            elif error.code == 429:
                detail = 'GDELT rate-limited the request (HTTP 429); scheduled search will back off.'
            else:
                detail = f'GDELT returned HTTP {error.code}.'
            return {'available': False, 'query': query, 'items': [],
                    'error_code': error.code, 'message': detail}
        except (OSError, urllib.error.URLError, TimeoutError) as error:
            return {'available': False, 'query': query, 'items': [],
                    'message': _transport_failure('GDELT', error) + ' Local saved news and AI remain available.'}
        except (UnicodeError, ValueError):
            return {'available': False, 'query': query, 'items': [],
                    'message': 'Folio could not read the GDELT response as JSON.'}

        items = []
        seen = set()
        for article in articles:
            if not isinstance(article, dict):
                continue
            try:
                url = public_url(article.get('url', ''))
                canonical = _canonical_url(url)
            except (TypeError, ValueError):
                continue
            title = ' '.join(str(article.get('title') or '').split())[:300]
            if not title or canonical in seen:
                continue
            seen.add(canonical)
            parts = urllib.parse.urlsplit(url)
            date_value = str(article.get('seendate') or '')[:32]
            indexed_label = 'GDELT first-seen index time; publisher date is unverified'
            try:
                indexed_at = datetime.strptime(date_value, '%Y%m%dT%H%M%SZ').replace(tzinfo=UTC)
                indexed_label = f'GDELT first seen {indexed_at.isoformat()}; publisher date is unverified'
            except ValueError:
                pass
            language = ' '.join(str(article.get('language') or '').split())[:40]
            items.append({'url': url, 'canonical_url': canonical, 'title': title,
                          'snippet': '', 'site': parts.hostname or '',
                          'engines': 'GDELT DOC 2.0' + (f' · {language}' if language else ''),
                          'published_at': '', 'published_label': indexed_label})
            if len(items) >= MAX_RESULTS:
                break
        return {'available': True, 'query': query, 'items': items, 'checked_at': _iso(),
                'message': ('GDELT is a broad news index. Results are discovery leads, not verified facts; '
                            'translations, relevance, dates, and duplicate coverage can be imperfect. '
                            'Open the publisher page to confirm.') if items else
                           'GDELT returned no eligible public HTTPS article links for this query.'}

    def _queries(self):
        if not self.store:
            return []
        active = [item for item in self.store.instruments()
                  if item.get('verified') and item.get('status') == 'watching']
        active.sort(key=lambda item: item['symbol'])
        queries = []
        for item in active:
            symbol = str(item.get('symbol') or '').upper()
            name = ' '.join(str(item.get('name') or '').split())[:100]
            if not symbol:
                continue
            query = ' '.join(part for part in (symbol, name, 'news') if part)
            queries.append({'query': query[:MAX_QUERY_CHARS], 'symbol': symbol, 'theme': '', 'name': name})
        themes = [{'query': query, 'symbol': '', 'theme': label} for label, query in DISCOVERY_THEMES]
        if not queries:
            return themes
        # Distribute broad themes throughout the company rotation. Appending
        # them all at the end creates a long gap between market-wide checks.
        # Preserve each target exactly once and retain the same request rate.
        combined = []
        theme_index = 0
        for index, query in enumerate(queries, 1):
            combined.append(query)
            desired = index * len(themes) // len(queries)
            while theme_index < desired:
                combined.append(themes[theme_index])
                theme_index += 1
        return combined

    @staticmethod
    def _query_index(queries, cursor, provider_lane=0):
        """Spread the three scheduled providers across the same rotating query list."""
        if not queries:
            return 0
        offset = (len(queries) * provider_lane) // 3
        return (int(cursor or 0) + offset) % len(queries)

    @staticmethod
    def _gdelt_query(target):
        """Use precise issuer names and avoid common short ticker false positives."""
        theme = str(target.get('theme') or '')
        if theme:
            return GDELT_THEME_QUERIES.get(theme, str(target.get('query') or '')[:MAX_QUERY_CHARS])
        name = re.sub(r'[^\w\s&.-]', ' ', str(target.get('name') or ''))
        name = ' '.join(name.split())[:100]
        symbol = str(target.get('symbol') or '').upper()
        terms = [f'"{name}"'] if name else []
        if re.fullmatch(r'[A-Z0-9.-]{4,15}', symbol):
            terms.append(symbol)
        query = '(' + ' OR '.join(terms) + ')' if len(terms) > 1 else (terms[0] if terms else '')
        return query[:MAX_QUERY_CHARS]

    def request_background_refresh(self):
        if not self.store:
            return False
        with self.store.db() as connection:
            due = _iso()
            # Refresh healthy providers promptly, but preserve failure backoffs
            # and access-denial pauses until their scheduled retry is due.
            for table, source_id in (
                ('web_discovery_state', 'search:searxng'),
                ('gdelt_discovery_state', 'search:gdelt'),
                ('google_news_discovery_state', 'search:google-news-rss'),
            ):
                connection.execute(f'''UPDATE {table} SET next_run_at=? WHERE id=1
                    AND COALESCE(failures,0)=0 AND NOT EXISTS
                    (SELECT 1 FROM sources WHERE id=? AND status='paused')''', (due, source_id))
        return True

    def _save_leads(self, result, target, fetched_at, preserve_existing_preview=False):
        saved = 0
        with self.store.db() as connection:
            for item in result.get('items', []):
                # Derive identity from the actual public link at the storage
                # boundary; a provider's supplied identity is only metadata.
                if not isinstance(item, dict):
                    continue
                try:
                    original_url = public_url(item.get('url', ''))
                    canonical = _canonical_url(original_url)
                except (TypeError, ValueError):
                    continue
                # Provider metadata is untrusted: a malformed field must not
                # roll back other valid leads in the same discovery batch.
                def text_field(name, limit):
                    value = item.get(name)
                    return value[:limit] if isinstance(value, str) else ''
                title = text_field('title', 300)
                snippet = text_field('snippet', 1200)
                site = text_field('site', 180)
                published_at = text_field('published_at', 100) or None
                published_label = text_field('published_label', 100)
                identity = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
                old = connection.execute('SELECT * FROM web_discovery_leads WHERE canonical_url=?', (canonical,)).fetchone()
                if old:
                    previous_seen = _parse_time(old['last_seen_at'])
                    incoming_seen = _parse_time(fetched_at)
                    older_result = bool(previous_seen and incoming_seen and incoming_seen < previous_seen)
                    last_seen = old['last_seen_at'] if older_result else fetched_at
                    def add_values(column, value):
                        try:values = json.loads(old[column])
                        except (TypeError, ValueError):values = []
                        if not isinstance(values, list):
                            values = []
                        values = [entry for entry in values if isinstance(entry, str) and entry]
                        if value and value not in values:values.append(value)
                        return json.dumps(values[-40:], ensure_ascii=False)
                    original_urls = add_values('original_urls', original_url)
                    queries = add_values('queries', target['query'])
                    symbols = add_values('symbols', target.get('symbol', ''))
                    themes = add_values('themes', target.get('theme', ''))
                    engines = json.dumps(_string_values(
                        _decoded_values(old['engines']) + _string_values(item.get('engines', ''))),
                        ensure_ascii=False)
                    if preserve_existing_preview or older_result:
                        connection.execute('''UPDATE web_discovery_leads SET original_urls=?,engines=?,queries=?,symbols=?,themes=?,last_seen_at=? WHERE canonical_url=?''',
                            (original_urls, engines, queries, symbols, themes, last_seen, canonical))
                    else:
                        connection.execute('''UPDATE web_discovery_leads SET original_urls=?,title=?,snippet=?,site=?,engines=?,queries=?,symbols=?,themes=?,published_at=COALESCE(?,published_at),published_label=CASE WHEN ?<>'' THEN ? ELSE published_label END,last_seen_at=? WHERE canonical_url=?''',
                            (original_urls, title or old['title'], snippet or old['snippet'],
                             site or old['site'], engines, queries, symbols, themes,
                             published_at, published_label, published_label, last_seen, canonical))
                else:
                    connection.execute('''INSERT INTO web_discovery_leads
                        (id,canonical_url,original_urls,title,snippet,site,engines,queries,symbols,themes,published_at,published_label,source_type,first_seen_at,last_seen_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                        (identity,canonical,json.dumps([original_url],ensure_ascii=False),title,
                         snippet,site,json.dumps(_string_values(item.get('engines','')),ensure_ascii=False),
                         json.dumps([target['query']],ensure_ascii=False),json.dumps([target.get('symbol','')] if target.get('symbol') else [],ensure_ascii=False),
                         json.dumps([target.get('theme','')] if target.get('theme') else [],ensure_ascii=False),
                         published_at,published_label,'search_result',fetched_at,fetched_at))
                saved += 1
            expiry = _iso(datetime.now(UTC) - LEAD_RETENTION)
            # Retain a bounded set the user explicitly marked useful, even when
            # the search providers stop rediscovering those links.
            protected = '''SELECT lead_id FROM web_discovery_lead_reviews WHERE status='useful'
                ORDER BY reviewed_at DESC,lead_id DESC LIMIT ?'''
            connection.execute('DELETE FROM web_discovery_leads WHERE last_seen_at<? AND id NOT IN ('+protected+')',
                               (expiry,USEFUL_LEAD_LIMIT))
            connection.execute('''DELETE FROM web_discovery_leads WHERE id IN
                (SELECT id FROM web_discovery_leads ORDER BY CASE WHEN id IN ('''+protected+''') THEN 0 ELSE 1 END,
                 last_seen_at DESC,id DESC LIMIT -1 OFFSET ?)''', (USEFUL_LEAD_LIMIT,LEAD_LIMIT))
        return saved

    def review_lead(self, data):
        """Save a user's usefulness label for a search lead, without verifying it."""
        if not self.store:
            raise ValueError('Discovery storage is unavailable')
        if not isinstance(data, dict) or set(data) != {'lead_id', 'status'}:
            raise ValueError('Choose a saved search lead and one review label')
        lead_id = data.get('lead_id')
        status = data.get('status')
        if not isinstance(lead_id, str) or not re.fullmatch(r'[a-f0-9]{64}', lead_id):
            raise ValueError('Choose a saved search lead')
        if not isinstance(status, str) or (status != 'unreviewed' and status not in LEAD_REVIEW_STATUSES):
            raise ValueError('Choose Useful, Wrong match, Duplicate, or Stale / broken')
        reviewed_at = _iso()
        with self.store.db() as connection:
            if not connection.execute('SELECT 1 FROM web_discovery_leads WHERE id=?', (lead_id,)).fetchone():
                raise ValueError('This saved search lead is no longer available')
            auto_read_enabled = True
            config_table = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_config'").fetchone()
            if config_table:
                config_row = connection.execute('SELECT body FROM research_config WHERE id=1').fetchone()
                if config_row:
                    try:
                        saved_config = json.loads(config_row['body'])
                        auto_read_enabled = saved_config.get('auto_read_leads', True) is True
                    except (TypeError, ValueError, AttributeError):
                        pass
            if status == 'unreviewed':
                connection.execute('DELETE FROM web_discovery_lead_reviews WHERE lead_id=?', (lead_id,))
                reviewed_at = None
            else:
                connection.execute('''INSERT INTO web_discovery_lead_reviews(lead_id,status,reviewed_at)
                    VALUES(?,?,?) ON CONFLICT(lead_id) DO UPDATE SET status=excluded.status,
                    reviewed_at=excluded.reviewed_at''', (lead_id, status, reviewed_at))
            if status == 'useful' and auto_read_enabled:
                existing = connection.execute('SELECT status FROM web_discovery_article_reads WHERE lead_id=?', (lead_id,)).fetchone()
                if not existing:
                    connection.execute('''INSERT INTO web_discovery_article_reads
                        (lead_id,status,message,last_attempt_at,next_attempt_at,fetched_at)
                        VALUES(?,?,?,?,NULL,NULL)''', (lead_id,'queued',
                        'Waiting for Folio’s paced public-page reader. Robots rules and publisher delays apply.',None))
                elif existing['status'] in ('cancelled','error','unavailable'):
                    connection.execute('''UPDATE web_discovery_article_reads SET status='queued',message=?,next_attempt_at=NULL
                        WHERE lead_id=?''',('Queued again after the lead was marked useful. Folio still follows robots rules.',lead_id))
            elif status != 'useful':
                connection.execute('''UPDATE web_discovery_article_reads SET status='cancelled',message=?,next_attempt_at=NULL
                    WHERE lead_id=? AND status='queued' ''',('Automatic reading stopped because this lead is no longer marked useful.',lead_id))
            read_state = connection.execute('SELECT status,message FROM web_discovery_article_reads WHERE lead_id=?', (lead_id,)).fetchone()
        return {'lead_id': lead_id, 'status': status, 'reviewed_at': reviewed_at,
                'article_read_status': read_state['status'] if read_state else None,
                'article_read_message': read_state['message'] if read_state else None,
                'auto_read_enabled': auto_read_enabled,'summary': self.review_summary()}

    def review_summary(self):
        """Summarize user ratings; they are not publisher verification."""
        summary = {'reviewed': 0, 'useful': 0, 'wrong_match': 0, 'duplicate': 0, 'stale': 0,
                   'useful_share_pct': None, 'engines': []}
        if not self.store:
            return summary
        counts = {name: 0 for name in LEAD_REVIEW_STATUSES}
        engine_counts = {}
        rows = self.store.rows('''SELECT r.status,l.engines FROM web_discovery_lead_reviews r
            JOIN web_discovery_leads l ON l.id=r.lead_id''')
        for row in rows:
            status = row['status']
            if status not in counts:
                continue
            counts[status] += 1
            for name in _decoded_values(row['engines']):
                record = engine_counts.setdefault(name, {'engine': name, 'reviewed': 0, 'useful': 0})
                record['reviewed'] += 1
                record['useful'] += status == 'useful'
        summary.update(counts)
        summary['reviewed'] = sum(counts.values())
        if summary['reviewed']:
            summary['useful_share_pct'] = round(100 * summary['useful'] / summary['reviewed'], 1)
        summary['engines'] = sorted(
            ({**record, 'useful_share_pct': round(100 * record['useful'] / record['reviewed'], 1)}
             for record in engine_counts.values() if record['reviewed']),
            key=lambda record: (-record['reviewed'], record['engine'].casefold()))
        return summary

    def _local_connection_recovered(self):
        """Occasionally detect a local listener after a connection-refused error."""
        with self._lock:
            clock=time.monotonic()
            if clock-self._last_local_probe<60:return False
            self._last_local_probe=clock
        try:
            with socket.create_connection(('127.0.0.1',8080),timeout=0.3):return True
        except OSError:return False

    def poll_background(self, moment=None):
        """Search one tracked name or theme every 15 minutes; save leads only."""
        if not self.store:
            return False
        moment = moment or datetime.now(UTC)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        moment = moment.astimezone(UTC)
        state = self.store.rows('SELECT * FROM web_discovery_state WHERE id=1')[0]
        next_run = _parse_time(state['next_run_at'])
        if next_run and moment < next_run:
            source=self.store.rows("SELECT status,message FROM sources WHERE id='search:searxng'")
            refused=bool(source and source[0]['status']=='error' and str(source[0]['message'] or '').startswith('The local SearXNG service is not accepting connections on port 8080.'))
            if not refused or not self._local_connection_recovered():return False
            # A manual search or another worker may have changed the source
            # while the socket probe ran; never advance a new access pause.
            source=self.store.rows("SELECT status,message FROM sources WHERE id='search:searxng'")
            if not source or source[0]['status']!='error' or not str(source[0]['message'] or '').startswith('The local SearXNG service is not accepting connections on port 8080.'):return False
        queries = self._queries()
        if not queries:
            self.store.source('search:searxng','SearXNG background discovery','setup','No verified active instruments or themes are configured.')
            return False
        cursor = int(state['cursor'] or 0) % len(queries)
        target = queries[self._query_index(queries,cursor,0)]
        result = self.search(target['query'], allow_fallback=False)
        error_code = result.get('error_code')
        if not result.get('available'):
            if 'wait before searching' in result.get('message','').lower() or 'wait a moment' in result.get('message','').lower():
                retry_after = moment + timedelta(seconds=5)
                self._update_state(next_run_at=retry_after, last_query=target['query'], last_result_count=0)
                return False
            failures = int(state['failures'] or 0) + 1
            if error_code == 403:
                delay = timedelta(hours=24)
                status = 'paused'
            elif error_code == 429:
                delay = timedelta(hours=min(24, 1 * (2 ** min(failures - 1, 4))))
                status = 'paused'
            else:
                delay = timedelta(minutes=min(360, 15 * (2 ** min(failures - 1, 4))))
                status = 'error'
            retry_at = moment + delay
            # A malformed search can be specific to this target. Skip it on
            # the next scheduled attempt so it cannot starve the whole list;
            # connection errors and access/rate limits retain their cursor.
            next_cursor = (cursor + 1) % len(queries) if error_code in (400, 422) else cursor
            self._update_state(cursor=next_cursor, next_run_at=retry_at, failures=failures,
                               last_query=target['query'], last_result_count=0)
            rotation = ' The next scheduled attempt will use another tracked name or theme.' if next_cursor != cursor else ''
            self.store.source('search:searxng','SearXNG background discovery',status,
                              result.get('message','Local search did not complete.') + rotation +
                              f' Next automatic attempt: {retry_at.isoformat()}.')
            return False

        fetched_at = result.get('checked_at') or _iso(moment)
        count = self._save_leads(result, target, fetched_at)
        next_run = moment + BACKGROUND_INTERVAL
        self._update_state(cursor=(cursor + 1) % len(queries), next_run_at=next_run,
                           failures=0, last_query=target['query'], last_result_count=count)
        self.store.source('search:searxng','SearXNG background discovery','ok',
                          f'One scheduled query checked {target["symbol"] or target["theme"]}; {count} search leads refreshed. Search results are candidate links, not publisher confirmation. No article pages were fetched, no alerts were created, and no AI review was queued. Next query due {next_run.isoformat()}.',True)
        return True

    def poll_gdelt_background(self, moment=None):
        """Independently search one verified name or theme through public GDELT every 15 minutes."""
        if not self.store:
            return False
        moment = moment or datetime.now(UTC)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        moment = moment.astimezone(UTC)
        state = self.store.rows('SELECT * FROM gdelt_discovery_state WHERE id=1')[0]
        next_run = _parse_time(state['next_run_at'])
        if next_run and moment < next_run:
            return False
        queries = self._queries()
        if not queries:
            self.store.source('search:gdelt','GDELT global news discovery','setup','No verified active instruments or configured research themes are available.')
            return False
        cursor = int(state['cursor'] or 0) % len(queries)
        target = queries[self._query_index(queries,cursor,1)]
        query = self._gdelt_query(target)
        gdelt_target = {**target, 'query': query}
        result = self._request_gdelt_search(query)
        error_code = result.get('error_code')
        if not result.get('available'):
            failures = int(state['failures'] or 0) + 1
            if error_code == 403:
                delay = timedelta(hours=24)
                status = 'paused'
            elif error_code == 429:
                delay = timedelta(hours=min(24, 1 * (2 ** min(failures - 1, 4))))
                status = 'paused'
            else:
                delay = timedelta(minutes=min(360, 15 * (2 ** min(failures - 1, 4))))
                status = 'error'
            retry_at = moment + delay
            # Preserve rate-limit and access-denial pauses. For other errors,
            # do not let a single problematic query block the entire universe.
            next_cursor = cursor if error_code in (403, 429) else (cursor + 1) % len(queries)
            self._update_state_for('gdelt_discovery_state', cursor=next_cursor, next_run_at=retry_at,
                                   failures=failures, last_query=query, last_result_count=0)
            rotation = ' The next scheduled attempt will use another tracked name or theme.' if next_cursor != cursor else ''
            self.store.source('search:gdelt','GDELT global news discovery',status,
                              result.get('message','The public search did not complete.') + rotation +
                              f' Next automatic attempt: {retry_at.isoformat()}.')
            return False

        fetched_at = result.get('checked_at') or _iso(moment)
        count = self._save_leads(result, gdelt_target, fetched_at, preserve_existing_preview=True)
        next_run = moment + GDELT_BACKGROUND_INTERVAL
        self._update_state_for('gdelt_discovery_state', cursor=(cursor + 1) % len(queries),
                               next_run_at=next_run, failures=0,
                               last_query=query, last_result_count=count)
        self.store.source('search:gdelt','GDELT global news discovery','ok',
                          f'One public-index query checked {target["symbol"] or target["theme"]}; {count} candidate links refreshed. '
                          'These are discovery leads, not publisher confirmation. No article pages were fetched, '
                          'no saved news or alerts were created, and no AI review was queued. '
                          f'Next query due {next_run.isoformat()}.',True)
        return True

    def poll_google_news_background(self, moment=None):
        """Check one tracked name or theme every 15 minutes, saving only bounded RSS leads."""
        if not self.store:
            return False
        moment = moment or datetime.now(UTC)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        moment = moment.astimezone(UTC)
        state = self.store.rows('SELECT * FROM google_news_discovery_state WHERE id=1')[0]
        next_run = _parse_time(state['next_run_at'])
        if next_run and moment < next_run:
            return False
        queries = self._queries()
        if not queries:
            self.store.source('search:google-news-rss', 'Google News RSS discovery', 'setup',
                              'No verified active instruments or configured research themes are available.')
            return False
        cursor = int(state['cursor'] or 0) % len(queries)
        target = queries[self._query_index(queries,cursor,2)]
        result = self._request_google_news_search(target['query'])
        message = str(result.get('message') or '')
        if not result.get('available'):
            if 'wait a few seconds' in message.lower() or 'already running' in message.lower():
                self._update_state_for('google_news_discovery_state', next_run_at=moment + timedelta(seconds=5),
                                       last_query=target['query'], last_result_count=0)
                return False
            self._schedule_google_retry(result, moment)
            next_cursor = (cursor + 1) % len(queries) if result.get('error_code') in (400, 422) else cursor
            self._update_state_for('google_news_discovery_state', cursor=next_cursor,
                                   last_query=target['query'], last_result_count=0)
            return False
        fetched_at = result.get('checked_at') or _iso(moment)
        count = self._save_leads(result, target, fetched_at, preserve_existing_preview=True)
        next_run = moment + GOOGLE_NEWS_BACKGROUND_INTERVAL
        self._update_state_for('google_news_discovery_state', cursor=(cursor + 1) % len(queries),
                               next_run_at=next_run, failures=0,
                               last_query=target['query'], last_result_count=count)
        self.store.source('search:google-news-rss', 'Google News RSS discovery', 'ok',
                          f'One personal-feed query checked {target["symbol"] or target["theme"]}; {count} candidate links refreshed. '
                          'Google RSS is used only for personal, non-commercial feed reading. These are headline leads, not '
                          'verified news; no article pages were fetched, no saved news or alerts were created, and no AI review was queued. '
                          f'Next query due {next_run.isoformat()}.', True)
        return True

    def _update_state(self, *, cursor=None, next_run_at=None, failures=None,
                      last_query=None, last_result_count=None):
        self._update_state_for('web_discovery_state', cursor=cursor, next_run_at=next_run_at,
                               failures=failures, last_query=last_query,
                               last_result_count=last_result_count)

    def _update_state_for(self, table, *, cursor=None, next_run_at=None, failures=None,
                          last_query=None, last_result_count=None):
        if table not in ('web_discovery_state', 'gdelt_discovery_state', 'google_news_discovery_state'):
            raise ValueError('Unknown web-discovery state table')
        fields={'cursor':cursor,'next_run_at':_iso(next_run_at) if isinstance(next_run_at,datetime) else next_run_at,
                'failures':failures,'last_query':last_query,'last_result_count':last_result_count}
        updates={key:value for key,value in fields.items() if value is not None}
        if not updates:
            return
        clause=','.join(f'{key}=?' for key in updates)
        with self.store.db() as connection:
            connection.execute(f'UPDATE {table} SET {clause} WHERE id=1',tuple(updates.values()))

    def useful_leads(self):
        """List explicitly rated useful links without scanning every discovery page."""
        rows=self.store.rows('''SELECT l.id,l.title,l.site,l.snippet,l.original_urls,r.reviewed_at
            FROM web_discovery_lead_reviews r JOIN web_discovery_leads l ON l.id=r.lead_id
            WHERE r.status='useful' ORDER BY r.reviewed_at DESC,r.lead_id DESC LIMIT ?''',
            (USEFUL_LEAD_LIMIT,))
        items=[]
        for row in rows:
            item=dict(row)
            try: urls=json.loads(item.pop('original_urls'))
            except (TypeError,ValueError): urls=[]
            item['url']=''
            for url in urls if isinstance(urls,list) else []:
                try: item['url']=public_url(url);break
                except (ValueError,TypeError):continue
            items.append(item)
        return {'items':items,'limit':USEFUL_LEAD_LIMIT}

    def search_saved(self, query, before_seen=None, before_id=None, review='all', symbol=''):
        """Search saved lead metadata locally without contacting a provider."""
        if not isinstance(symbol, str) or (symbol and not re.fullmatch(r'[A-Za-z0-9.-]{1,20}', symbol)):
            raise ValueError('Choose a valid ticker')
        symbol = symbol.upper()
        if not isinstance(query, str) or (not query.strip() and not symbol) or len(query) > 120:
            raise ValueError('Enter a saved-lead search of 1–120 characters')
        if review not in LEAD_REVIEW_STATUSES | {'all','unreviewed'}:
            raise ValueError('Choose a valid lead rating')
        term = query.strip().casefold()  # SQLite lower() only folds ASCII, so fold both sides with the same Unicode rule
        if term:
            where = " OR ".join(f"instr(folio_casefold({column}), ?) > 0" for column in
                                ('title', 'snippet', 'site', 'symbols', 'themes', 'queries', 'engines'))
            args = (term,) * 7
            where = f'({where})'
        else:
            where, args = '1=1', ()
        if symbol:
            where += " AND EXISTS (SELECT 1 FROM json_each(CASE WHEN json_valid(symbols) THEN symbols ELSE '[]' END) s WHERE s.type='text' AND upper(s.value)=?)"
            args += (symbol,)
        if review == 'unreviewed':
            where += ' AND NOT EXISTS (SELECT 1 FROM web_discovery_lead_reviews r WHERE r.lead_id=web_discovery_leads.id)'
        elif review != 'all':
            where += ' AND EXISTS (SELECT 1 FROM web_discovery_lead_reviews r WHERE r.lead_id=web_discovery_leads.id AND r.status=?)'
            args += (review,)
        count = self.store.rows(f'SELECT count(*) AS count FROM web_discovery_leads WHERE {where}', args)[0]['count']
        self._validate_lead_cursor(before_seen, before_id)
        page_where = f'({where})'
        if before_seen is not None:
            page_where += ' AND (last_seen_at<? OR (last_seen_at=? AND id<?))'
            args += (before_seen, before_seen, before_id)
        rows = self.store.rows(f'''SELECT id,title,site,snippet,original_urls,last_seen_at,
                                   COALESCE((SELECT status FROM web_discovery_lead_reviews r WHERE r.lead_id=web_discovery_leads.id),'unreviewed') AS review_status
                                   FROM web_discovery_leads WHERE {page_where}
                                   ORDER BY last_seen_at DESC,id DESC LIMIT 101''', args)
        has_more = len(rows) > 100
        items = []
        for row in rows[:100]:
            item = dict(row)
            try: urls = json.loads(item['original_urls'])
            except (TypeError, ValueError): urls = []
            item['original_urls'] = []
            for url in urls if isinstance(urls, list) else []:
                try: item['original_urls'].append(public_url(url))
                except (ValueError, TypeError): continue
            items.append(item)
        return {'query': query.strip(), 'symbol': symbol, 'review': review, 'count': count, 'items': items, 'limit': 100, 'has_more': has_more}

    @staticmethod
    def _validate_lead_cursor(before_seen, before_id):
        if (before_seen is None) != (before_id is None):
            raise ValueError('Invalid discovery cursor')
        if before_seen is not None:
            before_seen = str(before_seen)
            before_id = str(before_id)
            if len(before_seen) > 64:
                raise ValueError('Invalid discovery cursor')
            try:
                parsed_seen = datetime.fromisoformat(before_seen.replace('Z', '+00:00'))
            except ValueError:
                raise ValueError('Invalid discovery cursor') from None
            if parsed_seen.tzinfo is None or parsed_seen.utcoffset() != timedelta(0) or not re.fullmatch(r'[a-f0-9]{64}', before_id):
                raise ValueError('Invalid discovery cursor')

    def state(self, limit=100, before_seen=None, before_id=None):
        page_limit = max(1, min(LEAD_PAGE_LIMIT, int(limit)))
        self._validate_lead_cursor(before_seen, before_id)
        if not self.store:
            return {'source':None,'gdelt_source':None,'items':[],'count':0,'limit':LEAD_LIMIT,'has_more':False,'cap_reached':False,
                    'interval_minutes':15,'gdelt_interval_minutes':15,'query_count':0,
                    'review_summary':self.review_summary()}
        source=self.store.rows("SELECT id,label,status,message,last_success,last_attempt FROM sources WHERE id='search:searxng'")
        gdelt_source=self.store.rows("SELECT id,label,status,message,last_success,last_attempt FROM sources WHERE id='search:gdelt'")
        google_source=self.store.rows("SELECT id,label,status,message,last_success,last_attempt FROM sources WHERE id='search:google-news-rss'")
        auto_read_enabled = True
        config_rows = self.store.rows("SELECT body FROM research_config WHERE id=1") if self.store.rows("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_config'") else []
        if config_rows:
            try:auto_read_enabled = json.loads(config_rows[0]['body']).get('auto_read_leads',True) is True
            except (TypeError,ValueError,AttributeError):pass
        if before_seen is None:
            rows=self.store.rows('''SELECT l.*,r.status AS review_status,r.reviewed_at,a.status AS article_read_status,
                a.message AS article_read_message,a.fetched_at AS article_read_at
                FROM web_discovery_leads l LEFT JOIN web_discovery_lead_reviews r ON r.lead_id=l.id
                LEFT JOIN web_discovery_article_reads a ON a.lead_id=l.id
                ORDER BY l.last_seen_at DESC,l.id DESC LIMIT ?''',
                                 (page_limit+1,))
        else:
            rows=self.store.rows('''SELECT l.*,r.status AS review_status,r.reviewed_at,a.status AS article_read_status,
                a.message AS article_read_message,a.fetched_at AS article_read_at
                FROM web_discovery_leads l LEFT JOIN web_discovery_lead_reviews r ON r.lead_id=l.id
                LEFT JOIN web_discovery_article_reads a ON a.lead_id=l.id
                WHERE l.last_seen_at<? OR (l.last_seen_at=? AND l.id<?)
                ORDER BY l.last_seen_at DESC,l.id DESC LIMIT ?''',
                (before_seen,before_seen,before_id,page_limit+1))
        has_more = len(rows) > page_limit
        rows = rows[:page_limit]
        items=[]
        for row in rows:
            item=dict(row)
            item['review_status']=item.get('review_status') or 'unreviewed'
            for key in ('original_urls','engines','queries','symbols','themes'):
                if key=='engines':
                    item[key]=_decoded_values(item[key])
                else:
                    try:item[key]=json.loads(item[key])
                    except (TypeError,ValueError):item[key]=[]
            items.append(item)
        state=self.store.rows('SELECT cursor,next_run_at,failures,last_query,last_result_count FROM web_discovery_state WHERE id=1')[0]
        gdelt_state=self.store.rows('SELECT cursor,next_run_at,failures,last_query,last_result_count FROM gdelt_discovery_state WHERE id=1')[0]
        google_state=self.store.rows('SELECT cursor,next_run_at,failures,last_query,last_result_count FROM google_news_discovery_state WHERE id=1')[0]
        count=self.store.rows('SELECT COUNT(*) AS count FROM web_discovery_leads')[0]['count']
        return {'source':source[0] if source else None,'gdelt_source':gdelt_source[0] if gdelt_source else None,
                'google_source':google_source[0] if google_source else None,
                'items':items,'count':count,'limit':LEAD_LIMIT,'has_more':has_more,'cap_reached':count>=LEAD_LIMIT,
                'interval_minutes':15,'gdelt_interval_minutes':int(GDELT_BACKGROUND_INTERVAL.total_seconds()//60),
                'google_interval_minutes':int(GOOGLE_NEWS_BACKGROUND_INTERVAL.total_seconds()//60),
                'query_count':len(self._queries()),'state':state,'gdelt_state':gdelt_state,
                'google_state':google_state,'review_summary':self.review_summary(),
                'auto_read_enabled':auto_read_enabled}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
