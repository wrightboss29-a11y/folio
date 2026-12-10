"""Bounded parsers for public newsroom pages, sitemaps, and article URLs.

Page and News sitemap modes extract dated story links and publisher-provided
excerpts. Article-sitemap mode discovers candidate URLs from a regular XML
sitemap, then validates the original date and readable body on each article.
Direct-article mode also extracts readable text from its selected
robots-approved page. It does not follow arbitrary article links or execute
page scripts.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import hashlib
import html
from .json_safety import loads_strict
import json
import re
import urllib.parse
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET
from .xml_safety import reject_unsafe_xml_declarations
from .news_limits import MAX_STORED_ARTICLE_CHARS

UTC = timezone.utc
MAX_CRAWLED_STORIES = 100
MAX_STORY_TEXT = 12_000
MAX_TITLE = 400
_CARD_CLASS = re.compile(r"(?:article|story|news|press|release|entry|result|post|card)(?:[-_ ]|$)", re.I)
_CARD_LAYOUT_CLASS = re.compile(
    r"(?:constructor[-_]block|press[-_]releases[-_]block|"
    r"card[-_ ]?(?:layout|grid|container|content)|(?:layout|grid|container)[-_ ]?card|"
    r"post[-_]template)(?:[-_ ]|$)", re.I)
_DATE_CLASS = re.compile(r"(?:^|[\s_-])(?:date|published|publish-date|posted|kicker)(?:$|[\s_-])", re.I)
_CALENDAR_DATE_TAIL = re.compile(
    r"((?:January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan\.?|Feb\.?|Mar\.?|Apr\.?|Jun\.?|Jul\.?|Aug\.?|Sep\.?|Sept\.?|Oct\.?|Nov\.?|Dec\.?)"
    r"\s+\d{1,2},\s+\d{4})\s*$", re.I)
_BLOCKED = {"nav", "header", "footer", "aside", "form", "script", "style", "noscript", "svg", "template"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_ARTICLE_TYPES = {"article", "newsarticle", "reportagenewsarticle", "analysisnewsarticle", "blogposting", "pressrelease"}
_ARTICLE_PATH_HINTS = {"ai", "announcement", "announcements", "article", "articles", "blog", "blogs", "business", "insights", "market", "markets", "media", "news", "press", "press-release", "press-releases", "release", "releases", "research", "story", "stories", "technology", "update", "updates"}
_SOCIAL_HOSTS = {"bsky.app", "facebook.com", "instagram.com", "linkedin.com", "tiktok.com", "twitter.com", "x.com", "youtube.com", "youtu.be"}
_SHORT_LINK_HOSTS = {"bit.ly", "buff.ly", "goo.gl", "lnkd.in", "ow.ly", "t.co", "tinyurl.com", "yhoo.it"}
_NON_ARTICLE_HOST_LABELS = {"accounts", "consent", "legal", "policies", "privacy"}
_NON_ARTICLE_PATHS = {"/accessibility", "/cookie-policy", "/cookies", "/legal", "/privacy", "/privacy-policy", "/terms", "/terms-of-service", "/terms-of-use"}
_NON_ARTICLE_PATH_SEGMENTS = {"archive", "archives", "author", "authors", "categories", "category", "page", "search", "tag", "tags", "topic", "topics"}
_GENERIC_LINK_TEXT = re.compile(r"^(?:watch|view|follow|share|listen|read|learn|click|see)\s+(?:on|more|now|here|this|the)\b|^(?:x|linkedin|instagram|facebook|youtube)\s*(?:↗|→)?$", re.I)
_URL_LINK_TEXT = re.compile(r"^(?:https?://|www\.)", re.I)
PRESS_RELEASE_FEED_TOPICS = frozenset({
    "ai", "semiconductors", "cloud", "software", "energy", "investing",
    "cybersecurity", "industrial", "aerospace-defense", "mining", "telecom",
})
_PRESS_RELEASE_FEED_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def _text(value, limit=MAX_STORY_TEXT):
    return re.sub(r"\s+", " ", html.unescape(str(value or ""))).strip()[:limit]


def _date_info(value):
    """Return a source date and its precision without inventing a time of day."""
    raw = _text(value, 100)
    if not raw:
        return None, None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(raw)
        except (TypeError, ValueError, OverflowError):
            parsed = None
    if parsed is not None:
        if parsed.tzinfo is not None:
            return parsed.astimezone(UTC), "instant"
        # Only explicit calendar dates may be stored without a timezone. A
        # naive date-time still has no safe timezone and remains rejected.
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            try:
                return datetime.fromisoformat(raw).replace(tzinfo=UTC), "day"
            except ValueError:
                return None, None
        return None, None
    for pattern in ("%B %d, %Y", "%b %d, %Y", "%b. %d, %Y"):
        try:
            return datetime.strptime(raw, pattern).replace(tzinfo=UTC), "day"
        except ValueError:
            continue
    # Some public agency release indexes use an explicit U.S. calendar date.
    # Preserve it as day precision; never infer an intraday publication time.
    try:
        return datetime.strptime(raw, "%m/%d/%Y").replace(tzinfo=UTC), "day"
    except ValueError:
        pass
    return None, None



def _time_attribute(values):
    """Use a time element's explicit-zone title only when it matches datetime.

    Some pages render a naive ISO datetime alongside an RFC 822 title with a
    timezone. Matching wall times establish that the title describes the same
    timestamp; a mismatch, absent timezone, or naive value alone is rejected.
    """
    value = (values.get("datetime") or "").strip()
    if _date_info(value)[0] is not None:
        return value
    title = (values.get("title") or "").strip()
    try:
        local = datetime.fromisoformat(value)
        titled = parsedate_to_datetime(title)
        if local.tzinfo is None and titled.tzinfo is not None and local == titled.replace(tzinfo=None):
            return title
    except (ValueError, TypeError, OverflowError):
        pass
    return value


def _date(value):
    """Accept explicit timezone timestamps or an explicitly day-only date."""
    return _date_info(value)[0]


def _stanford_hai_day(value, moment=None):
    """Resolve Stanford HAI's month/day cards only inside a recent 183-day window."""
    raw=_text(value,80)
    explicit=_date_info(raw)[0]
    if explicit:return explicit
    match=re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})",raw)
    if not match:return None
    month_names={name.casefold():index for index,name in enumerate((
        'January','February','March','April','May','June','July','August','September','October','November','December'),1)}
    month_name=match.group(1).casefold()
    month=month_names.get(month_name) or next((number for name,number in month_names.items() if name.startswith(month_name)),None)
    if not month:return None
    day=int(match.group(2))
    moment=moment or datetime.now(UTC)
    if moment.tzinfo is None:return None
    today=moment.astimezone(UTC).date();cutoff=today-timedelta(days=183)
    candidates=[]
    for year in (today.year-1,today.year,today.year+1):
        try:candidate=datetime(year,month,day,tzinfo=UTC)
        except ValueError:continue
        if cutoff<=candidate.date()<=today:candidates.append(candidate)
    return max(candidates,default=None)


def _canonical_url(value, base_url, validate_url):
    try:
        url = validate_url(urllib.parse.urljoin(base_url, html.unescape(str(value or ""))))
    except (ValueError, TypeError, OSError):
        return ""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return ""
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query = [(key, item) for key, item in query if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}]
    return urllib.parse.urlunsplit(("https", parts.netloc.lower(), parts.path or "/", urllib.parse.urlencode(query), ""))


def _newsroom_anchor_is_noise(anchor, base_url):
    """Identify self-links, social/share links and opaque short links before reads."""
    title = _text(anchor.get("text"), MAX_TITLE)
    if _GENERIC_LINK_TEXT.search(title) or _URL_LINK_TEXT.search(title):
        return True
    try:
        target = urllib.parse.urlsplit(urllib.parse.urljoin(base_url, html.unescape(str(anchor.get("href") or ""))))
        host = (target.hostname or "").rstrip(".").lower()
    except ValueError:
        return True
    path = re.sub(r"/+$", "", target.path or "/").lower() or "/"
    # Feed and sitemap documents are source indexes, not individual articles.
    if path.endswith(('.xml','.rss','.atom')):return True
    base_parts = urllib.parse.urlsplit(base_url)
    base_path = re.sub(r"/+$", "", base_parts.path or "/").lower() or "/"
    if ((host == (base_parts.hostname or "").rstrip(".").lower())
            and (target.port or 443) == (base_parts.port or 443)
            and path == base_path):
        return True
    segments = {urllib.parse.unquote(segment).casefold() for segment in path.split("/") if segment}
    if (host.split(".", 1)[0] in _NON_ARTICLE_HOST_LABELS or path in _NON_ARTICLE_PATHS
            or segments.intersection(_NON_ARTICLE_PATH_SEGMENTS)):
        return True
    return any(host == domain or host.endswith("." + domain) for domain in _SOCIAL_HOSTS | _SHORT_LINK_HOSTS)


def _usable_newsroom_anchor(anchor, base_url):
    return len(_text(anchor.get("text"), MAX_TITLE)) >= 8 and not _newsroom_anchor_is_noise(anchor, base_url)


def _story(title, url, published, source, summary="", article_text="", validate_url=None, base_url="", article_text_truncated=False):
    title = _text(title, MAX_TITLE)
    url = _canonical_url(url, base_url, validate_url) if validate_url else ""
    stamp, precision = _date_info(published)
    if len(title) < 8 or not url or stamp is None:
        return None
    body = _text(article_text, MAX_STORED_ARTICLE_CHARS)
    result = {
        "title": title,
        "url": url,
        "published_at": stamp.isoformat(),
        "source_date_kind": "published",
        "source_date_precision": precision,
        "source": _text(source, 160) or "Publisher",
        "summary": _text(summary, 1500),
        "article_text": body,
        "article_text_source": "publisher_page_structured" if body else "",
        "kind": "news",
    }
    if article_text_truncated or len(_text(article_text, MAX_STORED_ARTICLE_CHARS + 1)) > MAX_STORED_ARTICLE_CHARS:
        result["article_text_truncated"] = True
    return result


