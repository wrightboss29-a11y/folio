"""Strict, bounded extraction for a small set of public issuer releases.

This reader is intentionally narrower than the general publisher reader. It only
accepts official AMD and Intel press-release URLs and keeps visible article text.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .providers import public_url, resolve_public
from .publisher_reader import REDIRECT_CODES, fetch_page

ISSUER_HOSTS = {'AMD': 'ir.amd.com', 'INTC': 'www.intc.com'}
PATH = re.compile(r'^/news-events/press-releases/detail/[0-9]+/[A-Za-z0-9-]+/?$')
STOP = re.compile(r'^(?:cautionary statement|forward[ -]looking statements?|about (?:amd|intel)\b|supporting resources|future product disclaimer)', re.I)
LIMIT = 4800


class IssuerPageError(ValueError):
    def __init__(self, message, status=None, headers=None):
        super().__init__(message)
        self.status = status
        self.headers = headers or {}


def supported(symbol, url):
    try:
        value = urlsplit(public_url(url))
        return (ISSUER_HOSTS.get(str(symbol or '').upper()) == value.hostname
                and value.scheme == 'https' and PATH.fullmatch(value.path) is not None
                and not value.query and not value.fragment and not value.username
                and not value.password and value.port in (None, 443))
    except (ValueError, TypeError):
        return False


def _text(value):
    return re.sub(r'\s+', ' ', html.unescape(value or '')).strip()


class _Announcement(HTMLParser):
    """Select visible headings, paragraphs and list items from one article."""
    VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    BLOCKED = {'script','style','noscript','table','footer','nav','form','svg'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.suppressed = []
        self.capture = None
        self.parts = []
        self.headings = []
        self.blocks = []
        self.articles = 0

    def handle_starttag(self, tag, raw_attrs):
        attrs = dict(raw_attrs)
        style = re.sub(r'\s+', '', (attrs.get('style') or '').lower())
        hidden = (tag in self.BLOCKED or 'hidden' in attrs or attrs.get('aria-hidden') == 'true'
                  or 'display:none' in style or 'display:none!important' in style)
        if not self.depth:
            if tag == 'article' and 'full-news-article' in (attrs.get('class') or '').split():
                self.depth = 1
                self.articles += 1
                if hidden:
                    self.suppressed.append(tag)
            return
        if tag not in self.VOID:
            self.depth += 1
        if self.suppressed or hidden:
            if tag not in self.VOID:
                self.suppressed.append(tag)
            return
        if self.capture is None and tag in ('h1','h2','h3','h4','h5','h6','p','li'):
            self.capture = tag
            self.parts = []
        elif self.capture and tag in ('br','p','div'):
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if not self.depth:
            return
        if self.suppressed:
            if tag in self.suppressed:
                index = len(self.suppressed) - 1 - self.suppressed[::-1].index(tag)
                self.suppressed = self.suppressed[:index]
        elif self.capture == tag:
            value = _text(''.join(self.parts))
            if tag == 'h1':
                self.headings.append(value)
            else:
                self.blocks.append((tag, value))
            self.capture = None
            self.parts = []
        elif self.capture and tag in ('p','div'):
            self.parts.append(' ')
        if tag not in self.VOID:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth and not self.suppressed and self.capture:
            self.parts.append(data)


def issuer_excerpt(symbol, url, title, robots_cache):
    """Fetch one validated release through Folio's pinned, robots-aware reader."""
    symbol = str(symbol or '').upper()
    if not supported(symbol, url):
        raise ValueError('Unsupported issuer announcement URL')
    current = public_url(url)
    operation = object()
    page = None
    for redirect_count in range(3):
        if not supported(symbol, current):
            raise ValueError('Issuer page redirected outside the supported release path')
        allowed, message = robots_cache.allows(current, fetch_page)
        if not allowed:
            raise ValueError(message or 'Issuer page is not available to Folio')
        allowed, remaining, _interval = robots_cache.claim_page_request(current, operation)
        if not allowed:
            raise ValueError(f'Issuer request spacing requires waiting about {remaining} seconds')
        page = fetch_page(current)
        if page.status not in REDIRECT_CODES:
            break
        location = (page.headers or {}).get('Location') or (page.headers or {}).get('location')
        if not location or redirect_count == 2:
            raise ValueError('Issuer page redirected too many times')
        try:
            current = resolve_public(urljoin(current, location))
        except (ValueError, TypeError, OSError):
            raise ValueError('Issuer page redirected to an unsafe address') from None
    if page is None or page.status != 200:
        status=page.status if page is not None else None
        raise IssuerPageError(f'Issuer page did not return readable HTML (HTTP {status})' if status else 'Issuer page did not return readable HTML',status,page.headers if page else {})
    if page.content_type not in ('text/html', 'application/xhtml+xml'):
        raise IssuerPageError('Issuer page did not return readable HTML',page.status,page.headers)
    if page.body.startswith(b'%PDF-'):
        raise ValueError('Issuer announcement is not supported HTML')
    parser = _Announcement()
    parser.feed(page.body.decode('utf-8-sig', errors='replace'))
    if parser.articles != 1 or len(parser.headings) != 1 or _text(parser.headings[0]) != _text(title):
        raise ValueError('Issuer page does not match the saved headline')
    paragraphs = []
    size = 0
    for tag, paragraph in parser.blocks:
        if STOP.match(paragraph):
            break
        if tag not in ('p', 'li') or len(paragraph) < 25 or len(paragraph.split()) < 5:
            continue
        if size + len(paragraph) + 2 > LIMIT:
            break
        paragraphs.append(paragraph)
        size += len(paragraph) + 2
    if not paragraphs:
        raise ValueError('No suitable issuer announcement paragraphs')
    return '\n\n'.join(paragraphs)
