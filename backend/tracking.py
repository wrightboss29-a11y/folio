"""Explicit setup of Wright's supplied snapshot. This module never creates positions."""
import hashlib
import json
from urllib.parse import urlencode
from .universe import seed_instruments

SNAPSHOT_DATE='2026-10-10'
TECHMEME_FEED_URL='https://www.techmeme.com/feed.xml'
UNDERLYINGS={'AMZU':'AMZN','NEBX':'NBIS','RKLX':'RKLB','SHPU':'SHOP','TEMT':'TEM','MULL':'MU','GGLL':'GOOGL','CRWU':'CRWV','CRWG':'CRWV','METU':'META','PLTU':'PLTR','RDTL':'RDDT','NOWL':'NOW'}
FUND_NAMES={'AMZU':'Direxion Daily AMZN Bull 2X ETF','NEBX':'Tradr 2X Long NBIS Daily ETF','RKLX':'Defiance Daily Target 2X Long RKLB ETF','SHPU':'Direxion Daily SHOP Bull 2X ETF','TEMT':'Tradr 2X Long TEM Daily ETF','MULL':'GraniteShares 2x Long MU Daily ETF','GGLL':'Direxion Daily GOOGL Bull 2X ETF','CRWU':'T-REX 2X Long CRWV Daily Target ETF','CRWG':'Leverage Shares 2X Long CRWV Daily ETF','METU':'Direxion Daily META Bull 2X ETF','PLTU':'Direxion Daily PLTR Bull 2X ETF','RDTL':'GraniteShares 2x Long RDDT Daily ETF','NOWL':'GraniteShares 2x Long NOW Daily ETF','SGOV':'iShares 0-3 Month Treasury Bond ETF','XLU':'State Street Utilities Select Sector SPDR ETF'}
PRIMARY={'VCX':'https://fundrise.com/verge','BNKU':'https://www.bmoetn.com/ETN/BNKU.P/','NOWL':'https://graniteshares.com/etfs/nowl/','RDTL':'https://graniteshares.com/etfs/rdtl/','MULL':'https://graniteshares.com/etfs/mull/','RKLX':'https://www.defianceetfs.com/rklx/','TEMT':'https://www.tradretfs.com/temt','NEBX':'https://www.tradretfs.com/etfs','CRWU':'https://www.rexshares.com/crwu/','CRWG':'https://leverageshares.com/us/documents/fact_sheets/Leverage-Shares-ETFs-Factsheet-CRWG.pdf','SGOV':'https://www.ishares.com/us/products/314116/','XLU':'https://www.ssga.com/us/en/institutional/etfs/state-street-utilities-select-sector-spdr-etf-xlu'}
OFFICIAL_FEEDS=(
    ('NVDA','NVIDIA Investor Relations','https://nvidianews.nvidia.com/cats/press_release.xml'),
    ('AXON','Axon Investor Relations · Press Releases','https://investor.axon.com/press-releases?pagetemplate=rss'),
    ('AVGO','Broadcom Investor Relations','https://investors.broadcom.com/rss/news-releases.xml'),
    ('SMCI','SMCI Investor Relations','https://ir.supermicro.com/rss/pressrelease.aspx'),
    ('AMD','AMD Investor Relations','https://ir.amd.com/news-events/press-releases/rss'),
    ('MRVL','Marvell Investor Relations','https://investor.marvell.com/news-events/press-releases/rss'),
    ('INTC','Intel Investor Relations','https://www.intc.com/news-events/press-releases/rss'),
    ('LITE','Lumentum Investor Relations','https://investor.lumentum.com/rss/pressrelease.aspx'),
    ('MSFT','Microsoft Official Blog','https://blogs.microsoft.com/feed/'),
    ('GGLL','Google AI Blog · Alphabet underlying','https://blog.google/innovation-and-ai/technology/ai/rss/'),
    ('ORCL','Oracle Investor Relations','https://investor.oracle.com/rss/pressrelease.aspx'),
    ('META','Meta Newsroom','https://about.fb.com/news/feed/'),
)
SUPPLEMENTAL_OFFICIAL_FEEDS=(
    ('META','Meta Investor Relations · Events','https://investor.atmeta.com/rss/event.aspx'),
)
OFFICIAL_RESEARCH_FEEDS=(
    ('macro','Federal Reserve press releases','https://www.federalreserve.gov/feeds/press_all.xml'),
    ('news','DOE Nuclear Energy press releases','https://www.energy.gov/rss/ne/2282917'),
    # NVIDIA's official RSS directory limits feeds to personal, non-commercial use.
    ('news','Official topic · NVIDIA Developer Blog','https://developer.nvidia.com/blog/feed'),
)
OFFICIAL_TECHNICAL_FEEDS=(
    ('news','Official topic · NIST Electronics','https://www.nist.gov/news-events/electronics/rss.xml'),
    ('news','Official topic · NIST Information Technology','https://www.nist.gov/news-events/information%20technology/rss.xml'),
    ('news','Official topic · NIST Cybersecurity','https://www.nist.gov/news-events/cybersecurity/rss.xml'),
    ('news','Official topic · NIST Standards','https://www.nist.gov/news-events/standards/rss.xml'),
    ('news','Official topic · NIST Cybersecurity Insights','https://www.nist.gov/blogs/cybersecurity-insights/rss.xml'),
)
PUBLISHER_RESEARCH_QUERIES=(
    ('AI and infrastructure','"artificial intelligence" OR semiconductors OR "data center" OR hyperscaler OR "power grid" OR "nuclear energy" OR "advanced packaging" OR GPU OR foundry OR "cloud computing"'),
    ('Drone & autonomous aircraft','"drone industry" OR "unmanned aircraft" OR "drone delivery" OR "autonomous drone"'),
    ('Battery & solar','"battery storage" OR "grid-scale battery" OR "solar energy" OR "solar power"'),
    ('Space industry','"space industry" OR satellite OR "rocket launch" OR "space company"'),
    ('Humanoid & robotics','"humanoid robot" OR robotics OR "industrial automation"'),
)
LEGACY_OFFICIAL_FEEDS=(('MSFT','Microsoft Official Newsroom','https://news.microsoft.com/feed/'),)
for symbol in ['AMZU','GGLL','SHPU','METU','PLTU']:PRIMARY[symbol]='https://www.direxion.com/all-etfs'

