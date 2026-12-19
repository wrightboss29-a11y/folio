"""On-demand readable text from public publisher pages.

This is a reader aid, not a crawler. Requests happen only after a user opens a
saved story and asks to load its readable text. It checks robots.txt at every
redirected host, never sends cookies or authorization, rejects private network
targets, and does not extract pages marked as subscriber-only.
"""
from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
import urllib.parse
from urllib.robotparser import RobotFileParser

from .providers import public_url, resolve_public

USER_AGENT = 'FolioPersonalMonitor'
MAX_REDIRECTS = 2
MAX_PAGE_BYTES = 2_000_000
MAX_PDF_BYTES = 5_000_000
MAX_ARTICLE_CHARS = 96_000
MIN_ARTICLE_CHARS = 350
# Bump this when article extraction rules change so cached page text is reread.
ARTICLE_TEXT_VERSION = 3
REDIRECT_CODES = {301, 302, 303, 307, 308}
ROBOTS_CACHE_TTL = 24 * 60 * 60
ROBOTS_FAILURE_TTL = 60
ROBOTS_CACHE_LIMIT = 128
PAYWALL = re.compile(
    r"\b(?:subscribers? only|subscription required|subscribe to (?:continue|read)"
    r"(?: reading)?(?: the| this)?(?: full)? (?:article|story)|sign in to (?:read|continue reading)|"
    r"this article is for subscribers|become a subscriber to read)\b",
    re.I,
)
HIDDEN_CLASS = re.compile(r"(?:^|[-_ ])(?:ad|advert|advertisement|cookie|consent|paywall|subscribe|related(?:[-_ ]?(?:content|quotes?|stories|articles?))?|recommendations?|sidebar|navigation)(?:$|[-_ ])", re.I)
TRAFILATURA_PRUNE_XPATH = (
    "//*[@class and ("
    "contains(translate(@class, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'relatedcontent') "
    "or contains(translate(@class, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'relatedquote') "
    "or contains(translate(@class, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'recommendation')"
    ")]"
)
CONTENT_CLASS = re.compile(r"(?:article[-_ ]?(?:body|content)|story[-_ ]?body|post[-_ ]?content|entry[-_ ]?content|articlebody|article__body|body[-_ ]?content)", re.I)
VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
BLOCKED_TAGS = {'script','style','noscript','nav','footer','header','aside','form','svg','button','iframe'}
TEXT_BLOCKS = {'p','blockquote','li','h1','h2','h3','h4','h5','h6'}
CHARSET = re.compile(r"""\bcharset\s*=\s*["']?([a-z0-9_.-]+)""", re.I)


@dataclass
class Page:
    status: int
    content_type: str
    url: str
    body: bytes = b''
    headers: dict | None = None


