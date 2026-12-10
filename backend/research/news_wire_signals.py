"""Attribution clues adapted from the user-supplied Folio side build."""
import re

WIRE_PATTERNS = (
    ('PR Newswire', re.compile(r'\b(?:PR\s*Newswire|PRNewswire|PRN)\b', re.I), re.compile(r'/pr-?newswire|/prnewswire', re.I)),
    ('Business Wire', re.compile(r'\b(?:Business\s*Wire|BusinessWire)\b', re.I), re.compile(r'/business-?wire|/businesswire', re.I)),
    ('GlobeNewswire', re.compile(r'\b(?:Globe\s*Newswire|GlobeNewswire)\b', re.I), re.compile(r'/globenewswire', re.I)),
    ('Newsfile', re.compile(r'\b(?:Newsfile\s*Corp|Newsfile)\b', re.I), re.compile(r'/newsfile', re.I)),
    ('Accesswire', re.compile(r'\b(?:Accesswire)\b', re.I), re.compile(r'/accesswire', re.I)),
    ('Reuters', re.compile(r'\b(?:Reuters|Thomson\s*Reuters)\b', re.I), re.compile(r'/reuters', re.I)),
    ('Associated Press', re.compile(r'\b(?:Associated\s*Press|\bAP\b)', re.I), re.compile(r'/associated-press', re.I)),
    ('Bloomberg', re.compile(r'\b(?:Bloomberg\s*News|Bloomberg)\b', re.I), re.compile(r'/bloomberg', re.I)),
)


def detect_syndication(text, title='', url=''):
    """Detect wire service markers or press release syndication clues in text, title, or url."""
    combined = f"{title} {text}"
    wires = []
    for name, text_pattern, url_pattern in WIRE_PATTERNS:
        if text_pattern.search(combined) or (url and url_pattern.search(url)):
            wires.append(name)
    return wires