def role(groups,symbol):
    if symbol in ['INTW','FBL']:return 'sold'
    if any(g.startswith('Tier ') for g in groups):return 'reported_core'
    if 'Leveraged · Tactical' in groups:return 'reported_tactical'
    if symbol in ['NOWL','SOLARIS-UNRESOLVED','ATEPILAT-UNRESOLVED']:return 'unconfirmed_history' if symbol=='NOWL' else 'unresolved'
    return 'watchlist'

def setup(store,companies,funds):
    corp={x['ticker']:x for x in companies};mf={x['symbol']:x for x in funds};counts={'verified':0,'unresolved':0,'sold':0}
    for seed in seed_instruments():
        symbol=seed['symbol'];existing=store.instrument(symbol);groups=list(dict.fromkeys(seed['groups']+(existing['groups'] if existing else [])))
        kind='etf' if symbol in FUND_NAMES else 'etn' if symbol=='BNKU' else 'closed_end_fund' if symbol=='VCX' else 'company'
        if symbol in ['INTW','FBL']:kind='etf'
        state='verified' if symbol in corp or symbol in mf else 'unresolved'
        if symbol=='ABB':state='unresolved'
        status='sold' if symbol in ['INTW','FBL'] else 'watching' if state=='verified' else 'unverified'
        verified=state=='verified' and status!='sold'
        cik=str(corp[symbol]['cik']).zfill(10) if symbol in corp and kind not in ['etf','etn'] else None
        name=FUND_NAMES.get(symbol,seed['name'])
        if symbol=='VCX':name='Fundrise Innovation Fund · NYSE-listed closed-end fund'
        if symbol=='BNKU':name='MicroSectors U.S. Big Banks 3X Leveraged ETN'
        notes=[]
        if symbol=='VCX':notes.append('Supplied description said private. Fundrise confirms NYSE listing on March 19, 2026; underlying portfolio includes private companies. Current ownership is unconfirmed.')
        if symbol=='BNKU':notes.append('3X daily ETN, not an ETF. Bank of Montreal issuer filings are not bank-index constituent news. Historical ticker reuse means broker CUSIP/transaction history must be checked separately.')
        if symbol=='NOWL':notes.append('Identity resolved to GraniteShares 2x Long NOW Daily ETF. The Oct 14 sell-order note (52.015604 shares at $7.66) is not evidence of execution or a current position.')
        if symbol=='ABB':notes.append('ABB company is known; the intended exchange/listing is unresolved. No silent substitution to another ticker.')
        if symbol in ['INTW','FBL']:notes.append('User reports forced sale October 14, 2026. Excluded from active monitoring; no sale price, proceeds or remaining position inferred.')
        if kind in ['etf','etn'] and symbol not in ['SGOV','XLU']:notes.append('Daily leveraged instrument. A multi-day return is not a fixed multiple of its underlying return. No trading instruction is generated.')
        profile={'snapshot_as_of':SNAPSHOT_DATE,'role':role(groups,symbol),'current_ownership_confirmed':False,'kind':kind,'underlying':UNDERLYINGS.get(symbol),'identity_status':state,'identity_sources':['https://www.sec.gov/files/company_tickers_exchange.json' if symbol in corp else 'https://www.sec.gov/files/company_tickers_mf.json'] if state=='verified' else [],'notes':notes,'sec_eligible':kind not in ['etf','etn'] and cik is not None}
        if symbol in PRIMARY:profile['identity_sources'].append(PRIMARY[symbol])
        if symbol in mf:profile['fund_registration']={k:mf[symbol][k] for k in ['cik','seriesId','classId']}
        store.save_instrument({'symbol':symbol,'name':name,'groups':groups,'status':status,'verified':verified,'cik':cik})
        with store.db() as c:
            if kind in ['etf','etn']:c.execute('UPDATE instruments SET cik=NULL WHERE symbol=?',(symbol,))
            c.execute('INSERT OR REPLACE INTO instrument_profiles VALUES(?,?)',(symbol,json.dumps(profile)))
        counts['sold' if status=='sold' else 'verified' if verified else 'unresolved']+=1
    defaults=[('rsi_below',30),('rsi_above',70),('daily_move',5),('volume',2),('drawdown',-15),('sma20_cross',None),('sma50_cross',None),('high52',None),('low52',None),('macd_bullish_cross',None),('macd_bearish_cross',None),('bb_upper_cross',None),('bb_lower_cross',None)]
    for kind,threshold in defaults:
        id='wright:'+kind
        if not store.rows('SELECT 1 FROM rules WHERE id=?',(id,)):store.save_rule(dict(id=id,kind=kind,target_type='all',target='',threshold=threshold,enabled=True))
    if not store.rows("SELECT 1 FROM rules WHERE id='macro'"):
        store.save_rule(dict(id='macro',kind='macro',target_type='all',target='',threshold=None,enabled=True))
    return counts