def _public_ip(host):
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    ips=[entry[4][0] for entry in addresses]
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError('Source resolves to a private address')
    return ips[0]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to the checked IP while validating TLS for the original host."""
    def __init__(self,host,ip,context):
        super().__init__(host,port=443,timeout=3.2,context=context)
        self.checked_ip=ip

    def connect(self):
        raw=socket.create_connection((self.checked_ip,self.port),self.timeout)
        try:self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def fetch_page(url, *, max_bytes=MAX_PAGE_BYTES, accept=None):
    """Fetch one public HTTPS response without forwarding credentials."""
    url = public_url(url)
    parts=urllib.parse.urlsplit(url)
    host=parts.hostname.encode('idna').decode('ascii')
    checked_ip=_public_ip(host)
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:
        pass
    connection=_PinnedHTTPSConnection(host,checked_ip,context)
    target=urllib.parse.urlunsplit(('', '',parts.path or '/',parts.query,''))
    try:
        connection.request('GET',target,headers={
        'User-Agent': USER_AGENT,
        'Accept': accept or 'text/html,application/xhtml+xml,text/plain;q=0.5',
        'Accept-Encoding': 'identity',
        })
        response=connection.getresponse()
        headers=dict(response.getheaders())
        content_type=response.getheader('Content-Type','').split(';',1)[0].strip().lower()
        body=response.read(max_bytes+1) if response.status==200 else b''
        if len(body)>max_bytes:return Page(413,content_type,url,b'',headers)
        return Page(response.status,content_type,url,body,headers)
    finally:
        connection.close()


def _robots_url(url):
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(('https', parts.netloc, '/robots.txt', '', ''))


def _robots_cache_lifetime(headers):
    cache_control = next((value for key, value in (headers or {}).items()
                          if str(key).lower() == 'cache-control'), '')
    if re.search(r'(?:^|,)\s*(?:no-store|no-cache)(?:\s|,|$)', cache_control, re.I):
        return 0
    max_age = re.search(r'(?:^|,)\s*max-age\s*=\s*(\d+)', cache_control, re.I)
    if max_age:
        return min(ROBOTS_CACHE_TTL, int(max_age.group(1)))
    return ROBOTS_CACHE_TTL


class RobotsPolicyCache:
    """Reuse publisher rules briefly; fail closed when rules cannot be checked."""

    def __init__(self):
        self._lock = threading.Lock()
        self._entries = {}
        self._delays = {}
        self._last_page_request = {}

    @staticmethod
    def _origin(url):
        parts = urllib.parse.urlsplit(url)
        return urllib.parse.urlunsplit(('https', parts.netloc.lower(), '/', '', ''))

    def _load(self, url, fetcher):
        origin = self._origin(url)
        moment = time.monotonic()
        with self._lock:
            cached = self._entries.get(origin)
            if cached and cached[0] > moment:
                return cached[1], cached[2]

        parser = None
        message = 'Folio could not confirm the publisher’s reading rules, so it did not fetch the article.'
        lifetime = ROBOTS_FAILURE_TTL
        robots_url = _robots_url(origin)
        try:
            page = fetcher(robots_url)
            if page.status in (404, 410):
                parser = RobotFileParser()
                parser.set_url(robots_url)
                parser.parse([])
                lifetime = _robots_cache_lifetime(page.headers)
                message = ''
            elif page.status == 200 and page.content_type in ('text/plain', 'text/robots'):
                parser = RobotFileParser()
                parser.set_url(robots_url)
                parser.parse(page.body.decode('utf-8', errors='replace').splitlines())
                lifetime = _robots_cache_lifetime(page.headers)
                message = ''
        except Exception:
            parser = None

        delay = self._delay_from_parser(parser) if parser is not None else 0.0
        with self._lock:
            if delay > 0:
                # Retaining a known delay only slows Folio down; it never grants
                # permission to fetch a URL. Rules themselves still honor cache headers.
                if len(self._delays) >= ROBOTS_CACHE_LIMIT and origin not in self._delays:
                    oldest = min(self._delays, key=lambda key: self._delays[key][0])
                    self._delays.pop(oldest, None)
                self._delays[origin] = (time.monotonic() + ROBOTS_CACHE_TTL, delay)
            else:
                self._delays.pop(origin, None)
        if lifetime > 0:
            with self._lock:
                if len(self._entries) >= ROBOTS_CACHE_LIMIT and origin not in self._entries:
                    oldest = min(self._entries, key=lambda key: self._entries[key][0])
                    self._entries.pop(oldest, None)
                self._entries[origin] = (time.monotonic() + lifetime, parser, message)
        return parser, message

    @staticmethod
    def _delay_from_parser(parser):
        delays = []
        try:
            delay = parser.crawl_delay(USER_AGENT)
            if delay is not None and float(delay) > 0:
                delays.append(float(delay))
        except (TypeError, ValueError):
            pass
        try:
            rate = parser.request_rate(USER_AGENT)
            if rate and rate.requests > 0 and rate.seconds > 0:
                delays.append(float(rate.seconds) / float(rate.requests))
        except (AttributeError, TypeError, ValueError):
            pass
        return max(delays, default=0.0)

    def allows(self, url, fetcher):
        parser, message = self._load(url, fetcher)
        if parser is None:
            return False, message
        if not parser.can_fetch(USER_AGENT, url):
            return False, 'The publisher’s robots.txt does not allow Folio to read this page. Open the original publisher instead.'
        return True, ''

    def minimum_delay(self, url):
        origin = self._origin(url)
        with self._lock:
            cached = self._entries.get(origin)
            if cached and cached[0] > time.monotonic() and cached[1] is not None:
                return self._delay_from_parser(cached[1])
            delay = self._delays.get(origin)
            if delay and delay[0] > time.monotonic():
                return delay[1]
            self._delays.pop(origin, None)
        return 0.0

    def claim_page_request(self, url, operation_id):
        """Apply the local floor and parsed site delay before fetching a page."""
        origin = self._origin(url)
        interval = max(30.0, self.minimum_delay(url))
        moment = time.monotonic()
        with self._lock:
            last = self._last_page_request.get(origin)
            if last is not None and last[1] is not operation_id:
                elapsed = moment - last[0]
                if elapsed < interval:
                    return False, max(1, int(interval - elapsed + 0.999)), interval
            self._last_page_request[origin] = (moment, operation_id)
            if len(self._last_page_request) > ROBOTS_CACHE_LIMIT:
                oldest = min(self._last_page_request, key=lambda key: self._last_page_request[key][0])
                self._last_page_request.pop(oldest, None)
        return True, 0, interval


def _robots_allows(url, fetcher, cache=None):
    if cache is not None:
        return cache.allows(url, fetcher)
    cache = RobotsPolicyCache()
    return cache.allows(url, fetcher)


def _clean(value):
    return re.sub(r'\s+', ' ', html.unescape(str(value or ''))).strip()


def _structured_article_text(value):
    value = re.sub(r'(?i)</(?:p|div|blockquote|li|h[1-6])\s*>|<br\s*/?\s*>', '\n', value)
    return '\n\n'.join(filter(None, (_clean(re.sub(r'<[^>]+>', '', block))
                                    for block in value.splitlines())))


def _trafilatura_article_text(raw_html):
    """Use the optional Trafilatura extractor on already-fetched public HTML."""
    try:
        from trafilatura import extract
    except ImportError:
        return ''
    try:
        extracted = extract(raw_html, output_format='txt', include_comments=False,
                            include_tables=False, include_links=False, favor_recall=True,
                            prune_xpath=TRAFILATURA_PRUNE_XPATH)
    except Exception:
        return ''
    if not isinstance(extracted, str):
        return ''
    paragraphs = []
    for block in re.split(r'\n\s*\n|\r?\n', extracted):
        cleaned = _clean(block)
        if cleaned and (not paragraphs or paragraphs[-1] != cleaned):
            paragraphs.append(cleaned)
    return '\n\n'.join(paragraphs)


class _ArticlePage(HTMLParser):
    """Collect visible article-like text without scripts, navigation or forms."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.candidates = []
        self.candidate_priority = []
        self.candidate_parent = []
        self.all_blocks = []
        self.capture_tag = None
        self.capture_parts = []
        self.capture_candidates = []
        self.script_parts = None
        self.jsonld = []
        self.paywall_marker = False
        self.headings = []

    def _inside_hidden(self):
        return any(entry[1] for entry in self.stack)

    def _active_candidates(self):
        return [entry[2] for entry in self.stack if entry[2] is not None]

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attrs = {str(key).lower(): str(value or '') for key, value in attrs if key}
        classes = attrs.get('class', '')
        style = re.sub(r'\s+', '', attrs.get('style', '').lower())
        hidden = (
            tag in BLOCKED_TAGS or 'hidden' in attrs or attrs.get('aria-hidden') == 'true'
            or 'display:none' in style or 'visibility:hidden' in style
            or bool(HIDDEN_CLASS.search(classes))
        )
        if HIDDEN_CLASS.search(classes) or attrs.get('data-paywall', '').lower() in ('true', '1'):
            self.paywall_marker = self.paywall_marker or bool(re.search(r'paywall|subscriber', classes + ' ' + attrs.get('data-paywall', ''), re.I))
        if tag == 'script' and attrs.get('type', '').split(';', 1)[0].strip().lower() == 'application/ld+json':
            self.script_parts = []
            hidden = True
        candidate_id = None
        if not self._inside_hidden() and not hidden:
            itemprop = attrs.get('itemprop', '').lower()
            if tag == 'article': priority = 3
            elif tag == 'main': priority = 2
            elif ('articlebody' in itemprop or CONTENT_CLASS.search(classes + ' ' + attrs.get('id', ''))
                  or 'post_cnt' in classes.split()):
                priority = 4
            else: priority = 0
            if priority:
                candidate_id = len(self.candidates)
                self.candidates.append([])
                self.candidate_priority.append(priority)
                active = self._active_candidates()
                self.candidate_parent.append(active[-1] if active else None)
        if tag in TEXT_BLOCKS and self.capture_tag is None and not self._inside_hidden() and not hidden:
            self.capture_tag = tag
            self.capture_parts = []
            self.capture_candidates = self._active_candidates() + ([candidate_id] if candidate_id is not None else [])
        if tag not in VOID:
            self.stack.append((tag, hidden, candidate_id))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.script_parts is not None and tag == 'script':
            raw = ''.join(self.script_parts).strip()
            if raw: self.jsonld.append(raw)
            self.script_parts = None
        if self.capture_tag == tag:
            value = _clean(''.join(self.capture_parts))
            if value:
                self.all_blocks.append(value)
                if tag.startswith('h') and len(tag) == 2: self.headings.append(value)
                for candidate_id in dict.fromkeys(self.capture_candidates):
                    if candidate_id < len(self.candidates): self.candidates[candidate_id].append(value)
            self.capture_tag = None
            self.capture_parts = []
            self.capture_candidates = []
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                self.stack = self.stack[:index]
                break

    def handle_data(self, data):
        if self.script_parts is not None:
            self.script_parts.append(data)
        elif self.capture_tag is not None and not self._inside_hidden():
            self.capture_parts.append(data)


