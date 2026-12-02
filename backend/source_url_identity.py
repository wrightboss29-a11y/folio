"""Canonical identity for known URL trackers, adapted from the supplied Folio side build."""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {
    'gclid', 'dclid', 'fbclid', 'msclkid', 'mc_cid', 'mc_eid', '_hsenc', '_hsmi',
    '_ga', '_gl', 'ref_src', 'igshid', 'vero_id', 'vero_conv', 'oly_anon_id',
    'oly_enc_id', 's_cid',
}


def source_url_identity(value, extra_tracking_params=()):
    """Strip fragments and common trackers while preserving article identity."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = urlsplit(value.strip())
        scheme = parsed.scheme.lower()
        if scheme not in ('http', 'https') or not parsed.hostname or parsed.username is not None or parsed.password is not None:
            return None
        hostname = parsed.hostname.rstrip('.').lower()
        if hostname.startswith('www.'):
            hostname = hostname[4:]
        hostname = hostname.encode('idna').decode('ascii')
        port = parsed.port
        if port == (443 if scheme == 'https' else 80):
            port = None
        host = f'[{hostname}]' if ':' in hostname else hostname
        netloc = host + (f':{port}' if port is not None else '')
        ignored_params = TRACKING_PARAMS | {
            str(key).casefold() for key in extra_tracking_params if isinstance(key, str) and key
        }
        query = [(key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
                 if not key.casefold().startswith('utm_') and key.casefold() not in ignored_params]
        return urlunsplit((scheme, netloc, parsed.path or '/', urlencode(query, doseq=True), ''))
    except (UnicodeError, ValueError):
        return None
