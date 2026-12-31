"""Additive service features built only from saved rows: notes and tags, saved searches, search,
alert digest, portfolio value history, watchlist CSV import, source health, data freshness,
bulk archive/restore and per-kind alert cooldowns.

Nothing here estimates, fills a gap or gives a buy/sell view. Every table is created with IF NOT EXISTS;
no existing table or row is changed except `instruments.status` by the explicit bulk archive/restore action.
"""
import csv
import datetime as dt
import io
import json
import re
import secrets
import urllib.parse
from zoneinfo import ZoneInfo

from . import alert_rule_stats, b5_market, b5_portfolio, b5_research, coverage_gaps, portfolio_benchmark, portfolio_big_days, portfolio_monthly, portfolio_sensitivity, portfolio_up_down, price_big_moves, price_breadth, price_drawdowns, price_extremes, price_gaps, price_ranges, price_streaks, price_volatility, corporate_actions, daily_snapshot, financials_annual, leveraged_drift, theme_baskets, real_return, target_weights
from .indicators import finite
from .store import RULE_KINDS, Store, UTC, now, parse_time

TICKER = re.compile(r'[A-Z0-9][A-Z0-9.\-]{0,31}')
SEARCH_SCOPES = ('all', 'tickers', 'notes', 'events', 'alerts')
# Read-only answers that may be revalidated with If-None-Match (see etag_path in extras).
ETAG_PATHS = {'/api/alerts', '/api/events/history', '/api/positions/removed', '/api/ui-presets', '/api/notes', '/api/saved-searches',
              '/api/alert-cooldowns', '/api/instruments/archived', '/api/alerts/digest', '/api/portfolio/history', '/api/sources/health',
              '/api/alerts/by-rule', '/api/calendar/week', '/api/backups', '/api/portfolio/allocation', '/api/market/breadth',
              '/api/alert-mutes', '/api/portfolio/upcoming', '/api/portfolio/cash'}
ETAG_PREFIXES = ('/api/history/', '/api/financials/')


def ensure_tables(c):
    c.execute("CREATE TABLE IF NOT EXISTS ticker_notes(symbol TEXT PRIMARY KEY,note TEXT NOT NULL DEFAULT '',tags_json TEXT NOT NULL DEFAULT '[]',updated_at TEXT NOT NULL)")
    c.execute('CREATE TABLE IF NOT EXISTS saved_searches(id TEXT PRIMARY KEY,name TEXT NOT NULL,query TEXT NOT NULL,scope TEXT NOT NULL,created_at TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS alert_cooldowns(kind TEXT PRIMARY KEY,hours REAL NOT NULL,updated_at TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS alert_sources(alert_id TEXT PRIMARY KEY,rule_id TEXT NOT NULL,rule_text TEXT NOT NULL)')  # which rule raised an alert, written only when exactly one rule is known
    c.execute('CREATE TABLE IF NOT EXISTS alert_mutes(symbol TEXT PRIMARY KEY,created_at TEXT NOT NULL)')
    if 'until' not in {r[1] for r in c.execute('PRAGMA table_info(alert_mutes)')}:
        c.execute('ALTER TABLE alert_mutes ADD COLUMN until TEXT')  # NULL = muted until the user unmutes; a time = a temporary mute
    c.execute('CREATE TABLE IF NOT EXISTS instrument_archive_log(id INTEGER PRIMARY KEY AUTOINCREMENT,symbol TEXT NOT NULL,previous_status TEXT NOT NULL,previous_verified INTEGER NOT NULL,archived_at TEXT NOT NULL,restored_at TEXT)')
    c.execute('CREATE INDEX IF NOT EXISTS alerts_symbol_kind_idx ON alerts(symbol,kind,created_at)')


def market_today():
    return dt.datetime.now(UTC).astimezone(ZoneInfo('America/New_York')).date()


def _args(query, allowed):
    """Single-valued query options; unknown or repeated ones are a client mistake, not something to guess at."""
    parsed = urllib.parse.parse_qs(query or '', keep_blank_values=True, max_num_fields=len(allowed) + 1)
    if set(parsed) - set(allowed) or any(len(v) != 1 for v in parsed.values()):
        raise ValueError('Invalid query options')
    return {k: v[0] for k, v in parsed.items()}


