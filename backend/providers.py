"""Bounded, server-side ingestion. Never execute text found in external content."""
import datetime as dt
from zoneinfo import ZoneInfo
import csv
import email.utils
import hashlib
import io
import html
from html.parser import HTMLParser
import ipaddress
import json
import math
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import ssl
import xml.etree.ElementTree as ET
import xml.parsers.expat as expat
from .store import now, UTC, parse_time
from . import corporate_actions, daily_snapshot
from .financials import normalize_companyfacts
from .insider import parse_form4_xml,format_form4_summary
from .event_dates import date_only_event_day, is_date_only_event
from .tracking import TECHMEME_FEED_URL,LAM_PRESS_RSS
from .market_price_feeds import MARKET_BENCHMARKS, PRICE_FEEDS, REFERENCE_SYMBOLS, SECTOR_BENCHMARKS, price_feed
from .alpaca_stream import AlpacaStreamWorker

NEWS_ONLY_FEEDS={
    'https://www.gevernova.com/news/subscribe/all/rss.xml',
    'https://blog.google/innovation-and-ai/technology/ai/rss/',
    'https://about.fb.com/news/feed/',
}
BEA_CALENDAR_URLS=('https://www.bea.gov/news/schedule/','https://www.bea.gov/news/schedule/next-year')
FOMC_CALENDAR_URL='https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'
BLS_CALENDAR_URL='https://www.bls.gov/schedule/news_release/bls.ics'
BLS_CALENDAR_PAGE='https://www.bls.gov/schedule/news_release/'
BLOOM_EVENT_CALENDAR_URL='https://investor.bloomenergy.com/rss/event.aspx'
BROADCOM_EVENT_CALENDAR_URL='https://investors.broadcom.com/rss/events.xml'
AMD_EVENT_CALENDAR_URL='https://ir.amd.com/news-events/ir-calendar'
AMAZON_EVENT_CALENDAR_URL='https://ir.aboutamazon.com/events/default.aspx'
NVIDIA_EVENT_CALENDAR_URL='https://investor.nvidia.com/rss/Event.aspx?LanguageId=1'
MICROSOFT_IR_URL='https://www.microsoft.com/en-us/investor/default?DocType=Current&SortOrder=Date%20Ascending'
PALANTIR_EVENTS_URL='https://investors.palantir.com/events.html'
NEBIUS_EVENT_CALENDAR_URL='https://nebius.com/investor-events'
META_EVENT_CALENDAR_URL='https://investor.atmeta.com/investor-events/default.aspx?ShowEvents=FUTURE'
REDDIT_EVENT_CALENDAR_URL='https://investor.redditinc.com/news-events/investor-events/default.aspx'
TREASURY_YIELD_CURVE_URL='https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month={month}'
TREASURY_YIELD_CSV_URL='https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv'
TREASURY_YIELD_TENORS={'3 mo':'3-month','6 mo':'6-month','1 yr':'1-year','2 yr':'2-year','5 yr':'5-year','10 yr':'10-year','30 yr':'30-year'}
MATERIAL_NEWS_TITLE=re.compile(r'\b(earnings|guidance|acquir\w*|merger|regulat\w*|FDA|CEO|chief executive|resign\w*|appoint\w*|contract|agreement|partnership|orders?\s+(?:for|from)|awarded|selected as|product\s+(?:launch|release|debut)|launch\w*|unveil\w*|introduc\w*|commercial availability|general availability|rolls? out|rollout|production capacity|manufacturing (?:facility|plant|expansion)|data cent(?:er|re) (?:opens?|opening|expansion|capacity)|capacity expansion|factory (?:opens?|opening|expansion)|restatement|material weakness|accounting investigation|cyberattack|data breach|ransomware|recall\w*|clinical (?:trial|results?)|phase\s+(?:[23]|II|III)|trial results|patent (?:infringement|settlement|license)|antitrust|class action|settlement|export (?:ban|restriction)|sanctions|share repurchase|stock buyback|dividend|spin[ -]?off|divest\w*|restructur\w*|layoffs?|workforce reduction|facility closure|cease operations|credit rating|debt refinancing|debt default|covenant breach|impairment charge|impairment of|strategic review|sale of (?:its|the) (?:business|unit|division)|accredited investor offering|convertible notes|tender offer|proxy contest|activist investor)\b',re.I)

def publisher_mentions_instrument(title, summary, instrument):
    """Recognize issuer names or uppercase ticker tokens, never common lowercase words."""
    raw=str(title or '')+' '+str(summary or '')
    haystack=re.sub(r'[^a-z0-9]+',' ',raw.lower()).strip()
    return _publisher_match_normalized(raw,haystack,instrument)

def _publisher_match_normalized(raw,haystack,instrument):
    name=re.sub(r'[^a-z0-9]+',' ',str(instrument.get('name') or '').lower()).strip()
    name_pattern=r'(?<![a-z0-9])'+re.escape(name).replace(r'\ ',r'\s+')+r'(?![a-z0-9])'
    name_match=len(name)>=5 and re.search(name_pattern,haystack) is not None
    ticker=str(instrument.get('symbol') or '')
    ticker_match=len(ticker)>=4 and re.search(r'(?<![A-Za-z0-9])'+re.escape(ticker)+r'(?![A-Za-z0-9])',raw) is not None
    if ticker=='MULL' and ticker_match:
        # MULL is also an English verb, including in all-capital headlines.
        ticker_match=re.search(r'(?:\$MULL\b|\b(?:NASDAQ|NYSE|NYSEARCA)\s*:\s*MULL\b|\(MULL\)|\bMULL\s+(?:ETF|fund|shares|stock)\b)',raw) is not None
    return name_match or ticker_match

def publisher_mentioned_symbols(title,summary,instruments):
    """Match one publisher story against active instruments with one text normalization."""
    raw=str(title or '')+' '+str(summary or '')
    haystack=re.sub(r'[^a-z0-9]+',' ',raw.lower()).strip()
    return [i['symbol'] for i in instruments if i.get('verified') and i.get('status')=='watching'
            and _publisher_match_normalized(raw,haystack,i)]

def material_news_title(title):
    """Notify on company releases likely to change outlook, operations, or plans."""
    return bool(MATERIAL_NEWS_TITLE.search(str(title or '')))

OFFICIAL_NEWSROOM_ALERT_SOURCES={
    'NBIS':'https://nebius.com/newsroom',
    'PLTR':'https://investors.palantir.com/news',
    'MU':'https://www.micron.com/about/press/news',
    'OKLO':'https://oklo.com/newsroom',
    'IONQ':'https://www.ionq.com/news',
}

def official_newsroom_alert_eligible(feed,story,baseline,moment=None):
    """Allow recent material headlines from exact official sources after baseline."""
    if baseline or OFFICIAL_NEWSROOM_ALERT_SOURCES.get(feed.get('symbol'))!=str(feed.get('url') or '').rstrip('/'):
        return False
    if not material_news_title(story.get('title')):return False
    try:
        stamp=parse_time(story.get('published_at'));at=moment or dt.datetime.now(UTC)
        return at-dt.timedelta(hours=48)<=stamp<=at
    except (ValueError,TypeError,AttributeError,OverflowError):return False

def public_url(value):
    value=str(value).strip();u=urllib.parse.urlsplit(value)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):raise ValueError('Use a public HTTPS source URL')
    hostname=u.hostname.lower().rstrip('.')
    if re.fullmatch(r'(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+))*',hostname):  # 127.1, 2130706433, 0x7f.0.0.1: no real domain is all numbers
        try:hostname=socket.inet_ntoa(socket.inet_aton(hostname))
        except OSError:raise ValueError('Use a public HTTPS source URL') from None
        if not ipaddress.ip_address(hostname).is_global:raise ValueError('Private source addresses are not allowed')
    if hostname=='localhost' or hostname.endswith(('.localhost','.local','.internal','.ts.net')):raise ValueError('Source must be a public website')
    try:
        if not ipaddress.ip_address(hostname).is_global:raise ValueError('Private source addresses are not allowed')
    except ValueError as e:
        if 'not allowed' in str(e):raise
    return value

def resolve_public(url):
    url=public_url(url);host=urllib.parse.urlsplit(url).hostname
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):raise ValueError('Source resolves to a private address')
    return url

class _FeedDiscoveryParser(HTMLParser):
    """Collect supported alternate links explicitly advertised by a page."""
    def __init__(self,base_url):
        super().__init__(convert_charrefs=True);self.base_url=base_url;self.items=[];self.seen=set()
    def handle_starttag(self,tag,attrs):
        if tag.lower()!='link' or len(self.items)>=10:return
        values={str(key).lower():str(value or '') for key,value in attrs if key}
        relations=set(values.get('rel','').lower().split())
        media=values.get('type','').split(';',1)[0].strip().lower()
        kind={'application/rss+xml':'RSS','application/atom+xml':'Atom','application/feed+json':'JSON Feed'}.get(media)
        if 'alternate' not in relations or not kind or not values.get('href'):return
        try:url=resolve_public(urllib.parse.urljoin(self.base_url,html.unescape(values['href'])))
        except (ValueError,OSError):return
        if url in self.seen:return
        self.seen.add(url)
        label=re.sub(r'\s+',' ',html.unescape(values.get('title',''))).strip()[:160]
        self.items.append({'url':url,'label':label or f'{kind} feed','format':kind})

def fetch_publisher_source(page_url,robots_cache):
    """Fetch a public source after checking publisher rules at every redirect."""
    from .publisher_reader import REDIRECT_CODES,fetch_page
    current=resolve_public(page_url)
    operation=object()
    for redirect_count in range(4):
        allowed,message=robots_cache.allows(current,fetch_page)
        if not allowed:raise ValueError(message or 'The publisher does not allow this page to be read.')
        allowed,remaining,interval=robots_cache.claim_page_request(current,operation)
        if not allowed:raise ValueError(f'The publisher request spacing is {interval:g} seconds. Try again in about {remaining} seconds.')
        page=fetch_page(current)
        if page.status in REDIRECT_CODES:
            location=(page.headers or {}).get('Location') or (page.headers or {}).get('location')
            if not location or redirect_count==3:raise ValueError('The issuer page redirected too many times.')
            try:current=resolve_public(urllib.parse.urljoin(current,location))
            except (ValueError,TypeError,OSError):raise ValueError('The issuer page redirected to an unsafe address.') from None
            continue
        if page.status in (403,429):
            raise urllib.error.HTTPError(current,page.status,'Publisher denied access',page.headers,None)
        if page.status!=200:raise ValueError(f'The issuer page could not be read (HTTP {page.status}).')
        return current,page
    raise ValueError('The issuer page redirected too many times.')

def discover_feeds(page_url,robots_cache,include_newsroom=False):
    """Read one user-selected public issuer page and return its advertised feeds."""
    current,page=fetch_publisher_source(page_url,robots_cache)
    if page.content_type not in ('text/html','application/xhtml+xml'):
        raise ValueError('The URL did not return an HTML page. Enter a feed URL directly instead.')
    parser=_FeedDiscoveryParser(current)
    content_type=next((value for key,value in (page.headers or {}).items() if str(key).lower()=='content-type'),'')
    charset=re.search(r'\bcharset\s*=\s*["\']?([A-Za-z0-9._-]+)',content_type,re.I)
    encoding=charset.group(1) if charset else 'utf-8-sig'
    try:
        try:document=page.body.decode(encoding,errors='replace')
        except LookupError:document=page.body.decode('utf-8-sig',errors='replace')
        parser.feed(document)
    except Exception as error:
        if isinstance(error,ValueError):raise
        raise ValueError('The issuer page could not be checked for advertised feeds.') from None
    if include_newsroom:
        from .web_news_crawler import parse_newsroom_page
        try:
            stories,quality=parse_newsroom_page(document,current,'Publisher newsroom',public_url)
            host=urllib.parse.urlsplit(current).hostname
            total_before_filter=len(stories)
            micron_index=host=='www.micron.com' and urllib.parse.urlsplit(current).path.rstrip('/')=='/about/press/news'
            stories=[story for story in stories if urllib.parse.urlsplit(story['url']).hostname==host or
                     (micron_index and urllib.parse.urlsplit(story['url']).hostname=='investors.micron.com' and
                      urllib.parse.urlsplit(story['url']).path.startswith('/news/press-release/'))]
            quality['offsite_filtered']=total_before_filter-len(stories)
        except (ValueError,TypeError,OverflowError,RecursionError):
            stories,quality=[],{'error':'The newsroom preview could not be parsed.'}
        return {'feeds':parser.items[:10], 'stories':stories, 'quality':quality}
    return parser.items[:10]

class UnsupportedNewsSitemap(ValueError):
    """A fetched response cannot be used as a News sitemap."""

def discover_json_feed(url,robots_cache,label='Publisher'):
    """Read a publisher JSON Feed using the same checks as scheduled polling."""
    from .web_news_crawler import parse_json_feed_articles
    current,page=fetch_publisher_source(url,robots_cache)
    if page.content_type not in ('application/json','application/feed+json','text/json','text/plain'):
        raise ValueError('The source did not return a JSON Feed.')
    stories,quality=parse_json_feed_articles(page.body,current,label,public_url)
    return {'stories':stories,'quality':quality,'current_url':current}

def discover_wordpress_feed(url,robots_cache,label='Publisher'):
    """Inspect a public WordPress article endpoint with normal access checks."""
    from .web_news_crawler import is_wordpress_content_endpoint,parse_wordpress_api_posts
    if not is_wordpress_content_endpoint(url):
        raise ValueError('Choose a public WordPress article API endpoint.')
    current,page=fetch_publisher_source(url,robots_cache)
    if page.content_type not in ('application/json','text/json','text/plain'):
        raise ValueError('The source did not return WordPress JSON.')
    stories,quality=parse_wordpress_api_posts(page.body,current,label,public_url)
    total_pages=next((v for k,v in (page.headers or {}).items() if str(k).lower()=='x-wp-totalpages'),'')
    try:total_pages=max(0,int(total_pages))
    except (TypeError,ValueError):total_pages=0
    return {'stories':stories,'quality':quality,'current_url':current,'total_pages':total_pages}


def discover_news_sitemap(url,robots_cache,label='Publisher'):
    """Inspect one News sitemap using the same access checks as the collector."""
    from .web_news_crawler import parse_news_sitemap
    current,page=fetch_publisher_source(url,robots_cache)
    if page.content_type not in ('application/xml','text/xml','application/rss+xml','application/xhtml+xml'):
        raise UnsupportedNewsSitemap('The source did not return an XML News sitemap.')
    try:
        parsed=parse_news_sitemap(page.body,current,label,public_url)
    except ValueError as error:
        raise UnsupportedNewsSitemap(str(error)) from error
    host=urllib.parse.urlsplit(current).hostname
    if parsed.get('is_index'):
        parsed['children']=[item for item in parsed['children']
                            if urllib.parse.urlsplit(item).hostname==host and item!=current]
    else:
        stories=parsed['items']
        parsed['items']=[story for story in stories if urllib.parse.urlsplit(story['url']).hostname==host]
        parsed['quality']['offsite_filtered']=len(stories)-len(parsed['items'])
    return current,parsed

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        resolve_public(newurl)
        # Never forward API authorization or contact headers across redirects.
        raise ValueError('Source redirected; configure its final HTTPS URL')

def fetch(url,headers=None,response_info=None):
    resolve_public(url)
    context=ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:pass
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=context))
    req=urllib.request.Request(url,headers={'User-Agent':'FolioPersonalMonitor/0.1',**(headers or {})})
    with opener.open(req,timeout=18) as r:
        data=r.read(12_000_001)
        if len(data)>12_000_000:raise ValueError('Source response is too large')
        if response_info is not None:
            response_info.update(etag=r.headers.get('ETag'),last_modified=r.headers.get('Last-Modified'),
                cache_control=r.headers.get('Cache-Control'),expires=r.headers.get('Expires'))
        return data

FORM4_LEGACY_FAILURE_MESSAGE='SEC transaction XML could not be read; open the original filing. Folio will retry after an hour.'

def form4_failure_message(error):
    """Explain a Form 4 enrichment failure without exposing fetched content."""
    if isinstance(error,urllib.error.HTTPError):
        if error.code==403:
            reason='SEC Archives denied the XML request (HTTP 403). Folio will retry after an hour and will not bypass the denial.'
        elif error.code==429:
            reason='SEC Archives rate-limited the XML request (HTTP 429). Folio will retry after an hour and will not bypass the limit.'
        elif error.code==404:
            reason='SEC Archives did not find the selected XML document (HTTP 404). Folio will retry after an hour.'
        else:
            reason=f'SEC Archives returned HTTP {error.code} for the XML request. Folio will retry after an hour.'
        return reason+' The original filing link remains in the filing record.'
    if isinstance(error,urllib.error.URLError):
        if isinstance(error.reason,(TimeoutError,socket.timeout)):
            return 'The SEC XML request timed out. No structured details were saved; Folio will retry after an hour. The original filing link remains in the filing record.'
        return 'Folio could not connect to the SEC XML document. No structured details were saved; Folio will retry after an hour. The original filing link remains in the filing record.'
    if isinstance(error,(TimeoutError,socket.timeout)):
        return 'The SEC XML request timed out. No structured details were saved; Folio will retry after an hour. The original filing link remains in the filing record.'
    known={
        'SEC Form 4 XML could not be parsed':'SEC returned XML that Folio could not parse. No structured details were saved; this may need parser review. Folio will retry after an hour.',
        'SEC Form 4 XML is empty or exceeds the 2 MB limit':'The SEC XML was empty or exceeded Folio’s 2 MB parsing limit. No structured details were saved; Folio will retry after an hour.',
        'SEC Form 4 XML declarations are not supported':'Folio declined XML containing a document or entity declaration. No structured details were saved; Folio will retry after an hour.',
        'SEC document is not an ownership filing':'The selected SEC XML document was not an ownership filing. Folio will retry after an hour.',
        'SEC Form 4 XML contains no supported transaction rows':'No supported transaction rows were found in the fetched ownership XML. Folio added no structured summary; check the original filing.',
        'No Form 4 XML document was listed':'The SEC filing index did not identify a Form 4 XML document. Folio will retry after an hour.',
        'Source redirected; configure its final HTTPS URL':'The SEC document redirected to another URL. Folio will not follow that redirect automatically; the original filing link remains available.',
        'Source response is too large':'The SEC XML response exceeded Folio’s 12 MB fetch limit. Folio will retry after an hour.',
        'Filing link is not a public SEC Archive document':'The filing URL was outside Folio’s allowed SEC Archive path. Folio did not fetch it.',
    }
    return known.get(str(error),'Folio could not classify the SEC Form 4 detail failure. No structured details were saved; Folio will retry after an hour. The original filing link remains in the filing record.')

def get_json(url,headers=None):return json.loads(fetch(url,headers))

class _FeedText(HTMLParser):
    """Extract readable RSS article text while dropping executable or hidden markup."""
    BLOCK={'address','article','blockquote','br','div','h1','h2','h3','h4','li','p','section','td','tr'}
    def __init__(self,boundary=' '):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.hidden=0;self.boundary=boundary
    def handle_starttag(self,tag,attrs):
        tag=tag.rsplit(':',1)[-1]
        if tag in {'script','style','noscript','svg'}:self.hidden+=1
        elif not self.hidden and tag in self.BLOCK:self.parts.append(self.boundary)
    def handle_endtag(self,tag):
        tag=tag.rsplit(':',1)[-1]
        if tag in {'script','style','noscript','svg'} and self.hidden:self.hidden-=1
        elif not self.hidden and tag in self.BLOCK:self.parts.append(self.boundary)
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)

def _feed_plain_text(value,paragraphs=False,escaped=True):
    parser=_FeedText('\n' if paragraphs else ' ')
    text=str(value or '')
    try:parser.feed(html.unescape(text) if escaped else text)
    except Exception:return ''
    text=' '.join(parser.parts)
    if paragraphs:
        return '\n\n'.join(line for line in (' '.join(part.split()) for part in text.splitlines()) if line)
    return re.sub(r'\s+',' ',text).strip()

class _DescriptionLinks(HTMLParser):
    """Read explicit links from a feed description without following them."""
    def __init__(self):super().__init__(convert_charrefs=True);self.links=[];self.active=None
    def handle_starttag(self,tag,attrs):
        if tag.lower()!='a':return
        href=dict(attrs).get('href','')
        self.links.append([href,'']);self.active=len(self.links)-1
    def handle_data(self,data):
        if self.active is not None:self.links[self.active][1]+=data
    def handle_endtag(self,tag):
        if tag.lower()=='a':self.active=None

def feed_article_text(item,limit=12000):
    """Keep bounded plain text only when a publisher explicitly includes it in RSS/Atom."""
    node=item.find('{http://purl.org/rss/1.0/modules/content/}encoded')
    if node is None:node=item.find('{http://www.w3.org/2005/Atom}content')
    if node is None:return ''
    xhtml=node.get('type')=='xhtml' and len(node)>0
    raw=''.join(ET.tostring(child,encoding='unicode') for child in node) if xhtml else ''.join(node.itertext())
    if not raw.strip():return ''
    text=_feed_plain_text(raw,paragraphs=True,escaped=not xhtml)
    return text[:max(0,min(int(limit),12000))]