def _jsonld_article_bodies(raw_items):
    bodies = []
    paywalled = False
    def visit(value):
        nonlocal paywalled
        if isinstance(value, list):
            for item in value: visit(item)
        elif isinstance(value, dict):
            kind = value.get('@type', [])
            kinds = {kind} if isinstance(kind, str) else set(kind) if isinstance(kind, list) else set()
            if kinds & {'Article','NewsArticle','ReportageNewsArticle','BlogPosting','AnalysisNewsArticle'}:
                access = value.get('isAccessibleForFree')
                if access is False or str(access).lower() == 'false': paywalled = True
                body = value.get('articleBody')
                if isinstance(body, str) and body.strip(): bodies.append(body)
            for item in value.values(): visit(item)
    for raw in raw_items:
        try: visit(json.loads(raw))
        except (ValueError, TypeError, RecursionError): continue
    return bodies, paywalled


def _decode_html(page):
    if page.body.startswith(b'\xef\xbb\xbf'):
        return page.body.decode('utf-8-sig', errors='replace')
    content_type = next((value for name, value in (page.headers or {}).items()
                         if name.lower() == 'content-type'), '')
    declaration = CHARSET.search(content_type)
    if declaration is None:
        head = page.body[:1024].decode('ascii', errors='ignore')
        declaration = CHARSET.search(' '.join(re.findall(r'<meta\b[^>]*>', head, re.I)))
    if declaration:
        charset = declaration.group(1).lower()
        if charset in {'iso-8859-1', 'latin1', 'us-ascii'}:
            charset = 'cp1252'
        try:
            return page.body.decode(charset, errors='replace')
        except (LookupError, UnicodeError):
            pass
    return page.body.decode('utf-8', errors='replace')


