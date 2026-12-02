"""Bounded, deterministic extraction of issuer-reported SEC Form 4 XML rows."""
from decimal import Decimal, InvalidOperation
import re
import xml.etree.ElementTree as ET

TRANSACTION_CODES={
    'A':'Grant, award, or other acquisition under Rule 16b-3(d)',
    'C':'Conversion of a derivative security',
    'D':'Disposition to the issuer under Rule 16b-3(e)',
    'E':'Expiration of a short derivative position',
    'F':'Shares delivered or withheld for an exercise price or tax liability',
    'G':'Bona fide gift',
    'H':'Expiration or cancellation of a long derivative position with value received',
    'I':'Discretionary transaction under Rule 16b-3(f)',
    'J':'Other acquisition or disposition; see the filing description',
    'L':'Small acquisition under Rule 16a-6',
    'M':'Exercise or conversion of a derivative security',
    'O':'Exercise of an out-of-the-money derivative security',
    'P':'Open-market or private purchase',
    'S':'Open-market or private sale',
    'U':'Disposition in a tender of shares in a change-of-control transaction',
    'W':'Acquisition or disposition by will or inheritance',
    'X':'Exercise of an in-the-money or at-the-money derivative security',
    'Z':'Deposit into or withdrawal from a voting trust',
}

def _local(tag):
    return tag.rsplit('}',1)[-1].split(':')[-1]

def _child(node,name):
    return next((item for item in node if _local(item.tag)==name),None) if node is not None else None

def _value(node,name):
    item=_child(node,name)
    if item is None:return ''
    child=_child(item,'value')
    text=child.text if child is not None else item.text
    return re.sub(r'\s+',' ',text or '').strip()

def _path_value(node,*names):
    for name in names:
        node=_child(node,name)
        if node is None:return ''
    child=_child(node,'value')
    text=child.text if child is not None else node.text
    return re.sub(r'\s+',' ',text or '').strip()

def _number(value):
    try:
        number=Decimal(value.replace(',',''))
        if not number.is_finite():return None
        return number
    except (InvalidOperation,AttributeError):return None

def _display_number(value):
    number=_number(value)
    if number is None:return ''
    return f'{number:,.6f}'.rstrip('0').rstrip('.')

def parse_form4_xml(content):
    """Return only explicitly reported owners, transactions, and following shares."""
    if isinstance(content,str):content=content.encode('utf-8')
    if not isinstance(content,(bytes,bytearray)) or not content or len(content)>2_000_000:
        raise ValueError('SEC Form 4 XML is empty or exceeds the 2 MB limit')
    if re.search(br'<!\s*(?:DOCTYPE|ENTITY)',content,re.I):raise ValueError('SEC Form 4 XML declarations are not supported')
    try:root=ET.fromstring(content)
    except ET.ParseError as error:raise ValueError('SEC Form 4 XML could not be parsed') from error
    if _local(root.tag)!='ownershipDocument':raise ValueError('SEC document is not an ownership filing')
    owners=[]
    for owner in (x for x in root.iter() if _local(x.tag)=='reportingOwner'):
        ident=_child(owner,'reportingOwnerId');relationship=_child(owner,'reportingOwnerRelationship')
        name=_value(ident,'rptOwnerName')
        roles=[]
        for field,label in [('isDirector','director'),('isOfficer','officer'),('isTenPercentOwner','10% owner'),('isOther','other')]:
            if _value(relationship,field).casefold() in {'1','true','yes'}:roles.append(label)
        title=_value(relationship,'officerTitle')
        if title:roles.append(title)
        if name:owners.append({'name':name[:160],'roles':roles})
    transactions=[]
    for item in root.iter():
        table=_local(item.tag)
        if table not in {'nonDerivativeTransaction','derivativeTransaction'}:continue
        code=_path_value(item,'transactionCoding','transactionCode').upper()
        date=_path_value(item,'transactionDate','value')
        amount=_number(_path_value(item,'transactionAmounts','transactionShares','value'))
        if not code or code not in TRANSACTION_CODES or amount is None or amount<=0:continue
        title=_value(item,'securityTitle')[:160]
        price=_path_value(item,'transactionAmounts','transactionPricePerShare','value')
        total=_path_value(item,'transactionAmounts','transactionTotalValue','value')
        acquired=_path_value(item,'transactionAmounts','transactionAcquiredDisposedCode','value').upper()
        following=_path_value(item,'postTransactionAmounts','sharesOwnedFollowingTransaction','value')
        direct=_path_value(item,'ownershipNature','directOrIndirectOwnership','value').upper()
        nature=_path_value(item,'ownershipNature','natureOfOwnership','value')[:180]
        transactions.append({'table':'derivative' if table=='derivativeTransaction' else 'non-derivative',
            'date':date[:10] if re.fullmatch(r'\d{4}-\d{2}-\d{2}',date) else '',
            'security':title,'code':code,'code_meaning':TRANSACTION_CODES[code],
            'shares':str(amount),'acquired_disposed':acquired,
            'price':str(_number(price)) if _number(price) is not None else '',
            'total_value':str(_number(total)) if _number(total) is not None else '',
            'shares_following':str(_number(following)) if _number(following) is not None else '',
            'ownership':'direct' if direct=='D' else 'indirect' if direct=='I' else '',
            'ownership_nature':nature})
        if len(transactions)>=100:break
    if not transactions:raise ValueError('SEC Form 4 XML contains no supported transaction rows')
    return {'period':_value(root,'periodOfReport')[:10], 'owners':owners[:8], 'transactions':transactions}

def format_form4_summary(parsed):
    """Make a cautious, source-grounded summary without assigning intent or impact."""
    owners=parsed.get('owners') or []
    lines=['SEC Form 4 structured transaction details (as reported):']
    if parsed.get('period'):lines.append('Report period: '+parsed['period'])
    if owners:
        people=[]
        for owner in owners:
            people.append(owner['name']+(' ('+', '.join(owner['roles'])+')' if owner.get('roles') else ''))
        lines.append('Reporting owner'+('s' if len(people)>1 else '')+': '+', '.join(people[:4])+('.' if len(people)<=4 else '; additional owners listed in the filing.'))
    transactions=parsed.get('transactions') or [];shown=transactions[:8]
    for number,row in enumerate(shown,1):
        parts=[f"{number}. {row['date'] or 'Transaction date not supplied'}"]
        if row['security']:parts.append(row['security'])
        action='reported as acquired' if row.get('acquired_disposed')=='A' else 'reported as disposed' if row.get('acquired_disposed')=='D' else 'transaction amount'
        parts.append(f"{action}: {_display_number(row['shares'])} shares")
        if row.get('price'):parts.append('price/share $'+_display_number(row['price']))
        elif row.get('total_value'):parts.append('reported transaction value $'+_display_number(row['total_value']))
        parts.append(f"code {row['code']} — {row['code_meaning']}")
        if row.get('shares_following'):parts.append('reported shares following '+_display_number(row['shares_following']))
        if row.get('ownership'):parts.append(row['ownership']+' ownership')
        if row.get('ownership_nature'):parts.append('ownership note: '+row['ownership_nature'])
        if row.get('table')=='derivative':parts.append('derivative security')
        lines.append('; '.join(parts)+'.')
    if len(transactions)>len(shown):lines.append(f"Showing {len(shown)} of {len(transactions)} structured transaction rows; see the filing for the rest.")
    lines.append('Issuer-reported filing data only. Transaction codes, footnotes, amendments, and ownership context matter; this is not current holdings, insider intent, or evidence of market impact. Verify the linked SEC filing.')
    return '\n'.join(lines)[:5000]