def seed_official_feeds(store):
    """Install a small, verified starter set without overriding user feed settings."""
    added=0
    with store.db() as c:
        for symbol,label,url in OFFICIAL_FEEDS:
            instrument=store.instrument(symbol)
            if not instrument or not instrument['verified'] or instrument['status']!='watching':continue
            id=hashlib.sha256((symbol+url).encode()).hexdigest()[:20]
            for old_symbol,old_label,old_url in LEGACY_OFFICIAL_FEEDS:
                if symbol!=old_symbol:continue
                old_id=hashlib.sha256((old_symbol+old_url).encode()).hexdigest()[:20]
                if c.execute('SELECT 1 FROM feeds WHERE id=?',(old_id,)).fetchone():
                    c.execute('UPDATE feeds SET id=?,symbol=?,url=?,label=? WHERE id=?',(id,symbol,url,label,old_id))
                    c.execute('DELETE FROM sources WHERE id=?',('feed:'+old_id,))
                    added+=1
            # Keep manually configured or previously connected feeds for the
            # same ticker. Only seed the official default when none exists.
            if c.execute('SELECT 1 FROM official_feed_suppressions WHERE id=? OR url=?',(id,url)).fetchone():continue  # the user removed it
            if c.execute('SELECT 1 FROM feeds WHERE symbol=?',(symbol,)).fetchone():continue
            cursor=c.execute('INSERT OR IGNORE INTO feeds VALUES(?,?,?,?,?)',(id,symbol,url,label,1))
            added+=cursor.rowcount>0
        # A verified auxiliary source can complement a user's existing feed
        # for the same company. Preserve every existing choice and add only
        # the exact new official URL once.
        for symbol,label,url in SUPPLEMENTAL_OFFICIAL_FEEDS:
            instrument=store.instrument(symbol)
            if not instrument or not instrument['verified'] or instrument['status']!='watching':continue
            id=hashlib.sha256((symbol+url).encode()).hexdigest()[:20]
            if c.execute('SELECT 1 FROM feeds WHERE id=? OR url=?',(id,url)).fetchone():continue
            if c.execute('SELECT 1 FROM official_feed_suppressions WHERE id=? OR url=?',(id,url)).fetchone():continue
            added+=c.execute('INSERT OR IGNORE INTO feeds VALUES(?,?,?,?,1)',(id,symbol,url,label)).rowcount>0
    return added