def extract_article(page, title=''):
    if page.status in (401, 402, 403, 451):
        return {'status': 'blocked', 'message': 'The publisher restricted access to this request. Open the original article to check your access.'}
    if page.status == 429 or 500 <= page.status < 600:
        return {'status': 'unavailable', 'message': 'The publisher is temporarily limiting requests or its server is unavailable. Try again later or open the original article.'}
    if page.status != 200:
        return {'status': 'unavailable', 'message': f'The publisher page returned HTTP {page.status}. Open the original publisher instead.'}
    if page.content_type not in ('text/html', 'application/xhtml+xml'):
        return {'status': 'unavailable', 'message': 'The publisher did not return a readable HTML article.'}
    parser = _ArticlePage()
    try: parser.feed(_decode_html(page))
    except Exception: return {'status': 'unavailable', 'message': 'Folio could not read this publisher page.'}
    jsonld_bodies, jsonld_paywalled = _jsonld_article_bodies(parser.jsonld)
    visible = '\n'.join(parser.all_blocks)
    if jsonld_paywalled or parser.paywall_marker or PAYWALL.search(visible):
        return {'status': 'blocked', 'message': 'This publisher page appears to require a subscription or sign-in. Folio will not retrieve gated text.'}
    candidate_texts = []
    article_sections = {}
    for priority, parent, blocks in zip(parser.candidate_priority, parser.candidate_parent, parser.candidates):
        joined = '\n\n'.join(dict.fromkeys(blocks))
        if len(joined) >= MIN_ARTICLE_CHARS:
            candidate_texts.append((priority, joined))
        if priority == 4 and parent is not None and parser.candidate_priority[parent] == 3 and blocks:
            article_sections.setdefault(parent, []).append(blocks)
    for sections in article_sections.values():
        if len(sections) > 1:
            combined = '\n\n'.join(block for section in sections for block in section)
            if len(combined) >= MIN_ARTICLE_CHARS:
                candidate_texts.append((4, combined))
    body = max(candidate_texts, key=lambda item: (item[0], len(item[1])), default=(0, ''))[1]
    if len(body) < MIN_ARTICLE_CHARS:
        body = '\n\n'.join(dict.fromkeys(parser.all_blocks))
    structured_candidates = [
        _structured_article_text(item) for item in jsonld_bodies
    ]
    structured_candidates = [
        item for item in structured_candidates if len(item) >= MIN_ARTICLE_CHARS
    ]
    if structured_candidates:
        if len(body) < MIN_ARTICLE_CHARS:
            body = max(structured_candidates, key=len)
        else:
            visible_words = set(re.findall(r'[a-z0-9]+', body.casefold()))
            for structured in sorted(structured_candidates, key=len, reverse=True):
                if len(structured) <= len(body) * 1.12:
                    break
                structured_words = set(re.findall(r'[a-z0-9]+', structured.casefold()))
                coverage = (len(visible_words & structured_words) / len(visible_words)) if visible_words else 0
                # JSON-LD is published as article metadata, but may contain a
                # different story on roundup pages. Use it to fill missing visible
                # paragraphs only when most of the visible article is retained.
                if coverage >= 0.78:
                    body = structured
                    break
    body = re.sub(r'\n{3,}', '\n\n', body).strip()
    if PAYWALL.search(body):
        return {'status': 'blocked', 'message': 'This publisher page appears to require a subscription or sign-in. Folio will not retrieve gated text.'}
    # The local parser is deliberately retained as the first path. Trafilatura
    # is a second extraction strategy over the same HTML, not a downloader or
    # a way around the robots, access, or paywall checks above. Prefer it only
    # when it finds materially more text and retains the words already found.
    alternate = _trafilatura_article_text(_decode_html(page))
    if len(alternate) >= MIN_ARTICLE_CHARS and not PAYWALL.search(alternate):
        current_words = set(re.findall(r'[a-z0-9]+', body.casefold()))
        alternate_words = set(re.findall(r'[a-z0-9]+', alternate.casefold()))
        coverage = (len(current_words & alternate_words) / len(current_words)) if current_words else 0
        if len(body) < MIN_ARTICLE_CHARS or (len(alternate) > len(body) * 1.12 and coverage >= 0.78):
            body = alternate
    if len(body) < MIN_ARTICLE_CHARS:
        return {'status': 'unavailable', 'message': 'The page did not expose enough readable article text. Use the publisher link for the full story.'}
    truncated = len(body) > MAX_ARTICLE_CHARS
    return {'status': 'available', 'text': body[:MAX_ARTICLE_CHARS], 'truncated': truncated,
            'message': 'Folio extracted readable text from the public publisher page. Formatting, images and tables may be omitted.'}