def techmeme_original_link(title,description):
    """Use a title-matched publisher link only when it has no query or fragment."""
    if not title or not description:return ''
    parser=_DescriptionLinks()
    try:parser.feed(html.unescape(description))
    except Exception:return ''
    expected=re.sub(r'\s+\([^()]{1,100}\)\s*$','',html.unescape(title)).strip()
    expected=re.sub(r'\s+',' ',expected).casefold()
    for href,label in parser.links:
        try:url=public_url(html.unescape(href))
        except ValueError:continue
        parts=urllib.parse.urlsplit(url)
        host=(parts.hostname or '').lower()
        if parts.query or parts.fragment or host in ('techmeme.com','www.techmeme.com'):continue
        label=re.sub(r'\s+',' ',html.unescape(label)).strip().casefold()
        if label and (label==expected or (len(expected)>=60 and label.startswith(expected))):return url
    return ''

class _IssuerRelease(HTMLParser):
    """Read paragraphs inside an official release, not navigation or scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.depth=0;self.paragraph=0;self.hidden=0;self.parts=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if not self.depth:
            if tag=='article' and 'full-news-article' in attrs.get('class','').split():self.depth=1
            return
        if tag in {'area','base','br','embed','hr','img','input','link','meta','param','source','track','wbr'}:return
        self.depth+=1
        if tag in ('script','style','noscript'):self.hidden+=1
        elif tag=='p' and not self.hidden:self.paragraph+=1;self.parts.append(' ')
    def handle_endtag(self,tag):
        if not self.depth:return
        if tag in ('script','style','noscript') and self.hidden:self.hidden-=1
        elif tag=='p' and self.paragraph and not self.hidden:self.paragraph-=1;self.parts.append(' ')
        self.depth-=1
    def handle_data(self,value):
        if self.depth and self.paragraph and not self.hidden:self.parts.append(value)

def intel_release_excerpt(content):
    parser=_IssuerRelease();parser.feed(content.decode('utf-8',errors='replace'))
    text=re.sub(r'\s+',' ',' '.join(parser.parts)).strip()
    if len(text)<100:raise ValueError('No substantive official release text')
    return text[:5000]

def feed_events(content,symbol,source,base_url='',quality=None):
    # Expat recognizes CDATA and comments correctly, so declaration-like article
    # text stays inert and actual DTDs are rejected before entity expansion.
    if b'\x00' in content:raise ValueError('Unsupported feed encoding')
    guard=expat.ParserCreate()
    def reject_declaration(*args):raise ValueError('Feed declarations are not supported')
    guard.StartDoctypeDeclHandler=reject_declaration
    guard.EntityDeclHandler=reject_declaration
    guard.ExternalEntityRefHandler=reject_declaration
    guard.Parse(content,True)
    root=ET.fromstring(content);items=root.findall('.//item') or root.findall('{http://www.w3.org/2005/Atom}entry');result=[]
    if quality is not None:quality.update(total=len(items),examined=min(len(items),100),capped=len(items)>100)
    for item in items[:100]:
        def txt(tag):return item.findtext(tag) or item.findtext('{http://www.w3.org/2005/Atom}'+tag) or ''
        url=txt('link')
        if not url:
            # Atom entries may list their own API URL or an enclosure before
            # the human-readable article. Select an alternate link and prefer
            # HTML, rather than treating the first link as the story.
            links=item.findall('{http://www.w3.org/2005/Atom}link')
            alternatives=[link for link in links if (link.get('rel') or 'alternate').lower()=='alternate' and link.get('href')]
            alternatives.sort(key=lambda link: 0 if (link.get('type') or '').lower().split(';')[0].strip() in ('','text/html','application/xhtml+xml') else 1)
            for link in alternatives:
                candidate=link.get('href','').strip()
                try:
                    public_url(urllib.parse.urljoin(base_url,candidate) if base_url else candidate)
                except ValueError:
                    continue
                url=candidate
                break
        if not url or not url.strip():continue
        # The FDA's official press feed publishes its own article links with
        # http:// even though the corresponding pages are served over HTTPS.
        # Upgrade only this specific feed's exact FDA host; all other links
        # still pass through the normal public HTTPS validator unchanged.
        if base_url=='https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml':
            parts=urllib.parse.urlsplit(url.strip())
            if parts.scheme=='http' and parts.netloc.lower()=='www.fda.gov':url=urllib.parse.urlunsplit(parts._replace(scheme='https'))
        try:url=public_url(urllib.parse.urljoin(base_url,url) if base_url else url)
        except ValueError:continue
        stamp=txt('pubDate') or txt('published') or txt('updated') or item.findtext('{http://purl.org/dc/elements/1.1/}date') or ''
        try:
            try:date=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
            except ValueError:date=email.utils.parsedate_to_datetime(stamp)
            if date.tzinfo is None:date=date.replace(tzinfo=UTC)
        except (ValueError,TypeError):continue
        title=_feed_plain_text(txt('title'))[:400]
        article_text=feed_article_text(item)
        # Some publishers include a fuller content:encoded or Atom content body,
        # while others provide only a short description. Keep the richest text
        # the feed actually supplies, without fetching article pages or scripts.
        summaries=[]
        for child in item:
            if child.tag.rsplit('}',1)[-1].lower() not in {'description','summary','encoded','content'}:continue
            if child.tag=='{http://www.w3.org/2005/Atom}content' and child.get('type')=='xhtml' and len(child):
                cleaned=' '.join(article_text.split())
            else:
                raw=child.text if child.text is not None else ''.join(child.itertext())
                cleaned=_feed_plain_text(raw)
            if cleaned and cleaned not in summaries:summaries.append(cleaned)
        summary=max(summaries,key=len,default='')[:5000]
        description=txt('description') or txt('summary')
        if base_url==TECHMEME_FEED_URL:
            url=techmeme_original_link(title,description) or url
        publisher=re.sub(r'\s+',' ',(txt('source') or '').strip())[:100]
        source_label=source+(' · '+publisher if publisher and publisher.lower()!=source.lower() else '')
        if not title:continue
        item_event={'id':'feed:'+hashlib.sha256((symbol+url).encode()).hexdigest(),'symbol':symbol,'kind':'company','title':title,'url':url,
                    'published_at':date.astimezone(UTC).isoformat(),'occurs_at':None,'source':source_label,'summary':summary,'article_text':article_text}
        release_id=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get('releaseId',[''])[0]
        if base_url==LAM_PRESS_RSS and date.utcoffset()==dt.timedelta(0) and date.time()==dt.time(0) and release_id.startswith(date.date().isoformat()+'-'):
            item_event['source_date_precision']='day'
        feed_parts=urllib.parse.urlsplit(base_url)
        article_parts=urllib.parse.urlsplit(url)
        if (feed_parts.scheme=='https' and feed_parts.hostname=='www.federalregister.gov'
                and feed_parts.path=='/api/v1/documents.rss'
                and article_parts.scheme=='https' and article_parts.hostname=='www.federalregister.gov'
                and article_parts.path.startswith('/documents/'+date.astimezone(UTC).strftime('%Y/%m/%d')+'/')):
            item_event['source_date_precision']='day'
        result.append(item_event)
    return result

EARNINGS_ANNOUNCEMENT=re.compile(r'\b(?:earnings|quarter(?:ly)? results|financial results|fiscal results)\b',re.I)
EARNINGS_SCHEDULE=re.compile(r'\b(?:to report|will report|to announce|will announce|sets? (?:the )?date|announces? (?:the )?date|scheduled for|schedule(?:d)? (?:its )?(?:earnings|results))\b',re.I)
COMPANY_EVENT_TOPIC=re.compile(r'\b(?:investor day|analyst day|shareholder meeting|annual (?:general )?meeting|developer conference|users? conference|product launch|product release|product debut)\b',re.I)
COMPANY_EVENT_SCHEDULE=re.compile(r'\b(?:will host|will hold|will convene|scheduled for|set for|will take place|to be held|date announced|announces? (?:the )?date|will launch|will release|will unveil|will introduce)\b',re.I)
EVENT_DATES=(
    re.compile(r'\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*(20\d{2})\b',re.I),
    re.compile(r'\b(20\d{2})-(\d{2})-(\d{2})\b'),
)
EVENT_TIME=re.compile(r'\b(?:at\s+)?(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(a\.?m\.?|p\.?m\.?)\s*(ET|EST|EDT|CT|CST|CDT|MT|MST|MDT|PT|PST|PDT|UTC|GMT|Eastern(?:\s+Time)?|Central(?:\s+Time)?|Mountain(?:\s+Time)?|Pacific(?:\s+Time)?)\b',re.I)
EVENT_ZONES={'ET':'America/New_York','EST':'America/New_York','EDT':'America/New_York','EASTERN':'America/New_York','EASTERN TIME':'America/New_York',
 'CT':'America/Chicago','CST':'America/Chicago','CDT':'America/Chicago','CENTRAL':'America/Chicago','CENTRAL TIME':'America/Chicago',
 'MT':'America/Denver','MST':'America/Denver','MDT':'America/Denver','MOUNTAIN':'America/Denver','MOUNTAIN TIME':'America/Denver',
 'PT':'America/Los_Angeles','PST':'America/Los_Angeles','PDT':'America/Los_Angeles','PACIFIC':'America/Los_Angeles','PACIFIC TIME':'America/Los_Angeles','UTC':'UTC','GMT':'UTC'}

# BLS publishes TZID=US-Eastern, which is not an IANA key; unknown names still fail loudly.
ICAL_ZONE_ALIASES={'US-EASTERN':'America/New_York','US-CENTRAL':'America/Chicago','US-MOUNTAIN':'America/Denver','US-PACIFIC':'America/Los_Angeles'}
def ical_zone(name):return ZoneInfo(ICAL_ZONE_ALIASES.get(str(name).upper(),name))

def announced_earnings_event(item,timezone='America/New_York'):
    """Extract only a future, year-specific earnings date explicitly announced by an issuer."""
    title=str(item.get('title') or '')
    summary=str(item.get('summary') or '')
    text=html.unescape(title+'\n'+summary)
    if not EARNINGS_ANNOUNCEMENT.search(title) or not EARNINGS_SCHEDULE.search(text):return None
    published=item.get('published_at')
    try:published_at=dt.datetime.fromisoformat(str(published).replace('Z','+00:00'))
    except (ValueError,TypeError):return None
    if published_at.tzinfo is None:published_at=published_at.replace(tzinfo=UTC)
    local_tz=ZoneInfo(timezone)
    candidates={}
    for matcher in EVENT_DATES:
        for match in matcher.finditer(text):
            try:
                if matcher is EVENT_DATES[0]:event_date=dt.date(int(match.group(3)),dt.datetime.strptime(match.group(1),'%B').month,int(match.group(2)))
                else:event_date=dt.date(int(match.group(1)),int(match.group(2)),int(match.group(3)))
            except ValueError:continue
            if published_at.astimezone(local_tz).date()<event_date<=published_at.astimezone(local_tz).date()+dt.timedelta(days=370):
                candidates.setdefault(event_date,match.end())
    if len(candidates)!=1:return None
    event_date,date_end=next(iter(candidates.items()))
    tail=text[date_end:date_end+100]
    timed=EVENT_TIME.search(tail)
    if timed:
        zone_name=EVENT_ZONES.get(re.sub(r'\s+',' ',timed.group(4)).upper())
        hour=int(timed.group(1))%12+(12 if timed.group(3).lower().startswith('p') else 0)
        minute=int(timed.group(2) or 0)
        if zone_name:
            occurs=dt.datetime.combine(event_date,dt.time(hour,minute),ZoneInfo(zone_name)).astimezone(UTC)
            time_note=f"Scheduled for {timed.group(1)}:{timed.group(2) or '00'} {timed.group(3).replace('.','').upper()} {timed.group(4)} per issuer announcement."
            source=str(item.get('source') or 'Issuer announcement')
        else:
            occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC)
            time_note='The issuer announced the date; no recognized time zone was supplied, so this is shown as date only.'
            source=str(item.get('source') or 'Issuer announcement')+' (date only)'
    else:
        occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC)
        time_note='The issuer announced the date but did not specify an event time.'
        source=str(item.get('source') or 'Issuer announcement')+' (date only)'
    symbol=str(item.get('symbol') or '').upper()
    url=str(item.get('url') or '')
    event_id='earnings:'+hashlib.sha256(f'{symbol}\n{url}\n{event_date.isoformat()}'.encode()).hexdigest()
    return {'id':event_id,'symbol':symbol,'kind':'earnings','title':f"{symbol} · {title[:340]}",'url':url,
            'published_at':published_at.astimezone(UTC).isoformat(),'occurs_at':occurs.isoformat(),'source':source,
            'summary':(summary[:850]+'\n' if summary else '')+time_note+' Automatically added from the issuer announcement; confirm the linked source for updates.'}

def announced_company_event(item,timezone='America/New_York'):
    """Extract a scheduled non-earnings company event only from an explicit, unique future date."""
    title=str(item.get('title') or '')
    summary=str(item.get('summary') or '')
    text=html.unescape(title+'\n'+summary)
    if EARNINGS_ANNOUNCEMENT.search(title) or not COMPANY_EVENT_TOPIC.search(text) or not COMPANY_EVENT_SCHEDULE.search(text):return None
    try:published_at=dt.datetime.fromisoformat(str(item.get('published_at') or '').replace('Z','+00:00'))
    except (ValueError,TypeError):return None
    if published_at.tzinfo is None:published_at=published_at.replace(tzinfo=UTC)
    local_tz=ZoneInfo(timezone);today=published_at.astimezone(local_tz).date();candidates={}
    for matcher in EVENT_DATES:
        for match in matcher.finditer(text):
            try:
                if matcher is EVENT_DATES[0]:event_date=dt.date(int(match.group(3)),dt.datetime.strptime(match.group(1),'%B').month,int(match.group(2)))
                else:event_date=dt.date(int(match.group(1)),int(match.group(2)),int(match.group(3)))
            except ValueError:continue
            if today<event_date<=today+dt.timedelta(days=370):candidates.setdefault(event_date,match.end())
    if len(candidates)!=1:return None
    event_date,date_end=next(iter(candidates.items()));timed=EVENT_TIME.search(text[date_end:date_end+100]);source=str(item.get('source') or 'Issuer announcement')
    if timed:
        zone_name=EVENT_ZONES.get(re.sub(r'\s+',' ',timed.group(4)).upper())
    else:zone_name=None
    if timed and zone_name:
        hour=int(timed.group(1))%12+(12 if timed.group(3).lower().startswith('p') else 0)
        occurs=dt.datetime.combine(event_date,dt.time(hour,int(timed.group(2) or 0)),ZoneInfo(zone_name)).astimezone(UTC)
        time_note=f"Scheduled for {timed.group(1)}:{timed.group(2) or '00'} {timed.group(3).replace('.','').upper()} {timed.group(4)} per issuer announcement."
    else:
        occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC);source+=' (date only)'
        time_note='The issuer announced the event date but did not specify a recognized time and time zone.'
    symbol=str(item.get('symbol') or '').upper();url=str(item.get('url') or '')
    event_id='company-event:'+hashlib.sha256(f'{symbol}\n{url}\n{event_date.isoformat()}'.encode()).hexdigest()
    return {'id':event_id,'symbol':symbol,'kind':'company','title':f"{symbol} · {title[:340]}",'url':url,
            'published_at':published_at.astimezone(UTC).isoformat(),'occurs_at':occurs.isoformat(),'source':source,
            'summary':(summary[:850]+'\n' if summary else '')+time_note+' Automatically added from the issuer announcement; confirm the linked source for updates.'}

def bea_schedule_events(document,moment=None):
    """Extract dated releases from the official BEA schedule table."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>5_000_000:raise ValueError('Schedule response is too large')
    year_match=re.search(r'Year\s+(20\d{2})',document)
    if not year_match:raise ValueError('BEA schedule year was not found')
    year=int(year_match.group(1));t=moment or dt.datetime.now(UTC);start=t-dt.timedelta(days=2);end=t+dt.timedelta(days=370);result=[]
    def plain(value):return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]*>',' ',value))).strip()
    rows=re.findall(r'<tr\b[^>]*>(.*?)</tr\s*>',document,re.I|re.S)
    for row in rows:
        date_cell=re.search(r'<div\b[^>]*class=["\'][^"\']*release-date[^"\']*["\'][^>]*>(.*?)</div>',row,re.I|re.S)
        title_cell=re.search(r'<td\b[^>]*class=["\'][^"\']*release-title[^"\']*["\'][^>]*>(.*?)</td>',row,re.I|re.S)
        if not date_cell or not title_cell:continue
        time_cell=re.search(r'<small\b[^>]*>(.*?)</small>',row,re.I|re.S)
        date_text=plain(date_cell.group(1));time_text=plain(time_cell.group(1)) if time_cell else ''
        title=plain(title_cell.group(1))
        if not title or not time_text:continue
        try:
            day=dt.datetime.strptime(f'{date_text} {year}','%B %d %Y').date()
            local=dt.datetime.combine(day,dt.datetime.strptime(time_text,'%I:%M %p').time()).replace(tzinfo=ZoneInfo('America/New_York'))
            when=local.astimezone(UTC)
        except (ValueError,OverflowError):continue
        if not start<=when<=end:continue
        ident=hashlib.sha256((day.isoformat()+'|'+time_text+'|'+title).encode()).hexdigest()
        result.append({'id':'macro:bea:'+ident,'symbol':'MACRO','kind':'macro','title':title,
                       'url':BEA_CALENDAR_URLS[0],'published_at':now(),'occurs_at':when.isoformat(),
                       'source':'BEA Release Schedule','summary':f'Scheduled U.S. economic data release at {time_text} Eastern. The date is source-published and may be revised; it is not a market forecast.'})
    return result

def fomc_schedule_events(document,moment=None):
    """Extract future two-day FOMC meeting dates from the Federal Reserve page."""
    if isinstance(document,bytes):document=document.decode('utf-8-sig','replace')
    if len(document)>5_000_000:raise ValueError('FOMC schedule response is too large')
    t=moment or dt.datetime.now(UTC);start=t-dt.timedelta(days=2);end=t+dt.timedelta(days=730);result=[]
    def plain(value):return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]*>',' ',value))).strip()
    # The Fed page's panels contain nested markup, so split on its explicit year headings.
    headings=list(re.finditer(r'<a\b[^>]*>\s*(20\d{2})\b.*?</a>',document,re.I|re.S))
    if not headings:raise ValueError('FOMC schedule years were not found')
    months={name[:3].lower():index for index,name in enumerate(('January','February','March','April','May','June','July','August','September','October','November','December'),1)}
    for index,heading in enumerate(headings):
        year=int(heading.group(1));limit=headings[index+1].start() if index+1<len(headings) else len(document)
        section=document[heading.end():limit]
        month_cells=re.findall(r'class=["\'][^"\']*fomc-meeting__month[^"\']*["\'][^>]*>(.*?)</div>',section,re.I|re.S)
        date_cells=re.findall(r'class=["\'][^"\']*fomc-meeting__date[^"\']*["\'][^>]*>(.*?)</div>',section,re.I|re.S)
        for month_html,date_html in zip(month_cells,date_cells):
            names=[months.get(name.strip()[:3].lower()) for name in plain(month_html).split('/')]  # "Jan/Feb" when a meeting crosses months
            month=names[0] if names and None not in names else None;date_text=plain(date_html).strip('* ')
            match=re.fullmatch(r'(\d{1,2})\s*[-–]\s*(\d{1,2})',date_text)
            if not month or not match:continue
            first,last=map(int,match.groups())
            if last<first and len(names)<2:continue  # only a two-month cell (Jan/Feb) can end in the next month
            try:
                day=dt.date(year,month,first);end_day=dt.date(year+(month==12 and last<first),month%12+1 if last<first else month,last)
                # A date-only marker anchors all-day reminders. UI and alert copy
                # state that the official schedule does not specify the release time.
                when=dt.datetime.combine(day,dt.time(),tzinfo=ZoneInfo('America/New_York')).astimezone(UTC)
            except (ValueError,OverflowError):continue
            if not start<=when<=end:continue
            title=f'FOMC meeting · {day.strftime("%B")} {day.day}–{end_day.strftime("%B ") if end_day.month!=day.month else ""}{end_day.day}, {end_day.year}'
            ident=hashlib.sha256((day.isoformat()+'|'+end_day.isoformat()).encode()).hexdigest()
            result.append({'id':'macro:fomc:'+ident,'symbol':'MACRO','kind':'macro','title':title,
                           'url':FOMC_CALENDAR_URL,'published_at':now(),'occurs_at':when.isoformat(),
                           'source':'Federal Reserve FOMC Calendar','summary':'Scheduled two-day Federal Open Market Committee meeting. The source provides the meeting dates but does not specify the policy announcement time; check the official calendar for updates. This is a date reminder, not a rate forecast.'})
    return result

