"""Service helpers: capabilities, full export and import dry-run, backup rotation, state ETag, logging.

Nothing here writes user data except the opt-in backup rotation, which only writes new backup files.
"""
import datetime as dt
import functools
import gzip
import hashlib
import importlib.util
import json
import logging
import logging.handlers
import os
import re
import threading
from pathlib import Path

from .indicators import finite
import sqlite3
from .store import now

SECRET_KEY = re.compile(r'key|token|secret|password|credential|auth', re.I)
STATUSES = ('watching', 'sold', 'unverified', 'archived')
VOLATILE = {'server_time', 'age_seconds', 'last_success_age_seconds', 'last_attempt_age_seconds'}
CODES = {400: 'bad_request', 401: 'unauthorized', 403: 'forbidden', 404: 'not_found', 408: 'request_timeout',
         413: 'too_large', 429: 'rate_limited', 503: 'unavailable'}
BACKUP_NAME = re.compile(r'folio-\d{4}-\d{2}-\d{2}\.sqlite3')


def _ticker(item):
    """Upper-case ticker text of an import row; a missing or non-text symbol is '' (str(None) would become the ticker "NONE")."""
    value = item.get('symbol') if isinstance(item, dict) else None
    return value.strip().upper() if isinstance(value, str) else ''


def error_code(status):
    """Stable machine-readable code for an error status, so the UI need not match message text."""
    return CODES.get(status, 'server_error' if status >= 500 else 'error')


def _module(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def capabilities(app):
    """Which optional pieces exist on this service, each with an honest reason when missing."""
    def feature(ok, reason):
        return {'available': bool(ok), 'reason': None if ok else reason}
    research = app.research.config()
    ai = app.research.model_status
    ai_ready = bool(research['enabled'] and research['model'] and ai.get('status') == 'ready' and research['model'] in ai.get('models', []))
    ai_reason = ('Local AI is switched off in Settings.' if not research['enabled'] else
                 'No local model is chosen.' if not research['model'] else
                 ai.get('message') or 'The selected local model is not ready.')
    keep = auto_backup_keep()
    return {
        'version': '0.3.0', 'network': app.network,
        'features': {
            'push': feature(app.push.available, app.push.reason),
            'article_extraction': feature(_module('trafilatura'), 'trafilatura is not installed; the built-in reader is used instead.'),
            'pdf_text': feature(_module('pypdf'), 'pypdf is not installed; uploaded company-report PDFs cannot be read.'),
            'market_calendar': feature(_module('exchange_calendars'), 'exchange_calendars is not installed; holiday-aware session state is unavailable.'),
            'local_ai': feature(ai_ready, ai_reason),
        },
        # rounds.daily_backup always keeps 7 start-up snapshots; FOLIO_AUTO_BACKUP_KEEP adds an hourly-checked daily copy.
        'auto_backup': {'enabled': True, 'keep': keep or 7,
                        'reason': None if keep else 'A backup is taken each time the service starts (last 7 kept). Set FOLIO_AUTO_BACKUP_KEEP=7 (1-60) to also back up once a day while it keeps running.'},
    }


def startup_lines(caps):
    """Plain lines for the console and the log; one per optional feature."""
    lines = [f"  {'ok ' if f['available'] else 'off'} {name}: " + ('available' if f['available'] else f['reason'])
             for name, f in caps['features'].items()]
    lines.append('  ' + ('ok ' if caps['auto_backup']['enabled'] else 'off') + ' auto_backup: ' +
                 (caps['auto_backup']['reason'] or f"keeping {caps['auto_backup']['keep']} daily backups"))
    return lines


def pragmas(store):
    """The connection settings that matter for durability and concurrency, as the database reports them."""
    with store.db() as c:
        return {'journal_mode': c.execute('PRAGMA journal_mode').fetchone()[0],
                'synchronous': {0: 'OFF', 1: 'NORMAL', 2: 'FULL', 3: 'EXTRA'}.get(c.execute('PRAGMA synchronous').fetchone()[0]),
                'busy_timeout_ms': c.execute('PRAGMA busy_timeout').fetchone()[0],
                'foreign_keys': bool(c.execute('PRAGMA foreign_keys').fetchone()[0])}


def state_etag(snapshot):
    """Hash of the state without fields that change on every call (clock time, ages)."""
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in VOLATILE}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    body = json.dumps(clean(snapshot), sort_keys=True, separators=(',', ':'), default=str)
    return '"' + hashlib.sha256(body.encode()).hexdigest()[:32] + '"'