class _RoundupLinks(HTMLParser):
    """Collect headline links from Techmeme's individual roundup cards."""
    CARD_ID = re.compile(r'^\d+i\d+$')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self.stack = []
        self.open_cards = []
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        values = {str(key).lower(): str(value or '') for key, value in attrs if key}
        card = None
        if tag == 'div' and self.CARD_ID.fullmatch(values.get('id', '')):
            card = {'links': []}
            self.open_cards.append(card)
        if tag == 'a' and self.open_cards and values.get('href'):
            self.anchor = {'href': values['href'], 'parts': [], 'card': self.open_cards[-1]}
        if tag not in VOID:
            self.stack.append((tag, card))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if self.anchor is not None:
            self.anchor['parts'].append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == 'a' and self.anchor is not None:
            link = self.anchor
            label = _clean(''.join(link['parts']))
            if label:
                link['card']['links'].append((link['href'], label))
            self.anchor = None
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                closing = self.stack[index:]
                self.stack = self.stack[:index]
                for _, card in reversed(closing):
                    if card is not None:
                        if card in self.open_cards:
                            self.open_cards.remove(card)
                        self.cards.append(card)
                break


def _headline_tokens(value):
    ignored = {'about', 'after', 'amid', 'among', 'and', 'are', 'as', 'at', 'before',
                'but', 'by', 'for', 'from', 'has', 'have', 'how', 'into', 'its', 'new',
                'not', 'now', 'of', 'on', 'or', 'over', 'says', 'said', 'that', 'the',
                'their', 'this', 'to', 'was', 'were', 'what', 'when', 'with', 'will'}
    return {token for token in re.findall(r'[a-z0-9]+', str(value or '').casefold())
            if len(token) > 2 and token not in ignored}