def bls_schedule_events(document,moment=None):
    """Read upcoming official BLS releases from its published iCalendar subscription."""
    if isinstance(document,bytes):document=document.decode('utf-8-sig','replace')
    if len(document)>12_000_000:raise ValueError('BLS calendar response is too large')
    raw_lines=document.replace('\r\n','\n').replace('\r','\n').split('\n');lines=[]
    for line in raw_lines:
        if line.startswith((' ','\t')) and lines:lines[-1]+=line[1:]
        else:lines.append(line)
    t=moment or dt.datetime.now(UTC);start=t-dt.timedelta(days=2);end=t+dt.timedelta(days=370);result=[];current=None
    def unescape(value):
        return re.sub(r'\\([nN,;\\])',lambda m:{'n':'\n','N':'\n',',':',',';':';','\\':'\\'}[m.group(1)],value)
    def property_value(line):
        name,sep,value=line.partition(':')
        if not sep:return '',{},''
        chunks=name.split(';');params={}
        for chunk in chunks[1:]:
            key,equals,param=chunk.partition('=')
            if equals:params[key.upper()]=param.strip('"')
        return chunks[0].upper(),params,value
    def scheduled_time(value,params):
        if params.get('VALUE','').upper()=='DATE' or re.fullmatch(r'\d{8}',value):
            day=dt.datetime.strptime(value[:8],'%Y%m%d').date()
            return dt.datetime.combine(day,dt.time.min,ZoneInfo('America/New_York')),True
        match=re.fullmatch(r'(\d{8})T(\d{6})(Z)?',value)
        if not match:raise ValueError('Unsupported BLS event date')
        day=dt.datetime.strptime(match.group(1)+match.group(2),'%Y%m%d%H%M%S')
        if match.group(3):return day.replace(tzinfo=UTC),False
        zone=params.get('TZID','America/New_York')
        try:tz=ical_zone(zone)
        except Exception:raise ValueError('Unsupported BLS time zone')
        return day.replace(tzinfo=tz),False
    def finish(props):
        starts=props.get('DTSTART')
        if not starts:return
        occurs,date_only=scheduled_time(*starts)
        utc=occurs.astimezone(UTC)
        if not start<=utc<=end:return
        title=unescape(props.get('SUMMARY',('',{}))[0]).strip()[:400]
        if not title:return
        raw_url=unescape(props.get('URL',('',{}))[0]).strip()
        try:url=public_url(raw_url) if raw_url else BLS_CALENDAR_PAGE
        except ValueError:url=BLS_CALENDAR_PAGE
        details=unescape(props.get('DESCRIPTION',('',{}))[0]).strip()
        summary=_feed_plain_text(details)[:1500] if details else ''
        if not summary:summary='Scheduled U.S. Bureau of Labor Statistics release. The calendar date is source-published and may be revised; it is not a market forecast.'
        uid=unescape(props.get('UID',('',{}))[0]).strip()
        identity='|'.join((uid,utc.isoformat(),title))
        ident=hashlib.sha256(identity.encode()).hexdigest()
        source='BLS Economic Release Calendar'+(' (date only)' if date_only else '')
        result.append({'id':'macro:bls:'+ident,'symbol':'MACRO','kind':'macro','title':title,'url':url,
                       'published_at':now(),'occurs_at':utc.isoformat(),'source':source,
                       'summary':summary+' Source: official BLS release calendar. Dates can be revised; consult the linked schedule.'})
    for line in lines:
        if line.strip().upper()=='BEGIN:VEVENT':current={}
        elif line.strip().upper()=='END:VEVENT':
            if current is not None:
                try:finish(current)
                except (ValueError,OverflowError):pass
            current=None
        elif current is not None:
            key,params,value=property_value(line)
            if key in {'DTSTART','SUMMARY','DESCRIPTION','URL','UID'} and key not in current:current[key]=(value,params)
    return result

def bloom_energy_calendar_events(document,timezone='America/New_York',moment=None):
    """Read explicitly dated entries from Bloom Energy's official event RSS feed."""
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date();result=[]
    for item in feed_events(document,'BE','Bloom Energy Event Calendar'):
        match=re.match(r'^\s*(\d{1,2})/(\d{1,2})/(20\d{2})\s*:\s*(.+)$',item['title'])
        if not match:continue
        try:event_date=dt.date(int(match.group(3)),int(match.group(1)),int(match.group(2)))
        except ValueError:continue
        if not today<=event_date<=today+dt.timedelta(days=370):continue
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(match.group(4)) else 'company'
        occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC)
        ident=hashlib.sha256(f"BE|{item['url']}|{event_date.isoformat()}".encode()).hexdigest()
        result.append({'id':'issuer-calendar:BE:'+ident,'symbol':'BE','kind':kind,
                       'title':f"BE · {match.group(4)[:340]}",'url':item['url'],'published_at':item['published_at'],
                       'occurs_at':occurs.isoformat(),'source':'Bloom Energy Event Calendar (date only)',
                       'summary':(item.get('summary') or '')+' Official issuer event-calendar date; no exact event time is supplied in this feed.'})
    return result

def broadcom_calendar_events(document,timezone='America/New_York',moment=None):
    """Read timed future events explicitly listed in Broadcom's official RSS calendar."""
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date();result=[]
    prefix=re.compile(r'^\s*(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*(20\d{2})\s+(\d{1,2}):(\d{2})\s*(AM|PM)\s*(EST|EDT|ET)\s*:\s*(.+)$',re.I)
    for item in feed_events(document,'AVGO','Broadcom Investor Relations Event Calendar'):
        match=prefix.match(item['title'])
        if not match:continue
        try:
            event_date=dt.date(int(match.group(3)),dt.datetime.strptime(match.group(1),'%B').month,int(match.group(2)))
            hour=int(match.group(4))%12+(12 if match.group(6).upper()=='PM' else 0)
            local=dt.datetime.combine(event_date,dt.time(hour,int(match.group(5))),ZoneInfo('America/New_York'))
        except (ValueError,OverflowError):continue
        if not today<=event_date<=today+dt.timedelta(days=370):continue
        title=match.group(8).strip()[:360]
        occurs=local.astimezone(UTC)
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(title) else 'company'
        ident=hashlib.sha256(f"AVGO|{item['url']}|{occurs.isoformat()}".encode()).hexdigest()
        result.append({'id':'issuer-calendar:AVGO:'+ident,'symbol':'AVGO','kind':kind,
                       'title':f'AVGO · {title}','url':item['url'],'published_at':now(),
                       'occurs_at':occurs.isoformat(),'source':'Broadcom Investor Relations Event Calendar',
                       'summary':f"Scheduled for {local.strftime('%B %d, %Y at %I:%M %p ET').replace(' 0',' ')} per Broadcom's official event calendar. Check the source for schedule changes."})
    return result

def nvidia_calendar_events(document,timezone='America/New_York',moment=None):
    """Read dated future events from NVIDIA's official Investor Relations RSS feed."""
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date();result=[]
    prefix=re.compile(r'^\s*(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*(20\d{2})\s+(\d{1,2}):(\d{2})\s*(AM|PM)\s*(PST|PDT|PT|EST|EDT|ET)\s*:?\s*(.*)$',re.I)
    zones={'PST':'America/Los_Angeles','PDT':'America/Los_Angeles','PT':'America/Los_Angeles',
           'EST':'America/New_York','EDT':'America/New_York','ET':'America/New_York'}
    for item in feed_events(document,'NVDA','NVIDIA Investor Relations Event Calendar'):
        if urllib.parse.urlsplit(item['url']).hostname!='investor.nvidia.com':continue
        match=prefix.match(item['title'])
        if not match:continue
        try:
            event_date=dt.date(int(match.group(3)),dt.datetime.strptime(match.group(1),'%B').month,int(match.group(2)))
            hour=int(match.group(4))%12+(12 if match.group(6).upper()=='PM' else 0)
            local=dt.datetime.combine(event_date,dt.time(hour,int(match.group(5))),ZoneInfo(zones[match.group(7).upper()]))
        except (ValueError,OverflowError):continue
        if not today<=event_date<=today+dt.timedelta(days=370):continue
        title=match.group(8).strip()[:360] or item['title'][:360]
        occurs=local.astimezone(UTC)
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(title) else 'company'
        ident=hashlib.sha256(f"NVDA|{item['url']}|{occurs.isoformat()}".encode()).hexdigest()
        result.append({'id':'issuer-calendar:NVDA:'+ident,'symbol':'NVDA','kind':kind,
                       'title':f'NVDA · {title}','url':item['url'],'published_at':item['published_at'],
                       'occurs_at':occurs.isoformat(),'source':'NVIDIA Investor Relations Event Calendar',
                       'summary':f"Scheduled for {local.strftime('%B %d, %Y at %I:%M %p %Z').replace(' 0',' ')} per NVIDIA's official event calendar. Check the source for schedule changes."})
    return result

def microsoft_earnings_calendar_events(document,timezone='America/New_York',moment=None):
    """Read Microsoft's explicitly labeled upcoming earnings date from its IR page."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>8_000_000:raise ValueError('Microsoft investor page is too large')
    text=_feed_plain_text(document)
    match=re.search(r'\b((?:Upcoming\s+)?Microsoft\s+FY\d{2}\s+Q\d\s+Earnings)\b.{0,220}?\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*(20\d{2})\b',text,re.I)
    if not match:
        if re.search(r'\b(?:Upcoming\s+)?Microsoft\s+FY\d{2}\s+Q\d\s+Earnings\b',text,re.I):return []
        raise ValueError('Microsoft investor page did not contain its labeled upcoming earnings date')
    try:event_date=dt.date(int(match.group(4)),dt.datetime.strptime(match.group(2),'%B').month,int(match.group(3)))
    except ValueError as error:raise ValueError('Microsoft investor page contained an invalid earnings date') from error
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date()
    if not today<=event_date<=today+dt.timedelta(days=370):return []
    occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC)
    ident=hashlib.sha256(f"MSFT|{match.group(1)}|{event_date.isoformat()}".encode()).hexdigest()
    return [{'id':'issuer-calendar:MSFT:'+ident,'symbol':'MSFT','kind':'earnings',
             'title':f"MSFT · {match.group(1)}",'url':MICROSOFT_IR_URL,'published_at':now(),
             'occurs_at':occurs.isoformat(),'source':'Microsoft Investor Relations Calendar (date only)',
             'summary':f"Microsoft lists {match.group(1)} for {event_date.strftime('%B %d, %Y')}. The investor page does not provide an event time here; check the official source for updates."}]

def palantir_calendar_events(document,timezone='America/New_York',moment=None):
    """Read date-only earnings and company events from Palantir's official IR page."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>8_000_000:raise ValueError('Palantir event page is too large')
    entries=re.findall(r'<p[^>]*class=["\'][^"\']*\breport-date\b[^"\']*["\'][^>]*>(.*?)</p>\s*<p[^>]*class=["\'][^"\']*\breport-name\b[^"\']*["\'][^>]*>(.*?)</p>',document,re.I|re.S)
    if not entries and not re.search(r'\bEvents\b',_feed_plain_text(document),re.I):
        raise ValueError('Palantir investor page did not contain its Events section')
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date();result=[]
    for raw_date,raw_title in entries:
        label=_feed_plain_text(html.unescape(raw_date)).strip()
        title=_feed_plain_text(html.unescape(raw_title)).strip()
        match=re.fullmatch(r'(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{2})',label)
        if not match or not title:continue
        try:event_date=dt.date(2000+int(match.group(3)),int(match.group(1)),int(match.group(2)))
        except ValueError:continue
        if not today<=event_date<=today+dt.timedelta(days=370):continue
        occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC)
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(title) else 'company'
        ident=hashlib.sha256(f"PLTR|{title}|{event_date.isoformat()}".encode()).hexdigest()
        result.append({'id':'issuer-calendar:PLTR:'+ident,'symbol':'PLTR','kind':kind,
                       'title':f'PLTR · {title[:340]}','url':PALANTIR_EVENTS_URL,'published_at':now(),
                       'occurs_at':occurs.isoformat(),'source':'Palantir Investor Relations Events (date only)',
                       'summary':f"Palantir lists {title[:220]} for {event_date.strftime('%B %d, %Y')}. The official Events page does not provide an event time here; check the source for schedule changes."})
    return result

def nebius_calendar_events(document,timezone='America/New_York',moment=None):
    """Read explicitly dated and timed events from Nebius's official investor page."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>8_000_000:raise ValueError('Nebius investor events page is too large')
    upcoming=re.search(r'\bUpcoming\s+Events\b',document,re.I)
    if not upcoming:raise ValueError('Nebius investor page did not contain its Upcoming Events section')
    past=re.search(r'\bPast\s+Events\b',document[upcoming.end():],re.I)
    if not past:raise ValueError('Nebius investor page did not contain the end of its Upcoming Events section')
    section=document[upcoming.end():upcoming.end()+past.start()]
    section_text=_feed_plain_text(section)
    empty=bool(re.search(r'\bno\s+upcoming\s+events\b|\bstay\s+tuned\s+for\s+upcoming\s+events\b',section_text,re.I))
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date()
    date_pattern=re.compile(r'\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*(20\d{2})\b',re.I)
    time_pattern=re.compile(r'\b(\d{1,2})(?::(\d{2}))?\s*(AM|PM)\s*\(([A-Z]{3,4})\)',re.I)
    result=[];found_links=False;parsed_records=0
    for anchor in re.finditer(r'<a\b[^>]*href\s*=\s*(["\'])(.*?)\1[^>]*>(.*?)</a\s*>',section,re.I|re.S):
        absolute=urllib.parse.urljoin(NEBIUS_EVENT_CALENDAR_URL,html.unescape(anchor.group(2)))
        try:absolute=public_url(absolute)
        except ValueError:continue
        parsed=urllib.parse.urlsplit(absolute)
        if parsed.hostname!='nebius.com' or not parsed.path.lower().startswith('/investor-events/'):continue
        found_links=True
        item_text=_feed_plain_text(html.unescape(anchor.group(3)))
        date_match=date_pattern.search(item_text)
        if not date_match:continue
        parsed_records+=1
        title=item_text[:date_match.start()].strip()
        title=re.sub(r'^For\s+Investors\s*','',title,flags=re.I).strip(' ·|–—-')[:340]
        if not title:continue
        try:event_date=dt.date(int(date_match.group(3)),dt.datetime.strptime(date_match.group(1),'%B').month,int(date_match.group(2)))
        except ValueError:continue
        if not today<=event_date<=today+dt.timedelta(days=370):continue
        time_candidates=[]
        for match in time_pattern.finditer(item_text[date_match.end():]):
            zone=re.sub(r'\s+',' ',match.group(4)).upper()
            zone_name=EVENT_ZONES.get(zone)
            if zone_name:time_candidates.append((match,zone,zone_name))
        chosen=next((item for item in time_candidates if item[1] in {'ET','EST','EDT'}),time_candidates[0] if time_candidates else None)
        if chosen:
            match,zone,zone_name=chosen
            hour=int(match.group(1))%12+(12 if match.group(3).upper()=='PM' else 0)
            minute=int(match.group(2) or 0)
            local=dt.datetime.combine(event_date,dt.time(hour,minute),ZoneInfo(zone_name))
            occurs=local.astimezone(UTC)
            timing=f"Scheduled for {local.strftime('%B %d, %Y at %I:%M %p %Z').replace(' 0',' ')} per Nebius Investor Relations."
        else:
            local=dt.datetime.combine(event_date,dt.time(12),local_tz)
            occurs=local.astimezone(UTC)
            timing='Nebius Investor Relations supplied the event date but no recognized time and time zone; shown as date only.'
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(title) else 'company'
        ident=hashlib.sha256(f"NBIS|{absolute}|{occurs.isoformat()}".encode()).hexdigest()
        result.append({'id':'issuer-calendar:NBIS:'+ident,'symbol':'NBIS','kind':kind,
                       'title':f'NBIS · {title}','url':absolute,'published_at':now(),'occurs_at':occurs.isoformat(),
                       'source':'Nebius Investor Relations Event Calendar',
                       'summary':f"{timing} The date and time come from Nebius's official investor events page; check the original page for schedule changes."})
    if not result and parsed_records==0 and empty and not found_links:return []
    if not result and parsed_records==0:raise ValueError('Nebius investor events page contained entries that Folio could not validate as dated records')
    return result

def meta_calendar_events(document,timezone='America/New_York',moment=None):
    """Read future Meta events only when the official page supplies a full date."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>8_000_000:raise ValueError('Meta investor events page is too large')
    page_text=_feed_plain_text(document)
    if not re.search(r'\bUpcoming\s+Events\b',page_text,re.I):
        raise ValueError('Meta investor page did not contain its Upcoming Events section')
    empty_page=bool(re.search(r'\bStay\s+tuned\s+for\s+upcoming\s+events\b',page_text,re.I))
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date();result=[];parsed_records=0;found_event_links=False
    date_pattern=re.compile(r'\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{1,2}),\s*(20\d{2})\b',re.I)
    for anchor in re.finditer(r'<a\b[^>]*href\s*=\s*(["\'])(.*?)\1[^>]*>(.*?)</a\s*>',document,re.I|re.S):
        raw_href=html.unescape(anchor.group(2))
        absolute=urllib.parse.urljoin(META_EVENT_CALENDAR_URL,raw_href)
        try:absolute=public_url(absolute)
        except ValueError:continue
        parsed=urllib.parse.urlsplit(absolute)
        if parsed.hostname!='investor.atmeta.com' or '/investor-events/event-details/' not in parsed.path.lower():continue
        found_event_links=True
        title=_feed_plain_text(html.unescape(anchor.group(3)))[:340]
        if not title:continue
        start=max(0,anchor.start()-900);end=min(len(document),anchor.end()+900)
        context=_feed_plain_text(document[start:end])
        dates=list(date_pattern.finditer(context));unique_dates={match.group(0).lower():match for match in dates}
        if len(unique_dates)!=1:continue
        date_match=next(iter(unique_dates.values()))
        try:month=dt.datetime.strptime(date_match.group(1)[:3].title(),'%b').month
        except ValueError:continue
        try:event_date=dt.date(int(date_match.group(3)),month,int(date_match.group(2)))
        except ValueError:continue
        parsed_records+=1
        if not today<=event_date<=today+dt.timedelta(days=370):continue
        time_match=EVENT_TIME.search(context[date_match.end():date_match.end()+150])
        if time_match:
            zone_name=EVENT_ZONES.get(re.sub(r'\s+',' ',time_match.group(4)).upper())
        else:zone_name=None
        if time_match and zone_name:
            hour=int(time_match.group(1))%12+(12 if time_match.group(3).lower().startswith('p') else 0)
            occurs=dt.datetime.combine(event_date,dt.time(hour,int(time_match.group(2) or 0)),ZoneInfo(zone_name)).astimezone(UTC)
            timing=f"Scheduled for {time_match.group(1)}:{time_match.group(2) or '00'} {time_match.group(3).replace('.','').upper()} {time_match.group(4)} per Meta Investor Relations."
        else:
            occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC)
            timing='Meta Investor Relations supplied a date but no recognized event time and time zone; shown as date only.'
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(title) else 'company'
        ident=hashlib.sha256(f"META|{absolute}|{event_date.isoformat()}".encode()).hexdigest()
        result.append({'id':'issuer-calendar:META:'+ident,'symbol':'META','kind':kind,
                       'title':f'META · {title}','url':absolute,'published_at':now(),
                       'occurs_at':occurs.isoformat(),'source':'Meta Investor Relations Events',
                       'summary':f"{timing} The date and event title come from Meta's official investor calendar; check the source for schedule changes."})
    if parsed_records==0 and not result and empty_page and not found_event_links:return []
    if parsed_records==0 and not result:
        raise ValueError('Meta investor events page contained entries that Folio could not validate as dated event records')
    return result