class _NewsroomHTML(HTMLParser):
    """Capture semantic article cards without reading navigation or scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self.card = None
        self.card_stack = []
        self.blocked = 0
        self.anchor = None
        self.jsonld_parts = None
        self.jsonld = []
        self.date_capture = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        values = {str(k).lower(): str(v or "") for k, v in attrs if k}
        classes = values.get("class", "") + " " + values.get("id", "")
        if tag in _BLOCKED and not (tag in {"header", "footer"} and self.card is not None):
            self.blocked += 1
            if tag == "script" and values.get("type", "").split(";", 1)[0].strip().lower() == "application/ld+json":
                self.jsonld_parts = []
                self.blocked -= 1
            return
        if self.blocked:
            return
        started_card = self.card is None and (tag in {"article", "li"} or _CARD_CLASS.search(classes)) and not _CARD_LAYOUT_CLASS.search(classes)
        if started_card:
            self.card = {"tag": tag, "title": "", "url": "", "date": "", "summary": [], "text": [], "anchors": []}
            self.card_stack = [] if tag in _VOID_TAGS else [tag]
        elif self.card is not None and tag not in _VOID_TAGS:
            self.card_stack.append(tag)
        if tag == "a" and values.get("href"):
            self.anchor = {"href": values["href"], "text": [], "label": values.get("aria-label") or values.get("title") or ""}
        if self.card is not None:
            if tag == "time":
                self.date_capture = {"tag": tag, "value": _time_attribute(values), "parts": []}
            elif self.date_capture is None and _DATE_CLASS.search(classes):
                self.date_capture = {"tag": tag, "value": "", "parts": []}
            if tag in {"h1", "h2", "h3", "h4"} and not self.card["title"]:
                # Keep category labels or other preceding inline text out of
                # the first heading when cards wrap them in one link element.
                self.card["active_block"] = []
        if self.card is not None and tag == "meta":
            prop = (values.get("itemprop") or values.get("property") or "").lower()
            if prop in {"datepublished", "article:published_time", "parsely-pub-date"}:
                self.card["date"] = values.get("content", "")
            elif prop in {"description", "og:description", "twitter:description"} and values.get("content"):
                self.card["summary"].append(values["content"])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "script" and self.jsonld_parts is not None:
            raw = "".join(self.jsonld_parts).strip()
            if raw:
                self.jsonld.append(raw)
            self.jsonld_parts = None
            return
        if tag in _BLOCKED and self.blocked:
            self.blocked -= 1
            return
        if self.blocked:
            return
        if tag == "a" and self.anchor is not None:
            self.anchor["text"] = _text("".join(self.anchor["text"]), MAX_TITLE) or _text(self.anchor.get("label"), MAX_TITLE)
            if self.card is not None:
                self.card["anchors"].append(self.anchor)
            self.anchor = None
        if self.date_capture is not None and tag == self.date_capture["tag"]:
            value = self.date_capture["value"] or "".join(self.date_capture["parts"])
            self.card["date"] = self.card["date"] or _text(value, 100)
            self.date_capture = None
        if self.card is not None:
            if tag in {"p", "h1", "h2", "h3", "h4", "li"}:
                block = _text("".join(self.card.get("active_block", [])), 2000)
                if block:
                    if tag.startswith("h") and not self.card["title"]:
                        self.card["title"] = block
                    elif tag == "p":
                        self.card["summary"].append(block)
                self.card["active_block"] = []
            if tag not in _VOID_TAGS:
                for index in range(len(self.card_stack) - 1, -1, -1):
                    if self.card_stack[index] == tag:
                        self.card_stack = self.card_stack[:index]
                        break
            if self.card is not None and not self.card_stack:
                self.cards.append(self.card)
                self.card = None
                self.date_capture = None

    def handle_data(self, data):
        if self.jsonld_parts is not None:
            self.jsonld_parts.append(data)
            return
        if self.blocked:
            return
        if self.anchor is not None:
            self.anchor["text"].append(data)
        if self.card is not None:
            if self.date_capture is not None:
                self.date_capture["parts"].append(data)
            else:
                self.card.setdefault("active_block", []).append(data)


class _Ai2ResearchIndexHTML(HTMLParser):
    """Read dated research cards from Ai2's server-rendered research index."""
    _ROW_CLASS = re.compile(r"(?:^|\s)@/md:grid-tc_15ch_minmax\(", re.I)

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.blocked = 0
        self.row = None
        self.capture = None
        self.anchor = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        values = {str(k).lower(): str(v or "") for k, v in attrs if k}
        classes = values.get("class", "")
        if tag in _BLOCKED:
            self.blocked += 1
            return
        if self.blocked:
            return
        if tag not in _VOID_TAGS:
            self.stack.append(tag)
        depth = len(self.stack)
        if (self.row is None and tag == "div" and self._ROW_CLASS.search(classes)):
            self.row = {"depth": depth, "date": "", "title": "", "url": "", "summary": ""}
        if self.row is None:
            return
        if tag == "div" and "as_start" in classes.split() and self.capture is None:
            self.capture = {"kind": "date", "tag": tag, "depth": depth, "parts": []}
        elif tag == "span" and "textStyle_wideCardBlurb" in classes and self.capture is None:
            self.capture = {"kind": "summary", "tag": tag, "depth": depth, "parts": []}
        if tag == "a" and values.get("href") and not self.row["title"]:
            self.anchor = {"depth": depth, "href": values["href"], "parts": []}

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in _BLOCKED and self.blocked:
            self.blocked -= 1
            return
        if self.blocked:
            return
        depth = len(self.stack)
        if self.capture is not None and tag == self.capture["tag"] and depth == self.capture["depth"]:
            value = _text("".join(self.capture["parts"]), 1500)
            if self.capture["kind"] == "date":
                self.row["date"] = value
            else:
                self.row["summary"] = value
            self.capture = None
        if tag == "a" and self.anchor is not None and depth == self.anchor["depth"]:
            title = _text("".join(self.anchor["parts"]), MAX_TITLE)
            if len(title) >= 8:
                self.row["title"] = title
                self.row["url"] = self.anchor["href"]
            self.anchor = None
        if self.row is not None and tag == "div" and depth == self.row["depth"]:
            self.rows.append(self.row)
            self.row = None
            self.capture = None
            self.anchor = None
        if tag not in _VOID_TAGS:
            for index in range(len(self.stack) - 1, -1, -1):
                if self.stack[index] == tag:
                    self.stack = self.stack[:index]
                    break

    def handle_data(self, data):
        if self.blocked:
            return
        if self.capture is not None:
            self.capture["parts"].append(data)
        if self.anchor is not None:
            self.anchor["parts"].append(data)


def _parse_ai2_research_index(content, base_url, source, validate_url, moment=None):
    parser = _Ai2ResearchIndexHTML()
    parser.feed(content.decode("utf-8-sig", errors="replace") if isinstance(content, bytes) else str(content))
    stories = []
    undated = missing_title = invalid_link = 0
    for row in parser.rows[:MAX_CRAWLED_STORIES * 2]:
        if len(_text(row.get("title"), MAX_TITLE)) < 8:
            missing_title += 1
            continue
        if not _date(row.get("date")):
            undated += 1
            continue
        item = _story(row["title"], row["url"], row["date"], source, row.get("summary", ""),
                      "", validate_url, base_url)
        if item:
            stories.append(item)
        else:
            invalid_link += 1
    return _finalize(stories, moment, examined=len(parser.rows) + undated + missing_title + invalid_link,
                     undated=undated, missing_title=missing_title, invalid_link=invalid_link)


class _NSFNewsIndexHTML(HTMLParser):
    """Read dated story cards from NSF's Drupal latest-news index."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.blocked = 0
        self.card = None
        self.headline_depth = None
        self.anchor = None
        self.summary_capture = None
        self.cards = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        values = {str(k).lower(): str(v or "") for k, v in attrs if k}
        classes = set(values.get("class", "").split())
        if tag in _BLOCKED:
            self.blocked += 1
            return
        if self.blocked:
            return
        if tag not in _VOID_TAGS:
            self.stack.append(tag)
        depth = len(self.stack)
        if self.card is None and tag == "div" and "latest-news-teaser" in classes:
            self.card = {"depth": depth, "date": "", "title": "", "url": "", "summary": ""}
        if self.card is None:
            return
        if tag == "time" and not self.card["date"]:
            self.card["date"] = _time_attribute(values)
        if tag == "div" and "latest-news-teaser__headline" in classes:
            self.headline_depth = depth
        if (tag == "a" and values.get("href") and self.headline_depth is not None
                and self.anchor is None):
            self.anchor = {"depth": depth, "href": values["href"], "parts": []}
        if (tag == "div" and "latest-news-teaser__text" in classes
                and self.summary_capture is None):
            self.summary_capture = {"depth": depth, "parts": []}

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in _BLOCKED and self.blocked:
            self.blocked -= 1
            return
        if self.blocked:
            return
        depth = len(self.stack)
        if self.anchor is not None and tag == "a" and depth == self.anchor["depth"]:
            self.card["title"] = _text("".join(self.anchor["parts"]), MAX_TITLE)
            self.card["url"] = self.anchor["href"]
            self.anchor = None
        if (self.summary_capture is not None and tag == "div"
                and depth == self.summary_capture["depth"]):
            self.card["summary"] = _text("".join(self.summary_capture["parts"]), 1500)
            self.summary_capture = None
        if tag == "div" and depth == self.headline_depth:
            self.headline_depth = None
        if tag not in _VOID_TAGS:
            for index in range(len(self.stack) - 1, -1, -1):
                if self.stack[index] == tag:
                    self.stack = self.stack[:index]
                    break
        if self.card is not None and tag == "div" and depth == self.card["depth"]:
            self.cards.append(self.card)
            self.card = None
            self.headline_depth = None
            self.anchor = None
            self.summary_capture = None

    def handle_data(self, data):
        if self.blocked or self.card is None:
            return
        if self.anchor is not None:
            self.anchor["parts"].append(data)
        if self.summary_capture is not None:
            self.summary_capture["parts"].append(data)


def parse_nsf_newsroom_page(content, base_url, source, validate_url, moment=None):
    """Parse only NSF's dated latest-news teaser cards and same-origin stories."""
    parts = urlsplit(base_url)
    if ((parts.hostname or "").casefold() != "www.nsf.gov"
            or parts.path.rstrip("/").casefold() != "/news"):
        raise ValueError("NSF's latest-news parser only accepts its /news index")
    parser = _NSFNewsIndexHTML()
    parser.feed(content.decode("utf-8-sig", errors="replace") if isinstance(content, bytes) else str(content))
    stories = []
    undated = missing_title = invalid_link = 0
    for card in parser.cards[:MAX_CRAWLED_STORIES * 2]:
        if len(_text(card.get("title"), MAX_TITLE)) < 8:
            missing_title += 1
            continue
        if not _date(card.get("date")):
            undated += 1
            continue
        canonical = _canonical_url(card.get("url"), base_url, validate_url)
        target = urlsplit(canonical) if canonical else None
        if not target or (target.hostname or "").casefold() != "www.nsf.gov":
            invalid_link += 1
            continue
        item = _story(card["title"], canonical, card["date"], source,
                      card.get("summary", ""), "", validate_url, base_url)
        if item:
            stories.append(item)
        else:
            invalid_link += 1
    return _finalize(stories, moment,
        examined=max(len(parser.cards), len(stories)), undated=undated,
        missing_title=missing_title, invalid_link=invalid_link)