def _roundup_story_target(page_url, page_body, title):
    """Return a single exact publisher headline link, or fail closed."""
    wanted = _headline_tokens(title)
    if len(wanted) < 3:
        return None
    parser = _RoundupLinks()
    try:
        parser.feed(_decode_html(Page(200, 'text/html', page_url, page_body)))
    except Exception:
        return None
    candidates = []
    roundup_host = (urllib.parse.urlsplit(page_url).hostname or '').lower().removeprefix('www.')
    for card in parser.cards:
        for href, label in card['links']:
            linked = _headline_tokens(label)
            overlap = len(wanted & linked)
            score = overlap / len(wanted)
            # Short headlines need a complete match. Longer headlines need at
            # least three quarters of their distinctive words in one card link.
            threshold = 0.95 if len(wanted) < 6 else 0.75
            if score < threshold or overlap < min(5, len(wanted)):
                continue
            try:
                target = public_url(urllib.parse.urljoin(page_url, html.unescape(href)))
            except (ValueError, TypeError):
                continue
            host = (urllib.parse.urlsplit(target).hostname or '').lower().removeprefix('www.')
            if host and host != roundup_host:
                candidates.append((score, overlap, target, label, host))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best = candidates[0]
    # If distinct publishers link substantially similar headline text, do not
    # guess which one the saved story meant.
    tied = [item for item in candidates[1:] if item[2] != best[2] and best[0] - item[0] < 0.08]
    return None if tied else {'url': best[2], 'title': best[3], 'publisher': best[4]}


def is_news_roundup_url(value):
    try:
        host = (urllib.parse.urlsplit(public_url(value)).hostname or '').lower().removeprefix('www.')
    except (ValueError, TypeError):
        return False
    return host == 'techmeme.com'