def _int(value, name, default, low, high):
    if value in (None, ''):
        return default
    try:
        n = int(value)
    except ValueError:
        raise ValueError(f'Choose {name} from {low} to {high}') from None
    if not low <= n <= high:
        raise ValueError(f'Choose {name} from {low} to {high}')
    return n


def _symbol(value):
    symbol = value.strip().upper() if isinstance(value, str) else ''
    if not TICKER.fullmatch(symbol):
        raise ValueError('Use a valid ticker')
    return symbol


# ---- notes and tags --------------------------------------------------------------------------

def _note(row):
    return {'symbol': row['symbol'], 'note': row['note'], 'tags': json.loads(row['tags_json']), 'updated_at': row['updated_at']}


def get_notes(store, query):
    a = _args(query, {'symbol', 'tag'})
    where, args = [], []
    if a.get('symbol'):
        where.append('symbol=?')
        args.append(_symbol(a['symbol']))
    notes = [_note(r) for r in store.rows('SELECT * FROM ticker_notes' + (' WHERE ' + ' AND '.join(where) if where else '') + ' ORDER BY symbol', args)]
    if a.get('tag'):
        wanted = a['tag'].strip().lower()
        notes = [n for n in notes if wanted in [t.lower() for t in n['tags']]]
    return {'notes': notes}


def save_note(store, data):
    symbol = _symbol(data.get('symbol'))
    if not store.instrument(symbol):
        raise ValueError('Unknown ticker')
    note, tags = data.get('note', ''), data.get('tags', [])
    if not isinstance(note, str) or len(note) > 5000:
        raise ValueError('A note is text of at most 5000 characters')
    if not isinstance(tags, list) or len(tags) > 10 or any(not isinstance(t, str) or not t.strip() or len(t.strip()) > 30 for t in tags):
        raise ValueError('Use at most 10 tags of 1 to 30 characters')
    tags = list({t.strip().lower(): t.strip() for t in tags}.values())
    note = note.strip()
    with store.db() as c:
        if not note and not tags:
            c.execute('DELETE FROM ticker_notes WHERE symbol=?', (symbol,))
            return {'symbol': symbol, 'removed': True}
        c.execute('INSERT INTO ticker_notes VALUES(?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET note=excluded.note,tags_json=excluded.tags_json,updated_at=excluded.updated_at',
                  (symbol, note, json.dumps(tags), now()))
    return {'symbol': symbol, 'removed': False}


# ---- saved searches ----------------------------------------------------------------------------

def get_saved_searches(store, query):
    _args(query, set())
    return {'searches': store.rows('SELECT id,name,query,scope,created_at FROM saved_searches ORDER BY created_at DESC,id')}


def save_search(store, data):
    name, text, scope = data.get('name'), data.get('query'), data.get('scope', 'all')
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError('Name the search with 1 to 80 characters')
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 200:
        raise ValueError('A search is 1 to 200 characters')
    if scope not in SEARCH_SCOPES:
        raise ValueError('Choose a scope: ' + ', '.join(SEARCH_SCOPES))
    with store.db() as c:
        if c.execute('SELECT COUNT(*) FROM saved_searches').fetchone()[0] >= 50:
            raise ValueError('At most 50 saved searches; delete one first')
        id = secrets.token_hex(8)
        c.execute('INSERT INTO saved_searches VALUES(?,?,?,?,?)', (id, name.strip(), text.strip(), scope, now()))
    return id


# ---- search over saved rows ------------------------------------------------------------------------