class _DirectArticleMetadata(HTMLParser):
    """Read publisher-declared metadata from one public article page."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.jsonld = []
        self.script_parts = None
        self.title_parts = []
        self.in_title = False
        self.headline_parts = []
        self.headline_candidates = []
        self.headline_capture = None
        self.in_headline = False
        self.published_time = ""
        self.date_capture = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        values = {str(k).lower(): str(v or "") for k, v in attrs if k}
        if tag == "meta":
            key = (values.get("property") or values.get("name") or values.get("itemprop") or "").strip().lower()
            value = values.get("content", "").strip()
            if key and value and key not in self.meta:
                self.meta[key] = value
        elif tag == "link" and "canonical" in values.get("rel", "").lower().split():
            if values.get("href"):
                self.meta.setdefault("canonical", values["href"])
        elif tag == "title":
            self.in_title = True
        elif tag == "h1":
            self.in_headline = True
            self.headline_capture = []
        elif tag == "time" and not self.published_time:
            date_value = _time_attribute(values)
            if date_value:
                self.published_time = date_value
            else:
                self.date_capture = {"tag": tag, "value": "", "parts": []}
        elif not self.published_time and _DATE_CLASS.search(values.get("class", "") + " " + values.get("itemprop", "")):
            date_value = values.get("datetime") or values.get("content") or ""
            self.date_capture = {"tag": tag, "value": date_value.strip(), "parts": []}
        elif tag == "script" and values.get("type", "").split(";", 1)[0].strip().lower() == "application/ld+json":
            self.script_parts = []

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        elif tag == "h1":
            candidate = _text("".join(self.headline_capture or []), MAX_TITLE)
            if candidate:
                self.headline_candidates.append(candidate)
                if not self.headline_parts:
                    self.headline_parts.append(candidate)
            self.headline_capture = None
            self.in_headline = False
        elif self.date_capture is not None and tag == self.date_capture["tag"]:
            self.published_time = self.date_capture["value"] or "".join(self.date_capture["parts"])
            self.date_capture = None
        elif tag == "script" and self.script_parts is not None:
            raw = "".join(self.script_parts).strip()
            if raw:
                self.jsonld.append(raw)
            self.script_parts = None

    def handle_data(self, data):
        if self.script_parts is not None:
            self.script_parts.append(data)
        elif self.in_title:
            self.title_parts.append(data)
        elif self.in_headline:
            if self.headline_capture is not None:
                self.headline_capture.append(data)
        elif self.date_capture is not None:
            self.date_capture["parts"].append(data)


def _direct_article_records(raw_items):
    records = []
    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            kinds = value.get("@type", [])
            kinds = {kinds.lower()} if isinstance(kinds, str) else {str(item).lower() for item in kinds} if isinstance(kinds, list) else set()
            if kinds & _ARTICLE_TYPES:
                records.append(value)
            for child in value.values():
                visit(child)
    for raw in raw_items:
        try:
            visit(json.loads(raw))
        except (ValueError, TypeError):
            continue
    return records


def parse_public_article_page(page, source, validate_url, moment=None):
    """Turn one dated, readable public article URL into a full-text news item."""
    if page.content_type not in ("text/html", "application/xhtml+xml"):
        raise ValueError("The article URL did not return a readable HTML page")
    if page.status != 200:
        raise ValueError(f"The publisher page returned HTTP {page.status}")
    parser = _DirectArticleMetadata()
    try:
        parser.feed(page.body.decode("utf-8-sig", errors="replace"))
    except Exception as error:
        raise ValueError("Folio could not read the article metadata") from error
    records = _direct_article_records(parser.jsonld)
    if any(item.get("isAccessibleForFree") is False or str(item.get("isAccessibleForFree")).lower() == "false" for item in records):
        raise ValueError("The publisher marks this article as subscriber-only")
    record = max(records, key=lambda item: len(str(item.get("articleBody") or "")), default={})
    og_title = parser.meta.get("og:title", "")
    matching_headlines = [candidate for candidate in parser.headline_candidates if candidate.casefold() in og_title.casefold()]
    visible_headline = max(matching_headlines, key=len, default="")
    headline = (record.get("headline") or record.get("name") or visible_headline or og_title or
                " ".join(parser.headline_parts) or " ".join(parser.title_parts))
    date_published = (record.get("datePublished") or parser.meta.get("article:published_time") or
                      parser.meta.get("datepublished") or parser.meta.get("parsely-pub-date") or parser.published_time)
    canonical = record.get("url") or record.get("mainEntityOfPage") or parser.meta.get("canonical") or page.url
    if isinstance(canonical, dict):
        canonical = canonical.get("@id") or canonical.get("url") or page.url
    publisher = record.get("publisher")
    if isinstance(publisher, dict):
        publisher = publisher.get("name")
    title = _text(headline, MAX_TITLE)
    stamp, precision = _date_info(date_published)
    if not title or len(title) < 8:
        raise ValueError("The article page did not provide a usable headline")
    if stamp is None:
        raise ValueError("The article page did not provide an explicit original publication date")
    item_url = _canonical_url(canonical, page.url, validate_url)
    if not item_url:
        raise ValueError("The article page did not provide a safe public link")
    summary = _text(record.get("description") or parser.meta.get("og:description") or parser.meta.get("description"), 1500)
    from .publisher_reader import extract_article
    readable = extract_article(page, title)
    if readable.get("status") != "available":
        raise ValueError(readable.get("message") or "The publisher did not expose readable public article text")
    item = _story(title, item_url, stamp.isoformat(), publisher or parser.meta.get("og:site_name") or source,
                  summary, readable["text"], validate_url, page.url,
                  article_text_truncated=bool(readable.get("truncated")))
    if item is None:
        raise ValueError("The article metadata could not be converted to a dated news item")
    item["article_text_source"] = "public_article_page"
    item["source_date_precision"] = precision
    return item


def _jsonld_stories(raw_items, base_url, source, validate_url):
    result = []

    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            kinds = value.get("@type", [])
            kinds = {kinds.lower()} if isinstance(kinds, str) else {str(item).lower() for item in kinds} if isinstance(kinds, list) else set()
            if kinds & _ARTICLE_TYPES:
                free = value.get("isAccessibleForFree")
                if free is not False and str(free).lower() != "false":
                    canonical = value.get("url") or value.get("mainEntityOfPage")
                    if isinstance(canonical, dict):
                        canonical = canonical.get("@id") or canonical.get("url")
                    headline = value.get("headline") or value.get("name")
                    publisher = value.get("publisher")
                    if isinstance(publisher, dict):
                        publisher = publisher.get("name")
                    body = value.get("articleBody", "")
                    item = None
                    if not _newsroom_anchor_is_noise({"href": canonical, "text": headline}, base_url):
                        item = _story(headline, canonical, value.get("datePublished"), publisher or source,
                                      value.get("description"), body, validate_url, base_url)
                    if item:
                        result.append(item)
            for child in value.values():
                visit(child)

    for raw in raw_items:
        try:
            visit(json.loads(raw))
        except (ValueError, TypeError):
            continue
    return result


def _fusion_cache_stories(content, base_url, source, validate_url):
    """Read dated article records from Arc Publishing's serialized Fusion cache.

    Arc pages expose JSON data as a `Fusion.contentCache=` assignment. Parse
    only that JSON value; never evaluate the surrounding JavaScript. Keep only
    dated story records that link back to the publisher's own host.
    """
    text = content.decode("utf-8-sig", errors="replace") if isinstance(content, bytes) else str(content)
    marker = "Fusion.contentCache="
    start = text.find(marker)
    if start < 0:
        return [], 0, False
    try:
        cache, _ = json.JSONDecoder().raw_decode(text[start + len(marker):].lstrip())
    except (json.JSONDecodeError, TypeError, ValueError):
        return [], 0, False
    if not isinstance(cache, (dict, list)):
        return [], 0, False
    base_host = (urllib.parse.urlsplit(base_url).hostname or "").casefold()
    section_path = urllib.parse.urlsplit(base_url).path.rstrip("/") or "/"
    candidates = []
    seen = set()
    scoped = False
    feed_cache = cache.get("story-feed") if isinstance(cache, dict) else None
    if isinstance(feed_cache, dict):
        for query_text, response in feed_cache.items():
            if not isinstance(query_text, str) or not isinstance(response, dict):
                continue
            try:
                query = json.loads(query_text)
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
            # Arc pages also embed recommendation cards from unrelated
            # sections. Keep only the exact section requested by this source.
            if not isinstance(query, dict) or query.get("includeSections") != section_path:
                continue
            scoped = True
            data = response.get("data")
            content_elements = data.get("content_elements") if isinstance(data, dict) else None
            if not isinstance(content_elements, list):
                continue
            for value in content_elements:
                if not isinstance(value, dict) or value.get("type") != "story" or not isinstance(value.get("headlines"), dict):
                    continue
                canonical = value.get("canonical_url") or value.get("website_url")
                try:
                    url = _canonical_url(canonical, base_url, validate_url)
                except (ValueError, TypeError, OSError):
                    url = ""
                host = (urllib.parse.urlsplit(url).hostname or "").casefold() if url else ""
                identity = str(value.get("_id") or url)
                if url and host == base_host and identity not in seen:
                    seen.add(identity)
                    candidates.append(value)
    stories = []
    for value in candidates[:MAX_CRAWLED_STORIES * 2]:
        headline = value.get("headlines") or {}
        description = value.get("description") or {}
        if not isinstance(headline, dict) or not isinstance(description, dict):
            continue
        canonical = value.get("canonical_url") or value.get("website_url")
        item = _story(headline.get("basic"), canonical, value.get("display_date"), source,
                      description.get("basic"), "", validate_url, base_url)
        if item:
            stories.append(item)
    return stories, len(candidates), scoped


class _StanfordHAINewsHTML(HTMLParser):
    """Read Stanford HAI's dated React server-rendered news cards."""
    _CARD_CLASSES=('ContentItem_root__','ContentCard_card__')
    _TITLE_CLASSES=('ContentItem_titleLink__','ContentCard_titleLink__')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.blocked=0;self.card=None
        self.title_capture=None;self.date_capture=None;self.summary_capture=None;self.cards=[]

    def handle_starttag(self,tag,attrs):
        tag=tag.lower();values={str(key).lower():str(value or '') for key,value in attrs if key}
        if tag in _BLOCKED:
            self.blocked+=1;return
        if self.blocked:return
        classes=values.get('class','').split()
        if tag not in _VOID_TAGS:self.stack.append(tag)
        depth=len(self.stack)
        if self.card is None and tag=='div' and any(any(value.startswith(prefix) for prefix in self._CARD_CLASSES) for value in classes):
            self.card={'depth':depth,'title':'','url':'','dates':[],'summary':''}
        if self.card is None:return
        if tag=='a' and values.get('href') and any(any(value.startswith(prefix) for prefix in self._TITLE_CLASSES) for value in classes):
            self.title_capture={'href':values['href'],'parts':[]}
        if tag=='span' and any(value.startswith('Typography_mono-small__') for value in classes):
            self.date_capture={'parts':[]}
        if tag=='p' and self.summary_capture is None and not self.card['summary']:
            self.summary_capture={'parts':[]}

    def handle_endtag(self,tag):
        tag=tag.lower()
        if tag in _BLOCKED and self.blocked:
            self.blocked-=1;return
        if self.blocked:return
        if self.card is not None:
            if tag=='a' and self.title_capture is not None:
                title=_text(''.join(self.title_capture['parts']),MAX_TITLE)
                if len(title)>=8 and not self.card['title']:
                    self.card['title']=title;self.card['url']=self.title_capture['href']
                self.title_capture=None
            if tag=='span' and self.date_capture is not None:
                value=_text(''.join(self.date_capture['parts']),80)
                if value:self.card['dates'].append(value)
                self.date_capture=None
            if tag=='p' and self.summary_capture is not None:
                value=_text(''.join(self.summary_capture['parts']),1500)
                if value and not self.card['summary']:self.card['summary']=value
                self.summary_capture=None
            if tag=='div' and len(self.stack)==self.card['depth']:
                self.cards.append(self.card);self.card=None
                self.title_capture=None;self.date_capture=None;self.summary_capture=None
        if tag not in _VOID_TAGS:
            for index in range(len(self.stack)-1,-1,-1):
                if self.stack[index]==tag:
                    self.stack=self.stack[:index];break

    def handle_data(self,data):
        if self.blocked:return
        if self.title_capture is not None:self.title_capture['parts'].append(data)
        if self.date_capture is not None:self.date_capture['parts'].append(data)
        if self.summary_capture is not None:self.summary_capture['parts'].append(data)