def read_roundup_article(url, title='', summary='', fetcher=None, robots_cache=None):
    """Resolve one saved Techmeme headline, then read its public publisher page."""
    fetcher = fetcher or fetch_page
    try:
        roundup_url = resolve_public(url)
    except (ValueError, TypeError, OSError):
        return {'status': 'blocked', 'message': 'This is not a safe public roundup link.'}
    roundup_host = (urllib.parse.urlsplit(roundup_url).hostname or '').lower().removeprefix('www.')
    if roundup_host != 'techmeme.com':
        return {'status': 'blocked', 'message': 'Only saved Techmeme roundup links can be resolved this way.'}
    operation_id = object()
    for redirect_count in range(MAX_REDIRECTS + 1):
        allowed, message = _robots_allows(roundup_url, fetcher, robots_cache)
        if not allowed:
            return {'status': 'blocked', 'message': message}
        if robots_cache is not None:
            allowed, remaining, interval = robots_cache.claim_page_request(roundup_url, operation_id)
            if not allowed:
                return {'status': 'unavailable', 'message': f'This roundup publisher’s request spacing is {interval:g} seconds. Try again in about {remaining} seconds.'}
        try:
            page = fetcher(roundup_url)
        except Exception:
            return {'status': 'unavailable', 'message': 'The news roundup could not be reached. Open the saved roundup instead.'}
        if page.status in REDIRECT_CODES:
            location = (page.headers or {}).get('Location') or (page.headers or {}).get('location')
            if not location or redirect_count >= MAX_REDIRECTS:
                return {'status': 'unavailable', 'message': 'The news roundup redirected too many times.'}
            try:
                roundup_url = resolve_public(urllib.parse.urljoin(roundup_url, location))
            except (ValueError, TypeError, OSError):
                return {'status': 'blocked', 'message': 'The roundup redirected to a non-public or insecure address.'}
            if not is_news_roundup_url(roundup_url):
                return {'status': 'blocked', 'message': 'The roundup redirected away from Techmeme. Open the saved roundup instead.'}
            continue
        if page.status != 200 or page.content_type not in ('text/html', 'application/xhtml+xml'):
            return {'status': 'unavailable', 'message': 'Folio could not read the saved roundup page. Open the roundup and choose its publisher link.'}
        if len(page.body) > MAX_PAGE_BYTES:
            return {'status': 'unavailable', 'message': 'The roundup page is too large for Folio to inspect.'}
        try:
            final_roundup_url = resolve_public(page.url)
        except (ValueError, TypeError, OSError):
            return {'status': 'blocked', 'message': 'The roundup resolved to a non-public or insecure address.'}
        if not is_news_roundup_url(final_roundup_url):
            return {'status': 'blocked', 'message': 'The roundup resolved away from Techmeme. Open the saved roundup instead.'}
        target = _roundup_story_target(final_roundup_url, page.body, title)
        if target is None:
            return {'status': 'unavailable', 'message': 'Folio could not match this saved headline to one exact publisher link in the roundup. Open the roundup and choose its article link.'}
        result = read_public_article(target['url'], title or target['title'], fetcher, robots_cache)
        result.setdefault('url', target['url'])
        result['resolved_source'] = target['publisher']
        result['resolved_title'] = target['title']
        result['roundup_url'] = final_roundup_url
        result['message'] = f"Matched the saved headline to {target['publisher']} in the roundup. {result.get('message') or 'Folio follows that publisher’s access rules.'}"
        return result
    return {'status': 'unavailable', 'message': 'The news roundup redirected too many times.'}