def seed_official_research_feeds(store):
    """Install free macro and publisher feeds without changing saved user choices."""
    added=0
    feeds=list(OFFICIAL_RESEARCH_FEEDS)
    feeds.append(('news','Techmeme technology headlines',TECHMEME_FEED_URL))
    feeds.append(('news','Ars Technica Technology Lab','https://feeds.arstechnica.com/arstechnica/technology-lab'))
    for label,query in PUBLISHER_RESEARCH_QUERIES:
        url='https://news.google.com/rss/search?'+urlencode({'q':query,'hl':'en-US','gl':'US','ceid':'US:en'})
        feeds.append(('news','Publisher news · '+label,url))
    with store.db() as c:
        for kind,label,url in feeds:
            id=hashlib.sha256((kind+url).encode()).hexdigest()[:24]
            if c.execute('SELECT 1 FROM research_feed_suppressions WHERE kind=? AND url=?',(kind,url)).fetchone():continue
            # Rename only these exact previous default labels; preserve custom
            # labels, paused state, and every manually configured feed.
            legacy=next((old for old in (label+' news',label.replace('AI and infrastructure','AI & infrastructure news')) if old!=label),None)
            if legacy:
                c.execute('UPDATE research_feeds SET label=? WHERE id=? AND label=?',(label,id,legacy))
            if c.execute('SELECT 1 FROM research_feeds WHERE label=?',(label,)).fetchone():continue
            added+=c.execute('INSERT OR IGNORE INTO research_feeds VALUES(?,?,?,?,1)',(id,label,kind,url)).rowcount>0
    return added

def seed_official_technical_feeds(store):
    """Add NIST technical RSS feeds without overriding saved feed choices."""
    added=0
    with store.db() as c:
        for kind,label,url in OFFICIAL_TECHNICAL_FEEDS:
            id=hashlib.sha256((kind+url).encode()).hexdigest()[:24]
            if c.execute('SELECT 1 FROM research_feed_suppressions WHERE kind=? AND url=?',(kind,url)).fetchone():continue
            if c.execute('SELECT 1 FROM research_feeds WHERE label=?',(label,)).fetchone():continue
            added+=c.execute('INSERT OR IGNORE INTO research_feeds VALUES(?,?,?,?,1)',(id,label,kind,url)).rowcount>0
    return added