def parse_stanford_hai_newsroom(content,base_url,source,validate_url,moment=None):
    """Parse HAI's current month/day cards without guessing dates outside six months."""
    parser=_StanfordHAINewsHTML()
    parser.feed(content.decode('utf-8-sig',errors='replace') if isinstance(content,bytes) else str(content))
    base_host=(urlsplit(base_url).hostname or '').casefold()
    stories=[];undated=missing_title=invalid_link=0
    for card in parser.cards[:MAX_CRAWLED_STORIES*2]:
        title=_text(card.get('title'),MAX_TITLE)
        if len(title)<8:
            missing_title+=1;continue
        published=next((_stanford_hai_day(value,moment) for value in card.get('dates',[]) if _stanford_hai_day(value,moment)),None)
        if published is None:
            undated+=1;continue
        url=_canonical_url(card.get('url'),base_url,validate_url)
        if not url or (urlsplit(url).hostname or '').casefold()!=base_host or not urlsplit(url).path.startswith('/news/'):
            invalid_link+=1;continue
        item=_story(title,url,published.date().isoformat(),source,card.get('summary',''),'',validate_url,base_url)
        if item:stories.append(item)
        else:invalid_link+=1
    return _finalize(stories,moment,examined=len(parser.cards),undated=undated,missing_title=missing_title,invalid_link=invalid_link)


class _MicronTeaserHTML(HTMLParser):
    """Read only the public dated Micron teaser component, without page scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.card=None;self.depth=0;self.cards=[]
    def handle_starttag(self,tag,attrs):
        values={str(k).lower():str(v or '') for k,v in attrs if k};tag=tag.lower()
        if self.card is not None and tag=='div':self.depth+=1
        if self.card is None and tag=='div' and 'cmp-teaser' in values.get('class','').split():
            try:
                data=loads_strict(values.get('data-cmp-data-layer',''))
                record=next((v for v in data.values() if isinstance(v,dict) and v.get('@type')=='micron/components/content/teaser'),None)
            except (ValueError,TypeError,AttributeError):record=None
            if record is not None:self.card={'title':record.get('dc:title',''),'date':record.get('dc:description',''),'url':''};self.depth=1
        if self.card is not None and tag=='a' and 'cmp-teaser__action-link' in values.get('class','').split() and not self.card['url']:
            self.card['url']=values.get('href','')
    def handle_endtag(self,tag):
        if self.card is not None and tag.lower()=='div':
            self.depth-=1
            if self.depth==0:self.cards.append(self.card);self.card=None

def parse_micron_newsroom(content,base_url,source,validate_url,moment=None):
    parser=_MicronTeaserHTML();parser.feed(content.decode('utf-8-sig',errors='replace') if isinstance(content,bytes) else str(content))
    stories=[];invalid=undated=missing=0
    for card in parser.cards[:MAX_CRAWLED_STORIES]:
        title=_text(re.sub(r'<[^>]*>',' ',str(card['title'])),MAX_TITLE)
        date=_text(re.sub(r'<[^>]*>',' ',str(card['date'])),100)
        if len(title)<8:missing+=1;continue
        if not _date(date):undated+=1;continue
        target=_canonical_url(card['url'],base_url,validate_url);parts=urlsplit(target) if target else None
        allowed=bool(parts and ((parts.hostname=='www.micron.com' and parts.path.startswith('/about/press/news/')) or
                                (parts.hostname=='investors.micron.com' and parts.path.startswith('/news/press-release/'))))
        if not allowed:
            invalid+=1;continue
        item=_story(title,target,date,source,validate_url=validate_url,base_url=base_url)
        if item:stories.append(item)
    items,quality=_finalize(stories,moment,examined=min(len(parser.cards),MAX_CRAWLED_STORIES),undated=undated,missing_title=missing,invalid_link=invalid)
    quality['capped']=len(parser.cards)>MAX_CRAWLED_STORIES
    return items,quality


def parse_newsroom_page(content, base_url, source, validate_url, moment=None):
    parts = urlsplit(base_url)
    if (parts.hostname or '').casefold()=='www.micron.com' and parts.path.rstrip('/').casefold()=='/about/press/news':
        return parse_micron_newsroom(content,base_url,source,validate_url,moment)
    if ((parts.hostname or '').casefold()=='hai.stanford.edu'
            and parts.path.rstrip('/').casefold()=='/news'):
        return parse_stanford_hai_newsroom(content,base_url,source,validate_url,moment)
    if ((parts.hostname or "").casefold() == "www.nsf.gov"
            and parts.path.rstrip("/").casefold() == "/news"):
        return parse_nsf_newsroom_page(content, base_url, source, validate_url, moment)
    if ((parts.hostname or "").casefold() == "allenai.org"
            and parts.path.rstrip("/") == "/research"):
        ai2_stories, ai2_quality = _parse_ai2_research_index(content, base_url, source, validate_url, moment)
        if ai2_quality.get("total", 0):
            return ai2_stories, ai2_quality
    parser = _NewsroomHTML()
    parser.feed(content.decode("utf-8-sig", errors="replace") if isinstance(content, bytes) else str(content))
    stories = _jsonld_stories(parser.jsonld, base_url, source, validate_url)
    fusion_stories, fusion_examined, fusion_scoped = _fusion_cache_stories(content, base_url, source, validate_url)
    stories.extend(fusion_stories)
    undated=missing_title=invalid_link=filtered_links=0
    if not fusion_scoped:
        for card in parser.cards:
            anchors = card.get("anchors", [])
            # Icon/avatar lists are often represented as bare li elements.
            # They are not malformed article cards and must not make an
            # otherwise readable newsroom look broken.
            if card.get("tag") == "li" and not anchors and not card.get("title") and not card.get("date"):
                continue
            anchor = next((item for item in anchors if _usable_newsroom_anchor(item, base_url)), None)
            if not anchor:
                if anchors and all(_newsroom_anchor_is_noise(item,base_url) for item in anchors):filtered_links+=1
                elif anchors:invalid_link+=1
                else:missing_title+=1
                continue
            title = card.get("title") or anchor["text"]
            if _GENERIC_LINK_TEXT.search(title) or _URL_LINK_TEXT.search(title):title=anchor["text"]
            if len(_text(title,MAX_TITLE))<8 or _GENERIC_LINK_TEXT.search(title) or _URL_LINK_TEXT.search(title):
                filtered_links+=1
                continue
            url = _canonical_url(anchor["href"], base_url, validate_url)
            if not url:
                invalid_link+=1
                continue
            # Some newsroom cards (including Nebius's public newsroom) place the
            # explicit calendar date inside the article link instead of a <time>
            # element. Use only a full date at the end of that link text; relative
            # labels and partial dates remain undated.
            published = card.get("date")
            if not _date(published):
                date_match = _CALENDAR_DATE_TAIL.search(anchor.get("text", ""))
                if date_match:
                    published = date_match.group(1)
            if not _date(published):
                undated+=1
                continue
            summary = next((value for value in card.get("summary", []) if _text(value) != _text(title)), "")
            item = _story(title, url, published, source, summary, "", validate_url, base_url)
            if item:
                stories.append(item)
    items,quality=_finalize(stories, moment, examined=max(len(stories),fusion_examined)+undated+missing_title+invalid_link+filtered_links,
                            undated=undated, missing_title=missing_title, invalid_link=invalid_link)
    quality["filtered_links"]=filtered_links
    return items,quality


class _USGSNewsroomHTML(HTMLParser):
    """Split USGS Drupal teaser cards even when their surrounding grid is nested."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards=[]
        self.card=None
        self.anchor=None
        self.date_capture=None
        self.heading_capture=None
        self.paragraph_capture=None

    def _finish_card(self):
        if self.card is not None:self.cards.append(self.card)
        self.card=None
        self.anchor=None
        self.date_capture=None
        self.heading_capture=None
        self.paragraph_capture=None

    def handle_starttag(self,tag,attrs):
        tag=tag.lower()
        values={str(k).lower():str(v or "") for k,v in attrs if k}
        classes=set(values.get("class","").split())
        if tag=="div" and "c-usgs-teaser" in classes:
            self._finish_card()
            self.card={"title":"","date":"","summary":[],"anchors":[]}
            return
        if self.card is None:return
        if tag=="a" and values.get("href"):
            self.anchor={"href":values["href"],"text":[],"label":values.get("aria-label") or values.get("title") or ""}
        if tag=="time":
            self.date_capture={"value":values.get("datetime",""),"parts":[]}
        if tag in {"h1","h2","h3","h4"}:self.heading_capture={"tag":tag,"parts":[]}
        if tag=="p":self.paragraph_capture=[]

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        self.handle_endtag(tag)

    def handle_endtag(self,tag):
        tag=tag.lower()
        if self.card is None:return
        if tag=="a" and self.anchor is not None:
            self.anchor["text"]=_text("".join(self.anchor["text"]),MAX_TITLE) or _text(self.anchor.get("label"),MAX_TITLE)
            self.card["anchors"].append(self.anchor)
            self.anchor=None
        if tag=="time" and self.date_capture is not None:
            value=_text(self.date_capture["value"] or "".join(self.date_capture["parts"]),100)
            self.card["date"]=self.card["date"] or value
            self.date_capture=None
        if self.heading_capture is not None and tag==self.heading_capture["tag"]:
            self.card["title"]=_text("".join(self.heading_capture["parts"]),MAX_TITLE)
            self.heading_capture=None
        if tag=="p" and self.paragraph_capture is not None:
            summary=_text("".join(self.paragraph_capture),1500)
            if summary:self.card["summary"].append(summary)
            self.paragraph_capture=None

    def handle_data(self,data):
        if self.card is None:return
        if self.anchor is not None:self.anchor["text"].append(data)
        if self.date_capture is not None:self.date_capture["parts"].append(data)
        if self.heading_capture is not None:self.heading_capture["parts"].append(data)
        if self.paragraph_capture is not None:self.paragraph_capture.append(data)


def parse_usgs_newsroom_page(content,base_url,source,validate_url,moment=None):
    """Read dated story teasers from USGS national-news-release HTML."""
    parser=_USGSNewsroomHTML()
    parser.feed(content.decode("utf-8-sig",errors="replace") if isinstance(content,bytes) else str(content))
    parser.close();parser._finish_card()
    base_host=(urllib.parse.urlsplit(base_url).hostname or "").casefold()
    stories=[];undated=missing_title=invalid_link=0
    for card in parser.cards:
        title=_text(card.get("title"),MAX_TITLE)
        anchors=[anchor for anchor in card.get("anchors",[]) if _usable_newsroom_anchor(anchor,base_url)]
        matching=[anchor for anchor in anchors if _text(anchor.get("text"),MAX_TITLE).casefold()==title.casefold()]
        anchor=next(iter(matching),None) or next((value for value in anchors if not re.fullmatch(r"read\s+article",_text(value.get("text"),MAX_TITLE),re.I)),None)
        if not card.get("date"):
            undated+=1;continue
        if not title:
            missing_title+=1;continue
        if not anchor:
            invalid_link+=1;continue
        url=_canonical_url(anchor["href"],base_url,validate_url)
        if not url or (urllib.parse.urlsplit(url).hostname or "").casefold()!=base_host:
            invalid_link+=1;continue
        summary=next((value for value in card.get("summary",[]) if value.casefold()!=title.casefold()),"")
        item=_story(title,url,card["date"],source,summary,"",validate_url,base_url)
        if item:stories.append(item)
        else:missing_title+=1
    items,quality=_finalize(stories,moment,examined=len(parser.cards),undated=undated,missing_title=missing_title,invalid_link=invalid_link)
    return items,quality