def reddit_calendar_events(document,timezone='America/New_York',moment=None):
    """Read dated RDDT event details from Reddit's official upcoming-events section."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>8_000_000:raise ValueError('Reddit investor events page is too large')
    upcoming=re.search(r'\bUpcoming\s+Events\b',document,re.I)
    if not upcoming:raise ValueError('Reddit investor page did not contain its Upcoming Events section')
    past=re.search(r'\bPast\s+Events\b',document[upcoming.end():],re.I)
    if not past:raise ValueError('Reddit investor page did not contain the end of its Upcoming Events section')
    section=document[upcoming.end():upcoming.end()+past.start()]
    section_text=_feed_plain_text(section)
    empty_section=bool(re.search(r'\bNo\s+events\s+available\s+right\s+now\b',section_text,re.I))
    t=moment or dt.datetime.now(UTC);local_tz=ZoneInfo(timezone);today=t.astimezone(local_tz).date();result=[];parsed_records=0;found_event_links=False
    date_pattern=re.compile(r'\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{1,2}),\s*(20\d{2})\b',re.I)
    for anchor in re.finditer(r'<a\b[^>]*href\s*=\s*(["\'])(.*?)\1[^>]*>(.*?)</a\s*>',section,re.I|re.S):
        absolute=urllib.parse.urljoin(REDDIT_EVENT_CALENDAR_URL,html.unescape(anchor.group(2)))
        try:absolute=public_url(absolute)
        except ValueError:continue
        parsed=urllib.parse.urlsplit(absolute)
        if parsed.hostname!='investor.redditinc.com' or '/news-events/investor-events/event-details/' not in parsed.path.lower():continue
        found_event_links=True
        title=_feed_plain_text(html.unescape(anchor.group(3)))[:340]
        if len(title)<6:continue
        start=max(upcoming.end(),anchor.start()-650);end=min(len(document),upcoming.end()+past.start(),anchor.end()+650)
        context=_feed_plain_text(document[start:end]);dates=list(date_pattern.finditer(context));unique_dates={match.group(0).lower():match for match in dates}
        if len(unique_dates)!=1:continue
        date_match=next(iter(unique_dates.values()))
        try:month=dt.datetime.strptime(date_match.group(1)[:3].title(),'%b').month
        except ValueError:continue
        try:event_date=dt.date(int(date_match.group(3)),month,int(date_match.group(2)))
        except ValueError:continue
        parsed_records+=1
        if not today<=event_date<=today+dt.timedelta(days=370):continue
        time_match=EVENT_TIME.search(context[date_match.end():date_match.end()+160]);zone_name=EVENT_ZONES.get(re.sub(r'\s+',' ',time_match.group(4)).upper()) if time_match else None
        if time_match and zone_name:
            hour=int(time_match.group(1))%12+(12 if time_match.group(3).lower().startswith('p') else 0)
            occurs=dt.datetime.combine(event_date,dt.time(hour,int(time_match.group(2) or 0)),ZoneInfo(zone_name)).astimezone(UTC)
            timing=f"Scheduled for {time_match.group(1)}:{time_match.group(2) or '00'} {time_match.group(3).replace('.','').upper()} {time_match.group(4)} per Reddit Investor Relations."
        else:
            occurs=dt.datetime.combine(event_date,dt.time(12),local_tz).astimezone(UTC)
            timing='Reddit Investor Relations supplied a date but no recognized event time and time zone; shown as date only.'
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(title) else 'company'
        ident=hashlib.sha256(f"RDDT|{absolute}|{event_date.isoformat()}".encode()).hexdigest()
        result.append({'id':'issuer-calendar:RDDT:'+ident,'symbol':'RDDT','kind':kind,'title':f'RDDT · {title}',
                       'url':absolute,'published_at':now(),'occurs_at':occurs.isoformat(),'source':'Reddit Investor Relations Events',
                       'summary':f"{timing} The event date and title come from Reddit's official investor calendar; check the source for schedule changes."})
    if parsed_records==0 and not result and empty_section and not found_event_links:return []
    # Q4 widget shell: the list is filled in by JavaScript, so an empty page does not mean "no events".
    if parsed_records==0 and not result and not found_event_links and re.search(r'Loading\.\.\.|evergreen-event-content[^>]*>\s*</div>',section):
        raise ValueError('Reddit investor events are loaded by JavaScript, so Folio cannot read them from the page')
    if parsed_records==0 and not result:
        raise ValueError('Reddit investor events page contained entries that Folio could not validate as dated event records')
    return result

def amd_calendar_ics_links(document):
    """Find only AMD's public Add to Calendar links on its official events page."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>8_000_000:raise ValueError('AMD event calendar page is too large')
    if not re.search(r'Upcoming Events',document,re.I):raise ValueError('AMD event calendar page did not contain its upcoming-events section')
    links=[]
    for raw in re.findall(r'''href\s*=\s*["']([^"']*/ical\?id=\d+[^"']*)["']''',document,re.I):
        candidate=urllib.parse.urljoin(AMD_EVENT_CALENDAR_URL,html.unescape(raw))
        parsed=urllib.parse.urlsplit(candidate)
        if parsed.scheme=='https' and parsed.hostname=='ir.amd.com' and parsed.path=='/ical' and re.fullmatch(r'id=\d+',parsed.query):
            links.append(candidate)
    return list(dict.fromkeys(links))

def amazon_upcoming_event_links(document):
    """Find Amazon event-detail links only inside the official Upcoming Events section."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>8_000_000:raise ValueError('Amazon investor events page is too large')
    upcoming=re.search(r'\bUpcoming\s+Events\b',document,re.I)
    if not upcoming:raise ValueError('Amazon investor page did not contain its Upcoming Events section')
    past=re.search(r'\bPast\s+Events\b',document[upcoming.end():],re.I)
    if not past:raise ValueError('Amazon investor page did not contain the end of its Upcoming Events section')
    section=document[upcoming.end():upcoming.end()+past.start()]
    if re.search(r'\.events\(\s*\{',section) and not re.search(r'event-details',section,re.I):
        raise ValueError('Amazon investor events are loaded by JavaScript, so Folio cannot read them from the page')
    links=[]
    for anchor in re.finditer(r'<a\b[^>]*href\s*=\s*(["\'])(.*?)\1[^>]*>',section,re.I|re.S):
        candidate=urllib.parse.urljoin(AMAZON_EVENT_CALENDAR_URL,html.unescape(anchor.group(2)))
        parsed=urllib.parse.urlsplit(candidate)
        if (parsed.scheme=='https' and parsed.hostname=='ir.aboutamazon.com' and parsed.port in (None,443)
                and not parsed.username and not parsed.password
                and re.fullmatch(r'/events/event-details(?:/[^?#]*)?/?',parsed.path,re.I)
                and not parsed.fragment):
            links.append(candidate)
    return list(dict.fromkeys(links))

def amazon_ical_links(document,detail_url):
    """Find validated Amazon Add to Calendar URLs on an official event detail page."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>5_000_000:raise ValueError('Amazon event detail page is too large')
    links=[]
    for anchor in re.finditer(r'<a\b[^>]*href\s*=\s*(["\'])(.*?)\1[^>]*>',document,re.I|re.S):
        candidate=urllib.parse.urljoin(detail_url,html.unescape(anchor.group(2)))
        parsed=urllib.parse.urlsplit(candidate)
        if (parsed.scheme!='https' or parsed.hostname!='ir.aboutamazon.com' or parsed.port not in (None,443)
                or parsed.username or parsed.password or parsed.path!='/DownloadICal.aspx' or parsed.fragment):continue
        params=urllib.parse.parse_qs(parsed.query,keep_blank_values=True)
        if len(params.get('id',[]))!=1 or not re.fullmatch(r'\d+',params['id'][0]):continue
        if len(params.get('platform',[]))!=1 or params['platform'][0].lower()!='ical':continue
        links.append(candidate)
    return list(dict.fromkeys(links))

def issuer_ical_events(document,source_url,symbol,issuer,timezone='America/New_York',moment=None,
                       calendar_ticker=None,display_symbol=None,summary_note=''):
    """Convert an issuer Add to Calendar record to a source-linked Folio event."""
    if isinstance(document,bytes):document=document.decode('utf-8-sig','replace')
    if len(document)>1_000_000:raise ValueError('Issuer calendar item is too large')
    lines=[]
    for line in document.replace('\r\n','\n').replace('\r','\n').split('\n'):
        if line.startswith((' ','\t')) and lines:lines[-1]+=line[1:]
        else:lines.append(line)
    t=moment or dt.datetime.now(UTC);start=t-dt.timedelta(days=2);end=t+dt.timedelta(days=370);tz=ZoneInfo(timezone);result=[];current=None
    def unescape(value):return re.sub(r'\\([nN,;\\])',lambda m:{'n':'\n','N':'\n',',':',',';':';','\\':'\\'}[m.group(1)],value)
    def property_value(line):
        name,sep,value=line.partition(':')
        if not sep:return '',{},''
        chunks=name.split(';');params={}
        for chunk in chunks[1:]:
            key,equals,param=chunk.partition('=')
            if equals:params[key.upper()]=param.strip('"')
        return chunks[0].upper(),params,value
    def finish(props):
        begins=props.get('DTSTART')
        if not begins:return
        value,params=begins;date_only=params.get('VALUE','').upper()=='DATE' or bool(re.fullmatch(r'\d{8}',value))
        if date_only:
            scheduled=dt.datetime.strptime(value[:8],'%Y%m%d').replace(tzinfo=tz)
        else:
            match=re.fullmatch(r'(\d{8})T(\d{6})(Z)?',value)
            if not match:raise ValueError('Unsupported issuer calendar date')
            scheduled=dt.datetime.strptime(match.group(1)+match.group(2),'%Y%m%d%H%M%S')
            if match.group(3):scheduled=scheduled.replace(tzinfo=UTC)
            else:
                try:event_tz=ical_zone(params.get('TZID',timezone))
                except Exception:raise ValueError('Unsupported issuer event time zone')
                scheduled=scheduled.replace(tzinfo=event_tz)
        occurs=scheduled.astimezone(UTC)
        if not start<=occurs<=end:return
        title=unescape(props.get('SUMMARY',('',{}))[0]).strip()[:400]
        if not title:return
        raw_url=unescape(props.get('URL',('',{}))[0]).strip()
        try:url=public_url(raw_url) if raw_url else source_url
        except ValueError:url=source_url
        detail=unescape(props.get('DESCRIPTION',('',{}))[0]).strip()
        summary=_feed_plain_text(detail)[:1500] if detail else ''
        if not summary:summary=f'Scheduled on {issuer} Investor Relations. Consult the linked issuer calendar for changes.'
        uid=unescape(props.get('UID',('',{}))[0]).strip()
        ident=hashlib.sha256('|'.join((uid,occurs.isoformat(),title)).encode()).hexdigest()
        kind='earnings' if EARNINGS_ANNOUNCEMENT.search(title) else 'company'
        source=f'{issuer} Investor Relations Event Calendar'+(' (date only)' if date_only else '')
        event_symbol=str(symbol).upper();prefix=str(display_symbol or event_symbol).upper();id_symbol=str(calendar_ticker or event_symbol).upper()
        result.append({'id':f'issuer-calendar:{id_symbol}:'+ident,'symbol':event_symbol,'kind':kind,'title':f'{prefix} · {title}',
                       'url':url,'published_at':now(),'occurs_at':occurs.isoformat(),'source':source,
                       'summary':summary+' Official issuer event schedule; check the source for changes.'+(' '+summary_note if summary_note else '')})
    for line in lines:
        if line.strip().upper()=='BEGIN:VEVENT':current={}
        elif line.strip().upper()=='END:VEVENT':
            if current is not None:
                try:finish(current)
                except (ValueError,OverflowError):pass
            current=None
        elif current is not None:
            key,params,value=property_value(line)
            if key in {'DTSTART','SUMMARY','DESCRIPTION','URL','UID'} and key not in current:current[key]=(value,params)
    return result

def amd_ical_events(document,source_url,timezone='America/Los_Angeles',moment=None):
    """Convert an AMD Add to Calendar record to a source-linked Folio event."""
    return issuer_ical_events(document,source_url,'AMD','AMD',timezone,moment)

class _TreasuryTableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.tables=[];self.depth=0;self.table=None;self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        tag=tag.lower()
        if tag=='table' and self.depth==0:self.depth=1;self.table=[]
        elif self.depth and tag=='tr':self.row=[]
        elif self.depth and self.row is not None and tag in ('td','th'):self.cell=[]
        elif self.cell is not None and tag=='br':self.cell.append(' ')
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        tag=tag.lower()
        if self.depth and tag in ('td','th') and self.cell is not None:
            self.row.append(re.sub(r'\s+',' ',' '.join(self.cell)).strip());self.cell=None
        elif self.depth and tag=='tr' and self.row is not None:
            if self.row:self.table.append(self.row)
            self.row=None
        elif self.depth and tag=='table':
            if self.table:self.tables.append(self.table)
            self.table=None;self.depth=0

def treasury_yield_curve_rows(document):
    """Read Treasury's dated par-yield table without treating missing values as zero."""
    if isinstance(document,bytes):document=document.decode('utf-8','replace')
    if len(document)>12_000_000:raise ValueError('Treasury yield response is too large')
    # HTMLParser never resolves DTDs or external entities; a standard HTML doctype
    # is required by Treasury's page and is safe to ignore. Reject entity
    # declarations explicitly so a custom entity cannot masquerade as a rate.
    if '<!ENTITY' in document.upper():raise ValueError('Treasury entity declarations are not supported')
    parser=_TreasuryTableParser()
    # Treasury's TextView page now fills its table with JavaScript; its official CSV export has the same columns.
    if document.lstrip().lower().startswith('date,'):parser.tables=[list(csv.reader(io.StringIO(document.strip())))]
    else:parser.feed(document)
    result=[]
    for table in parser.tables:
        for index,headers in enumerate(table):
            if not headers or headers[0].strip().lower()!='date':continue
            tenors={}
            for column,label in enumerate(headers[1:],1):
                normalized=re.sub(r'[^a-z0-9.]+',' ',label.lower()).strip()
                target=TREASURY_YIELD_TENORS.get(normalized)
                if target:tenors[target]=column
            if not {'3-month','6-month','1-year','2-year','5-year','10-year','30-year'}.issubset(tenors):continue
            for cells in table[index+1:]:
                if not cells:continue
                try:day=dt.datetime.strptime(cells[0].strip(),'%m/%d/%Y').date()
                except ValueError:continue
                rates={}
                for tenor,column in tenors.items():
                    if column>=len(cells):continue
                    value=cells[column].strip()
                    if not value or value.upper()=='N/A':continue
                    try:rate=float(value)
                    except ValueError:continue
                    if -5<=rate<=30:rates[tenor]=rate
                if len(rates)>=4:result.append({'date':day,'rates':rates})
            if result:break
    return sorted({item['date']:item for item in result}.values(),key=lambda item:item['date'])

def treasury_yield_curve_evidence(documents,moment=None):
    """Build source-linked macro evidence from official daily Treasury rates."""
    t=moment or dt.datetime.now(UTC);today=t.date();records=[]
    for url,document in documents:
        for item in treasury_yield_curve_rows(document):records.append({**item,'url':url})
    unique={item['date']:item for item in records if item['date']<=today}
    records=sorted(unique.values(),key=lambda item:item['date'])
    if not records:raise ValueError('No current Treasury yield-curve rows could be read')
    latest=records[-1]
    if (today-latest['date']).days>7:raise ValueError('The latest Treasury yield-curve data is more than seven days old')
    previous=next((item for item in reversed(records[:-1]) if item['rates']),None)
    order=['3-month','6-month','1-year','2-year','5-year','10-year','30-year']
    reported=', '.join(f"{tenor} {latest['rates'][tenor]:.2f}%" for tenor in order if tenor in latest['rates'])
    text=f"Official U.S. Treasury par yield curve for {latest['date'].isoformat()}. Reported indicative yields: {reported}. These are Treasury par yields based on market bid quotations; they are not trade prices or a stock-market explanation. The source table gives a calendar date, not an intraday publication time."
    if previous:
        deltas=[]
        for tenor in order:
            if tenor in latest['rates'] and tenor in previous['rates']:
                bps=(latest['rates'][tenor]-previous['rates'][tenor])*100
                deltas.append(f"{tenor} {bps:+.1f} bp")
        if deltas:text+=f" Change from the prior available Treasury data date ({previous['date'].isoformat()}): "+', '.join(deltas)+'.'
    ident=f"treasury:yield-curve:{latest['date'].isoformat()}"
    return {'id':ident,'title':f"U.S. Treasury yield rates · {latest['date'].isoformat()}",'text':text,
            'url':latest['url'],'source':'U.S. Treasury Daily Par Yield Curve Rates',
            'published_at':dt.datetime.combine(latest['date'],dt.time.min,UTC).isoformat(),'symbol':''}

