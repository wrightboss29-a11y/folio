"""Extract a bounded SEC document excerpt. Never execute source content."""
from html.parser import HTMLParser
import io
import re
from .providers import fetch

class Text(HTMLParser):
    VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    BLOCKED={'script','style','noscript','ix:header','ix:hidden'}
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.suppressed=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);style=re.sub(r'\s+','',attrs.get('style','').lower())
        hidden=tag in self.BLOCKED or 'hidden' in attrs or 'display:none' in style or attrs.get('aria-hidden')=='true'
        if self.suppressed or hidden:
            if tag not in self.VOID:self.suppressed.append(tag)
            return
        if tag in ['p','div','tr','br','h1','h2','h3','h4']:self.parts.append('\n')
    def handle_endtag(self,tag):
        if self.suppressed:
            if tag in self.suppressed:
                index=len(self.suppressed)-1-self.suppressed[::-1].index(tag);self.suppressed=self.suppressed[:index]
            return
        if tag in ['p','div','tr']:self.parts.append('\n')
    def handle_data(self,value):
        if not self.suppressed and value.strip():self.parts.append(value.strip()+' ')

def sec_text(url,contact):
    if not re.match(r'^https://www\.sec\.gov/Archives/edgar/data/\d+/\d+/[^?#]+$',url):raise ValueError('Only stored original SEC filing documents can be analyzed')
    if '@' not in contact:raise ValueError('Add your SEC contact first')
    raw=fetch(url,{'User-Agent':contact,'Accept-Encoding':'identity'})
    if raw.startswith(b'%PDF-'):
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(raw));text='\n'.join(page.extract_text() or '' for page in list(reader.pages)[:30])
    else:
        parser=Text();parser.feed(raw.decode('utf-8',errors='replace'));text=''.join(parser.parts)
    text=re.sub(r'[ \t]+',' ',text);text=re.sub(r'\n\s*\n+','\n\n',text).strip()
    if len(text)<30:raise ValueError('No readable filing text')
    return text

def filing_excerpt(text,limit=12000):
    """Prefer narrative context to flattened financial tables a small model can misread."""
    bounded=text[:120000]
    heading=re.search(r'(?im)^Item[ \t]+(?:2|7)[ \t]*[.\u2014-]?[ \t]*Management[\u2019\']?s?\s+Discussion[^\n]*\n',bounded)
    if heading:bounded=bounded[heading.start():]
    paragraphs=[]
    for block in re.split(r'\n\s*\n',bounded):
        block=block.strip()
        # Rows/column labels do not establish a reliable period or unit after HTML flattening.
        if len(block)>=160 and re.search(r'[a-z]{3,}',block) and re.search(r'[.!?](?:\s|$)',block):
            paragraphs.append(block)
    narrative='\n\n'.join(paragraphs)
    if len(narrative)<160:raise ValueError('No sufficient narrative excerpt; review the original tables manually')
    return narrative[:limit]