def search(store, query):
    a = _args(query, {'q', 'limit', 'scope'})
    q = a.get('q', '').strip()
    if not 1 <= len(q) <= 100:
        raise ValueError('Search for 1 to 100 characters')
    scope = a.get('scope', 'all')
    if scope not in SEARCH_SCOPES:
        raise ValueError('Choose a scope: ' + ', '.join(SEARCH_SCOPES))
    limit = _int(a.get('limit'), 'a limit', 10, 1, 50)
    needle_cf = q.casefold()  # instr() on folio_casefold: no wildcards to escape, and non-ASCII letters match
    result = {'query': q}
    if scope in ('all', 'tickers'):
        result['tickers'] = store.rows("SELECT symbol,name,status FROM instruments WHERE instr(folio_casefold(symbol), ?) OR instr(folio_casefold(name), ?) ORDER BY symbol=? DESC,symbol LIMIT ?", (needle_cf, needle_cf, q.upper(), limit))
    if scope in ('all', 'notes'):
        # Matched in Python: tags_json stores non-ASCII as \\u escapes and LIKE would also match its JSON punctuation.
        needle = q.casefold()
        notes = (_note(r) for r in store.rows("SELECT * FROM ticker_notes ORDER BY symbol"))
        result['notes'] = [n for n in notes if needle in n['note'].casefold() or any(needle in t.casefold() for t in n['tags'])][:limit]
    if scope in ('all', 'events'):
        result['events'] = store.rows("SELECT id,symbol,kind,title,published_at,occurs_at FROM events WHERE instr(folio_casefold(title), ?) ORDER BY COALESCE(occurs_at,published_at) DESC,id LIMIT ?", (needle_cf, limit))
    if scope in ('all', 'alerts'):
        result['alerts'] = store.rows("SELECT id,symbol,kind,title,created_at,read_at FROM alerts WHERE instr(folio_casefold(title), ?) ORDER BY created_at DESC,id DESC LIMIT ?", (needle_cf, limit))
    return result


# ---- alert digest -------------------------------------------------------------------------------

def alert_digest(store, query):
    """Saved alerts counted per local day and kind. Days with no saved alert show 0."""
    a = _args(query, {'days'})
    days = _int(a.get('days'), 'a number of days', 7, 1, 90)
    zone = ZoneInfo(store.settings()['timezone'])
    today = dt.datetime.now(UTC).astimezone(zone).date()
    first = today - dt.timedelta(days=days - 1)
    cutoff = dt.datetime.combine(first, dt.time.min, tzinfo=zone).astimezone(UTC).isoformat()
    rows = store.rows('SELECT created_at,kind,read_at FROM alerts WHERE created_at>=? ORDER BY created_at LIMIT 50001', (cutoff,))
    truncated = len(rows) > 50000
    per_day = {(first + dt.timedelta(days=n)).isoformat(): {'date': (first + dt.timedelta(days=n)).isoformat(), 'total': 0, 'unread': 0, 'kinds': {}} for n in range(days)}
    by_kind = {}
    for row in rows[:50000]:
        try:
            day = parse_time(row['created_at']).astimezone(zone).date().isoformat()
        except (ValueError, TypeError, AttributeError):
            continue
        entry = per_day.get(day)
        if entry is None:
            continue
        kind = row['kind'] or 'other'
        entry['total'] += 1
        entry['unread'] += row['read_at'] is None
        entry['kinds'][kind] = entry['kinds'].get(kind, 0) + 1
        by_kind[kind] = by_kind.get(kind, 0) + 1
    return {'days': list(per_day.values()), 'by_kind': dict(sorted(by_kind.items(), key=lambda kv: (-kv[1], kv[0]))),
            'total': sum(d['total'] for d in per_day.values()), 'timezone': str(zone), 'truncated': truncated,
            'note': 'Counts come from saved alerts only.'}


# ---- portfolio value history -----------------------------------------------------------------------

def portfolio_history(store, query):
    """Daily value of today's holdings at each saved close. A date where any holding has no saved close is a gap (value null), never filled."""
    a = _args(query, {'days'})
    days = _int(a.get('days'), 'a number of days', 90, 1, 730)
    held = {r['symbol']: r['quantity'] for r in store.rows('SELECT symbol,quantity FROM positions WHERE quantity>0')}
    note = 'Uses the quantities held now with each date\'s saved daily close; it is not a record of past holdings. A date with a missing close for any holding is left as a gap.'
    if not held:
        return {'days': days, 'points': [], 'complete_points': 0, 'note': note}
    cutoff = (market_today() - dt.timedelta(days=days)).isoformat()  # bar dates are New York session dates, not the server's local date
    marks = ','.join('?' for _ in held)
    closes = {}
    for r in store.rows(f'SELECT symbol,date,close FROM bars WHERE symbol IN ({marks}) AND date>=? ORDER BY date', (*held, cutoff)):
        closes.setdefault(r['date'], {})[r['symbol']] = r['close']
    points = []
    for date in sorted(closes):
        missing = sorted(set(held) - set(closes[date]))
        value = None if missing else sum(held[s] * closes[date][s] for s in held)
        points.append({'date': date, 'value': value, 'missing': missing})
    return {'days': days, 'points': points, 'complete_points': sum(p['value'] is not None for p in points), 'note': note}