class _TreasuryPressReleaseHTML(HTMLParser):
    """Read Treasury press-release cards from its explicitly marked news list."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.div_depth=0
        self.list_depth=None
        self.item_depth=None
        self.current=None
        self.headline_depth=0
        self.anchor=None
        self.rows=[]

    def handle_starttag(self,tag,attrs):
        tag=tag.lower()
        values={str(key).lower():str(value or '') for key,value in attrs if key}
        if tag=='div':
            if (self.list_depth is None and 'data-news-list' in values
                    and values.get('data-news-category','').casefold()=='press-releases'):
                self.list_depth=self.div_depth+1
            elif self.list_depth is not None and self.div_depth==self.list_depth:
                self.current={'date':'','href':'','title':''}
                self.item_depth=self.div_depth+1
            self.div_depth+=1
        if self.current is None:return
        if tag=='time' and not self.current['date']:
            self.current['date']=values.get('datetime','').strip()
        if tag=='h3' and 'featured-stories__headline' in values.get('class','').split():
            self.headline_depth+=1
        if tag=='a' and self.headline_depth and values.get('href'):
            self.anchor={'href':values['href'],'text':[]}

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        self.handle_endtag(tag)

    def handle_endtag(self,tag):
        tag=tag.lower()
        if tag=='a' and self.anchor is not None:
            self.current['href']=self.current['href'] or self.anchor['href']
            self.current['title']=self.current['title'] or _text(''.join(self.anchor['text']),MAX_TITLE)
            self.anchor=None
        if tag=='h3' and self.headline_depth:
            self.headline_depth-=1
        if tag=='div' and self.div_depth:
            if self.current is not None and self.item_depth==self.div_depth:
                self.rows.append(self.current)
                self.current=None
                self.item_depth=None
                self.anchor=None
                self.headline_depth=0
            if self.list_depth==self.div_depth:
                self.list_depth=None
            self.div_depth-=1

    def handle_data(self,data):
        if self.anchor is not None:
            self.anchor['text'].append(data)


def parse_treasury_press_releases(content,base_url,source,validate_url,moment=None):
    """Parse the dated cards on Treasury's press-release index, not its page metadata."""
    parts=urllib.parse.urlsplit(base_url)
    if ((parts.hostname or '').casefold()!='home.treasury.gov'
            or parts.path.rstrip('/')!='/news/press-releases'):
        raise ValueError('Choose Treasury’s press-release index')
    parser=_TreasuryPressReleaseHTML()
    parser.feed(content.decode('utf-8-sig',errors='replace') if isinstance(content,bytes) else str(content))
    parser.close()
    stories=[];undated=missing_title=invalid_link=0
    base_host=(parts.hostname or '').casefold()
    for row in parser.rows:
        title=_text(row.get('title'),MAX_TITLE)
        if not title:
            missing_title+=1;continue
        if not row.get('date'):
            undated+=1;continue
        url=_canonical_url(row.get('href'),base_url,validate_url)
        target=urllib.parse.urlsplit(url) if url else None
        if (not target or (target.hostname or '').casefold()!=base_host
                or not re.fullmatch(r'/news/press-releases/[A-Za-z0-9_-]+/?',target.path)):
            invalid_link+=1;continue
        item=_story(title,url,row['date'],source,'','',validate_url,base_url)
        if item:stories.append(item)
        else:undated+=1
    return _finalize(stories,moment,examined=len(parser.rows),undated=undated,
                     missing_title=missing_title,invalid_link=invalid_link)


class _TreasuryManifestHTML(HTMLParser):
    """Discover only the JSON manifest attached to Treasury's press-release list."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.url=''

    def handle_starttag(self,tag,attrs):
        if self.url or tag.lower()!='div':return
        values={str(key).lower():str(value or '') for key,value in attrs if key}
        if ('data-news-list' in values and values.get('data-news-category','').casefold()=='press-releases'
                and values.get('data-news-manifest')):
            self.url=values['data-news-manifest'].strip()


def treasury_press_release_manifest_url(content,base_url,validate_url):
    """Resolve the exact same-origin manifest advertised by the Treasury listing."""
    parts=urllib.parse.urlsplit(base_url)
    if ((parts.hostname or '').casefold()!='home.treasury.gov'
            or parts.path.rstrip('/')!='/news/press-releases'):
        return ''
    parser=_TreasuryManifestHTML()
    parser.feed(content.decode('utf-8-sig',errors='replace') if isinstance(content,bytes) else str(content))
    parser.close()
    if not parser.url:return ''
    url=_canonical_url(parser.url,base_url,validate_url)
    target=urllib.parse.urlsplit(url) if url else None
    if (not target or (target.hostname or '').casefold()!='home.treasury.gov'
            or target.path!='/news-data/press-releases/manifest.json' or target.query):
        return ''
    return url


def treasury_press_release_search_shard_url(content,manifest_url,validate_url,moment=None):
    """Choose the current (or newest available) shard from Treasury's manifest."""
    parts=urllib.parse.urlsplit(manifest_url)
    if ((parts.hostname or '').casefold()!='home.treasury.gov'
            or parts.path!='/news-data/press-releases/manifest.json' or parts.query):
        return ''
    try:data=json.loads(content.decode('utf-8-sig',errors='replace') if isinstance(content,bytes) else str(content))
    except (ValueError,TypeError):return ''
    if not isinstance(data,dict) or data.get('category')!='press-releases' or not isinstance(data.get('searchShards'),list):
        return ''
    year=(moment or datetime.now(UTC)).year
    candidates=[]
    for row in data['searchShards']:
        if not isinstance(row,dict):continue
        path=row.get('path')
        if not isinstance(path,str) or not re.fullmatch(r'/news-data/press-releases/search/\d{4}\.json',path):continue
        start=row.get('startYear');end=row.get('endYear')
        if isinstance(start,bool) or not isinstance(start,int):continue
        if isinstance(end,bool) or not isinstance(end,int):end=start
        shard_year=int(path.rsplit('/',1)[-1][:4])
        if start>end or not start<=shard_year<=end or shard_year>year:continue
        candidates.append((shard_year,path))
    if not candidates:return ''
    _,path=max(candidates,key=lambda entry:entry[0])
    url=_canonical_url(path,manifest_url,validate_url)
    target=urllib.parse.urlsplit(url) if url else None
    if (not target or (target.hostname or '').casefold()!='home.treasury.gov'
            or not re.fullmatch(r'/news-data/press-releases/search/\d{4}\.json',target.path)
            or target.query):return ''
    return url


def parse_treasury_press_release_search_index(content,base_url,source,validate_url,moment=None):
    """Parse one bounded Treasury year-index shard into dated original releases."""
    parts=urllib.parse.urlsplit(base_url)
    if ((parts.hostname or '').casefold()!='home.treasury.gov'
            or not re.fullmatch(r'/news-data/press-releases/search/\d{4}\.json',parts.path)):
        raise ValueError('Choose a Treasury press-release search-index shard')
    try:data=json.loads(content.decode('utf-8-sig',errors='replace') if isinstance(content,bytes) else str(content))
    except (ValueError,TypeError):raise ValueError('Treasury returned invalid press-release index JSON') from None
    if not isinstance(data,dict) or data.get('category')!='press-releases' or not isinstance(data.get('items'),list):
        raise ValueError('Treasury search index did not contain press-release records')
    stories=[];undated=missing_title=invalid_link=0
    for row in data['items']:
        if not isinstance(row,dict) or row.get('sectionSlug')!='press-releases':
            invalid_link+=1;continue
        title=_text(row.get('title'),MAX_TITLE)
        if not title:
            missing_title+=1;continue
        stamp,precision=_date_info(row.get('datetime'))
        if stamp is None:
            undated+=1;continue
        url=_canonical_url(row.get('url'),base_url,validate_url)
        target=urllib.parse.urlsplit(url) if url else None
        if (not target or (target.hostname or '').casefold()!='home.treasury.gov'
                or not re.fullmatch(r'/news/press-releases/[A-Za-z0-9_-]+/?',target.path)):
            invalid_link+=1;continue
        item=_story(title,url,stamp.isoformat(),source,'','',validate_url,base_url)
        if item:
            item['source_date_precision']=precision
            stories.append(item)
        else:undated+=1
    items,quality=_finalize(stories,moment,examined=len(data['items']),undated=undated,
                            missing_title=missing_title,invalid_link=invalid_link)
    reported_count=data.get('count')
    if isinstance(reported_count,bool) or not isinstance(reported_count,int) or reported_count<0:
        reported_count=len(data['items'])
    quality['treasury_index_count']=reported_count
    quality['limited']=bool(quality.get('capped') or reported_count>len(items))
    quality['capped']=False
    return items,quality


class _DatedRowHTML(HTMLParser):
    """Capture explicit dates and article links from publisher event-list rows."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.frames=[]
        self.rows=[]
        self.active_rows=[]
        self.anchor=None
        self.date_capture=None

    def handle_starttag(self, tag, attrs):
        tag=tag.lower()
        values={str(k).lower():str(v or "") for k,v in attrs if k}
        classes=set((values.get("class","")+" "+values.get("id","")).split())
        row=None
        if tag=="div" and "row" in classes and "eventlist" not in classes:
            row={"date":"","anchors":[]}
            self.rows.append(row)
            self.active_rows.append(row)
        if tag=="a" and values.get("href"):
            self.anchor={"href":values["href"],"text":[],"label":values.get("aria-label") or values.get("title") or ""}
        if tag=="time":
            self.date_capture={"value":values.get("datetime", ""),"parts":[]}
        if tag not in _VOID_TAGS:
            self.frames.append((tag,row))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag=tag.lower()
        if tag=="a" and self.anchor is not None:
            self.anchor["text"]=_text("".join(self.anchor["text"]),MAX_TITLE) or _text(self.anchor.get("label"),MAX_TITLE)
            for row in self.active_rows:
                row["anchors"].append(self.anchor)
            self.anchor=None
        if tag=="time" and self.date_capture is not None:
            value=_text(self.date_capture["value"] or "".join(self.date_capture["parts"]),100)
            if value:
                for row in self.active_rows:
                    row["date"]=row["date"] or value
            self.date_capture=None
        for index in range(len(self.frames)-1,-1,-1):
            if self.frames[index][0]!=tag:
                continue
            closing=self.frames[index:]
            del self.frames[index:]
            for _,row in reversed(closing):
                if row is not None and row in self.active_rows:
                    self.active_rows.remove(row)
            break

    def handle_data(self,data):
        if self.anchor is not None:self.anchor["text"].append(data)
        if self.date_capture is not None:self.date_capture["parts"].append(data)


def parse_dated_row_page(content,base_url,source,validate_url,moment=None):
    """Parse same-publisher dated event rows such as Federal Reserve releases."""
    parser=_DatedRowHTML()
    parser.feed(content.decode("utf-8-sig",errors="replace") if isinstance(content,bytes) else str(content))
    base_host=(urllib.parse.urlsplit(base_url).hostname or "").casefold()
    stories=[];undated=invalid_link=missing_title=0
    for row in parser.rows:
        usable=[anchor for anchor in row["anchors"] if _usable_newsroom_anchor(anchor,base_url)]
        anchor=usable[0] if usable else None
        if not row["date"]:
            undated+=1;continue
        if not anchor:
            invalid_link+=1;continue
        url=_canonical_url(anchor["href"],base_url,validate_url)
        if not url or (urllib.parse.urlsplit(url).hostname or "").casefold()!=base_host:
            invalid_link+=1;continue
        item=_story(anchor["text"],url,row["date"],source,"", "",validate_url,base_url)
        if item:stories.append(item)
        else:missing_title+=1
    items,quality=_finalize(stories,moment,examined=len(parser.rows),undated=undated,missing_title=missing_title,invalid_link=invalid_link)
    return items,quality


class _DrupalListingArticles(HTMLParser):
    """Capture leaf Drupal article cards inside a listing-page article wrapper."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.frames=[]
        self.hidden=0
        self.title_captures=[]
        self.summary_captures=[]
        self.anchor=None
        self.records=[]

    def handle_starttag(self,tag,attrs):
        tag=tag.lower()
        values={str(key).lower():str(value or "") for key,value in attrs if key}
        if tag in _BLOCKED:
            self.hidden+=1
            return
        if self.hidden:return
        if tag=="article":
            if self.frames:self.frames[-1]["children"]+=1
            self.frames.append({"about":values.get("about",""),"classes":values.get("class",""),
                                "children":0,"titles":[],"dates":[],"summaries":[],"anchors":[]})
        if not self.frames:return
        frame=self.frames[-1]
        classes=values.get("class","")
        if tag in {"h1","h2","h3","h4"} or "schema:name" in values.get("property","") or "field--title" in classes:
            capture={"tag":tag,"text":[]}
            self.title_captures.append((frame,capture));frame["titles"].append(capture)
        if "listing-item__summary" in classes:
            capture={"tag":tag,"text":[]}
            self.summary_captures.append((frame,capture));frame["summaries"].append(capture)
        if tag=="time":
            value=values.get("datetime","").strip()
            if value:frame["dates"].append(value)
        if tag=="a" and values.get("href"):
            self.anchor={"href":values["href"],"text":[]}

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs);self.handle_endtag(tag)

    def handle_endtag(self,tag):
        tag=tag.lower()
        if tag in _BLOCKED and self.hidden:
            self.hidden-=1;return
        if self.hidden or not self.frames:return
        frame=self.frames[-1]
        if tag=="a" and self.anchor is not None:
            self.anchor["text"]=_text("".join(self.anchor["text"]),MAX_TITLE)
            frame["anchors"].append(self.anchor);self.anchor=None
        for captures in (self.title_captures,self.summary_captures):
            for index in range(len(captures)-1,-1,-1):
                capture_frame,capture=captures[index]
                if capture_frame is frame and capture["tag"]==tag:
                    captures.pop(index);break
        if tag!="article":return
        item=self.frames.pop()
        if item["children"] or "listing-item" not in item["classes"].split():return
        titles=[_text("".join(value["text"]),MAX_TITLE) for value in item["titles"]]
        title=next((value for value in titles if len(value)>=8),"")
        if not title:
            title=next((value["text"] for value in item["anchors"] if len(value["text"])>=8),"")
        url=item["about"] or next((value["href"] for value in item["anchors"] if value["text"]==title),"")
        published=next((value for value in item["dates"] if _date(value)),"")
        summaries=[_text("".join(value["text"]),1500) for value in item["summaries"]]
        self.records.append({"title":title,"url":url,"published":published,
                             "summary":next((value for value in summaries if value),"")})

    def handle_data(self,data):
        if self.hidden or not self.frames:return
        frame=self.frames[-1]
        if self.anchor is not None:self.anchor["text"].append(data)
        for capture_frame,capture in self.title_captures:
            if capture_frame is frame:capture["text"].append(data)
        for capture_frame,capture in self.summary_captures:
            if capture_frame is frame:capture["text"].append(data)