def etag_path(path):
    """Read-only list answers that support If-None-Match (the 304 saves re-sending an unchanged body)."""
    from . import insights
    return path in insights.ETAG_PATHS or path.startswith(insights.ETAG_PREFIXES)


COMPRESSIBLE = ('text/', 'application/javascript', 'application/json', 'image/svg+xml', 'application/manifest+json')


def accepts_gzip(header):
    """True when Accept-Encoding allows gzip; 'gzip;q=0' is a refusal, not a request."""
    for part in (header or '').lower().split(','):
        name, _, params = part.strip().partition(';')
        if name.strip() in ('gzip', '*'):
            q = params.strip().removeprefix('q=') if params.strip().startswith('q=') else '1'
            try:
                return float(q) > 0
            except ValueError:
                return False
    return False


@functools.lru_cache(maxsize=32)
def gzip_file(path, mtime_ns, size):
    """Compressed bytes of a built frontend file; keyed by modification time and size so a rebuild is never served stale."""
    with open(path, 'rb') as f:
        return gzip.compress(f.read(), compresslevel=6, mtime=0)


def etag_matches(header, etag):
    return bool(header) and (header.strip() == '*' or etag in [x.strip().removeprefix('W/') for x in header.split(',')])


# ---- export / import dry run -------------------------------------------------------------

def full_export(store):
    """Watchlist, holdings, rules, feeds and settings. Credentials, access key, sessions and push subscriptions are never included."""
    from . import migrate  # lazy: migrate imports this module
    instruments = [{k: i[k] for k in ('symbol', 'name', 'groups', 'status', 'verified', 'cik')} for i in store.instruments()]
    return {'format': 'folio-export', 'version': 1, 'exported_at': now(),
            'instruments': instruments,
            'positions': [{'symbol': p['symbol'], 'quantity': p['quantity'], 'avg_cost': p['avg_cost']} for p in store.rows('SELECT * FROM positions ORDER BY symbol')],
            'rules': store.rows('SELECT id,kind,target_type,target,enabled,threshold FROM rules ORDER BY id'),
            'feeds': store.rows('SELECT symbol,url,label,enabled FROM feeds ORDER BY symbol,url'),
            # temporary mutes (until is set) stay on this monitor
            'alert_mutes': [r['symbol'] for r in store.rows('SELECT symbol FROM alert_mutes WHERE until IS NULL ORDER BY symbol')],
            'settings': {k: v for k, v in store.settings().items() if not SECRET_KEY.search(k)},
            'ui_presets': {k: v for k, v in migrate.get_presets(store).items() if not SECRET_KEY.search(k)},
            'excluded': 'API keys, the access key, saved sessions and push subscriptions are never exported.'}