# ---- watchlist CSV import ----------------------------------------------------------------------------

SYMBOL_HEADERS = {'symbol', 'ticker', 'symbols', 'tickers', 'ticker symbol', 'stock symbol', 'code'}


def import_watchlist_csv(store, data):
    """Add tickers from CSV text as unconfirmed instruments. Existing tickers are never touched. dry_run (default true) writes nothing."""
    text, dry_run = data.get('csv'), data.get('dry_run', True)
    if not isinstance(dry_run, bool):
        raise ValueError('dry_run must be true or false')
    if not isinstance(text, str) or not text.strip() or len(text) > 100_000:
        raise ValueError('Send the CSV text (at most 100000 characters)')
    text = text.lstrip('\ufeff')  # Folio's own CSV export starts with a byte-order mark; str.strip() does not remove it
    try:
        first = next((l for l in text.splitlines() if l.strip()), '')
        delimiter = max(',;\t|', key=lambda d: (first.count(d), d == ','))  # spreadsheet exports in many locales use ; or tab
        reader, rows, lines = csv.reader(io.StringIO(text), delimiter=delimiter), [], []
        for record in reader:
            if any(cell.strip() for cell in record):rows.append([cell.strip() for cell in record]);lines.append(reader.line_num)  # real line numbers: blank lines are skipped but still counted
    except csv.Error:
        raise ValueError('That is not valid CSV') from None
    if not rows:
        raise ValueError('The CSV has no rows')
    header = [' '.join(h.lower().split()) for h in rows[0]]
    symbol_header = next((i for i, h in enumerate(header) if h in SYMBOL_HEADERS), None)
    column = {'symbol': symbol_header}
    if column['symbol'] is None:
        width = max(len(r) for r in rows)
        column = {'symbol': 0, 'name': 1 if width > 1 else None, 'groups': 2 if width > 2 else None}
    else:
        rows, lines = rows[1:], lines[1:]
        column.update(name=header.index('name') if 'name' in header else header.index('company') if 'company' in header else None,
                      groups=header.index('groups') if 'groups' in header else header.index('group') if 'group' in header else None)
    if len(rows) > 500:
        raise ValueError('At most 500 rows per import')

    def cell(row, key):
        i = column.get(key)
        return row[i] if i is not None and i < len(row) else ''
    new, skipped, errors, seen = [], [], [], set()
    for n, row in zip(lines, rows):
        symbol = cell(row, 'symbol')
        symbol = symbol.upper() if symbol.isascii() else symbol  # upper() turns 'ß' into 'SS' and 'ſ' into 'S': never make a ticker out of another letter
        if not TICKER.fullmatch(symbol):
            errors.append({'row': n, 'symbol': symbol or None, 'message': 'Invalid ticker.'})
            continue
        name = cell(row, 'name')
        groups = list(dict.fromkeys(g.strip() for g in re.split(r'[;|]', cell(row, 'groups')) if g.strip()))
        if len(name) > 180 or len(groups) > 25 or any(len(g) > 90 for g in groups):
            errors.append({'row': n, 'symbol': symbol, 'message': 'Name is at most 180 characters; at most 25 groups of at most 90.'})
        elif symbol in seen:
            skipped.append({'symbol': symbol, 'reason': 'repeated in the file'})
        elif existing := store.instrument(symbol):
            seen.add(symbol)
            hidden = existing.get('status') in ('archived', 'sold')
            skipped.append({'symbol': symbol, 'reason': 'archived or sold; restore it under Archived tickers' if hidden else 'already on this monitor; left unchanged'})
        else:
            seen.add(symbol)
            new.append({'symbol': symbol, 'name': name or symbol, 'groups': groups, 'name_missing': not name})
    if errors and not dry_run:
        raise ValueError(f'{len(errors)} row(s) have problems (first: row {errors[0]["row"]}). Fix them and import again; nothing was added.')
    if not dry_run:
        with store.lock:
            for item in new:
                store.save_instrument({'symbol': item['symbol'], 'name': item['name'], 'groups': item['groups'], 'status': 'unverified', 'verified': False})
    return {'dry_run': dry_run, 'new': new, 'skipped': skipped, 'errors': errors[:50], 'error_count': len(errors), 'applied': 0 if dry_run else len(new),
            'note': 'New tickers are added as unconfirmed; confirm each identity before adding a holding. A missing name is shown as the ticker.'}