def parse_drupal_listing_page(content,base_url,source,validate_url,moment=None):
    """Parse dated story rows from DOE-style Drupal Views listing pages."""
    parser=_DrupalListingArticles()
    parser.feed(content.decode("utf-8-sig",errors="replace") if isinstance(content,bytes) else str(content))
    stories=[];invalid=undated=missing_title=0
    base_host=(urllib.parse.urlsplit(base_url).hostname or "").casefold()
    for card in parser.records:
        if not card["published"]:undated+=1;continue
        if not card["title"]:missing_title+=1;continue
        if not card["url"]:invalid+=1;continue
        item=_story(card["title"],card["url"],card["published"],source,card["summary"],"",validate_url,base_url)
        if item is None or (urllib.parse.urlsplit(item["url"]).hostname or "").casefold()!=base_host:invalid+=1
        else:stories.append(item)
    items,quality=_finalize(stories,moment,examined=len(parser.records),
                            undated=undated,missing_title=missing_title,invalid_link=invalid)
    return items,quality


class _FederalReserveArchiveLinks(HTMLParser):
    """Find only the current-year press-release archive on the Fed index."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
        self.anchor=None

    def handle_starttag(self,tag,attrs):
        if tag.lower()!="a":return
        values={str(k).lower():str(v or "") for k,v in attrs if k}
        if values.get("href"):
            self.anchor={"href":values["href"],"text":[]}

    def handle_endtag(self,tag):
        if tag.lower()=="a" and self.anchor is not None:
            self.links.append({"href":self.anchor["href"],"text":_text("".join(self.anchor["text"]),100)})
            self.anchor=None

    def handle_data(self,data):
        if self.anchor is not None:self.anchor["text"].append(data)


def federal_reserve_current_archive(content,base_url,validate_url,year=None):
    """Resolve the current annual press-release page from the stable Fed index."""
    year=int(year or datetime.now(UTC).year)
    base=urllib.parse.urlsplit(base_url)
    if (base.hostname or "").casefold()!="www.federalreserve.gov" or base.path.rstrip("/")!="/newsevents/pressreleases.htm":
        return ""
    parser=_FederalReserveArchiveLinks()
    parser.feed(content.decode("utf-8-sig",errors="replace") if isinstance(content,bytes) else str(content))
    expected=f"/newsevents/pressreleases/{year}-press.htm"
    for link in parser.links:
        try:
            joined=urllib.parse.urlsplit(urllib.parse.urljoin(base_url,html.unescape(link["href"])))
        except ValueError:
            continue
        if (joined.hostname or "").casefold()!=(base.hostname or "").casefold() or joined.path!=expected:
            continue
        url=_canonical_url(link["href"],base_url,validate_url)
        if url:return url
    return ""


def parse_news_sitemap(content, base_url, source, validate_url, moment=None):
    raw = content if isinstance(content, bytes) else str(content).encode()
    raw = reject_unsafe_xml_declarations(raw, 'Sitemap')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError("The URL is not a readable News sitemap") from error
    local = root.tag.rsplit("}", 1)[-1].lower()
    if local == "sitemapindex":
        children = []
        offsite = 0
        host = urlsplit(base_url).hostname
        for node in root:
            if node.tag.rsplit("}", 1)[-1].lower() != "sitemap":
                continue
            loc = next((child.text for child in node if child.tag.rsplit("}", 1)[-1].lower() == "loc"), "")
            url = _canonical_url(loc, base_url, validate_url)
            if url and urlsplit(url).hostname != host:
                offsite += 1
                continue
            if url and url not in children:
                children.append(url)
        quality = _quality(len(children) + offsite, 0, 0, 0, capped=len(children) > 3)
        quality["offsite_filtered"] = offsite
        return {"items": [], "children": children[:3], "is_index": True, "quality": quality}
    if local != "urlset":
        raise ValueError("Choose a News sitemap URL, not a general XML document")
    stories = []
    examined = 0
    undated = missing_title = invalid_link = 0
    for node in root:
        if node.tag.rsplit("}", 1)[-1].lower() != "url":
            continue
        examined += 1
        loc = title = published = summary = ""
        for child in node:
            local_name = child.tag.rsplit("}", 1)[-1].lower()
            if local_name == "loc" and not loc:
                loc = child.text or ""
        for child in node.iter():
            local_name = child.tag.rsplit("}", 1)[-1].lower()
            if local_name == "title":
                title = child.text or title
            elif local_name in {"publication_date", "datepublished"}:
                published = child.text or published
            elif local_name in {"keywords", "description"}:
                summary = child.text or summary
        if not loc or not _canonical_url(loc, base_url, validate_url):
            invalid_link += 1
            continue
        if not title:
            missing_title += 1
            continue
        if not _date(published):
            undated += 1
            continue
        item = _story(title, loc, published, source, summary, "", validate_url, base_url)
        if item:
            stories.append(item)
    items, quality = _finalize(stories, moment, examined=examined, undated=undated, missing_title=missing_title, invalid_link=invalid_link)
    return {"items": items, "children": [], "is_index": False, "quality": quality}


def parse_article_sitemap(content, base_url, validate_url):
    """Read a regular sitemap as a bounded list of same-host article candidates.

    Sitemap ``lastmod`` is only a discovery hint. Callers must obtain the
    publication date and text from the linked page before saving a news item.
    """
    raw = content if isinstance(content, bytes) else str(content).encode()
    raw = reject_unsafe_xml_declarations(raw, 'Sitemap')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError("The URL is not a readable XML sitemap") from error
    local = root.tag.rsplit("}", 1)[-1].lower()
    base_host = (urllib.parse.urlsplit(base_url).hostname or "").casefold()

    def fields(node):
        return {child.tag.rsplit("}", 1)[-1].lower(): (child.text or "").strip() for child in node}

    invalid = 0
    if local == "sitemapindex":
        candidates = []
        for index, node in enumerate(root):
            if node.tag.rsplit("}", 1)[-1].lower() != "sitemap":
                continue
            value = fields(node)
            url = _canonical_url(value.get("loc", ""), base_url, validate_url)
            if not url or (urllib.parse.urlsplit(url).hostname or "").casefold() != base_host:
                invalid += 1
                continue
            stamp = _date_info(value.get("lastmod", ""))[0]
            candidates.append((stamp or datetime.min.replace(tzinfo=UTC), -index,
                               {"url": url, "lastmod": value.get("lastmod", "")}))
        candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
        children = [row[2] for row in candidates[:3]]
        return {"kind": "index", "items": [], "children": children,
                "quality": _quality(len(candidates) + invalid, len(candidates) + invalid,
                                     len(children), 0, invalid_link=invalid,
                                     capped=len(candidates) > len(children))}
    if local != "urlset":
        raise ValueError("Choose a regular XML sitemap or sitemap index")
    candidates = []
    examined = 0
    for index, node in enumerate(root):
        if node.tag.rsplit("}", 1)[-1].lower() != "url":
            continue
        examined += 1
        value = fields(node)
        url = _canonical_url(value.get("loc", ""), base_url, validate_url)
        if not url or (urllib.parse.urlsplit(url).hostname or "").casefold() != base_host:
            invalid += 1
            continue
        stamp = _date_info(value.get("lastmod", ""))[0]
        candidates.append((stamp or datetime.min.replace(tzinfo=UTC), -index,
                           {"url": url, "lastmod": value.get("lastmod", "")}))
    candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
    article_candidates=[];filtered_path=0
    for row in candidates:
        parts=[part.casefold() for part in urllib.parse.urlsplit(row[2]["url"]).path.split("/") if part]
        year_path=bool(parts and re.fullmatch(r"20\d{2}",parts[0]))
        if (len(parts)>=2 and not set(parts).intersection(_NON_ARTICLE_PATH_SEGMENTS)
                and (parts[0] in _ARTICLE_PATH_HINTS or year_path)):
            article_candidates.append(row)
        else:filtered_path+=1
    selected=[row[2] for row in article_candidates[:MAX_CRAWLED_STORIES]]
    quality = _quality(examined, examined, len(selected), 0, invalid_link=invalid,
                       capped=len(article_candidates) > MAX_CRAWLED_STORIES)
    quality["missing_lastmod"] = sum(not row[2]["lastmod"] for row in candidates)
    quality["filtered_path"] = filtered_path
    return {"kind": "urlset", "items": selected, "children": [], "quality": quality}


def _quality(total, examined, accepted, undated, missing_title=0, invalid_link=0, capped=False):
    return {"total": total, "examined": examined, "accepted": accepted, "invalid_link": invalid_link,
            "undated": undated, "future": 0, "past_event": 0, "missing_title": missing_title,
            "missing_timezone": 0, "updated_only": 0, "capped": capped}


def _finalize(stories, moment=None, examined=None, undated=0, missing_title=0, invalid_link=0):
    moment = moment or datetime.now(UTC)
    unique = {}
    future = 0
    for item in stories:
        stamp = datetime.fromisoformat(item["published_at"])
        if stamp > moment.astimezone(UTC):
            future += 1
            continue
        unique[item["url"]] = item
    ordered = sorted(unique.values(), key=lambda item: item["published_at"], reverse=True)
    capped = len(ordered) > MAX_CRAWLED_STORIES
    result = ordered[:MAX_CRAWLED_STORIES]
    total = examined if examined is not None else len(stories) + undated + missing_title + invalid_link
    examined=total
    quality = _quality(total, examined, len(result), undated, missing_title, invalid_link, capped)
    quality["future"] = future
    return result, quality


_FEDERAL_REGISTER_AI_TITLE = re.compile(
    r"\b(?:ai|artificial intelligence|machine learning|generative ai|large language models?|"
    r"foundation models?|algorithmic|automated decision(?:-making)?)\b", re.I)


def parse_federal_register_api_documents(content,base_url,source,validate_url,moment=None,title_filter=None):
    """Parse dated Federal Register API results while keeping only verified document links."""
    parts=urlsplit(base_url)
    if parts.scheme!='https' or (parts.hostname or '').casefold()!='www.federalregister.gov' or parts.path!='/api/v1/documents.json':
        raise ValueError('Choose the Federal Register documents JSON API endpoint')
    try:data=json.loads(content.decode('utf-8-sig',errors='replace') if isinstance(content,bytes) else str(content))
    except (ValueError,TypeError):raise ValueError('Federal Register API returned invalid JSON') from None
    if not isinstance(data,dict) or not isinstance(data.get('results'),list):
        raise ValueError('Federal Register API response did not include a document list')
    rows=data['results'];stories=[];invalid_link=undated=missing_title=filtered_relevance=0
    for row in rows[:MAX_CRAWLED_STORIES]:
        if not isinstance(row,dict):
            invalid_link+=1;continue
        title=_text(row.get('title',''),MAX_TITLE)
        if title_filter=='ai_policy' and not _FEDERAL_REGISTER_AI_TITLE.search(title):
            filtered_relevance+=1
            continue
        published=_text(row.get('publication_date',''),40)
        document_number=_text(row.get('document_number',''),32)
        target=row.get('html_url','')
        try:
            canonical=_canonical_url(target,base_url,validate_url)
            target_parts=urlsplit(canonical) if canonical else None
        except (ValueError,TypeError):
            canonical='';target_parts=None
        if (not canonical or not target_parts or target_parts.scheme!='https'
                or (target_parts.hostname or '').casefold()!='www.federalregister.gov'):
            invalid_link+=1;continue
        match=re.fullmatch(r'/documents/(\d{4})/(\d{2})/(\d{2})/(\d{4}-\d{5})/[^/]+/?',target_parts.path)
        expected_date=f'{match.group(1)}-{match.group(2)}-{match.group(3)}' if match else ''
        if not match or not document_number or match.group(4)!=document_number or expected_date!=published:
            invalid_link+=1;continue
        if not title:
            missing_title+=1;continue
        if not published:
            undated+=1;continue
        item=_story(title,canonical,published,source,row.get('abstract',''),'',validate_url,base_url)
        if item:stories.append(item)
        else:undated+=1
    items,quality=_finalize(stories,moment,examined=min(len(rows),MAX_CRAWLED_STORIES),
                            undated=undated,missing_title=missing_title,invalid_link=invalid_link)
    query=parse_qs(parts.query)
    page_requested=int((query.get('page') or ['1'])[0]) if (query.get('page') or ['1'])[0].isdigit() else 1
    reported_total=data.get('count') if isinstance(data.get('count'),int) and not isinstance(data.get('count'),bool) else len(rows)
    total_pages=data.get('total_pages') if isinstance(data.get('total_pages'),int) and not isinstance(data.get('total_pages'),bool) else 1
    limited=page_requested<total_pages or reported_total>len(rows)
    quality['limited']=limited
    quality['empty_page']=not bool(items)
    quality['federal_register_api']={'returned':len(rows),'reported_total':reported_total,'total_pages':total_pages,
                                     'page':page_requested,'kept':len(items),
                                     'filtered_relevance':filtered_relevance,
                                     'title_filter':'AI policy terms' if title_filter=='ai_policy' else ''}
    return items,quality


def _press_release_feed_query(url, allow_runtime=False):
    """Validate Folio's narrow, unauthenticated Press Release Feed API route."""
    parts=urlsplit(url)
    if (parts.scheme!="https" or (parts.hostname or "").casefold()!="pressreleasefeed.org"
            or parts.port not in (None,443) or parts.username or parts.password
            or parts.path!="/api/v1/releases" or parts.fragment or len(url)>2000):
        return None
    params=parse_qs(parts.query,keep_blank_values=True)
    allowed={"topic","language","per_page"}
    if allow_runtime:allowed|={"page","since"}
    if set(params)-allowed or any(len(values)!=1 for values in params.values()):
        return None
    topic=(params.get("topic") or [""])[0]
    if (topic not in PRESS_RELEASE_FEED_TOPICS or (params.get("language") or [""])[0]!="en"
            or (params.get("per_page") or [""])[0]!="50"):
        return None
    if "page" in params:
        page=(params["page"] or [""])[0]
        if page not in ("1","2"):
            return None
    if "since" in params:
        stamp,precision=_date_info((params.get("since") or [""])[0])
        if stamp is None or precision!="instant":
            return None
    return topic