def validate_import(store, payload):
    """Check an export file against the rules Folio applies on save. Writes nothing."""
    errors, warnings = [], []

    def bad(section, index, message, symbol=None):
        if len(errors) < 50:
            errors.append({'section': section, 'index': index, 'symbol': symbol, 'message': message})
    if not isinstance(payload, dict) or payload.get('format') != 'folio-export':
        return {'ok': False, 'errors': [{'section': 'file', 'index': None, 'symbol': None, 'message': 'This is not a Folio export file.'}], 'warnings': [], 'summary': {}}
    if payload.get('version') != 1:
        bad('file', None, 'Unsupported export version.')
    sections = {}
    for name in ('instruments', 'positions', 'rules', 'feeds'):
        value = payload.get(name, [])
        if not isinstance(value, list) or len(value) > 5000:
            bad(name, None, 'Expected a list of at most 5000 items.')
            value = []
        sections[name] = value
    have = {i['symbol']: i for i in store.instruments()}
    incoming = {}
    for n, item in enumerate(sections['instruments']):
        symbol = _ticker(item)
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,31}', symbol):
            bad('instruments', n, 'Invalid ticker.', symbol or None)
            continue
        groups = item.get('groups', [])
        if not isinstance(item.get('name'), str) or not item['name'].strip() or len(item['name']) > 180:
            bad('instruments', n, 'Provide a name of at most 180 characters.', symbol)
        elif not isinstance(groups, list) or len(groups) > 25 or any(not isinstance(g, str) or not g.strip() or len(g) > 90 for g in groups):
            bad('instruments', n, 'Invalid groups.', symbol)
        elif item.get('status', 'watching') not in STATUSES:
            bad('instruments', n, 'Invalid status.', symbol)
        elif not isinstance(item.get('verified', False), bool):
            bad('instruments', n, 'Verification must be true or false.', symbol)
        else:
            incoming[symbol] = item
    for n, item in enumerate(sections['positions']):
        symbol = _ticker(item)
        try:
            q = finite(item.get('quantity'), 'quantity', 0)
            cost = finite(item.get('avg_cost'), 'average cost', 0)
        except (ValueError, AttributeError) as e:
            bad('positions', n, str(e), symbol or None)
            continue
        if q > 1e12 or cost > 1e9:
            bad('positions', n, 'Quantity or average cost is too large.', symbol)
            continue
        target = incoming.get(symbol) or have.get(symbol)
        if not target:
            bad('positions', n, 'No instrument with this ticker in the file or on this monitor.', symbol)
        elif q > 0 and (target.get('status', 'watching') in ('sold', 'archived', 'unverified') or not target.get('verified')):
            bad('positions', n, 'A holding needs a confirmed, active instrument.', symbol)
        elif q == 0:
            warnings.append({'section': 'positions', 'index': n, 'symbol': symbol, 'message': 'Zero shares means watch-only; no holding would be saved.'})
    for n, item in enumerate(sections['rules']):
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item.get(k) for k in ('id', 'kind')):
            bad('rules', n, 'A rule needs an id and a kind.')
    for n, item in enumerate(sections['feeds']):
        if not isinstance(item, dict) or not str(item.get('url', '')).startswith(('http://', 'https://')):
            bad('feeds', n, 'A feed needs an http(s) address.', item.get('symbol') if isinstance(item, dict) else None)
    settings = payload.get('settings', {})
    if not isinstance(settings, dict):
        bad('settings', None, 'Settings must be an object.')
    else:
        for key in settings:
            if SECRET_KEY.search(key):
                warnings.append({'section': 'settings', 'index': None, 'symbol': None, 'message': f'"{key}" looks like a credential and would be ignored.'})
    summary = {'instruments_new': sum(s not in have for s in incoming), 'instruments_existing': sum(s in have for s in incoming),
               'positions': len(sections['positions']), 'rules': len(sections['rules']), 'feeds': len(sections['feeds'])}
    return {'ok': not errors, 'errors': errors, 'warnings': warnings[:50], 'summary': summary,
            'note': 'Dry run only: nothing was imported or changed. A saved list on this monitor always wins over file contents.'}


# ---- backup rotation ----------------------------------------------------------------------

def auto_backup_keep(environ=None):
    """Days of backups to keep; 0 (the default) means automatic backups are off."""
    raw = (environ if environ is not None else os.environ).get('FOLIO_AUTO_BACKUP_KEEP', '')
    return int(raw) if raw.isascii() and raw.isdigit() and 1 <= int(raw) <= 60 else 0


def rotate_backup(store, folder, keep, moment=None):
    """Write today's verified backup unless it already exists, then delete older ones beyond `keep`.

    Only files named folio-YYYY-MM-DD.sqlite3 are ever created or deleted. Returns the new path or None.
    """
    folder = Path(folder)
    day = (moment or dt.datetime.now(dt.timezone.utc)).date().isoformat()
    target = folder / f'folio-{day}.sqlite3'
    created = None
    if not target.exists():
        store.backup(target)  # writes a temp file, verifies it, then moves it into place
        created = target
    # A file dated in the future (clock moved back, copied from elsewhere) must not count toward `keep`
    # or it would push real backups out; it is left alone.
    for old in sorted(f for f in folder.iterdir() if BACKUP_NAME.fullmatch(f.name) and f.name[6:16] <= day)[:-keep]:
        old.unlink(missing_ok=True)
    return created