# ---- source health ---------------------------------------------------------------------------------------

def _ago(seconds):
    if seconds is None:
        return 'never'
    for size, unit in ((86400, 'day'), (3600, 'hour'), (60, 'minute')):
        if seconds >= size:
            n = seconds // size
            return f'{n} {unit}{"" if n == 1 else "s"} ago'
    return 'moments ago'


def classify_source(row, stale_hours=24):
    """(state, severity, plain reason) for one saved source row."""
    status, message = row['status'], (row.get('message') or '').strip()[:200]
    worked = row.get('last_success_age_seconds')
    last_ok = f'It last worked {_ago(worked)}.' if worked is not None else 'It has not worked yet.'
    if status == 'error':
        return 'failing', 3, f'The last check failed. {last_ok}' + (f' Reported: {message}' if message else '')
    if status == 'partial':
        return 'degraded', 2, 'Some data arrived but not all of it.' + (f' Reported: {message}' if message else '')
    if status == 'ok' and worked is not None and worked > stale_hours * 3600:
        return 'stale', 2, f'Marked healthy, but its last success was {_ago(worked)}.'
    if status == 'ok' and worked is None:
        return 'unknown', 1, 'Marked working, but no successful check is recorded yet.'
    if status == 'ok':
        return 'healthy', 0, f'Working. Last success {_ago(worked)}.'
    if status == 'setup':
        return 'waiting', 1, 'Not set up or not checked yet.' + (f' {message}' if message else '')
    if status == 'paused':
        return 'paused', 1, 'Paused.' + (f' {message}' if message else '')
    if status == 'running':
        return 'running', 0, 'A check is in progress.'
    if status == 'resolved':
        return 'healthy', 0, 'An earlier problem was marked resolved.'
    return 'unknown', 1, f'Unrecognised status "{str(status)[:30]}".'


def source_health(store, query):
    a = _args(query, {'stale_hours'})
    stale = _int(a.get('stale_hours'), 'stale hours', 24, 1, 720)
    out, counts = [], {}
    for row in store.source_rows():
        state, severity, reason = classify_source(row, stale)
        counts[state] = counts.get(state, 0) + 1
        out.append({'id': row['id'], 'label': row['label'], 'state': state, 'severity': severity, 'reason': reason,
                    'last_success': row['last_success'], 'last_attempt': row['last_attempt']})
    out.sort(key=lambda r: (-r['severity'], r['label'] or '', r['id']))
    return {'counts': dict(sorted(counts.items())), 'sources': out[:300], 'truncated': len(out) > 300, 'stale_hours': stale}


# ---- data freshness ------------------------------------------------------------------------------------------