def is_press_release_feed_api_url(url):
    """Return whether this is a configured API route, before a runtime cursor is added."""
    return _press_release_feed_query(str(url or ""),allow_runtime=False) is not None


def parse_press_release_feed_api(content,base_url,validate_url,moment=None):
    """Parse free press-release metadata while ignoring API-gated full-text fields.

    The only article destination retained is each response item's original
    ``url``. ``page_url``, ``body_html`` and ``body_text`` are intentionally
    ignored; full article text must come from a separately allowed original
    publisher page through Folio's normal reader.
    """
    topic=_press_release_feed_query(base_url,allow_runtime=True)
    if not topic:
        raise ValueError("Choose the supported Press Release Feed public JSON endpoint")
    try:
        payload=json.loads(content.decode("utf-8-sig",errors="replace") if isinstance(content,bytes) else str(content))
    except (json.JSONDecodeError,TypeError,ValueError):
        raise ValueError("Press Release Feed returned invalid JSON") from None
    if not isinstance(payload,dict) or not isinstance(payload.get("data"),list) or not isinstance(payload.get("meta"),dict):
        raise ValueError("Press Release Feed response did not include dated release metadata")
    meta=payload["meta"]
    reported_total=meta.get("total")
    if isinstance(reported_total,bool) or not isinstance(reported_total,int) or reported_total<0:
        raise ValueError("Press Release Feed response did not include a valid result count")
    query=parse_qs(urlsplit(base_url).query,keep_blank_values=True)
    requested_page=int((query.get("page") or ["1"])[0])
    meta_page=meta.get("page",requested_page)
    if isinstance(meta_page,bool) or not isinstance(meta_page,int) or meta_page!=requested_page:
        raise ValueError("Press Release Feed returned an unexpected page")
    if len(payload["data"])>50:
        raise ValueError("Press Release Feed exceeded Folio's 50-release page limit")
    stories=[];undated=missing_title=invalid_link=0
    for row in payload["data"]:
        if not isinstance(row,dict) or not _PRESS_RELEASE_FEED_ID.fullmatch(str(row.get("id") or "")):
            invalid_link+=1;continue
        title=_text(row.get("title"),MAX_TITLE)
        published=_text(row.get("published_at"),80)
        stamp,precision=_date_info(published)
        publisher=row.get("publisher")
        publisher_name=_text(publisher.get("name"),120) if isinstance(publisher,dict) else ""
        publisher_kind=_text(publisher.get("kind"),24).casefold() if isinstance(publisher,dict) else ""
        if not publisher_name or publisher_kind not in ("brand","wire") or row.get("language")!="en":
            invalid_link+=1;continue
        if precision!="instant" or stamp is None:
            undated+=1;continue
        if len(title)<8:
            missing_title+=1;continue
        # Use only `url`, the source's original-publication URL. `page_url`
        # points to the aggregator's full-text page and must never be scraped
        # as a substitute for the API's separately gated body fields.
        original=row.get("url")
        try:
            original_parts=urlsplit(original) if isinstance(original,str) else None
            original_port=original_parts.port if original_parts else None
        except ValueError:
            original_parts=None;original_port=None
        if (not original_parts or original_parts.scheme!="https" or not original_parts.hostname
                or original_parts.username or original_parts.password or original_port not in (None,443)
                or (original_parts.hostname or "").casefold()=="pressreleasefeed.org"
                or (original_parts.hostname or "").casefold().endswith(".pressreleasefeed.org")):
            invalid_link+=1;continue
        source=f"Press Release Feed · {publisher_name} · {publisher_kind}"
        story=_story(title,original,published,source,row.get("summary",""),"",validate_url,base_url)
        if story:stories.append(story)
        else:invalid_link+=1
    items,quality=_finalize(stories,moment,examined=len(payload["data"]),undated=undated,
                            missing_title=missing_title,invalid_link=invalid_link)
    quality["total"]=max(reported_total,len(payload["data"]))
    quality["limited"]=quality["total"]>len(payload["data"])
    quality["empty_page"]=not bool(items)
    quality["press_release_feed_api"]={
        "topic":topic,"page":requested_page,"returned":len(payload["data"]),
        "reported_total":reported_total,"kept":len(items),
        "full_text_available":bool(meta.get("full_text")),"full_text_used":False,
    }
    return items,quality