class Collector:
    def __init__(self,store):
        from .worker_heartbeat import WorkerHeartbeat
        self.heartbeat=WorkerHeartbeat()
        self.store=store;self.stop=threading.Event();self.wake=threading.Event();self.thread=None;self.last_sec=0;self.last_feeds=0;self.last_prices=0;self.last_calendar=0;self.calendar_interval=21600;self.last_treasury=0;self.last_live=0;self.last_form4=0;self.last_iex_trade_sample=0
        self.source_lock=threading.Lock();self.source_cycle_active=False;self.source_refresh_pending=False;self.force_source_refresh=False;self.force_paused_calendar=False
        self.live_thread=None;self.live_wake=threading.Event();self.live_lock=threading.Lock();self.live_retry_until=0
        self.discovery_heartbeats={}
        self.key=os.environ.get('MASSIVE_API_KEY','');self.tickers=None;self.last_directory=0;self.next_price=0;self.price_cursor=0;self.news_turn=True;self.corp_turn=0
        self.alpaca_key=os.environ.get('ALPACA_API_KEY_ID','');self.alpaca_secret=os.environ.get('ALPACA_API_SECRET_KEY','')
        self.alpaca_stream=AlpacaStreamWorker(self.store,self.stop,
            lambda:(self.alpaca_key,self.alpaca_secret),
            lambda:self.store.settings().get('alpaca_price_feed','iex'))
    def request_refresh(self):
        """Wake the monitor for a source refresh without overlapping an active cycle."""
        with self.source_lock:
            self.force_paused_calendar=True
            if self.source_cycle_active:
                self.source_refresh_pending=True
                return False
            self.force_source_refresh=True
            self.last_sec=0;self.last_feeds=0;self.last_calendar=0;self.last_treasury=0
        self.wake.set()
        return True
    def start(self):
        self.live_thread=threading.Thread(target=self.run_live_prices,daemon=True,name='folio-market-prices')
        self.live_thread.start()
        self.alpaca_stream.start()
        discovery=getattr(self,'web_discovery',None)
        if discovery is not None:
            searches=(
                (discovery.poll_background,'search:searxng','SearXNG background discovery'),
                (discovery.poll_gdelt_background,'search:gdelt','GDELT global news discovery'),
                (discovery.poll_google_news_background,'search:google-news-rss','Google News RSS discovery'),
            )
            self.discovery_threads={}
            for poll,source_id,label in searches:
                from .worker_heartbeat import WorkerHeartbeat
                self.discovery_heartbeats[source_id]=WorkerHeartbeat()
                thread=threading.Thread(target=self.run_discovery,args=(poll,source_id,label),
                                        daemon=True,name='folio-'+source_id.replace(':','-'))
                self.discovery_threads[source_id]=thread;thread.start()
        self.thread=threading.Thread(target=self.run,daemon=True,name='folio-monitor');self.thread.start()
    def run_discovery(self,poll,source_id,label):
        """Check one provider's saved schedule without delaying other collectors."""
        while not self.stop.is_set():
            delay=15
            heartbeat=self.discovery_heartbeats.get(source_id)
            if heartbeat:heartbeat.start()
            success=False
            try:
                poll()
                success=True
            except Exception as exc:
                delay=60
                try:self.error(source_id,label,exc)
                except Exception:pass
            finally:
                if heartbeat:heartbeat.finish(success)
            self.stop.wait(delay)
    def run_live_prices(self):
        """Keep quote checks responsive even during a long news or SEC cycle."""
        while not self.stop.is_set():
            self.live_wake.clear()
            try:
                self.check_live_prices()
            except Exception:
                self.store.source('market-prices','Market price checks','error','A price check failed; Folio will retry.')
            self.live_wake.wait(1)
    def reset_live_prices(self):
        """Call with live_lock held when changing provider configuration."""
        self.last_live=0
        self.live_retry_until=0
        self.last_iex_trade_sample=0
        self.next_price=0
        self.live_wake.set()
        self.wake.set()
        self.alpaca_stream.reset()
    def run(self):
        while not self.stop.is_set():
            self.heartbeat.start();success=False
            try:self.tick();success=True
            except Exception:self.store.source('monitor','Background monitor','error','A monitoring cycle failed; retrying automatically.')
            finally:self.heartbeat.finish(success)
            self.wake.wait(5);self.wake.clear()
    def error(self,id,label,e):
        # Do not echo URLs, keys, responses, or contact credentials into logs/UI.
        cause=e
        while isinstance(cause,urllib.error.URLError) and isinstance(cause.reason,BaseException):cause=cause.reason
        if id=='alpaca' and self.store.settings().get('alpaca_price_feed')=='delayed_sip' and isinstance(cause,urllib.error.HTTPError) and cause.code==403:
            self.store.source(id,label,'error','Alpaca denied this historical SIP request. Paper Only accounts are limited to IEX; broad delayed SIP needs account access to historical SIP data. Use IEX or verify SIP access for this account in Folio Settings.')
            return
        if id=='massive-snapshot' and isinstance(cause,urllib.error.HTTPError) and cause.code==403:
            self.store.source(id,label,'error','Massive denied snapshot access. The free Basic plan is end-of-day only; select a plan that includes 15-minute delayed snapshots.')
            return
        if id.startswith('calendar:') and isinstance(cause,urllib.error.HTTPError) and cause.code in (403,429):
            if id=='calendar:bls' and cause.code==403:
                message='The official BLS calendar returned HTTP 403. Automatic checks are paused; use Refresh sources after BLS allows access. BLS release dates are not available until then.'
            else:
                message=f'HTTP {cause.code} from this calendar source. Automatic checks are paused; use Refresh sources after confirming access is available.'
            self.store.source(id,label,'paused',message)
            return
        if id.startswith(('feed:','researchfeed:')) and isinstance(cause,urllib.error.HTTPError) and cause.code in (403,429):
            table,feed_id=('feeds',id.removeprefix('feed:')) if id.startswith('feed:') else ('research_feeds',id.removeprefix('researchfeed:'))
            with self.store.db() as c:
                exists=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
                if exists:c.execute(f'UPDATE {table} SET enabled=0 WHERE id=?',(feed_id,))
            self.store.source(id,label,'paused',f'HTTP {cause.code} from this source. Folio paused the feed to stop repeated requests; re-enable it only after the source allows access.')
            return
        if isinstance(e,urllib.error.HTTPError) and e.code==403:msg='This source denied automated requests (HTTP 403). Folio will retry at the next scheduled check; use the source link for updates in the meantime.'
        elif isinstance(e,urllib.error.HTTPError) and e.code==429:
            retry=(e.headers.get('Retry-After') if e.headers else None) or ''
            hint=f' The source asked for a wait of {int(retry)} seconds.' if retry.isdigit() and 0<int(retry)<=86400 else ''
            msg='The source is rate-limiting Folio (HTTP 429).'+hint+' Folio will back off and retry on the next source cycle.'
        elif isinstance(e,urllib.error.HTTPError) and e.code>=500:msg=f'The source had a server error (HTTP {e.code}); this is on its side. Folio will retry on the next source cycle.'
        elif isinstance(e,urllib.error.HTTPError) and e.code in (401,404):msg=f'The source returned HTTP {e.code} ('+('credentials were not accepted' if e.code==401 else 'address not found')+'); check its settings or link. Folio will keep retrying on the next source cycle.'
        elif isinstance(e,urllib.error.HTTPError):msg=f'HTTP {e.code}; check source access or rate limits.'
        elif isinstance(e,socket.gaierror) or (isinstance(e,urllib.error.URLError) and isinstance(e.reason,socket.gaierror)):msg='DNS lookup failed; check the internet connection or DNS settings. Folio will retry on the next source cycle.'
        elif isinstance(e,urllib.error.URLError) and isinstance(e.reason,TimeoutError):msg='Source request timed out; Folio will retry on the next source cycle.'
        elif isinstance(e,urllib.error.URLError) and isinstance(e.reason,ssl.SSLError):msg='Secure connection failed; Folio will retry on the next source cycle.'
        else:msg='Source unavailable. Folio will retry on the next source cycle.'
        self.store.source(id,label,'error',msg)
    def reconcile_disabled_feeds(self):
        """Keep disabled feeds visibly paused without fabricating a new check time."""
        with self.store.db() as c:
            tables={row['name'] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table,prefix in (('feeds','feed:'),('research_feeds','researchfeed:')):
                if table not in tables:continue
                for feed in c.execute(f'SELECT id,label FROM {table} WHERE enabled=0').fetchall():
                    source_id=prefix+feed['id']
                    source=c.execute('SELECT status,message FROM sources WHERE id=?',(source_id,)).fetchone()
                    if source and source['status'] in ('paused','resolved'):continue
                    previous=(source['message'] or '').strip() if source else ''
                    message='This feed is disabled; Folio is not checking it.'
                    if previous and 'This feed is disabled' not in previous:
                        message+=' Last recorded source result: '+previous[:500]
                    if source:
                        c.execute("UPDATE sources SET label=?,status='paused',message=? WHERE id=?",
                                  (feed['label'],message,source_id))
                    else:
                        c.execute('INSERT INTO sources(id,label,status,message,last_success,last_attempt) VALUES(?,?,?,?,NULL,NULL)',
                                  (source_id,feed['label'],'paused',message))
    def tick(self):
        t=time.monotonic();settings=self.store.settings()
        self.reconcile_disabled_feeds()
        self.store.source('monitor','Background monitor','ok','Running; issuer checks and enabled news feeds rotate in small batches. Each source targets a five-minute interval, subject to queue length and source availability.',True)
        self.store.reminders()
        if t-getattr(self,'last_snapshot_check',-300)>=300:
            self.last_snapshot_check=t
            try:daily_snapshot.maybe_write(self.store,os.path.dirname(self.store.path))
            except Exception:pass  # the snapshot is optional; maybe_write records its own errors in Service status
        with self.source_lock:
            calendar_due=t-self.last_calendar>=self.calendar_interval or self.last_calendar==0
            treasury_due=t-self.last_treasury>=21600 or self.last_treasury==0
            sec_due=bool(settings['sec_user_agent']) and (t-self.last_sec>=5 or self.last_sec==0)
            feeds_due=t-self.last_feeds>=5 or self.last_feeds==0
            force_refresh=self.force_source_refresh
            if force_refresh:
                calendar_due=True;treasury_due=True
                sec_due=bool(settings['sec_user_agent']);feeds_due=True
                self.force_source_refresh=False
            self.source_cycle_active=calendar_due or treasury_due or sec_due or feeds_due
            if calendar_due:self.last_calendar=t
            if treasury_due:self.last_treasury=t
            if sec_due:self.last_sec=t
            if feeds_due:self.last_feeds=t
        try:
            if calendar_due:self.poll_economic_calendar()
            if treasury_due:
                try:self.poll_treasury_yields()
                except Exception as e:self.error('treasury-yields','U.S. Treasury yield curve',e)
            if not settings['sec_user_agent']:
                self.store.source('sec','SEC EDGAR','setup','Add your SEC contact identity in Settings.')
            if feeds_due:
                self.poll_due_feeds(limit=None if force_refresh else 2,force=force_refresh)
            if sec_due:
                try:self.sec(settings,limit=None if force_refresh else 1,force=force_refresh)
                except Exception as e:self.error('sec','SEC EDGAR',e)
        finally:
            with self.source_lock:
                self.source_cycle_active=False
                if self.source_refresh_pending:
                    self.source_refresh_pending=False
                    self.force_source_refresh=True
                    self.last_sec=0;self.last_feeds=0;self.last_calendar=0;self.last_treasury=0
                    self.wake.set()
        if self.live_thread is None:
            self.check_live_prices()
        if not self.key:
            if self.alpaca_key and self.alpaca_secret:
                self.store.source('massive','Massive daily data','setup','Optional. Consolidated Alpaca SIP daily history is active; connect Massive only for its publisher news and end-of-day dataset.')
            else:
                self.store.source('massive','Massive daily data','setup','Connect Alpaca in Settings for market data. Paper Only keys support live IEX; delayed SIP needs SIP-history access and real-time consolidated SIP needs the paid plan. Massive can provide its separate end-of-day dataset.')
            self.store.source('news','Company news','setup','Set MASSIVE_API_KEY to enable hourly publisher news. Confirm tickers first.')
            if self.alpaca_key and self.alpaca_secret and t>=self.next_price:
                self.next_price=time.monotonic()+13
                try:self.price_one()
                except Exception as e:self.error('alpaca-daily','Alpaca SIP daily history',e)
        elif t>=self.next_price:
            self.next_price=time.monotonic()+13  # Shared budget, measured at request dispatch after SEC/feed work.
            try:
                self.corp_turn+=1
                # Every 4th turn of the shared gate goes to dividends/splits for held tickers, when any are due.
                if self.corp_turn%4==0 and corporate_actions.fetch_one(self.store,self.key,get_json):pass
                else:
                    if self.news_turn:self.news_one()
                    else:self.price_one()
                    self.news_turn=not self.news_turn
            except Exception as e:self.error('massive','Daily market data',e)
    def news_one(self):
        active=[i for i in self.store.instruments() if i['verified'] and i['status']=='watching']
        pending=[]
        for i in active:
            old=self.store.rows('SELECT * FROM sources WHERE id=?',('news:'+i['symbol'],))
            if not old or not old[0]['last_attempt'] or (dt.datetime.now(UTC)-dt.datetime.fromisoformat(old[0]['last_attempt'])).total_seconds()>=3600:pending.append((i,old[0] if old else None))
        if not pending:
            self.store.source('news','Company news','ok',f'{len(active)} confirmed tickers on an hourly cycle. Publisher coverage is not exhaustive.',bool(active));return
        first,old=pending[0];query=(first.get('tracking') or {}).get('underlying') or first['symbol']
        targets=[i for i in active if ((i.get('tracking') or {}).get('underlying') or i['symbol'])==query]
        start=dt.datetime.now(UTC)-dt.timedelta(hours=48)
        if old and old['last_success']:start=max(start,dt.datetime.fromisoformat(old['last_success'])-dt.timedelta(hours=2))
        params=urllib.parse.urlencode({'ticker':query,'published_utc.gte':start.isoformat(),'order':'desc','sort':'published_utc','limit':1000})
        try:
            data=get_json('https://api.massive.com/v2/reference/news?'+params,{'Authorization':'Bearer '+self.key})
            for i in targets:
                previous=self.store.rows('SELECT last_success FROM sources WHERE id=?',('news:'+i['symbol'],));baseline=not previous or not previous[0]['last_success']
                for e in news_events(data,query):
                    e['symbol']=i['symbol'];e['id']='news:'+hashlib.sha256((i['symbol']+e['url']).encode()).hexdigest()
                    if query!=i['symbol']:e['summary']=f"Underlying-company news for {i['symbol']} ({query}); not a fund-specific announcement.\n"+e['summary']
                    self.store.ingest_event(e,notify=not baseline and material_news_title(e['title']))
                partial=bool(data.get('next_url'));message=f'Hourly source checked for {query}. '+('Result capped; more pages exist, coverage is partial.' if partial else 'Not a real-time or complete news wire.')
                self.store.source('news:'+i['symbol'],i['symbol']+' news','partial' if partial else 'ok',message,True)
            self.store.source('news','Company news','partial',f'Updated {query} coverage for {len(targets)} tracked instruments. Hourly publisher updates share the free price request budget.',True)
        except Exception as e:
            for i in targets:self.error('news:'+i['symbol'],i['symbol']+' news',e)
    def sec(self,settings,limit=None,force=False):
        ua=settings['sec_user_agent']
        if '@' not in ua:raise ValueError('SEC requires a contact email in the User-Agent identity')
        headers={'User-Agent':ua,'Accept-Encoding':'identity'}
        if self.tickers is None or time.monotonic()-self.last_directory>86400:
            self.tickers=get_json('https://www.sec.gov/files/company_tickers.json',headers);self.last_directory=time.monotonic()
            lookup={v['ticker'].upper():str(v['cik_str']).zfill(10) for v in self.tickers.values()}
            with self.store.db() as c:
                for i in self.store.instruments():
                    if not i['cik'] and i['symbol'] in lookup and (i.get('tracking') or {}).get('sec_eligible',True):c.execute('UPDATE instruments SET cik=? WHERE symbol=?',(lookup[i['symbol']],i['symbol']))
        active=[i for i in self.store.instruments() if i['verified'] and i['status']=='watching' and i['cik'] and (i.get('tracking') or {}).get('sec_eligible',True)]
        selected=active
        if limit is not None and not force:
            moment=dt.datetime.now(UTC)
            attempts={row['id']:row['last_attempt'] for row in self.store.rows("SELECT id,last_attempt FROM sources WHERE id LIKE 'sec:%'")}
            def sec_due(instrument):
                attempted=attempts.get('sec:'+instrument['symbol'])
                if not attempted:return True
                try:return (moment-parse_time(attempted)).total_seconds()>=300
                except (TypeError,ValueError):return True
            selected=[instrument for instrument in active if sec_due(instrument)]
            selected.sort(key=lambda instrument:(attempts.get('sec:'+instrument['symbol']) or '',instrument['symbol']))
            selected=selected[:max(1,int(limit))]
        success=0;fail=0
        for i in selected:
            if self.stop.is_set():break
            try:
                data=get_json(f"https://data.sec.gov/submissions/CIK{i['cik']}.json",headers)
                source='sec:'+i['symbol'];previous=self.store.rows('SELECT last_success FROM sources WHERE id=?',(source,))
                baseline=not previous or not previous[0]['last_success']
                recent=data.get('filings',{}).get('recent',{})
                accessions=recent.get('accessionNumber',[])
                for n,accession in enumerate(accessions[:100]):
                    form=recent['form'][n];date=recent.get('acceptanceDateTime',recent['filingDate'])[n]
                    if len(date)==10:date+='T12:00:00+00:00'
                    else:date=dt.datetime.fromisoformat(date.replace('Z','+00:00')).isoformat()
                    doc=recent.get('primaryDocument',[])[n]
                    if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession):continue
                    url=f"https://www.sec.gov/Archives/edgar/data/{int(i['cik'])}/{accession.replace('-','')}/{urllib.parse.quote(doc,safe='/')}"
                    self.store.ingest_event({'id':f"sec:{i['symbol']}:{accession}",'symbol':i['symbol'],'kind':'filing','title':f"{i['symbol']} filed {form}",'url':url,'published_at':date,'occurs_at':None,'source':'SEC EDGAR','summary':f"{data.get('name',i['name'])} · Form {form}. Open the original filing to read its contents."},notify=not baseline and filing_notifiable(form,i))
                self.store.source(source,i['symbol']+' filings','ok','Baseline saved; future filings can notify.' if baseline else 'Filings are up to date.',True);success+=1
            except Exception as e:self.error('sec:'+i['symbol'],i['symbol']+' filings',e);fail+=1
            facts_source='sec-facts:'+i['symbol']
            previous_facts=self.store.rows('SELECT last_success FROM sources WHERE id=?',(facts_source,))
            last_facts=dt.datetime.fromisoformat(previous_facts[0]['last_success']) if previous_facts and previous_facts[0]['last_success'] else None
            if not last_facts or (dt.datetime.now(UTC)-last_facts).total_seconds()>=86400:
                try:
                    facts_payload=get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{i['cik']}.json",headers)
                    facts=normalize_companyfacts(i['symbol'],i['cik'],facts_payload)
                    self.store.put_financial_facts(i['symbol'],facts)
                    status='ok' if facts else 'partial'
                    message=f'{len(facts)} standardized reported data points refreshed. Review periods, filing links, and source limitations.' if facts else 'SEC facts refreshed; no supported standard-tag facts matched this company.'
                    self.store.source(facts_source,i['symbol']+' financial facts',status,message,True)
                except Exception as e:self.error(facts_source,i['symbol']+' financial facts',e)
            if self.stop.wait(.15):break
        if limit is None or force:
            message=f'{success} verified issuers checked; {fail} unavailable.'
            if fail:message+=' Folio will retry on the next cycle; inspect per-issuer source health if an error persists.'
            else:message+=' All mapped issuers responded.'
            self.store.source('sec','SEC EDGAR','error' if fail else 'ok',message,success>0 or not active)
        else:
            states={row['id']:row for row in self.store.rows("SELECT * FROM sources WHERE id LIKE 'sec:%'")}
            recent=sum(bool(states.get('sec:'+instrument['symbol'],{}).get('last_success')) and
                       (dt.datetime.now(UTC)-parse_time(states['sec:'+instrument['symbol']]['last_success'])).total_seconds()<600
                       for instrument in active)
            errors=sum(states.get('sec:'+instrument['symbol'],{}).get('status')=='error' for instrument in active)
            status='partial' if errors or recent<len(active) else 'ok'
            self.store.source('sec','SEC EDGAR',status,
                f'{recent}/{len(active)} verified issuers successfully checked in the last 10 minutes; {errors} latest filing checks failed. Folio rotates one issuer per cycle and targets a five-minute interval; actual latency depends on queue length and source availability.',
                success>0)
        if force or time.monotonic()-self.last_form4>=300 or self.last_form4==0:
            self.last_form4=time.monotonic()
            self.enrich_one_form4(ua)

    def poll_due_feeds(self,limit=2,force=False,moment=None):
        """Poll a bounded, oldest-attempt-first batch of enabled feeds."""
        moment=moment or dt.datetime.now(UTC)
        attempts={row['id']:row['last_attempt'] for row in self.store.rows(
            "SELECT id,last_attempt FROM sources WHERE id LIKE 'feed:%' OR id LIKE 'researchfeed:%'")}
        candidates=[('feed:'+feed['id'],feed,self.poll_feed) for feed in self.store.rows(
            "SELECT f.* FROM feeds f JOIN instruments i ON i.symbol=f.symbol "
            "WHERE f.enabled=1 AND i.verified=1 AND i.status='watching'")]
        has_research=self.store.rows("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_feeds'")
        if has_research:
            candidates.extend(('researchfeed:'+feed['id'],feed,self.poll_research_feed)
                              for feed in self.store.rows('SELECT * FROM research_feeds WHERE enabled=1'))
        def due(item):
            if not self.feed_due(item[0],moment):return False
            attempted=attempts.get(item[0])
            if force or not attempted:return True
            try:return (moment-parse_time(attempted)).total_seconds()>=300
            except (TypeError,ValueError):return True
        pending=[item for item in candidates if due(item)]
        pending.sort(key=lambda item:(attempts.get(item[0]) or '',item[0]))
        selected=pending if limit is None else pending[:max(0,int(limit))]
        checked=0
        for source,feed,poll in selected:
            if self.stop.is_set():break
            try:poll(feed)
            except Exception as error:self.feed_failure(source,feed['label'],error,moment)
            checked+=1
        return checked

    def feed_state(self,source):
        rows=self.store.rows('SELECT * FROM feed_polling WHERE source_id=?',(source,))
        return rows[0] if rows else {}

    def feed_due(self,source,moment=None):
        retry=self.feed_state(source).get('next_attempt_at')
        if not retry:return True
        try:return parse_time(retry)<=(moment or dt.datetime.now(UTC))
        except (TypeError,ValueError):return True

    def feed_failure(self,source,label,error,moment=None):
        moment=moment or dt.datetime.now(UTC)
        cause=error
        while isinstance(cause,urllib.error.URLError) and isinstance(cause.reason,BaseException):cause=cause.reason
        code=cause.code if isinstance(cause,urllib.error.HTTPError) else None
        if code in (403,429):
            # These are already paused by error(); clear any older transient delay
            # so an explicit user resume can check the source immediately.
            with self.store.db() as c:c.execute('UPDATE feed_polling SET failures=0,next_attempt_at=NULL WHERE source_id=?',(source,))
            self.error(source,label,error)
            return
        state=self.feed_state(source)
        try:failures=min(20,max(0,int(state.get('failures') or 0))+1)
        except (ValueError,TypeError):failures=1
        delay=min(21600,300*2**min(failures-1,7))
        if code in (401,404,410):delay=max(delay,21600)
        headers=getattr(cause,'headers',None)
        if code==503 and headers:
            value=headers.get('Retry-After','')
            try:delay=max(delay,int(value))
            except (ValueError,TypeError):
                try:
                    retry_after=email.utils.parsedate_to_datetime(value)
                    if retry_after.tzinfo is None:retry_after=retry_after.replace(tzinfo=UTC)
                    delay=max(delay,(retry_after.astimezone(UTC)-moment).total_seconds())
                except (ValueError,TypeError,OverflowError,AttributeError):pass
        try:retry=(moment+dt.timedelta(seconds=max(60,delay))).isoformat()
        except OverflowError:retry=dt.datetime.max.replace(tzinfo=UTC).isoformat()
        with self.store.db() as c:
            c.execute('''INSERT INTO feed_polling(source_id,failures,next_attempt_at) VALUES(?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET failures=excluded.failures,next_attempt_at=excluded.next_attempt_at''',
                (source,failures,retry))
        self.error(source,label,error)
        with self.store.db() as c:
            c.execute('UPDATE sources SET message=COALESCE(message,\'Source unavailable.\')||? WHERE id=?',
                (f' Automatic retry scheduled for {retry}.',source))

    def enrich_one_form4(self,ua):
        """Read one recent and one aging Form 4 per SEC cycle, linked to EDGAR."""
        current=dt.datetime.now(UTC)
        cutoff=(current-dt.timedelta(days=2)).isoformat()
        candidates=self.store.rows("SELECT * FROM events WHERE kind='filing' AND (title GLOB '* filed 4' OR title GLOB '* filed 4/A') AND published_at>=? ORDER BY published_at DESC LIMIT 50",(cutoff,))
        def due(last_attempt):
            if not last_attempt:return True
            try:
                attempted=dt.datetime.fromisoformat(last_attempt)
                if attempted.tzinfo is None:attempted=attempted.replace(tzinfo=UTC)
                return current-attempted.astimezone(UTC)>=dt.timedelta(hours=1)
            except (TypeError,ValueError):return True
        # A steady stream of recent filings must not starve old failed records.
        # Keep the normal recent queue first, then advance one legacy retry.
        legacy={row['id']:row['last_attempt'] for row in self.store.rows(
            'SELECT id,last_attempt FROM sources WHERE status=\'error\' AND message=?',(FORM4_LEGACY_FAILURE_MESSAGE,))}
        def eligible(event):
            if (event.get('summary') or '').startswith('SEC Form 4 structured transaction details (as reported):'):return False
            candidate_source='insider-form4:'+hashlib.sha256(event['id'].encode()).hexdigest()[:24]
            recent=self.store.rows('SELECT last_attempt FROM sources WHERE id=?',(candidate_source,))
            return not recent or due(recent[0]['last_attempt'])
        recent_candidate=next((event for event in candidates if eligible(event)),None)
        legacy_candidate=None
        if legacy:
            older=self.store.rows("SELECT * FROM events WHERE kind='filing' AND (title GLOB '* filed 4' OR title GLOB '* filed 4/A') AND published_at<? ORDER BY published_at DESC",(cutoff,))
            for candidate in older:
                candidate_source='insider-form4:'+hashlib.sha256(candidate['id'].encode()).hexdigest()[:24]
                if candidate_source in legacy and due(legacy[candidate_source]) and eligible(candidate):
                    legacy_candidate=candidate
                    break
        for event in (recent_candidate,legacy_candidate):
            if event is None:continue
            source_id='insider-form4:'+hashlib.sha256(event['id'].encode()).hexdigest()[:24]
            try:
                headers={'User-Agent':ua,'Accept-Encoding':'identity'}
                url=event['url']
                parsed=urllib.parse.urlsplit(url)
                if parsed.scheme!='https' or parsed.hostname!='www.sec.gov' or not parsed.path.startswith('/Archives/edgar/data/'):
                    raise ValueError('Filing link is not a public SEC Archive document')
                # EDGAR's xslF345X display URL renders HTML even though it ends
                # in .xml. The ownership XML is in the parent accession folder.
                raw_path=re.sub(r'/xslF345X\d+/(?=[^/]+\.xml$)', '/', parsed.path, flags=re.I)
                if raw_path != parsed.path:
                    url=urllib.parse.urlunsplit((parsed.scheme,parsed.netloc,raw_path,'',''))
                    parsed=urllib.parse.urlsplit(url)
                if not parsed.path.lower().endswith('.xml'):
                    folder=parsed.path.rsplit('/',1)[0]+'/'
                    index=json.loads(fetch(urllib.parse.urlunsplit((parsed.scheme,parsed.netloc,folder+'index.json','','')),headers))
                    items=index.get('directory',{}).get('item',[])
                    names=[str(item.get('name','')) for item in items if str(item.get('type','')).upper() in {'4','4/A'} and str(item.get('name','')).lower().endswith('.xml')]
                    if not names:names=[str(item.get('name','')) for item in items if re.search(r'(?:form.?4|primarydocument).*\.xml$',str(item.get('name','')),re.I)]
                    name=next((n for n in names if re.fullmatch(r'[A-Za-z0-9._-]{1,120}\.xml',n)),None)
                    if not name:raise ValueError('No Form 4 XML document was listed')
                    url=urllib.parse.urlunsplit((parsed.scheme,parsed.netloc,folder+urllib.parse.quote(name,safe='-._'),'',''))
                content=fetch(url,headers)
                details=parse_form4_xml(content)
                self.store.update_filing_summary(event['id'],format_form4_summary(details))
                self.store.source(source_id,event['symbol']+' Form 4 details','ok','Structured rows parsed from the linked SEC Form 4 XML. Check the filing for footnotes and amendments.',True)
            except Exception as error:
                # Filing metadata and its original link remain usable when XML is unavailable.
                self.store.source(source_id,event['symbol']+' Form 4 details','error',form4_failure_message(error))
    def feed_content(self,url,source):
        """Use saved HTTP validators only after a successfully parsed feed response."""
        saved=self.store.rows('SELECT etag,last_modified FROM feed_polling WHERE source_id=?',(source,))
        checked=self.store.rows('SELECT last_success FROM sources WHERE id=?',(source,))
        headers={}
        if saved and checked and checked[0]['last_success']:
            if saved[0]['etag']:headers['If-None-Match']=saved[0]['etag']
            if saved[0]['last_modified']:headers['If-Modified-Since']=saved[0]['last_modified']
        info={}
        try:
            return fetch(url,headers or None,response_info=info),info
        except urllib.error.HTTPError as error:
            if error.code!=304 or not headers:raise
            response_headers=error.headers
            info={'not_modified':True,
                  'etag':response_headers.get('ETag') if response_headers else None,
                  'last_modified':response_headers.get('Last-Modified') if response_headers else None,
                  'cache_control':response_headers.get('Cache-Control') if response_headers else None,
                  'expires':response_headers.get('Expires') if response_headers else None}
            error.close()
            return None,info
    def save_feed_validators(self,source,info,quality=None):
        saved=self.store.rows('SELECT etag,last_modified FROM feed_polling WHERE source_id=?',(source,))
        etag=info.get('etag');modified=info.get('last_modified')
        if info.get('not_modified') and saved:
            etag=etag or saved[0]['etag'];modified=modified or saved[0]['last_modified']
        cache_control=str(info.get('cache_control') or '')
        no_store=info.get('expires')=='0' or any(part.split('=',1)[0].strip().lower()=='no-store' for part in cache_control.split(','))
        if no_store or quality and (quality.get('capped') or quality.get('unusable')):etag=modified=None
        def valid(value):
            return value if isinstance(value,str) and len(value)<=2000 and '\r' not in value and '\n' not in value else None
        with self.store.db() as c:
            c.execute('''INSERT INTO feed_polling(source_id,etag,last_modified) VALUES(?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET etag=excluded.etag,last_modified=excluded.last_modified,failures=0,next_attempt_at=NULL''',
                (source,valid(etag),valid(modified)))
    def poll_feed(self,f):
        i=self.store.instrument(f['symbol'])
        if not i or not i['verified'] or i['status']!='watching':return
        source='feed:'+f['id'];old=self.store.rows('SELECT last_success FROM sources WHERE id=?',(source,));baseline=not old or not old[0]['last_success']
        underlying=(i.get('tracking') or {}).get('underlying')
        if self.store.rows('SELECT 1 FROM company_wordpress_sources WHERE feed_id=?',(f['id'],)):
            self.poll_company_newsroom(f,source,baseline,underlying,wordpress=True)
            return
        if self.store.rows('SELECT 1 FROM company_json_feed_sources WHERE feed_id=?',(f['id'],)):
            self.poll_company_newsroom(f,source,baseline,underlying,jsonfeed=True)
            return
        if self.store.rows('SELECT 1 FROM company_sitemap_sources WHERE feed_id=?',(f['id'],)):
            self.poll_company_newsroom(f,source,baseline,underlying,sitemap=True)
            return
        if self.store.rows('SELECT 1 FROM company_newsroom_sources WHERE feed_id=?',(f['id'],)):
            self.poll_company_newsroom(f,source,baseline,underlying)
            return
        content,info=self.feed_content(f['url'],source)
        if content is None:
            self.save_feed_validators(source,info)
            self.store.source(source,f['label'],'ok','Feed unchanged.',True)
            if f['symbol']=='INTC' and f['url']=='https://www.intc.com/news-events/press-releases/rss':
                self.enrich_intel_release()
            elif f['symbol']=='AMD' and f['url']=='https://ir.amd.com/news-events/press-releases/rss':
                self.enrich_issuer_release('AMD')
            elif f['symbol']=='MRVL' and f['url']=='https://investor.marvell.com/news-events/press-releases/rss':
                self.enrich_issuer_release('MRVL')
            return
        quality={};items=feed_events(content,f['symbol'],f['label'],base_url=f['url'],quality=quality)
        quality['unusable']=bool(quality.get('examined') and not items)
        for e in items:
            if underlying:e['summary']=f"Underlying-company news for {f['symbol']} ({underlying}); not a fund-specific announcement.\n"+e['summary']
            if f['url'] in NEWS_ONLY_FEEDS:e['kind']='news'
            fresh=self.store.ingest_event(e,notify=not baseline and e['kind']=='company')
            if not fresh:self.store.enrich_feed_excerpt(e)
            if not underlying and e['kind']=='company':
                announced=announced_earnings_event(e,self.store.settings()['timezone']) or announced_company_event(e,self.store.settings()['timezone'])
                if announced:self.store.ingest_event(announced,notify=False)
        self.save_feed_validators(source,info,quality)
        capped=bool(quality.get('capped'))
        message=('Feed baseline saved. ' if baseline else 'Feed checked. ')
        if capped:message+=f"Only the first 100 of {quality['total']} entries were examined; conditional polling remains disabled while the feed is capped."
        if quality['unusable']:message+='No entries could be imported; check source links and dates. Conditional polling is disabled for retry.'
        self.store.source(source,f['label'],'partial' if capped or quality['unusable'] else 'ok',message,not quality['unusable'])
        if f['symbol']=='INTC' and f['url']=='https://www.intc.com/news-events/press-releases/rss':
            self.enrich_intel_release()
        elif f['symbol']=='AMD' and f['url']=='https://ir.amd.com/news-events/press-releases/rss':
            self.enrich_issuer_release('AMD')
        elif f['symbol']=='MRVL' and f['url']=='https://investor.marvell.com/news-events/press-releases/rss':
            self.enrich_issuer_release('MRVL')
    def poll_company_newsroom(self,feed,source,baseline,underlying,sitemap=False,jsonfeed=False,wordpress=False):
        cache=getattr(self,'article_robots_cache',None)
        if cache is None:
            from .publisher_reader import RobotsPolicyCache
            cache=self.article_robots_cache=RobotsPolicyCache()
        if wordpress:
            from .web_news_crawler import is_wordpress_content_endpoint
            if not is_wordpress_content_endpoint(feed['url']):
                raise ValueError('Choose a public WordPress article API endpoint.')
            parts=urllib.parse.urlsplit(feed['url'])
            query=urllib.parse.parse_qsl(parts.query,keep_blank_values=True)
            specified=[value for key,value in query if key=='page']
            if len(specified)>1 or (specified and (not specified[0].isdigit() or not 1<=int(specified[0])<=10000)):
                raise ValueError('WordPress page must be a single positive page number.')
            initial_page=int(specified[0]) if specified else 1
            state=self.store.rows('SELECT page,depth FROM company_wordpress_pages WHERE feed_id=?',(feed['id'],))
            wp_page=initial_page
            wp_depth=0
            if state:
                try:
                    next_page=int(state[0]['page']);depth=int(state[0]['depth'])
                    if 1<=depth<=2 and initial_page+depth==next_page<=10000:
                        wp_page=next_page;wp_depth=depth
                except (TypeError,ValueError):pass
            next_query=[(key,value) for key,value in query if key!='page']
            if wp_depth or specified:next_query.append(('page',str(wp_page)))
            requested=urllib.parse.urlunsplit((parts.scheme,parts.netloc,parts.path,urllib.parse.urlencode(next_query),''))
            checked=discover_wordpress_feed(requested,cache,feed['label'])
            if wp_depth and urllib.parse.urlsplit(checked['current_url']).hostname!=parts.hostname:
                raise ValueError('The WordPress API page redirected to another website.')
            stories,quality=checked['stories'],checked['quality']
            wp_has_next=checked['total_pages']>wp_page
            quality['more_pages']=bool(wp_has_next and wp_depth<2 and wp_page<10000)
            quality['page_limit_reached']=bool(wp_has_next and not quality['more_pages'])
            result={'stories':stories,'quality':quality}
        elif jsonfeed:
            page_state=self.store.rows('SELECT next_url,depth,seen FROM company_json_feed_pages WHERE feed_id=?',(feed['id'],))
            page_depth=0
            seen=[]
            requested=feed['url']
            if page_state:
                try:
                    page_depth=int(page_state[0]['depth'])
                    seen=json.loads(page_state[0]['seen'])
                    if not isinstance(seen,list) or not 1<=page_depth<=2:raise ValueError('Invalid page cursor')
                    requested=public_url(page_state[0]['next_url'])
                except (TypeError,ValueError):
                    page_depth=0;seen=[];requested=feed['url']
            result=discover_json_feed(requested,cache,feed['label'])
            if page_depth and urllib.parse.urlsplit(result['current_url']).hostname!=urllib.parse.urlsplit(requested).hostname:
                raise ValueError('The JSON Feed page redirected to another website.')
        elif sitemap:
            state=self.store.rows('SELECT children,cursor,capped FROM company_sitemap_index_state WHERE feed_id=?',(feed['id'],))
            children=[]
            cursor=0
            flags=0
            if state:
                try:
                    children=json.loads(state[0]['children'])
                    cursor=int(state[0]['cursor'])
                    flags=int(state[0]['capped'])
                    if not isinstance(children,list) or not 0<=cursor<len(children):children=[]
                except (TypeError,ValueError):children=[]
            requested=children[cursor] if children else feed['url']
            try:
                current,parsed=discover_news_sitemap(requested,cache,feed['label'])
            except UnsupportedNewsSitemap:
                if not children:raise
                with self.store.db() as c:
                    if cursor+1>=len(children):
                        c.execute('DELETE FROM company_sitemap_index_state WHERE feed_id=?',(feed['id'],))
                    else:
                        c.execute('UPDATE company_sitemap_index_state SET cursor=?,capped=? WHERE feed_id=?',(cursor+1,flags|2,feed['id']))
                self.save_feed_validators(source,{})
                self.store.source(source,feed['label'],'partial',
                    'A child was not a readable News sitemap. Folio will continue on later cycles.',True)
                return
            if children and urllib.parse.urlsplit(current).hostname!=urllib.parse.urlsplit(requested).hostname:
                raise ValueError('The News sitemap redirected to another website.')
            if children and parsed.get('is_index'):
                # An unsupported child must not permanently block later siblings.
                with self.store.db() as c:
                    if cursor+1>=len(children):
                        c.execute('DELETE FROM company_sitemap_index_state WHERE feed_id=?',(feed['id'],))
                    else:
                        c.execute('UPDATE company_sitemap_index_state SET cursor=?,capped=? WHERE feed_id=?',(cursor+1,flags|2,feed['id']))
                self.save_feed_validators(source,{})
                self.store.source(source,feed['label'],'partial',
                    'One child is another sitemap index, which Folio cannot follow. Folio will continue on later cycles.',True)
                return
            if parsed.get('is_index'):
                host=urllib.parse.urlsplit(current).hostname
                children=[url for url in parsed['children'] if urllib.parse.urlsplit(url).hostname==host and url!=current]
                if children:
                    with self.store.db() as c:
                        c.execute('''INSERT INTO company_sitemap_index_state(feed_id,children,cursor,capped) VALUES(?,?,0,?)
                            ON CONFLICT(feed_id) DO UPDATE SET children=excluded.children,cursor=0,capped=excluded.capped''',
                            (feed['id'],json.dumps(children),int(parsed['quality']['capped'])))
                    self.save_feed_validators(source,{})
                    self.store.source(source,feed['label'],'partial',
                        f"Sitemap index found; {len(children)} same-site sitemaps queued for later checks.",True)
                    return
                self.store.source(source,feed['label'],'partial',
                    'The sitemap index contains no supported same-site News sitemap links.',True)
                return
            result={'stories':parsed['items'],'quality':parsed['quality']}
            if children:
                result['quality']['capped']=bool(result['quality'].get('capped') or flags&1)
                result['quality']['skipped_sitemap']=bool(flags&2)
        elif feed['symbol']=='PLTR' and feed['url'].rstrip('/')=='https://investors.palantir.com/news':
            from .web_news_crawler import parse_palantir_ir_api
            year=dt.datetime.now(UTC).year
            api=f'https://investors.palantir.com/feed/PressRelease.svc/GetPressReleaseList?languageId=1&bodyType=1&year={year}&includeTags=true&pressReleaseDateFilter=1'
            current,page=fetch_publisher_source(api,cache)
            if urllib.parse.urlsplit(current).hostname!='investors.palantir.com' or page.content_type!='application/json':
                raise ValueError('The official investor API did not return same-site JSON')
            result=parse_palantir_ir_api(page.body,feed['label'],public_url)
            if dt.datetime.now(UTC).month==1:result['quality']['year_boundary']=True
        else:
            result=discover_feeds(feed['url'],cache,include_newsroom=True)
        quality=result['quality']
        if quality.get('error'):
            raise ValueError(quality['error'])
        notified_candidates=0
        for story in result['stories']:
            event_id='feed:'+hashlib.sha256((feed['symbol']+story['url']).encode()).hexdigest()
            summary=str(story.get('summary') or '').strip()
            # A sparse listing must not erase a fuller excerpt already saved by
            # the same source or a previously connected RSS feed.
            existing=self.store.rows('SELECT e.kind,e.summary,e.published_at,p.precision FROM events e LEFT JOIN event_publication_precision p ON p.event_id=e.id WHERE e.id=?',(event_id,))
            if not summary and existing:
                summary=existing[0]['summary'] or ''
            elif underlying:
                summary=f"Underlying-company news for {feed['symbol']} ({underlying}); not a fund-specific announcement.\n"+summary
            event={'id':event_id,
                   'symbol':feed['symbol'],'kind':'news','title':story['title'],'summary':summary,
                   'url':story['url'],'source':feed['label'],'published_at':story['published_at'],'occurs_at':None,
                   'article_text':story.get('article_text',''),'source_date_precision':story.get('source_date_precision')}
            if existing and existing[0]['kind']=='company':
                # The official RSS release is the primary record. Only fill a
                # missing excerpt; keep its timestamp, source and alert history.
                self.store.enrich_feed_excerpt({**event,'kind':'company'})
                continue
            if existing and story.get('source_date_precision')=='day':
                try:
                    old_stamp=parse_time(existing[0]['published_at'])
                    new_stamp=parse_time(story['published_at'])
                    if old_stamp.date()==new_stamp.date() and (existing[0]['precision']=='instant' or old_stamp.time()!=dt.time.min):
                        event['published_at']=existing[0]['published_at']
                        event['source_date_precision']='instant'
                except (TypeError,ValueError):
                    pass
            notify=not existing and notified_candidates<3 and official_newsroom_alert_eligible(feed,story,baseline)
            fresh=self.store.ingest_event(event,notify=notify)
            if notify and fresh:notified_candidates+=1
            if not fresh:self.store.enrich_feed_excerpt(event)
            if not underlying and OFFICIAL_NEWSROOM_ALERT_SOURCES.get(feed['symbol'])==feed['url'].rstrip('/'):
                timezone=self.store.settings()['timezone'];zone=ZoneInfo(timezone)
                announced=announced_earnings_event(event,timezone) or announced_company_event(event,timezone)
                if announced:
                    event_day=parse_time(announced['occurs_at']).astimezone(zone).date()
                    publication_day=dt.date.fromisoformat(event['published_at'][:10]) if event.get('source_date_precision')=='day' else None
                    if event_day>=dt.datetime.now(zone).date() and (publication_day is None or event_day>publication_day):
                        duplicate=False
                        if announced['kind']=='earnings':
                            prior=self.store.rows("SELECT occurs_at FROM events WHERE symbol=? AND kind='earnings' AND occurs_at IS NOT NULL",(feed['symbol'],))
                            for saved in prior:
                                try:
                                    if parse_time(saved['occurs_at']).astimezone(zone).date()==event_day:duplicate=True;break
                                except (ValueError,TypeError,AttributeError):pass
                        if not duplicate:self.store.ingest_event(announced,notify=False)
        self.save_feed_validators(source,{})
        if wordpress:
            with self.store.db() as c:
                if quality['more_pages']:
                    c.execute('''INSERT INTO company_wordpress_pages(feed_id,page,depth) VALUES(?,?,?)
                        ON CONFLICT(feed_id) DO UPDATE SET page=excluded.page,depth=excluded.depth''',
                        (feed['id'],wp_page+1,wp_depth+1))
                else:
                    c.execute('DELETE FROM company_wordpress_pages WHERE feed_id=?',(feed['id'],))
        if jsonfeed:
            next_page=quality.get('next_url')
            seen=[*seen,result['current_url']]
            pending=bool(next_page and next_page not in seen and page_depth<2)
            quality['more_pages']=pending
            quality['page_limit_reached']=bool(next_page and not pending)
            with self.store.db() as c:
                if pending:
                    c.execute('''INSERT INTO company_json_feed_pages(feed_id,next_url,depth,seen) VALUES(?,?,?,?)
                        ON CONFLICT(feed_id) DO UPDATE SET next_url=excluded.next_url,depth=excluded.depth,seen=excluded.seen''',
                        (feed['id'],next_page,page_depth+1,json.dumps(seen)))
                else:
                    c.execute('DELETE FROM company_json_feed_pages WHERE feed_id=?',(feed['id'],))
        if sitemap and children:
            with self.store.db() as c:
                if cursor+1>=len(children):
                    c.execute('DELETE FROM company_sitemap_index_state WHERE feed_id=?',(feed['id'],))
                else:
                    c.execute('UPDATE company_sitemap_index_state SET cursor=? WHERE feed_id=?',(cursor+1,feed['id']))
        partial=bool(quality.get('more_pages') or quality.get('page_limit_reached') or quality.get('invalid_next_url') or (sitemap and children and cursor+1<len(children)) or quality.get('skipped_sitemap') or quality.get('capped') or quality.get('year_boundary') or not result['stories'] or quality.get('undated') or quality.get('offsite_filtered') or quality.get('invalid_link') or quality.get('missing_title') or quality.get('future') or quality.get('unavailable_body') or quality.get('missing_id'))
        source_type='WordPress article API' if wordpress else 'JSON Feed' if jsonfeed else 'News sitemap' if sitemap else 'Newsroom'
        message=f"{source_type} checked; {len(result['stories'])} dated stories found. Original links and publisher dates are retained."
        if partial:
            reasons=[]
            if not result['stories']:reasons.append('no dated same-site stories found')
            if quality.get('undated'):reasons.append(f"{quality['undated']} undated")
            if quality.get('offsite_filtered'):reasons.append(f"{quality['offsite_filtered']} offsite")
            if quality.get('capped'):reasons.append('result limit reached')
            if quality.get('year_boundary'):reasons.append('only the current calendar year is checked')
            if quality.get('more_pages'):reasons.append('another feed page queued')
            if quality.get('page_limit_reached'):reasons.append('feed page limit or loop reached')
            if quality.get('invalid_next_url'):reasons.append('unsupported next-page link')
            if quality.get('skipped_sitemap'):reasons.append('an unsupported sitemap was skipped')
            if sitemap and children and cursor+1<len(children):reasons.append(f'{len(children)-cursor-1} sitemaps still queued')
            if quality.get('invalid_link') or quality.get('missing_title') or quality.get('future'):reasons.append('some entries unavailable')
            if quality.get('unavailable_body') or quality.get('missing_id'):reasons.append('some feed entries lack usable text or identity')
            message+=' Partial coverage ('+', '.join(reasons)+'); open the newsroom for complete coverage.'
        self.store.source(source,feed['label'],'partial' if partial else 'ok',message,True)
    def enrich_intel_release(self):
        return self.enrich_issuer_release('INTC')
    def enrich_issuer_release(self,symbol):
        # Only explicit official feeds and original issuer hosts are eligible.
        options={'INTC':('Intel','www.intc.com','Intel Investor Relations',7),
                 'AMD':('AMD','ir.amd.com','AMD Investor Relations',30),
                 'MRVL':('Marvell','investor.marvell.com','Marvell Investor Relations',30)}
        if symbol not in options:return
        label,host,event_source,days=options[symbol]
        source={'INTC':'intel','AMD':'amd','MRVL':'marvell'}[symbol]+'-release-excerpt'
        health=self.store.rows('SELECT last_attempt,status FROM sources WHERE id=?',(source,))
        if health and health[0]['status']=='error' and health[0]['last_attempt']:
            from .store import parse_time
            if dt.datetime.now(UTC)-parse_time(health[0]['last_attempt'])<dt.timedelta(hours=1):return
        cutoff=(dt.datetime.now(UTC)-dt.timedelta(days=days)).isoformat()
        rows=self.store.rows("SELECT * FROM events WHERE symbol=? AND kind='company' AND source=? AND occurs_at IS NULL AND (summary IS NULL OR TRIM(summary)='') AND published_at>=? ORDER BY published_at DESC LIMIT 1",(symbol,event_source,cutoff))
        if not rows:return
        event=rows[0];url=event['url'];parts=urllib.parse.urlsplit(url)
        if parts.hostname!=host or not re.fullmatch(r'/news-events/press-releases/detail/[0-9]+/[A-Za-z0-9-]+',parts.path) or parts.query or parts.fragment:return
        try:
            excerpt=intel_release_excerpt(fetch(url))
            self.store.enrich_feed_excerpt({**event,'summary':excerpt})
            self.store.source(source,label+' release excerpts','ok','Latest official issuer release excerpt checked. The original release remains linked.',True)
        except Exception as e:self.error(source,label+' release excerpts',e)
    def poll_research_feed(self,f):
        source='researchfeed:'+f['id'];content,info=self.feed_content(f['url'],source)
        if content is None:
            self.save_feed_validators(source,info)
            self.store.source(source,f['label'],'ok','Topic feed unchanged. Excerpts only; not complete coverage.',True)
            return
        quality={};items=feed_events(content,'MARKET',f['label'],base_url=f['url'],quality=quality)
        quality['unusable']=bool(quality.get('examined') and not items)
        evidence_rows=[]
        nuclear_alerts=[]
        from .company_alerts import is_nuclear_sector_milestone
        match_companies=(f['kind']=='news' or f['url']=='https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml')
        instruments=self.store.instruments() if match_companies else []
        for e in items:
            symbol=''
            if match_companies:
                # Attribute broad publisher headlines only when the title or excerpt
                # contains a distinctive company name or an unambiguous ticker.
                # Search-feed membership alone is never treated as proof.
                matches=publisher_mentioned_symbols(e['title'],e['summary'],instruments)
                for matched in matches:
                    attributed={**e,'id':'feed:'+hashlib.sha256((matched+e['url']).encode()).hexdigest(),
                                    'symbol':matched,'kind':'news'}
                    # General publisher coverage is useful research context, but a
                    # ticker mention is not a verified company event. Keep it out
                    # of the alert inbox; issuer releases and SEC filings retain
                    # their existing alert rules.
                    self.store.ingest_event(attributed,notify=False)
                if matches:symbol=', '.join(matches)
            id='rss:'+hashlib.sha256((f['kind']+e['url']).encode()).hexdigest()
            evidence={'id':id,'title':e['title'],'text':e['title']+'\n'+e['summary'],'url':e['url'],'source':e['source'],'published_at':e['published_at'],'symbol':symbol}
            if e.get('source_date_precision'):evidence['source_date_precision']=e['source_date_precision']
            evidence_rows.append((id,f['kind'],json.dumps(evidence)))
            if f['label']=='DOE Nuclear Energy press releases' and is_nuclear_sector_milestone(e['title']):
                nuclear_alerts.append((id,e))
        with self.store.db() as c:
            from .research.evidence_history import ingest as ingest_research_evidence
            ingest_research_evidence(c,evidence_rows,now())
        self.save_feed_validators(source,info,quality)
        if f['label']=='DOE Nuclear Energy press releases' and self.store.rule_matches('NUCLEAR','sector_nuclear'):
            for evidence_id,e in nuclear_alerts:
                body=('Official DOE nuclear-sector milestone. This is sector context; it does not identify a tracked company or establish a company-specific impact.\n'
                      +str(e.get('summary') or 'Review the linked DOE release for project details.'))
                alert_id='nuclear-sector:'+hashlib.sha256(evidence_id.encode()).hexdigest()
                self.store.create_alert(alert_id,None,'NUCLEAR','sector_nuclear',e['title'],body,e['url'])
        capped=bool(quality.get('capped'))
        message='Topic feed checked. Excerpts only; not complete coverage.'
        if capped:message+=f" Only the first 100 of {quality['total']} entries were examined; conditional polling remains disabled while the feed is capped."
        if quality['unusable']:message+=' No entries could be imported; check source links and dates. Conditional polling is disabled for retry.'
        self.store.source(source,f['label'],'partial' if capped or quality['unusable'] else 'ok',message,not quality['unusable'])
    def load_amd_calendar_events(self):
        """Fetch AMD's official upcoming-events page and its linked calendar records."""
        page=fetch(AMD_EVENT_CALENDAR_URL)
        events=[]
        for url in amd_calendar_ics_links(page):
            events.extend(amd_ical_events(fetch(url),url,self.store.settings()['timezone']))
        return events
    def load_amazon_calendar_events(self):
        """Fetch Amazon's official upcoming events and their linked iCalendar records."""
        page=fetch(AMAZON_EVENT_CALENDAR_URL)
        details=amazon_upcoming_event_links(page)
        if len(details)>20:raise ValueError('Amazon Upcoming Events list exceeds the safe review limit')
        events=[]
        for detail_url in details:
            calendar_urls=amazon_ical_links(fetch(detail_url),detail_url)
            if not calendar_urls:raise ValueError('Amazon event detail did not contain a validated Add to Calendar link')
            for calendar_url in calendar_urls:
                events.extend(issuer_ical_events(fetch(calendar_url),calendar_url,'AMZU','Amazon',
                    self.store.settings()['timezone'],calendar_ticker='AMZN',display_symbol='AMZN',
                    summary_note='This is an Amazon company event, shown for AMZU because AMZU tracks Amazon; it is not a fund-specific event.'))
        return events
    def poll_economic_calendar(self):
        force_paused=self.force_paused_calendar
        self.force_paused_calendar=False
        transient_failure=False
        bea_partial=[]
        def load_bea():
            events=[]; failures=[]
            for url in BEA_CALENDAR_URLS:
                try:events.extend(bea_schedule_events(fetch(url)))
                except urllib.error.HTTPError as exc:
                    # Preserve the existing pause on explicit access/rate limits.
                    if exc.code in (403,429):raise
                    failures.append(exc)
                except Exception as exc:failures.append(exc)
            if len(failures)==len(BEA_CALENDAR_URLS):raise failures[0]
            bea_partial.extend(failures)
            return events
        sources=[('calendar:bea','BEA economic release calendar','BEA Release Schedule',load_bea,
                  'Scheduled economic releases checked across this year and next year. Dates can be revised; consult the original schedule.'),
                 ('calendar:fomc','Federal Reserve FOMC calendar','Federal Reserve FOMC Calendar',lambda:fomc_schedule_events(fetch(FOMC_CALENDAR_URL)),
                  'Scheduled meeting dates checked against the official Federal Reserve calendar. Announcement times are not specified there.'),
                 ('calendar:be','Bloom Energy event calendar','Bloom Energy Event Calendar',lambda:bloom_energy_calendar_events(fetch(BLOOM_EVENT_CALENDAR_URL),self.store.settings()['timezone']),
                  'Issuer event dates checked. Date-only entries use issuer source links; consult them for schedule changes.'),
                 ('calendar:avgo','Broadcom event calendar','Broadcom Investor Relations Event Calendar',lambda:broadcom_calendar_events(fetch(BROADCOM_EVENT_CALENDAR_URL),self.store.settings()['timezone']),
                  'Official issuer events checked. Scheduled times use Eastern Time; consult the original source for changes.'),
                 ('calendar:amd','AMD event calendar','AMD Investor Relations Event Calendar',self.load_amd_calendar_events,
                  'Official issuer events checked from AMD’s Add to Calendar records; consult the source for changes.'),
                 ('calendar:nvda','NVIDIA event calendar','NVIDIA Investor Relations Event Calendar',lambda:nvidia_calendar_events(fetch(NVIDIA_EVENT_CALENDAR_URL),self.store.settings()['timezone']),
                  'Official issuer events checked from NVIDIA’s Event RSS feed; consult the source for changes.'),
                 ('calendar:msft','Microsoft earnings calendar','Microsoft Investor Relations Calendar',lambda:microsoft_earnings_calendar_events(fetch(MICROSOFT_IR_URL),self.store.settings()['timezone']),
                  'Official issuer earnings date checked from Microsoft Investor Relations; no event time is inferred.'),
                 ('calendar:pltr','Palantir event calendar','Palantir Investor Relations Events',lambda:palantir_calendar_events(fetch(PALANTIR_EVENTS_URL),self.store.settings()['timezone']),
                  'Official investor-relations event dates checked. Listed dates do not specify an event time.'),
                 ('calendar:nbis','Nebius event calendar','Nebius Investor Relations Event Calendar',lambda:nebius_calendar_events(fetch(NEBIUS_EVENT_CALENDAR_URL),self.store.settings()['timezone']),
                  'Official investor-relations event dates and stated times checked; no unlisted time is inferred.'),
                 ('calendar:meta','Meta event calendar','Meta Investor Relations Events',lambda:meta_calendar_events(fetch(META_EVENT_CALENDAR_URL),self.store.settings()['timezone']),
                  'Official investor-relations event dates checked. Date-only records do not include an inferred event time.'),
                 ('calendar:amzn','Amazon event calendar','Amazon Investor Relations Event Calendar',self.load_amazon_calendar_events,
                  'Official issuer events checked from Amazon’s Add to Calendar records; events are shown for AMZU as underlying-company context.'),
                 ('calendar:rddt','Reddit event calendar','Reddit Investor Relations Events',lambda:reddit_calendar_events(fetch(REDDIT_EVENT_CALENDAR_URL),self.store.settings()['timezone']),
                  'Official investor-relations dates checked; only dated records from the Upcoming Events section are imported.'),
                 ('calendar:bls','BLS economic release calendar','BLS Economic Release Calendar',lambda:bls_schedule_events(fetch(BLS_CALENDAR_URL)),
                  'Scheduled labor and inflation releases checked against the official BLS calendar. Dates can be revised; consult the original schedule.')]
        empty_ok={'calendar:avgo','calendar:amd','calendar:nvda','calendar:msft','calendar:pltr','calendar:nbis','calendar:meta','calendar:amzn','calendar:rddt'}
        empty_partial={'calendar:be'}
        issuer_reconcile={'calendar:amd','calendar:nvda','calendar:msft','calendar:pltr','calendar:nbis','calendar:meta','calendar:amzn','calendar:rddt'}
        for source_id,label,source_name,load_events,message in sources:
            if not force_paused:
                saved=self.store.rows('SELECT status FROM sources WHERE id=?',(source_id,))
                if saved and saved[0]['status']=='paused':continue
            try:
                events=list({event['id']:event for event in load_events()}.values())
                no_events_partial=(not events and source_id in empty_partial) or (source_id=='calendar:bea' and bool(bea_partial))
                if source_id=='calendar:bea' and bea_partial:transient_failure=True
                if not events and source_id not in empty_ok and not no_events_partial:raise ValueError('No upcoming dates were found in the official schedule')
                with self.store.db() as c:
                    for event in events:
                        if source_name=='Bloom Energy Event Calendar' or source_id in issuer_reconcile:
                            existing=c.execute("SELECT occurs_at FROM events WHERE symbol=? AND kind=? AND id<>? AND occurs_at IS NOT NULL",(event['symbol'],event['kind'],event['id'])).fetchall()
                            event_day=dt.datetime.fromisoformat(event['occurs_at']).astimezone(ZoneInfo(self.store.settings()['timezone'])).date()
                            if any(dt.datetime.fromisoformat(row['occurs_at']).astimezone(ZoneInfo(self.store.settings()['timezone'])).date()==event_day for row in existing):continue
                        c.execute('''INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)
                            ON CONFLICT(id) DO UPDATE SET title=excluded.title,url=excluded.url,
                            occurs_at=excluded.occurs_at,published_at=excluded.published_at,
                            source=excluded.source,summary=excluded.summary''',
                            tuple(event[k] for k in ['id','symbol','kind','title','url','published_at','occurs_at','source','summary']))
                    retained={e['id'] for e in events}
                    timezone=self.store.settings()['timezone']
                    today=dt.datetime.now(UTC).astimezone(ZoneInfo(timezone)).date()
                    for row in c.execute('SELECT id,source,occurs_at FROM events WHERE source IN (?,?)',(source_name,source_name+' (date only)')).fetchall():
                        event=dict(row)
                        if not event['occurs_at'] or event['id'] in retained:continue
                        if no_events_partial:continue
                        day=date_only_event_day(event,timezone) if is_date_only_event(event) else dt.datetime.fromisoformat(event['occurs_at'].replace('Z','+00:00')).astimezone(ZoneInfo(timezone)).date()
                        # Preserve past scheduled dates for the agenda. Their presence
                        # records a source schedule, not confirmation the event occurred.
                        if day>=today:c.execute('DELETE FROM events WHERE id=?',(event['id'],))
                if no_events_partial:
                    detail=('One BEA schedule could not be checked. Available dates were updated and previously saved dates were preserved; the missing year will be retried.' if source_id=='calendar:bea' else 'The official issuer feed responded and parsed, but returned no dated upcoming event entries. Existing future dates are preserved; this does not establish that no company events are scheduled.')
                    self.store.source(source_id,label,'partial',detail,True)
                else:
                    detail=(f'{len(events)} upcoming events. ' if source_id in empty_ok else f'{len(events)} ')+message
                    self.store.source(source_id,label,'ok',detail,True)
            except Exception as e:
                cause=e
                while isinstance(cause,urllib.error.URLError) and isinstance(cause.reason,BaseException):cause=cause.reason
                transient_failure|=isinstance(cause,(socket.gaierror,TimeoutError,ConnectionError,ssl.SSLError))
                self.error(source_id,label,e)
        # Retry temporary network failures sooner than an otherwise healthy
        # six-hour schedule, while keeping blocked or malformed sources paced.
        self.calendar_interval=900 if transient_failure else 21600
    def poll_treasury_yields(self,moment=None):
        moment=moment or dt.datetime.now(UTC);local_day=moment.astimezone(ZoneInfo(self.store.settings()['timezone'])).date()
        month=local_day.year*12+local_day.month-1
        months=[(month//12,month%12+1)]
        url=lambda year,number:TREASURY_YIELD_CURVE_URL.format(month=f'{year}{number:02d}')
        documents=[]
        for year in (local_day.year,local_day.year-1):
            csv_url=TREASURY_YIELD_CSV_URL.format(year=year)
            try:
                document=fetch(csv_url);rows=treasury_yield_curve_rows(document)
            except Exception:break  # keep what was already read; the old page is the fallback only when no CSV had rows
            documents.append((csv_url,document))
            if len(rows)>=2:break
        if not any(treasury_yield_curve_rows(document) for _,document in documents):
          current_url=url(*months[0]);documents=[(current_url,fetch(current_url))]
        if len(treasury_yield_curve_rows(documents[0][1]))<2 and 'TextView' in documents[0][0]:
            previous=month-1;previous_month=(previous//12,previous%12+1)
            previous_url=url(*previous_month);documents.append((previous_url,fetch(previous_url)))
        evidence=treasury_yield_curve_evidence(documents,moment)
        with self.store.db() as c:
            c.execute('INSERT INTO research_evidence VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',
                      (evidence['id'],'macro',json.dumps(evidence,ensure_ascii=False),now()))
        date=evidence['id'].rsplit(':',1)[-1]
        self.store.source('treasury-yields','U.S. Treasury yield curve','ok',
                          f'Official par-yield data saved for {date}; latest available trading date is shown with its prior available-data comparison.',True)
        return evidence
    def price_one(self):
        active=[i for i in self.store.instruments() if i['verified'] and i['status']=='watching']
        tracked={i['symbol'] for i in active}
        # Sector ETFs for Market Breakdown and SPY for the holdings-vs-SPY comparison ride the same paced queue, after the user's own tickers.
        if active:active+=[{'symbol':symbol} for symbol in [*SECTOR_BENCHMARKS,'SPY'] if symbol not in tracked]
        pending=[]
        for i in active:
            s=self.store.rows('SELECT last_success,last_attempt FROM sources WHERE id=?',('price:'+i['symbol'],))
            # Retry failures after an hour; refresh successful daily histories every 20 hours.
            if not s or not s[0]['last_attempt'] or (dt.datetime.now(UTC)-dt.datetime.fromisoformat(s[0]['last_attempt'])).total_seconds()>(72000 if s[0]['last_success'] and s[0]['last_success']==s[0]['last_attempt'] else 3600):pending.append(i)
        if not pending:return
        i=pending[0];today=dt.datetime.now(UTC).astimezone(ZoneInfo('America/New_York')).date();start=today-dt.timedelta(days=730);end=today-dt.timedelta(days=1)
        try:
            if self.key:
                provider='Massive';source_label='Massive · end of day'
                url=f"https://api.massive.com/v2/aggs/ticker/{urllib.parse.quote(i['symbol'],safe='')}/range/1/day/{start}/{end}?adjusted=true&sort=asc&limit=5000"
                data=get_json(url,{'Authorization':'Bearer '+self.key})
                raw_bars=data.get('results',[])
            elif self.alpaca_key and self.alpaca_secret:
                provider='Alpaca SIP';source_label='Alpaca SIP · daily'
                # Completed historical SIP bars may be available without the paid
                # real-time plan, but Paper Only accounts remain limited to IEX.
                params=urllib.parse.urlencode({'timeframe':'1Day','start':start.isoformat(),'end':end.isoformat(),'adjustment':'all','feed':'sip','sort':'asc','limit':1000})
                url=f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(i['symbol'],safe='')}/bars?{params}"
                headers={'APCA-API-KEY-ID':self.alpaca_key,'APCA-API-SECRET-KEY':self.alpaca_secret,'Accept':'application/json'}
                try:data=get_json(url,headers)
                except urllib.error.HTTPError as e:
                    if e.code!=403:raise
                    # Preserve daily coverage if a key or account cannot access SIP.
                    provider='Alpaca IEX';source_label='Alpaca IEX · daily'
                    iex_params=urllib.parse.urlencode({'timeframe':'1Day','start':start.isoformat(),'end':end.isoformat(),'adjustment':'all','feed':'iex','sort':'asc','limit':1000})
                    iex_url=f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(i['symbol'],safe='')}/bars?{iex_params}"
                    data=get_json(iex_url,headers)
                raw_bars=data.get('bars',[])
            else:
                raise ValueError('Connect Alpaca or Massive in Settings to enable daily price history')
            bars=[]
            for b in raw_bars:
                stamp=b['t']
                if isinstance(stamp,(int,float)):
                    date=dt.datetime.fromtimestamp(stamp/1000,UTC).astimezone(ZoneInfo('America/New_York')).date()
                else:
                    date=dt.datetime.fromisoformat(str(stamp).replace('Z','+00:00')).astimezone(ZoneInfo('America/New_York')).date()
                # Keep only completed daily bars; today's bar may still be forming.
                if date>=today:continue
                bars.append({'date':date.isoformat(),'close':b['c'],'open':b['o'],'high':b['h'],'low':b['l'],'volume':b['v']})
            if not bars:raise ValueError('No daily data returned')
            old=self.store.rows('SELECT last_success FROM sources WHERE id=?',('price:'+i['symbol'],))
            self.store.put_bars(i['symbol'],bars,source=source_label)
            try:self.store.evaluate_portfolio_weight_limits()
            except Exception:self.store.source('portfolio:weight-limits','Portfolio weight alerts','error','Weight limits could not be checked; no weight result was recorded.')
            if i['symbol'] in tracked and old and old[0]['last_success'] and (today-dt.date.fromisoformat(bars[-1]['date'])).days<=4:self.store.technical_alerts(i['symbol'])
            self.store.source('price:'+i['symbol'],i['symbol']+' prices','ok',f'Daily history updated from {provider}.',True)
            source_id='massive' if provider=='Massive' else 'alpaca-daily'
            label='Massive daily data' if provider=='Massive' else f'{provider} daily history'
            self.store.source(source_id,label,'ok',f"Updated {i['symbol']} from {provider}. {len(pending)-1} instruments remain in the paced history queue.",True)
        except Exception as e:
            source_id='massive' if self.key else 'alpaca-daily'
            label='Massive daily data' if self.key else 'Alpaca daily history'
            self.error(source_id,label,e);self.error('price:'+i['symbol'],i['symbol']+' prices',e);raise

    def live_price_label(self):
        return price_feed(self.store.settings().get('alpaca_price_feed','iex'))['market_label']
    def check_live_prices(self):
        with self.live_lock:
            if self.stop.is_set():
                return
            moment=time.monotonic()
            if moment<self.live_retry_until or (self.last_live and moment-self.last_live<15):
                return
            feed=self.store.settings().get('alpaca_price_feed','iex')
            massive=feed=='massive_delayed'
            configured=bool(self.key if massive else self.alpaca_key and self.alpaca_secret)
            interval=60 if not configured or feed in ('delayed_sip','massive_delayed') else 15
            if self.last_live and moment-self.last_live<interval:
                return
            self.last_live=moment
            source_id='massive-snapshot' if massive else 'alpaca'
            label=price_feed(feed)['market_label']
            if not configured:
                detail=('Connect a Massive key and a plan that includes delayed snapshots.' if massive
                        else 'Connect Alpaca market data in Settings. Basic includes real-time prices from IEX.')
                self.store.source(source_id,label,'setup',detail)
                return
            try:
                self.live_one()
            except urllib.error.HTTPError as e:
                if e.code==429:
                    try:
                        wait=max(60,int(e.headers.get('Retry-After','60'))) if e.headers else 60
                    except ValueError:
                        wait=60
                    self.live_retry_until=time.monotonic()+wait
                    self.store.source(source_id,label,'error',f'Price provider rate limit (HTTP 429). Retrying in {wait} seconds.')
                else:
                    if e.code in (401,403):
                        self.live_retry_until=time.monotonic()+300
                    self.error(source_id,label,e)
            except Exception as e:
                self.error(source_id,label,e)
            else:
                if feed in ('iex','sip','delayed_sip'):
                    self.backfill_market_minutes(feed)

    def backfill_market_minutes(self,feed):
        """Fill the Market Screen's lookback after a late start or interrupted polling."""
        end=dt.datetime.now(UTC).replace(second=0,microsecond=0)
        if feed=='delayed_sip':
            end-=dt.timedelta(minutes=16)
        local=end.astimezone(ZoneInfo('America/New_York'))
        market_open=local.replace(hour=9,minute=30).astimezone(UTC)
        if local.weekday()>=5 or not dt.timedelta(minutes=5)<=end-market_open<=dt.timedelta(hours=10,minutes=30):
            return
        backfill_key=(feed,local.date(),local.hour)
        if getattr(self,'last_minute_backfill',None)==backfill_key:
            return
        self.last_minute_backfill=backfill_key
        start=market_open
        # Use the same market feed and avoid overwriting data already captured by snapshots.
        symbols=[item['symbol'] for item in self.store.instruments()
                 if item['verified'] and item['status']=='watching' and re.fullmatch(r'[A-Z0-9.\-]{1,20}',item['symbol'])]
        symbols=list(dict.fromkeys([*symbols,*REFERENCE_SYMBOLS]))
        headers={'APCA-API-KEY-ID':self.alpaca_key,'APCA-API-SECRET-KEY':self.alpaca_secret,'Accept':'application/json'}
        count=0
        try:
            for offset in range(0,len(symbols),30):
                batch=symbols[offset:offset+30]
                params=urllib.parse.urlencode({'symbols':','.join(batch),'timeframe':'1Min','feed':'sip' if feed=='delayed_sip' else feed,
                                               'start':start.isoformat(),'end':end.isoformat(),'limit':10000,'adjustment':'raw'})
                rows=[]
                token=''
                for _ in range(3):
                    query=params+('&'+urllib.parse.urlencode({'page_token':token}) if token else '')
                    result=get_json('https://data.alpaca.markets/v2/stocks/bars?'+query,headers)
                    for symbol in batch:
                        for bar in (result.get('bars') or {}).get(symbol,[]):
                            try:
                                stamp=dt.datetime.fromisoformat(bar['t'].replace('Z','+00:00')).astimezone(UTC)
                                o,h,l,c,v=(float(bar[key]) for key in ('o','h','l','c','v'))
                                if start<=stamp<end and all(math.isfinite(value) for value in (o,h,l,c,v)) and 0<l<=min(o,c)<=max(o,c)<=h and v>=0:
                                    rows.append((symbol,stamp.isoformat(),o,h,l,c,v,feed))
                            except (KeyError,TypeError,ValueError,OverflowError,AttributeError):
                                continue
                    next_token=result.get('next_page_token')
                    if not next_token or token==next_token:
                        break
                    token=next_token
                with self.store.db() as connection:
                    connection.executemany('INSERT OR IGNORE INTO intraday_bars(symbol,timestamp,open,high,low,close,volume,feed) VALUES(?,?,?,?,?,?,?,?)',rows)
                count+=len(rows)
            self.store.source('alpaca-minute-backfill','Alpaca minute history','ok' if count else 'partial',
                              f'{count} matching minute bars available for the Market Screen lookback.',bool(count))
        except Exception as error:
            self.error('alpaca-minute-backfill','Alpaca minute history',error)

    def persist_live_market_quote(self,symbol,quote,minute,active_symbols):
        saved_company=symbol in active_symbols and self.store.put_live_snapshot(symbol,quote,minute)
        saved_benchmark=symbol in REFERENCE_SYMBOLS and self.store.put_market_benchmark_quote(symbol,quote)
        if saved_benchmark and symbol not in active_symbols and minute:
            try:
                stamp=dt.datetime.fromisoformat(minute['timestamp'].replace('Z','+00:00')).astimezone(UTC)
                o,h,l,c,v=(float(minute[key]) for key in ('open','high','low','close','volume'))
                if all(math.isfinite(value) for value in (o,h,l,c,v)) and 0<l<=min(o,c)<=max(o,c)<=h and v>=0:
                    with self.store.db() as connection:
                        connection.execute('INSERT OR REPLACE INTO intraday_bars(symbol,timestamp,open,high,low,close,volume,feed) VALUES(?,?,?,?,?,?,?,?)',
                                           (symbol,stamp.isoformat(),o,h,l,c,v,quote['feed']))
            except (KeyError,TypeError,ValueError,OverflowError,AttributeError):
                pass
        return saved_company,saved_benchmark

    def live_one(self):
        active=[i for i in self.store.instruments() if i['verified'] and i['status']=='watching' and re.fullmatch(r'[A-Z0-9.\-]{1,20}',i['symbol'])]
        symbols=list(dict.fromkeys(i['symbol'] for i in active))
        feed=self.store.settings().get('alpaca_price_feed','iex')
        if feed not in PRICE_FEEDS:feed='iex'
        feed_name=price_feed(feed)['name']
        label=price_feed(feed)['market_label']
        # With Alpaca keys saved, still request the market references (SPY, QQQ, SMH and the sector funds) so a fresh
        # install shows prices before any company identity has been confirmed.
        if not symbols and not (feed in ('iex','sip') and self.alpaca_key and self.alpaca_secret):
            source_id='massive-snapshot' if feed=='massive_delayed' else 'alpaca'
            self.store.source(source_id,label,'setup','Confirm active ticker identities to enable market snapshots.');return
        if feed=='massive_delayed':
            self.live_massive_delayed(symbols,label)
            return
        if feed=='delayed_sip':
            self.live_delayed_sip(symbols,label)
            return
        active_symbols=set(symbols)
        request_symbols=list(dict.fromkeys([*symbols,*REFERENCE_SYMBOLS]))
        query=urllib.parse.urlencode({'symbols':','.join(request_symbols),'feed':feed})
        data=get_json('https://data.alpaca.markets/v2/stocks/snapshots?'+query,{'APCA-API-KEY-ID':self.alpaca_key,'APCA-API-SECRET-KEY':self.alpaca_secret,'Accept':'application/json'})
        snapshots=data if isinstance(data,dict) else {}
        updated=0;minute_count=0;benchmark_updated=0;fresh_count=0;iex_trade_checks={}
        checked_at=dt.datetime.now(UTC);freshness=dt.timedelta(minutes=price_feed(feed)['freshness_minutes'])
        for symbol in request_symbols:
            item=snapshots.get(symbol)
            if not isinstance(item,dict):continue
            trade=item.get('latestTrade') or {};minute=item.get('minuteBar') or {};day=item.get('dailyBar') or {};previous=item.get('prevDailyBar') or {}
            def stamp(value):
                try:
                    parsed=dt.datetime.fromisoformat(str(value).replace('Z','+00:00'))
                    return parsed.astimezone(UTC) if parsed.tzinfo else None
                except (TypeError,ValueError):return None
            trade_stamp=stamp(trade.get('t'));minute_stamp=stamp(minute.get('t'))
            if feed=='iex' and trade_stamp is not None and trade.get('p') is not None:
                iex_trade_checks[symbol]={'price':trade.get('p'),'traded_at':trade_stamp.isoformat()}
            latest_quote=item.get('latestQuote') or {}
            quote_stamp=stamp(latest_quote.get('t')) if isinstance(latest_quote,dict) else None
            def quote_number(name):
                try:
                    value=float(latest_quote.get(name))
                    return value if math.isfinite(value) and value>=0 else None
                except (TypeError,ValueError,OverflowError,AttributeError):return None
            use_minute=minute_stamp is not None and (trade_stamp is None or minute_stamp>trade_stamp)
            rawstamp=minute.get('t') if use_minute else trade.get('t')
            close=minute.get('c') if use_minute else trade.get('p')
            if not rawstamp or close is None:continue
            quote={'timestamp':rawstamp,'close':close,'previous_close':previous.get('c'),'open':day.get('o'),'high':day.get('h'),'low':day.get('l'),'volume':day.get('v'),'feed':feed,
                   'bid':quote_number('bp'),'ask':quote_number('ap'),'bid_size':quote_number('bs'),'ask_size':quote_number('as'),
                   'quote_timestamp':quote_stamp.isoformat() if quote_stamp else None,
                   'bid_exchange':latest_quote.get('bx') if isinstance(latest_quote,dict) else None,
                   'ask_exchange':latest_quote.get('ax') if isinstance(latest_quote,dict) else None}
            bar={'timestamp':minute.get('t'),'open':minute.get('o'),'high':minute.get('h'),'low':minute.get('l'),'close':minute.get('c'),'volume':minute.get('v')} if minute.get('t') is not None else None
            company_saved,benchmark_saved=self.persist_live_market_quote(symbol,quote,bar,active_symbols)
            if company_saved:
                updated+=1;minute_count+=bool(bar)
                chosen_stamp=minute_stamp if use_minute else trade_stamp
                if chosen_stamp and dt.timedelta(0)<=checked_at-chosen_stamp<=freshness:fresh_count+=1
            if benchmark_saved:benchmark_updated+=1
        # Reuse the existing snapshot request. Saving a two-hour sample here avoids
        # a second Alpaca poller while retaining exact IEX trade times and prices.
        if iex_trade_checks and time.monotonic()-self.last_iex_trade_sample>=7200:
            if self.store.record_iex_trade_checks(iex_trade_checks,now()):
                self.last_iex_trade_sample=time.monotonic()
        status=('ok' if benchmark_updated else 'partial') if not symbols else ('ok' if updated==len(symbols) else 'partial')
        feed_scope=('IEX is one exchange, not consolidated U.S. market coverage.' if feed=='iex' else
                    'The SIP sample is delayed by 15 minutes.' if feed=='delayed_sip' else
                    'SIP covers U.S. exchanges in real time, subject to the account subscription.')
        message=(f'{updated} of {len(symbols)} confirmed symbols returned usable Alpaca snapshots from {feed_name}; '
                 f'{minute_count} latest minute bars were supplied. Market references saved: {benchmark_updated}/{len(REFERENCE_SYMBOLS)}. '
                 f'{fresh_count} of {updated} returned company snapshots have timestamps within {int(freshness.total_seconds()/60)} minutes; older snapshots can be normal outside trading hours. {feed_scope}')
        if not symbols:message=(f'No companies are confirmed yet, so only the market references were requested from {feed_name}: '
                                f'{benchmark_updated}/{len(REFERENCE_SYMBOLS)} saved. Confirm company identities in Watchlists to price them.')
        elif not updated:message+=' No usable quotes were returned on this check; this can happen outside trading hours or for unavailable symbols.'
        self.store.source('alpaca',label,status,message,updated>0 or benchmark_updated>0)

    def live_massive_delayed(self,symbols,label):
        """Read Massive's batched 15-minute delayed full-market snapshot endpoint."""
        active_symbols=set(symbols)
        request_symbols=list(dict.fromkeys([*symbols,*REFERENCE_SYMBOLS]))
        params=urllib.parse.urlencode({'tickers':','.join(request_symbols)})
        data=get_json('https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers?'+params,
                      {'Authorization':'Bearer '+self.key,'Accept':'application/json'})
        records=data.get('tickers',[]) if isinstance(data,dict) else []
        if not isinstance(records,list):records=[]
        if isinstance(data,dict) and data.get('status') not in (None,'OK','DELAYED'):
            raise ValueError('Massive did not return a usable snapshot response')

        def bar_time(value):
            try:
                # Massive snapshot minute bars use Unix milliseconds.
                stamp=float(value)
                return dt.datetime.fromtimestamp(stamp/1000,UTC) if stamp>0 else None
            except (OverflowError,OSError,TypeError,ValueError):return None

        snapshots={str(item.get('ticker','')).upper():item for item in records if isinstance(item,dict)}
        updated=0;minute_count=0;benchmark_updated=0
        for symbol in request_symbols:
            item=snapshots.get(symbol)
            if not isinstance(item,dict):continue
            minute=item.get('min') or {};day=item.get('day') or {};previous=item.get('prevDay') or {}
            stamp=bar_time(minute.get('t'))
            close=minute.get('c')
            if stamp is None or close is None:continue
            quote={'timestamp':stamp.isoformat(),'close':close,'previous_close':previous.get('c'),
                   'open':day.get('o'),'high':day.get('h'),'low':day.get('l'),'volume':day.get('v'),
                   'feed':'massive_delayed'}
            bar={'timestamp':stamp.isoformat(),'open':minute.get('o'),'high':minute.get('h'),
                 'low':minute.get('l'),'close':close,'volume':minute.get('v')}
            company_saved,benchmark_saved=self.persist_live_market_quote(symbol,quote,bar,active_symbols)
            if company_saved:updated+=1;minute_count+=1
            if benchmark_saved:benchmark_updated+=1
        status='ok' if updated==len(symbols) else 'partial'
        message=(f'{updated} of {len(symbols)} confirmed symbols returned Massive consolidated snapshots; '
                 f'{minute_count} delayed minute bars were saved. Market references saved: {benchmark_updated}/{len(REFERENCE_SYMBOLS)}. '
                 'Massive Starter snapshots are delayed by 15 minutes; provider timestamps determine freshness.')
        if not updated:message+=' No usable minute bars were returned on this check; this can happen outside trading hours or for unavailable symbols.'
        self.store.source('massive-snapshot',label,status,message,updated>0)

    def live_delayed_sip(self,symbols,label):
        """Read consolidated one-minute bars outside Alpaca's 15-minute live-data window."""
        headers={'APCA-API-KEY-ID':self.alpaca_key,'APCA-API-SECRET-KEY':self.alpaca_secret,'Accept':'application/json'}
        # Historical SIP outside the recent-data window may be available to
        # eligible accounts; Paper Only accounts remain limited to IEX.
        # Keep a one-minute safety margin beyond the documented cutoff.
        as_of=(dt.datetime.now(UTC)-dt.timedelta(minutes=16)).replace(second=0,microsecond=0)
        stamp=as_of.isoformat().replace('+00:00','Z')
        window_start=(as_of-dt.timedelta(minutes=5)).isoformat().replace('+00:00','Z')
        active_symbols=set(symbols)
        request_symbols=list(dict.fromkeys([*symbols,*REFERENCE_SYMBOLS]))
        common={'symbols':','.join(request_symbols),'feed':'sip','sort':'asc','limit':10000}
        minute_params=urllib.parse.urlencode({**common,'timeframe':'1Min','start':window_start,'end':stamp,'adjustment':'all'})
        minute_data=get_json('https://data.alpaca.markets/v2/stocks/bars?'+minute_params,headers)
        minute_rows=minute_data.get('bars',{}) if isinstance(minute_data,dict) else {}
        if not isinstance(minute_rows,dict):minute_rows={}

        # A short daily-bar range supplies the same-session open/high/low/volume
        # and prior close without relying on a separate paid latest-snapshot feed.
        local_day=as_of.astimezone(ZoneInfo('America/New_York')).date()
        daily_params=urllib.parse.urlencode({**common,'timeframe':'1Day','start':(local_day-dt.timedelta(days=7)).isoformat(),'end':stamp,'adjustment':'all'})
        daily_data=get_json('https://data.alpaca.markets/v2/stocks/bars?'+daily_params,headers)
        daily_rows=daily_data.get('bars',{}) if isinstance(daily_data,dict) else {}
        if not isinstance(daily_rows,dict):daily_rows={}

        def bar_time(bar):
            try:
                parsed=dt.datetime.fromisoformat(str(bar.get('t','')).replace('Z','+00:00'))
                return parsed.astimezone(UTC) if parsed.tzinfo else None
            except (TypeError,ValueError):return None

        updated=0;benchmark_updated=0
        for symbol in request_symbols:
            minute_candidates=[bar for bar in (minute_rows.get(symbol) or []) if isinstance(bar,dict) and bar_time(bar)]
            if not minute_candidates:continue
            minute=max(minute_candidates,key=lambda bar:bar_time(bar))
            minute_stamp=bar_time(minute)
            close=minute.get('c')
            if minute_stamp is None or close is None:continue
            session_day=minute_stamp.astimezone(ZoneInfo('America/New_York')).date()
            daily_candidates=[bar for bar in (daily_rows.get(symbol) or []) if isinstance(bar,dict) and bar_time(bar)]
            daily_candidates.sort(key=bar_time)
            same_day=[bar for bar in daily_candidates if bar_time(bar).astimezone(ZoneInfo('America/New_York')).date()==session_day]
            prior_day=[bar for bar in daily_candidates if bar_time(bar).astimezone(ZoneInfo('America/New_York')).date()<session_day]
            daily=same_day[-1] if same_day else None
            previous=prior_day[-1].get('c') if prior_day else None
            quote={'timestamp':minute_stamp.isoformat(),'close':close,'previous_close':previous,
                   'open':daily.get('o') if daily else None,'high':daily.get('h') if daily else None,
                   'low':daily.get('l') if daily else None,'volume':daily.get('v') if daily else None,
                   'feed':'delayed_sip'}
            bar={'timestamp':minute_stamp.isoformat(),'open':minute.get('o'),'high':minute.get('h'),
                 'low':minute.get('l'),'close':close,'volume':minute.get('v')}
            company_saved,benchmark_saved=self.persist_live_market_quote(symbol,quote,bar,active_symbols)
            if company_saved:updated+=1
            if benchmark_saved:benchmark_updated+=1
        status='ok' if updated==len(symbols) else 'partial'
        message=(f'{updated} of {len(symbols)} confirmed symbols returned consolidated SIP one-minute bars; '
                 f'market references saved: {benchmark_updated}/{len(REFERENCE_SYMBOLS)}. '
                 'The requested endpoint is kept at least 16 minutes behind current time and refreshed about once per minute. '
                 'Quotes show the bar timestamp; historical SIP prices may be unavailable for unsupported or inactive symbols.')
        if not updated:message+=' No usable bars were returned on this check; this can happen outside trading hours or when no eligible market data is available.'
        self.store.source('alpaca',label,status,message,updated>0)

def news_events(data,symbol):
    """Keep publisher excerpts and original links; never download/paywall-bypass articles."""
    result=[]
    for article in (data.get('results') or [])[:1000]:
        if not isinstance(article,dict) or symbol not in (article.get('tickers') or []):continue
        try:
            url=public_url(article.get('article_url',''));date=dt.datetime.fromisoformat(article['published_utc'].replace('Z','+00:00'))
            if date.tzinfo is None or date>dt.datetime.now(UTC):continue
        except (ValueError,KeyError,TypeError):continue
        title=re.sub('<[^>]*>','',str(article.get('title',''))).strip()[:400]
        if not title:continue
        result.append({'id':'news:'+hashlib.sha256((symbol+url).encode()).hexdigest(),'symbol':symbol,'kind':'news','title':title,'url':url,'published_at':date.astimezone(UTC).isoformat(),'occurs_at':None,'source':str((article.get('publisher') if isinstance(article.get('publisher'),dict) else {}).get('name','Publisher via Massive'))[:160],'summary':re.sub('<[^>]*>','',str(article.get('description') or '')).strip()[:2500]})
    return result


def filing_notifiable(form,instrument):
    meaningful={'4','4/A','8-K','8-K/A','10-K','10-K/A','10-Q','10-Q/A','6-K','20-F','SC 13D','SC 13D/A','SC 13G','SC 13G/A','13D','13G','SCHEDULE 13D','SCHEDULE 13G','SCHEDULE 13D/A','SCHEDULE 13G/A'}
    if form not in meaningful:return False
    profile=instrument.get('tracking')
    return form not in ['4','4/A'] or not profile or profile.get('role')=='reported_core'