class AutoBackup:
    """Hourly check that today's backup exists. Failures are logged without data and retried next hour."""
    def __init__(self, store, directory, keep):
        self.store, self.folder, self.keep = store, Path(directory) / 'backups', keep
        self.stop = threading.Event()

    def start(self):
        if self.keep:
            threading.Thread(target=self.run, daemon=True, name='folio-backup').start()

    def run(self):
        while True:
            try:
                rotate_backup(self.store, self.folder, self.keep)
            except (OSError, ValueError, sqlite3.Error) as e:
                logging.getLogger('folio').warning('Automatic backup failed: %s', type(e).__name__)
            if self.stop.wait(3600):
                return


# ---- logging ------------------------------------------------------------------------------

def setup_logging(directory):
    """Rotating log file (1 MB x 3) in the data folder. Callers pass only counts, codes and route names, never data or keys."""
    log = logging.getLogger('folio')
    if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in log.handlers):
        folder = Path(directory) / 'logs'
        try:
            folder.mkdir(parents=True, exist_ok=True)
            handler = logging.handlers.RotatingFileHandler(folder / 'folio.log', maxBytes=1_000_000, backupCount=3, encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
            log.addHandler(handler)
            log.setLevel(logging.INFO)
            log.propagate = False
        except OSError:
            pass  # logging must never stop the service from starting
    return log


def slow_threshold_ms(environ=None):
    raw = (environ if environ is not None else os.environ).get('FOLIO_SLOW_REQUEST_MS', '')
    return int(raw) if raw.isascii() and raw.isdigit() and int(raw) > 0 else 1000


def route_label(method, path):
    """First two path segments only: enough to find a slow route, never a ticker, id or query."""
    return f"{method} /{'/'.join([p for p in path.split('/') if p][:2])}"


def alpaca_check(key, secret, opener=None):
    """Ask Alpaca's market-data API one tiny read-only question to see whether the keys are accepted.

    Returns {ok, status, message}. The keys are never returned or logged. `opener` is injectable for tests."""
    import urllib.error
    import urllib.request
    key, secret = str(key or '').strip(), str(secret or '').strip()
    if not key or not secret:
        return {'ok': False, 'status': None, 'message': 'No Alpaca keys are saved yet. Enter the key ID and secret first.'}
    request = urllib.request.Request('https://data.alpaca.markets/v2/stocks/snapshots?symbols=SPY&feed=iex',
                                     headers={'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret, 'Accept': 'application/json'})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=12) as response:
            status = getattr(response, 'status', 200)
            body = json.loads(response.read() or b'{}')
    except urllib.error.HTTPError as error:
        status = error.code
        reason = {401: 'Alpaca rejected these keys. Check that the key ID and secret belong to the same account and were copied in full.',
                  403: 'Alpaca refused this request. The account may not have market-data access or the keys were revoked.',
                  429: 'Alpaca says Folio is asking too often. Wait a minute and test again.'}.get(status)
        return {'ok': False, 'status': status, 'message': reason or f'Alpaca answered with an error ({status}).'}
    except Exception:
        return {'ok': False, 'status': None, 'message': 'Could not reach Alpaca from this computer. Check the internet connection, a VPN or a firewall.'}
    quote = (body.get('SPY') or {}) if isinstance(body, dict) else {}
    price = (quote.get('latestTrade') or {}).get('p')
    if price is None:
        return {'ok': True, 'status': status, 'message': 'Alpaca accepted the keys but returned no SPY price right now (the market may be closed). Prices will appear when it is open.'}
    return {'ok': True, 'status': status, 'message': 'Alpaca accepted the keys and returned a live SPY price. Prices will appear on the Market screen within about 15 seconds.'}