def parse_wordpress_api_posts(content,base_url,source,validate_url,moment=None):
    """Read dated, published article bodies from a publisher-advertised WP REST API."""
    parts=urlsplit(base_url)
    if not is_wordpress_content_endpoint(base_url):
        raise ValueError('Choose a publisher WordPress article API endpoint')
    try:
        rows=loads_strict(content.decode('utf-8-sig') if isinstance(content,bytes) else str(content).lstrip('\ufeff'))
    except (ValueError,TypeError):
        raise ValueError('Publisher content API returned invalid JSON') from None
    if not isinstance(rows,list):
        raise ValueError('Publisher content API did not return a post list')
    stories=[];undated=missing_title=invalid_link=unavailable_body=unpublished=0
    from .publisher_reader import Page,extract_article
    api_origin=(parts.scheme.casefold(),(parts.hostname or '').casefold(),parts.port or 443)
    for row in rows[:MAX_CRAWLED_STORIES]:
        if not isinstance(row,dict):
            invalid_link+=1;continue
        if row.get('status') not in (None,'publish'):
            unpublished+=1;continue
        rendered_title=row.get('title',{}).get('rendered','') if isinstance(row.get('title'),dict) else row.get('title','')
        title=_text(re.sub(r'<[^>]*>',' ',html.unescape(str(rendered_title or ''))),MAX_TITLE)
        if len(title)<8:
            missing_title+=1;continue
        raw_url=row.get('link','')
        try:
            canonical=_canonical_url(raw_url,base_url,validate_url)
            target=urlsplit(canonical) if canonical else None
            target_origin=(target.scheme.casefold(),(target.hostname or '').casefold(),target.port or 443) if target else None
        except (ValueError,TypeError):
            canonical='';target=None;target_origin=None
        if not canonical or not target or target.scheme!='https' or target_origin!=api_origin:
            invalid_link+=1;continue
        stamp=row.get('date_gmt') or row.get('date') or ''
        # WordPress names the first value explicitly as GMT, even though its
        # timestamp commonly omits the trailing Z. Do not infer the local zone
        # for the separate `date` field.
        if row.get('date_gmt') and isinstance(stamp,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?',stamp):
            stamp+='Z'
        parsed_date,precision=_date_info(stamp)
        if parsed_date is None:
            undated+=1;continue
        content_value=row.get('content',{})
        rendered_content=content_value.get('rendered','') if isinstance(content_value,dict) else content_value
        content_protected=isinstance(content_value,dict) and content_value.get('protected') is True
        readable={}
        if not content_protected and isinstance(rendered_content,str) and rendered_content.strip():
            fragment=('<html><body><article><h1>'+html.escape(title)+'</h1>'
                      '<div class="article-body">'+rendered_content+'</div></article></body></html>').encode('utf-8')
            readable=extract_article(Page(200,'text/html',canonical,fragment,{}),title)
        article_text=readable.get('text','') if readable.get('status')=='available' else ''
        if len(article_text)<350:
            unavailable_body+=1
            article_text=''
        excerpt_value=row.get('excerpt',{})
        if isinstance(excerpt_value,dict):
            excerpt_html='' if excerpt_value.get('protected') else excerpt_value.get('rendered','')
        else:
            excerpt_html=excerpt_value
        summary=_text(re.sub(r'<[^>]*>',' ',html.unescape(str(excerpt_html or ''))),1500)
        item=_story(title,canonical,parsed_date.isoformat(),source,summary,article_text,
                    validate_url,base_url,article_text_truncated=bool(readable.get('truncated')))
        if item:
            if article_text:item['article_text_source']='publisher_api'
            item['source_date_precision']=precision
            stories.append(item)
        else:invalid_link+=1
    items,quality=_finalize(stories,moment,examined=min(len(rows),MAX_CRAWLED_STORIES),undated=undated,
                            missing_title=missing_title,invalid_link=invalid_link)
    quality['unpublished']=unpublished
    quality['unavailable_body']=unavailable_body
    quality['capped']=len(rows)>MAX_CRAWLED_STORIES
    quality['empty_page']=not bool(items)
    quality['wordpress_api']={'returned':len(rows),'published':max(0,len(rows)-unpublished),
                              'full_text_saved':sum(bool(item.get('article_text')) for item in items),'unavailable_body':unavailable_body,
                              'unpublished':unpublished}
    return items,quality


def parse_json_feed_articles(content,base_url,source,validate_url,moment=None):
    """Save dated article bodies from a publisher's advertised JSON Feed."""
    try:
        data=loads_strict(content.decode('utf-8-sig') if isinstance(content,bytes) else str(content).lstrip('\ufeff'))
    except (ValueError,TypeError):
        raise ValueError('Publisher JSON Feed returned invalid JSON') from None
    if not isinstance(data,dict) or data.get('version') not in (
            'https://jsonfeed.org/version/1','https://jsonfeed.org/version/1.1'):
        raise ValueError('The endpoint did not return a supported JSON Feed document')
    rows=data.get('items')
    if not isinstance(rows,list):
        raise ValueError('Publisher JSON Feed did not contain an items list')
    feed_parts=urlsplit(base_url)
    home=data.get('home_page_url')
    try:
        home_url=_canonical_url(home,base_url,validate_url) if isinstance(home,str) and home.strip() else ''
        home_parts=urlsplit(home_url) if home_url else feed_parts
        feed_origin=(feed_parts.scheme.casefold(),(feed_parts.hostname or '').casefold(),feed_parts.port or 443)
        home_origin=(home_parts.scheme.casefold(),(home_parts.hostname or '').casefold(),home_parts.port or 443)
    except (TypeError,ValueError):
        home_url='';home_parts=feed_parts;feed_origin=home_origin=None
    if not feed_origin or not home_origin or feed_origin!=home_origin:
        raise ValueError('JSON Feed homepage must match the public feed origin')
    stories=[];undated=missing_title=invalid_link=unavailable_body=missing_id=0;seen_ids=set()
    from .publisher_reader import Page,extract_article
    for row in rows[:MAX_CRAWLED_STORIES]:
        if not isinstance(row,dict):
            invalid_link+=1;continue
        identity=row.get('id')
        if not isinstance(identity,str) or not identity.strip() or len(identity)>2000 or identity in seen_ids:
            missing_id+=1;continue
        seen_ids.add(identity)
        title=_text(row.get('title'),MAX_TITLE)
        if len(title)<8:
            missing_title+=1;continue
        raw_url=row.get('url')
        try:
            canonical=_canonical_url(raw_url,base_url,validate_url)
            target=urlsplit(canonical) if canonical else None
            target_origin=(target.scheme.casefold(),(target.hostname or '').casefold(),target.port or 443) if target else None
        except (TypeError,ValueError):
            canonical='';target=None;target_origin=None
        if not canonical or not target or target.scheme!='https' or target_origin!=home_origin:
            invalid_link+=1;continue
        published=row.get('date_published')
        parsed_date,precision=_date_info(published)
        if parsed_date is None:
            undated+=1;continue
        content_html=row.get('content_html')
        content_text=row.get('content_text')
        if isinstance(content_html,str) and content_html.strip():
            body_html=content_html
        elif isinstance(content_text,str) and content_text.strip():
            body_html='<p>'+html.escape(content_text).replace('\r\n','\n').replace('\n','<br>')+'</p>'
        else:
            body_html=''
        readable={}
        readable_text=''
        if body_html:
            fragment=('<html><body><article><h1>'+html.escape(title)+'</h1>'
                      '<div class="article-body">'+body_html+'</div></article></body></html>').encode('utf-8')
            readable=extract_article(Page(200,'text/html',canonical,fragment,{}),title)
            readable_text=_text(readable.get('text',''),MAX_STORED_ARTICLE_CHARS)
        if readable.get('status')!='available' or len(readable_text)<350:
            unavailable_body+=1
            readable_text=''
        summary=_text(row.get('summary',''),1500)
        if not summary and isinstance(content_text,str) and readable.get('status')!='blocked':
            # A short plain-text item is still a feed excerpt, not a verified
            # complete article. Do not reuse text flagged as restricted.
            summary=_text(content_text,1500)
        item=_story(title,canonical,parsed_date.isoformat(),source,summary,readable_text,
                    validate_url,base_url,article_text_truncated=bool(readable.get('truncated')))
        if item:
            if readable_text:item['article_text_source']='publisher_json_feed'
            item['source_date_precision']=precision
            stories.append(item)
        else:invalid_link+=1
    items,quality=_finalize(stories,moment,examined=min(len(rows),MAX_CRAWLED_STORIES),
                            undated=undated,missing_title=missing_title,invalid_link=invalid_link)
    quality['unavailable_body']=unavailable_body
    quality['missing_id']=missing_id
    quality['empty_page']=not bool(items)
    quality['capped']=len(rows)>MAX_CRAWLED_STORIES
    next_url=data.get('next_url')
    if isinstance(next_url,str) and next_url.strip():
        candidate=_canonical_url(next_url,base_url,validate_url)
        next_parts=urlsplit(candidate) if candidate else None
        if next_parts and (next_parts.scheme.casefold(),(next_parts.hostname or '').casefold(),next_parts.port or 443)==feed_origin and candidate!=base_url:
            quality['next_url']=candidate
        else:
            quality['invalid_next_url']=True
    quality['json_feed']={'returned':len(rows),'full_text_saved':sum(bool(item.get('article_text')) for item in items),
                          'unavailable_body':unavailable_body,'missing_id':missing_id}
    return items,quality


def is_wordpress_content_endpoint(value):
    """Recognize a public WordPress article-type route using its advertised REST base."""
    try:
        parts=urlsplit(str(value or ''))
        if parts.scheme!='https' or not parts.hostname:return False
        path_match=re.search(r'(?:^|/)wp-json/wp/v2/([A-Za-z0-9-]+)/?$',parts.path,re.I)
        routes=parse_qs(parts.query,keep_blank_values=True).get('rest_route',[])
        route_match=re.fullmatch(r'/wp/v2/([A-Za-z0-9-]+)/?',routes[0],re.I) if len(routes)==1 else None
        base=(path_match.group(1) if path_match else route_match.group(1) if route_match else '').casefold()
        tokens=set(base.split('-'))
        return bool(tokens.intersection({'post','posts','news','article','articles','story','stories'})) or {'press','release'}.issubset(tokens)
    except (TypeError,ValueError):return False

def is_wordpress_posts_endpoint(value):
    """Compatibility alias for existing integrations; supports safe public content endpoints."""
    return is_wordpress_content_endpoint(value)



def parse_palantir_ir_api(content,source,validate_url,moment=None):
    """Parse Palantir's public investor-release list without inferring a time zone."""
    try:data=loads_strict(content.decode('utf-8-sig') if isinstance(content,bytes) else str(content).lstrip('\ufeff'))
    except (ValueError,TypeError):raise ValueError('Investor release API returned invalid JSON') from None
    rows=data.get('GetPressReleaseListResult') if isinstance(data,dict) else None
    if not isinstance(rows,list):raise ValueError('Investor release API did not return a release list')
    base='https://investors.palantir.com/';today=(moment or datetime.now(UTC)).astimezone(UTC).date()
    stories=[];invalid=undated=future=unavailable_body=0;seen=set()
    from .publisher_reader import Page,extract_article
    for row in rows[:MAX_CRAWLED_STORIES]:
        if not isinstance(row,dict):invalid+=1;continue
        stamp=str(row.get('PressReleaseDate') or '')
        match=re.match(r'^(\d{2}/\d{2}/\d{4})(?:\s|$)',stamp)
        if not match:undated+=1;continue
        try:day=datetime.strptime(match.group(1),'%m/%d/%Y').date()
        except ValueError:undated+=1;continue
        if day>today:future+=1;continue
        target=_canonical_url(row.get('LinkToDetailPage'),base,validate_url)
        if not target or urlsplit(target).hostname!='investors.palantir.com' or target in seen:
            invalid+=1;continue
        summary=re.sub(r'<[^>]*>',' ',str(row.get('ShortBody') or ''))
        body=row.get('Body')
        readable={}
        if isinstance(body,str) and body.strip():
            fragment=('<html><body><article><h1>'+html.escape(str(row.get('Headline') or ''))+'</h1>'
                      '<div class="article-body">'+body+'</div></article></body></html>').encode('utf-8')
            readable=extract_article(Page(200,'text/html',target,fragment,{}),str(row.get('Headline') or ''))
        article_text=readable.get('text','') if readable.get('status')=='available' else ''
        if len(article_text)<350:article_text='';unavailable_body+=1
        item=_story(row.get('Headline'),target,day.isoformat(),source,summary=summary,article_text=article_text,
                    validate_url=validate_url,base_url=base,article_text_truncated=bool(readable.get('truncated')))
        if item and article_text:item['article_text_source']='publisher_api'
        if not item:invalid+=1;continue
        stories.append(item);seen.add(target)
    return {'stories':stories,'quality':{'capped':len(rows)>MAX_CRAWLED_STORIES,'undated':undated,
            'invalid_link':invalid,'future':future,'unavailable_body':unavailable_body}}
