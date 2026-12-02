"""Conservative headline-topic hints for official issuer releases."""
import re


COMPANY_ALERT_LABELS = {
    'company_results': 'Earnings and guidance',
    'company_deals': 'Acquisitions and contracts',
    'company_leadership': 'Leadership and board changes',
    'company_capital': 'Dividends and capital actions',
    'company_risks': 'Regulatory, clinical, financial and operations risks',
    'company_ai_infrastructure': 'AI products and infrastructure',
    'sector_nuclear': 'Nuclear sector milestones',
}

_RESULTS = re.compile(r'\b(?:earnings|financial results|quarterly results|annual results|preliminary results|profit warning|financial guidance|revenue guidance|(?:raises?|cuts?|lowers?|reduces?|increases?)\s+(?:(?:its|financial|revenue|earnings|quarterly|full-year)\s+){0,2}(?:guidance|outlook|forecast)|(?:reports?|announces?|releases?)\b[^.!?]{0,100}\b(?:first|second|third|fourth|[1-4](?:st|nd|rd|th)|q[1-4]|full[ -]year|fiscal year)[ -]*(?:quarter)?\b[^.!?]{0,50}\bresults)\b', re.I)
_DEALS = re.compile(r'\b(?:acquir(?:e|es|ed|ing)|acquisition|merger|merg(?:e|es|ed|ing)|definitive agreement)\b', re.I)
_CONTRACT = re.compile(r'\b(?:contract award|(?:wins?|secures?|awarded)\s+(?:an?\s+)?(?:[^.!?]{0,70}\s+)?contract)\b', re.I)
_NEGATIVE_CONTRACT = re.compile(r"\b(?:not|never|did not|didn't|does not|failed to|fails to|seeks? to|plans? to|hopes? to|expects? to)\s+(?:win|secure|receive|be awarded|awarded)\b", re.I)
_LEADER = re.compile(r'\b(?:ceo|cfo|coo|cto|chief\s+executive|chief\s+financial|chief\s+operating|chief\s+technology|board\s+of\s+directors|board\s+member|director|leadership)\b', re.I)
_CHANGE = re.compile(r'\b(?:appoint(?:s|ed|ment)?|names|named|elect(?:s|ed|ion)?|resign(?:s|ed|ation)?|retir(?:es|ed|ement)|depart(?:s|ed|ure)?|succession|leadership update)\b', re.I)
_CAPITAL = re.compile(r'\b(?:dividends?|share repurchases?|stock repurchases?|stock splits?|reverse stock splits?|share splits?|public offerings?|secondary offerings?|registered direct offerings?|at[- ]the[- ]market offerings?|atm offerings?|debt offerings?|convertible notes?|convertible bonds?|dilutive financing|share buybacks?|stock buybacks?|tender offers?)\b', re.I)
_RISKS = re.compile(r'\b(?:data breach|cyberattack|ransomware|product recall|safety warning|warning letter|regulatory (?:investigation|probe|enforcement|action|rejection)|antitrust (?:investigation|probe|lawsuit|challenge)|sec (?:investigation|probe|subpoena)|doj (?:investigation|probe|subpoena)|ftc (?:investigation|probe|challenge)|class action|patent infringement|bankruptcy|chapter 11|restructuring|plant closure|facility closure|layoffs|workforce reduction|going concern|material weakness|accounting restatement|auditor resignation|clinical hold|trial halted|clinical trial results|fda (?:approval|approves|clearance|clears|rejection|rejects|refusal|refuses|denial|denies|warning letter)|debt default|covenant breach|credit downgrade|liquidity warning|(?:nrc|nuclear regulatory commission).{0,80}\b(?:grants?|issues?|approves?)\b.{0,80}\b(?:license|licence|permit)\b|(?:receives?|obtains?|granted).{0,80}\b(?:nrc|nuclear regulatory commission)\b.{0,80}\b(?:license|licence|permit)\b)\b', re.I)
_TECH = re.compile(r'\b(?:ai|artificial intelligence|gpu|accelerator|chip|semiconductor|data cent(?:er|re)|ai factor(?:y|ies)|reactor|nuclear|energy storage|battery storage|optical|transceiver|robotics|humanoid)\b', re.I)
_TECH_ACTION = re.compile(r'\b(?:launch(?:es|ed)?|introduc(?:e|es|ed)|unveil(?:s|ed)?|expand(?:s|ed)?|advanc(?:e|es|ed)|announc(?:e|es|ed)|ship(?:s|ped)?|buildout|open(?:s|ed)?|new|partner(?:s|ed|ship)?)\b', re.I)
_NUCLEAR_PROJECT = re.compile(r'\b(?:nuclear|reactor|small modular reactor|\bsmr\b|uranium|enrichment|fuel fabrication)\b', re.I)
_NUCLEAR_MILESTONE = re.compile(r'\b(?:(?:licenses?|licences?|permits?)\s+(?:approved|issued|granted|finalized)|(?:approved|issues?|grants?|receives?|obtains?)\b[^.!?]{0,60}\b(?:license|licence|permit)|construction (?:starts?|begins?|began|commences?)|groundbreaking|first criticality|achieves? criticality|begins? (?:commercial )?operation|enters? operation|commercial operation|starts? up|placed into service|(?:finalized|closed|approved|issued)\b[^.!?]{0,40}\bloan guarantee|loan guarantee\b[^.!?]{0,30}\b(?:finalized|closed|approved|issued)|(?:selects?|announces?|awards?|commits?|approves?)\b[^.!?]{0,60}\b(?:funding|conditional commitment|loan guarantee)|fuel production begins|begins? production\b[^.!?]{0,30}\b(?:fuel|uranium|enrichment)|first production\b[^.!?]{0,30}\b(?:fuel|uranium|enrichment)|enrichment facility (?:opens?|starts? operations?))\b', re.I)


def is_nuclear_sector_milestone(title):
    """Restrict DOE sector alerts to concrete project, licensing, or fuel milestones."""
    title = str(title or '')[:1000]
    return bool(_NUCLEAR_PROJECT.search(title) and _NUCLEAR_MILESTONE.search(title))


def company_alert_topics(event):
    if event.get('kind') != 'company' or event.get('occurs_at'):
        return []
    title = str(event.get('title') or '')[:1000]
    checks = (
        ('company_results', bool(_RESULTS.search(title))),
        ('company_deals', bool(_DEALS.search(title) or (_CONTRACT.search(title) and not _NEGATIVE_CONTRACT.search(title)))),
        ('company_leadership', bool(_LEADER.search(title) and _CHANGE.search(title))),
        ('company_capital', bool(_CAPITAL.search(title))),
        ('company_risks', bool(_RISKS.search(title))),
        ('company_ai_infrastructure', bool(_TECH.search(title) and _TECH_ACTION.search(title))),
    )
    return [kind for kind, matched in checks if matched]


def setup_focused_company_rules(store):
    """Add missing all-company topic rules once without changing existing rules."""
    created = 0
    with store.db() as connection:
        for kind in COMPANY_ALERT_LABELS:
            existing = connection.execute("SELECT 1 FROM rules WHERE kind=? AND target_type='all'", (kind,)).fetchone()
            if existing:
                continue
            inserted = connection.execute('INSERT OR IGNORE INTO rules VALUES(?,?,?,?,?,?)',
                                          ('folio:topic:' + kind, kind, 'all', '', 1, None))
            created += inserted.rowcount
    return created