def read_public_article(url, title='', fetcher=None, robots_cache=None):
    """Read one user-requested public page, checking robots on each redirect."""
    fetcher = fetcher or fetch_page
    operation_id = object()
    try: current = resolve_public(url)
    except (ValueError, TypeError, OSError):
        return {'status': 'blocked', 'message': 'This is not a safe public HTTPS article link.'}
    for redirect_count in range(MAX_REDIRECTS + 1):
        allowed, message = _robots_allows(current, fetcher, robots_cache)
        if not allowed: return {'status': 'blocked', 'message': message}
        if robots_cache is not None:
            allowed, remaining, interval = robots_cache.claim_page_request(current, operation_id)
            if not allowed:
                return {'status': 'unavailable', 'message': f'This publisher’s request spacing is {interval:g} seconds. Try again in about {remaining} seconds.'}
        try: page = fetcher(current)
        except Exception:
            return {'status': 'unavailable', 'message': 'The publisher page could not be reached. Open the original publisher instead.'}
        if page.status in REDIRECT_CODES:
            location = (page.headers or {}).get('Location') or (page.headers or {}).get('location')
            if not location or redirect_count >= MAX_REDIRECTS:
                return {'status': 'unavailable', 'message': 'The publisher redirected too many times. Open the original publisher instead.'}
            try: current = resolve_public(urllib.parse.urljoin(current, location))
            except (ValueError, TypeError, OSError):
                return {'status': 'blocked', 'message': 'The publisher redirected to a non-public or insecure address.'}
            continue
        try: final_url = resolve_public(page.url)
        except (ValueError, TypeError, OSError):
            return {'status': 'blocked', 'message': 'The publisher resolved to a non-public or insecure address.'}
        if len(page.body) > MAX_PAGE_BYTES:
            return {'status': 'unavailable', 'message': 'The publisher page is too large for the in-app reader.'}
        result = extract_article(page, title)
        if result.get('status') == 'available': result['url'] = final_url
        return result
    return {'status': 'unavailable', 'message': 'The publisher redirected too many times. Open the original publisher instead.'}


def read_public_pdf(url, fetcher=None, robots_cache=None):
    """Fetch one explicitly selected public PDF under the same robots and redirect rules."""
    fetcher = fetcher or (lambda target: fetch_page(
        target, max_bytes=MAX_PDF_BYTES,
        accept='application/pdf,text/plain;q=0.8,*/*;q=0.5'))
    operation_id = object()
    try:
        current = resolve_public(url)
    except (ValueError, TypeError, OSError):
        return {'status': 'blocked', 'message': 'This is not a safe public HTTPS PDF link.'}
    for redirect_count in range(MAX_REDIRECTS + 1):
        allowed, message = _robots_allows(current, fetcher, robots_cache)
        if not allowed:
            return {'status': 'blocked', 'message': message}
        if robots_cache is not None:
            allowed, remaining, interval = robots_cache.claim_page_request(current, operation_id)
            if not allowed:
                return {'status': 'unavailable', 'message': f'This publisher’s request spacing is {interval:g} seconds. Try again in about {remaining} seconds.'}
        try:
            page = fetcher(current)
        except Exception:
            return {'status': 'unavailable', 'message': 'The selected public PDF could not be reached.'}
        if page.status in REDIRECT_CODES:
            location = (page.headers or {}).get('Location') or (page.headers or {}).get('location')
            if not location or redirect_count >= MAX_REDIRECTS:
                return {'status': 'unavailable', 'message': 'The PDF redirected too many times.'}
            try:
                current = resolve_public(urllib.parse.urljoin(current, location))
            except (ValueError, TypeError, OSError):
                return {'status': 'blocked', 'message': 'The PDF redirected to a non-public or insecure address.'}
            continue
        if page.status == 413:
            return {'status': 'unavailable', 'message': 'This PDF is larger than Folio’s 5 MB import limit. Download it and use the existing upload flow if it is smaller.'}
        try:
            final_url = resolve_public(page.url)
        except (ValueError, TypeError, OSError):
            return {'status': 'blocked', 'message': 'The PDF resolved to a non-public or insecure address.'}
        if page.status != 200 or page.content_type != 'application/pdf' or not page.body.startswith(b'%PDF-'):
            return {'status': 'unavailable', 'message': 'This source did not provide a readable PDF. Open the original link or use a text transcript.'}
        if len(page.body) > MAX_PDF_BYTES:
            return {'status': 'unavailable', 'message': 'This PDF is larger than Folio’s 5 MB import limit.'}
        return {'status': 'available', 'url': final_url, 'body': page.body}
    return {'status': 'unavailable', 'message': 'The PDF redirected too many times.'}