def freshness(store, query):
    """How current the saved price data is for confirmed active companies. Missing data is listed, never replaced."""
    _args(query, set())
    watched = [r['symbol'] for r in store.rows("SELECT symbol FROM instruments WHERE verified=1 AND status='watching' ORDER BY symbol")]
    latest = {r['symbol']: r['d'] for r in store.rows('SELECT symbol,MAX(date) AS d FROM bars GROUP BY symbol')}
    today = dt.datetime.now(UTC).astimezone(ZoneInfo('America/New_York')).date()
    no_bars = [s for s in watched if s not in latest]
    old = []
    for s in watched:
        if s in latest:
            gap = (today - dt.date.fromisoformat(latest[s])).days
            if gap > 5:  # longer than a long weekend plus a day
                old.append({'symbol': s, 'latest_bar': latest[s], 'days_old': gap})
    quotes = store.rows('SELECT symbol,timestamp,feed FROM live_quotes')
    live = [Store.quote_freshness(q['timestamp'], q['feed']) for q in quotes if q['symbol'] in set(watched)]
    newest_quote = max((q['timestamp'] for q in quotes), default=None)
    return {'watched': len(watched), 'daily': {'newest_bar': max(latest.values(), default=None), 'without_bars': no_bars, 'older_than_5_days': old[:100]},
            'live': {'quotes': len(live), 'fresh': sum(x['fresh'] for x in live), 'newest_quote': newest_quote,
                     'newest_quote_age_seconds': Store.quote_freshness(newest_quote, 'iex')['age_seconds'] if newest_quote else None},
            'newest_intraday_bar': store.rows('SELECT MAX(timestamp) AS t FROM intraday_bars')[0]['t'], 'server_time': now()}


# ---- bulk archive / restore ----------------------------------------------------------------------------------------

def bulk_instruments(store, data):
    """Archive or restore several instruments at once. The previous status is kept in instrument_archive_log so restore (the undo) is exact."""
    action, symbols = data.get('action'), data.get('symbols')
    if action not in ('archive', 'restore'):
        raise ValueError('Choose archive or restore')
    if not isinstance(symbols, list) or not 1 <= len(symbols) <= 100:
        raise ValueError('Choose 1 to 100 tickers')
    symbols = list(dict.fromkeys(_symbol(s) for s in symbols))
    changed, skipped = [], []
    with store.lock, store.db() as c:
        for symbol in symbols:
            row = c.execute('SELECT status,verified FROM instruments WHERE symbol=?', (symbol,)).fetchone()
            if not row:
                skipped.append({'symbol': symbol, 'reason': 'unknown ticker'})
            elif action == 'archive':
                if row['status'] == 'archived':
                    skipped.append({'symbol': symbol, 'reason': 'already archived'})
                elif c.execute('SELECT 1 FROM positions WHERE symbol=? AND quantity>0', (symbol,)).fetchone():
                    skipped.append({'symbol': symbol, 'reason': 'has a current holding; remove it first'})
                else:
                    c.execute('INSERT INTO instrument_archive_log(symbol,previous_status,previous_verified,archived_at) VALUES(?,?,?,?)', (symbol, row['status'], row['verified'], now()))
                    c.execute("UPDATE instruments SET status='archived' WHERE symbol=?", (symbol,))
                    changed.append(symbol)
            elif row['status'] != 'archived':
                skipped.append({'symbol': symbol, 'reason': 'not archived'})
            else:
                log = c.execute('SELECT id,previous_status,previous_verified FROM instrument_archive_log WHERE symbol=? AND restored_at IS NULL ORDER BY id DESC LIMIT 1', (symbol,)).fetchone()
                status = log['previous_status'] if log else 'watching' if row['verified'] else 'unverified'
                c.execute('UPDATE instruments SET status=?,verified=? WHERE symbol=?', (status, log['previous_verified'] if log else row['verified'], symbol))
                if log:
                    c.execute('UPDATE instrument_archive_log SET restored_at=? WHERE id=?', (now(), log['id']))
                changed.append(symbol)
    return {'action': action, 'changed': changed, 'skipped': skipped, 'undo': {'action': 'restore' if action == 'archive' else 'archive', 'symbols': changed}}


def archived_instruments(store, query):
    _args(query, set())
    return {'archived': store.rows("SELECT i.symbol,i.name,(SELECT MAX(archived_at) FROM instrument_archive_log l WHERE l.symbol=i.symbol AND l.restored_at IS NULL) AS archived_at FROM instruments i WHERE i.status='archived' ORDER BY i.symbol")}


# ---- alert cooldowns ----------------------------------------------------------------------------------------------------

def get_cooldowns(store, query):
    _args(query, set())
    return {'cooldowns': store.rows('SELECT kind,hours,updated_at FROM alert_cooldowns ORDER BY kind')}


