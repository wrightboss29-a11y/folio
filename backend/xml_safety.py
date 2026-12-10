"""Small guard shared by Folio's untrusted XML readers."""
import re

_DECLARATION = re.compile(rb'<!\s*(?:DOCTYPE|ENTITY)\b', re.IGNORECASE)


def reject_unsafe_xml_declarations(raw, label='XML'):
    """Reject DTD/entity declarations and UTF-16/32 bytes before stdlib parsing."""
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError(f'{label} must be provided as XML bytes')
    document = bytes(raw)
    # SEC, RSS, and sitemap inputs are expected to be UTF-8/ASCII-compatible.
    # NUL bytes would let encoded declarations evade the byte-level check.
    if b'\x00' in document or _DECLARATION.search(document):
        raise ValueError(f'{label} declarations or encoding are not supported')
    return document