def save_cooldown(store, data):
    """Hold back repeat alerts of one kind for the same ticker for `hours` (0 removes the cooldown). Applies to alerts Folio creates itself."""
    kind = data.get('kind')
    if kind not in RULE_KINDS:
        raise ValueError('Unknown alert type')
    hours = finite(data.get('hours'), 'hours', 0)
    if hours > 720:
        raise ValueError('A cooldown is at most 720 hours')
    with store.db() as c:
        if hours == 0:
            c.execute('DELETE FROM alert_cooldowns WHERE kind=?', (kind,))
        else:
            c.execute('INSERT INTO alert_cooldowns VALUES(?,?,?) ON CONFLICT(kind) DO UPDATE SET hours=excluded.hours,updated_at=excluded.updated_at', (kind, hours, now()))
    return {'kind': kind, 'hours': hours}


# ---- per-company alert mute ---------------------------------------------------------------------------------------------

def get_mutes(store, query):
    _args(query, set())
    return {'mutes': store.rows('SELECT symbol,created_at,until FROM alert_mutes WHERE until IS NULL OR until>? ORDER BY symbol', (now(),))}


def save_mute(store, data):
    """Stop Folio creating new alerts for one tracked company (muted=false lets them resume). `days` (1 to 365) makes the mute temporary.
    Alerts already saved are kept."""
    symbol = str(data.get('symbol') or '').strip().upper()
    muted = data.get('muted')
    if not isinstance(muted, bool):
        raise ValueError('muted must be true or false')
    days = data.get('days')
    if days is not None and (isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 365):
        raise ValueError('days must be a whole number from 1 to 365')
    until = (dt.datetime.now(UTC) + dt.timedelta(days=days)).isoformat() if muted and days else None
    if muted and not store.instrument(symbol):
        raise ValueError('Unknown ticker')
    with store.db() as c:
        if muted:
            c.execute('INSERT INTO alert_mutes(symbol,created_at,until) VALUES(?,?,?) ON CONFLICT(symbol) DO UPDATE SET until=excluded.until', (symbol, now(), until))
        else:
            c.execute('DELETE FROM alert_mutes WHERE symbol=?', (symbol,))
    return {'symbol': symbol, 'muted': muted, 'until': until}


GET_ROUTES = {'/api/notes': get_notes, '/api/saved-searches': get_saved_searches, '/api/search': search, '/api/alerts/digest': alert_digest,
              '/api/portfolio/history': portfolio_history, '/api/sources/health': source_health, '/api/freshness': freshness,
              '/api/instruments/archived': archived_instruments, '/api/alert-cooldowns': get_cooldowns, '/api/alert-mutes': get_mutes,
              **alert_rule_stats.GET_ROUTES, **coverage_gaps.GET_ROUTES, **price_streaks.GET_ROUTES, **price_drawdowns.GET_ROUTES, **portfolio_benchmark.GET_ROUTES,
              **portfolio_monthly.GET_ROUTES, **price_gaps.GET_ROUTES, **price_big_moves.GET_ROUTES,
              **portfolio_sensitivity.GET_ROUTES, **price_ranges.GET_ROUTES, **portfolio_big_days.GET_ROUTES, **price_volatility.GET_ROUTES,
              **price_extremes.GET_ROUTES, **portfolio_up_down.GET_ROUTES, **price_breadth.GET_ROUTES, **b5_market.GET_ROUTES, **b5_portfolio.GET_ROUTES, **b5_research.GET_ROUTES, **daily_snapshot.GET_ROUTES, **financials_annual.GET_ROUTES, **theme_baskets.GET_ROUTES, **leveraged_drift.GET_ROUTES, **corporate_actions.GET_ROUTES, **real_return.GET_ROUTES, **target_weights.GET_ROUTES}
POST_ROUTES = {'/api/notes': save_note, '/api/saved-searches': save_search, '/api/alert-cooldowns': save_cooldown, '/api/alert-mutes': save_mute,
               '/api/instruments/bulk': bulk_instruments, '/api/import/watchlist-csv': import_watchlist_csv}
