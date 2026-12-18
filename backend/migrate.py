"""Carry a previous Folio over to a fresh install: UI presets, JSON export import and old-database import.

Merge rules (nothing is ever deleted; everything is additive):
- Instruments: added when missing. If a local one exists and is an unverified row with no position, the
  imported record wins. If the local one is verified or has a position, local is kept and listed in
  `skipped` with reason "local record kept". Sold/archived instruments keep their status.
- Positions: skipped when a local position exists unless overwrite_positions is true (the replaced row is
  copied to position_archive). Same limits as Store.save_position.
- Rules are matched by (kind, target_type, target) and feeds by url; matches are skipped, never duplicated.
- Settings: only keys in store.DEFAULTS that do not look like secrets; validated with Store.update_settings rules.
- UI presets: upserted by key.
- Provider keys, the access key, sessions and push subscriptions are never exported, read or imported.
A real apply runs in ONE transaction; any problem found during checking returns the problem list and writes nothing.
"""
import hashlib
import json
import re
import secrets
import sqlite3
import urllib.parse
from pathlib import Path

from . import extras
from .indicators import finite
from .providers import public_url
from .store import DEFAULTS, RULE_KINDS, now

PRESET_KEY = re.compile(r'^folio-[A-Za-z0-9:_.-]{1,80}$')
# Never stored or synced: secrets, and anything that decides where the app sends its requests (folio-server).
PRESET_PRIVATE = re.compile(r'^folio-(ticker-notes|market-pinned|market-muted-publishers|concentration-limit|quick-search-recent|presets-restored)-v\d+$')  # the UI promises these stay on the device
PRESET_SECRET = re.compile(r'token|key|secret|password|credential|auth|session|server|url|origin|host', re.I)
DB_SUFFIXES = ('.sqlite3', '.db', '.sqlite')


class ImportProblems(ValueError):
    def __init__(self, problems):
        super().__init__('; '.join(str(p.get('message', p)) for p in problems[:5]) or 'Import failed')
        self.problems = problems


def _public_https(url):
    try:
        public_url(url)
        return True
    except ValueError:
        return False


def check_presets(presets):
    if not isinstance(presets, dict) or len(presets) > 100:
        raise ValueError('presets must be an object with at most 100 keys')
    for k, v in presets.items():
        if not isinstance(k, str) or not PRESET_KEY.fullmatch(k) or PRESET_SECRET.search(k):
            raise ValueError(f'Invalid preset key: {str(k)[:40]}')
        if not isinstance(v, str) or len(v) > 20000:
            raise ValueError(f'Preset {k} must be text of at most 20000 characters')
    return presets


def ensure_table(c):
    c.execute('CREATE TABLE IF NOT EXISTS ui_presets(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_at TEXT NOT NULL)')


def get_presets(store):
    with store.db() as c:
        ensure_table(c)
        # Older builds uploaded device-only keys; they are left in the table but never served or exported.
        return {r['key']: r['value'] for r in c.execute('SELECT key,value FROM ui_presets ORDER BY key') if not PRESET_PRIVATE.match(r['key'])}


def put_presets(store, presets, c=None):
    check_presets(presets)
    if c is None:
        with store.db() as c2:
            return put_presets(store, presets, c2)
    ensure_table(c)
    for k, v in presets.items():
        if PRESET_PRIVATE.match(k):continue
        c.execute('INSERT INTO ui_presets VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at', (k, v, now()))
    return len(presets)


def _rule_threshold(kind, threshold):
    if kind in ('rsi_below', 'rsi_above', 'daily_move', 'price_above', 'price_below', 'volume', 'drawdown'):
        t = finite(threshold, 'threshold')
        if kind in ('rsi_below', 'rsi_above') and not 0 <= t <= 100 or kind == 'drawdown' and not -100 <= t <= 0 or kind in ('price_above', 'price_below', 'volume', 'daily_move') and t < 0:
            raise ValueError('Threshold is outside the allowed range')
        return t
    return None


def apply_export(store, export, dry_run=True, overwrite_positions=False):
    """Check then (unless dry_run) write an export-shaped dict. Returns the result object of /api/import/apply."""
    # The checks read local state that the write then depends on: no other writer may slip in between them.
    with store.lock:
        return _apply_export(store, export, dry_run, overwrite_positions)


def _apply_export(store, export, dry_run, overwrite_positions):
    report = extras.validate_import(store, export)
    # An unconfirmed holding is skipped below, not a reason to refuse the whole import.
    problems = [e for e in report['errors'] if not e['message'].startswith('A holding needs')]
    if problems:
        raise ImportProblems(problems)
    skipped, warnings = [], [w['message'] for w in report['warnings']]
    applied = dict.fromkeys(('instruments', 'positions', 'rules', 'feeds', 'settings', 'ui_presets', 'alert_mutes'), 0)

    def skip(section, symbol, reason):
        skipped.append({'section': section, 'symbol': symbol, 'reason': reason})

    def problem(section, symbol, message):
        problems.append({'section': section, 'index': None, 'symbol': symbol, 'message': message})

    local = {i['symbol']: i for i in store.instruments()}
    held = {r['symbol'] for r in store.rows('SELECT symbol FROM positions WHERE quantity>0')}
    local_positions = {r['symbol'] for r in store.rows('SELECT symbol FROM positions')}
    final = dict(local)  # symbol -> record as it will be after the import
    inst_writes, pos_writes, rule_writes, feed_writes = [], [], [], []

    for item in export.get('instruments', []):
        symbol = item['symbol'].strip().upper()
        status = item.get('status', 'watching')
        cik = str(item.get('cik') or '').strip()
        if cik and (not cik.isdigit() or len(cik) > 10):
            problem('instruments', symbol, 'CIK must contain at most ten digits')
            continue
        old = local.get(symbol)
        if old and (old['verified'] or symbol in held):
            skip('instruments', symbol, 'local record kept')
            continue
        rec = {'symbol': symbol, 'name': str(item['name']).strip(), 'groups': list(dict.fromkeys(item.get('groups', []))), 'status': status,
               'verified': bool(item.get('verified', False)) and status != 'unverified', 'cik': cik.zfill(10) if cik else (old or {}).get('cik')}
        inst_writes.append(rec)
        final[symbol] = rec

    for item in export.get('positions', []):
        symbol = item['symbol'].strip().upper()
        q, cost = float(item['quantity']), float(item['avg_cost'])
        target = final.get(symbol)
        if q <= 0:
            skip('positions', symbol, 'zero shares means watch-only')
        elif symbol in local_positions and not overwrite_positions:
            skip('positions', symbol, 'local position kept')
        elif not target or target['status'] in ('sold', 'archived', 'unverified') or not target['verified']:
            skip('positions', symbol, 'instrument is not confirmed and active on this monitor')
        else:
            pos_writes.append((symbol, q, cost))

    rule_rows = store.rows('SELECT * FROM rules')
    have_rules = {(r['kind'], r['target_type'], r['target']): r['id'] for r in rule_rows}
    # Default rules a fresh install seeds and nobody has changed yet; the user's own saved choice replaces them.
    seeded = {r['id'] for r in rule_rows if r['id'] in (r['kind'], 'wright:' + r['kind']) and r['target_type'] == 'all' and r['target'] == '' and r['enabled'] == 1 and r['threshold'] is None}
    rule_updates = []
    ids = {r['id'] for r in store.rows('SELECT id FROM rules')}
    groups_final = {g for i in final.values() for g in i['groups']}
    for n, r in enumerate(export.get('rules', [])):
        kind, typ, target = r.get('kind'), r.get('target_type', 'all'), str(r.get('target') or '')
        try:
            if kind not in RULE_KINDS or typ not in ('all', 'symbol', 'group'):
                raise ValueError('Unknown alert type or target')
            enabled = r.get('enabled', True)
            if isinstance(enabled, int) and not isinstance(enabled, bool):
                enabled = bool(enabled)
            if not isinstance(enabled, bool):
                raise ValueError('Enabled must be true or false')
            threshold = _rule_threshold(kind, r.get('threshold'))
        except ValueError as e:
            problem('rules', target or None, f'Rule {n + 1}: {e}')
            continue
        if (kind, typ, target) in have_rules and have_rules[(kind, typ, target)] in seeded and (not enabled or threshold is not None):
            rule_updates.append((int(enabled), threshold, have_rules[(kind, typ, target)]))
        elif (kind, typ, target) in have_rules:
            skip('rules', target or None, 'rule already present')
        elif typ == 'symbol' and target not in final or typ == 'group' and target not in groups_final:
            skip('rules', target or None, 'rule target not on this monitor')
        else:
            rid = str(r['id'])[:100]
            if rid in ids:
                rid = secrets.token_hex(8)
            ids.add(rid)
            have_rules[(kind, typ, target)] = rid
            rule_writes.append((rid, kind, typ, target, int(enabled), threshold))

    have_urls = {r['url'] for r in store.rows('SELECT url FROM feeds')}
    have_feed_ids = {r['id'] for r in store.rows('SELECT id FROM feeds')}
    for f in export.get('feeds', []):
        url, symbol, label = f['url'], str(f.get('symbol') or '').upper(), str(f.get('label') or '').strip()[:160]
        if len(url) > 2000 or not label:
            skip('feeds', symbol or None, 'feed needs an address under 2000 characters and a label')
        elif url in have_urls:
            skip('feeds', symbol or None, 'feed already present')
        elif not symbol or symbol not in final:
            skip('feeds', symbol or None, 'feed ticker not on this monitor')
        elif not _public_https(url):
            skip('feeds', symbol, 'feed address is not a public HTTPS address')
        elif hashlib.sha256((symbol + url).encode()).hexdigest()[:20] in have_feed_ids:
            skip('feeds', symbol, 'feed id already present')  # INSERT OR IGNORE would drop it silently and it would still be counted
        else:
            have_urls.add(url)
            feed_id = hashlib.sha256((symbol + url).encode()).hexdigest()[:20]
            have_feed_ids.add(feed_id)
            feed_writes.append((feed_id, symbol, url, label, int(f.get('enabled', 1) not in (0, False))))

    # Mutes only ever add: an import never un-mutes a company the user muted here.
    mute_writes = []
    incoming_mutes = export.get('alert_mutes') or []
    if not isinstance(incoming_mutes, list) or not all(isinstance(s, str) for s in incoming_mutes):
        problem('alert_mutes', None, 'Muted companies must be a list of tickers.')
    else:
        have_mutes = {r['symbol'] for r in store.rows('SELECT symbol FROM alert_mutes WHERE until IS NULL OR until>?', (now(),))}
        for symbol in dict.fromkeys(s.strip().upper() for s in incoming_mutes[:5000]):
            if symbol in have_mutes:
                skip('alert_mutes', symbol, 'already muted')
            elif symbol not in final:
                skip('alert_mutes', symbol, 'muted ticker not on this monitor')
            else:
                mute_writes.append(symbol)
    incoming_settings = export.get('settings') or {}
    setting_writes = {k: v for k, v in incoming_settings.items() if k in DEFAULTS and not extras.SECRET_KEY.search(k)}
    for k in incoming_settings:
        if k not in setting_writes:
            skip('settings', None, f'"{k}" is not an importable setting')
    current_settings = store.settings()
    if 'push_enabled' in setting_writes and setting_writes['push_enabled'] != current_settings.get('push_enabled'):
        warnings.append('The file switches phone/browser notifications ' + ('on' if setting_writes['push_enabled'] else 'off') + '. This device still needs its own notification subscription.')
    if 'sec_user_agent' in setting_writes and setting_writes['sec_user_agent'] != current_settings.get('sec_user_agent'):
        warnings.append('The file replaces the SEC contact identity saved on this monitor. SEC requests will use the imported one.')
    merged = None
    try:
        merged = store.checked_settings(setting_writes) if setting_writes else None
    except ValueError as e:
        problem('settings', None, str(e))
    presets = export.get('ui_presets') or {}
    try:
        check_presets(presets)
    except ValueError as e:
        problem('ui_presets', None, str(e))
    if problems:
        raise ImportProblems(problems)

    applied.update(instruments=len(inst_writes), positions=len(pos_writes), rules=len(rule_writes) + len(rule_updates), feeds=len(feed_writes), settings=len(setting_writes), ui_presets=len(presets), alert_mutes=len(mute_writes))
    if not dry_run:
        with store.db() as c:
            ensure_table(c)
            for r in inst_writes:
                c.execute('INSERT INTO instruments VALUES(?,?,?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET name=excluded.name,groups_json=excluded.groups_json,status=excluded.status,verified=excluded.verified,cik=excluded.cik',
                          (r['symbol'], r['name'], json.dumps(r['groups']), r['status'], int(r['verified']), r['cik']))
            if pos_writes:
                if not c.in_transaction:c.execute('BEGIN IMMEDIATE')
                batch = store.prepare_portfolio_activity_batch(c)
            for symbol, q, cost in pos_writes:
                stamp = now()
                prior = c.execute('SELECT quantity,avg_cost FROM positions WHERE symbol=?', (symbol,)).fetchone()
                before = {'quantity': float(prior['quantity']), 'avg_cost': float(prior['avg_cost'])} if prior else None
                after = {'quantity': q, 'avg_cost': cost}
                # Keep the portfolio activity ledger in step with the saved holding, or later trades and splits are refused.
                if store.record_position_change(c, symbol, before, after, 'manual', stamp):
                    store.record_portfolio_adjustment(c, symbol, before, after, 'manual', stamp, 'Holdings imported from a Folio export', batch=batch)
                c.execute('INSERT INTO position_archive(symbol,quantity,avg_cost,removed_at) SELECT symbol,quantity,avg_cost,? FROM positions WHERE symbol=?', (stamp, symbol))
                c.execute('INSERT OR REPLACE INTO positions VALUES(?,?,?,?)', (symbol, q, cost, stamp))
            c.executemany('INSERT INTO rules VALUES(?,?,?,?,?,?)', rule_writes)
            c.executemany('UPDATE rules SET enabled=?,threshold=? WHERE id=?', rule_updates)
            c.executemany('INSERT INTO alert_mutes(symbol,created_at) VALUES(?,?) ON CONFLICT(symbol) DO UPDATE SET until=NULL', [(s, now()) for s in mute_writes])
            applied['feeds'] = sum(c.execute('INSERT OR IGNORE INTO feeds VALUES(?,?,?,?,?)', row).rowcount for row in feed_writes)
            if merged:
                store.write_settings(c, merged, setting_writes)
            put_presets(store, presets, c)
    return {'dry_run': bool(dry_run), 'applied': applied, 'skipped': skipped[:500], 'warnings': warnings[:50]}


def read_database(path, live_path):
    """Read an old Folio database file read-only into an export-shaped dict. Returns (export, notes)."""
    p = Path(str(path or '')).expanduser()
    if p.suffix.lower() not in DB_SUFFIXES:
        raise ValueError('Choose a Folio database file ending in .sqlite3, .db or .sqlite')
    try:
        p = p.resolve(strict=True)
    except OSError:
        raise ValueError('That file was not found on this computer') from None
    if not p.is_file():
        raise ValueError('That path is not a file')
    if p == Path(live_path).resolve():
        raise ValueError('That is the database this Folio is running on; choose the old copy')
    try:
        c = sqlite3.connect('file:' + urllib.parse.quote(p.as_posix()) + '?mode=ro', uri=True, timeout=5)
        c.execute('PRAGMA query_only=ON')
    except sqlite3.Error:
        raise ValueError('That file could not be opened as a database') from None
    c.row_factory = sqlite3.Row
    notes = []
    try:
        try:
            tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        except sqlite3.DatabaseError:
            raise ValueError('That file is not a SQLite database') from None
        if not {'instruments', 'positions'} <= tables:
            raise ValueError('That does not look like a Folio database (no instruments and positions tables)')

        def select(table, wanted):
            if table not in tables:
                notes.append({'section': table, 'symbol': None, 'reason': 'table missing in the old database'})
                return []
            cols = {r[1] for r in c.execute(f'PRAGMA table_info({table})')}
            for w in wanted:
                if w not in cols:
                    notes.append({'section': table, 'symbol': None, 'reason': f'column {w} missing in the old database'})
            have = [w for w in wanted if w in cols]
            # One more than the 5000 an import accepts, so an oversized table is reported instead of silently cut.
            return [dict(r) for r in c.execute(f'SELECT {",".join(have)} FROM {table} LIMIT 5001')] if have else []
        instruments = []
        for r in select('instruments', ['symbol', 'name', 'groups_json', 'status', 'verified', 'cik']):
            if not isinstance(r.get('symbol'), str) or not r['symbol'].strip():
                notes.append({'section': 'instruments', 'symbol': None, 'reason': 'row without a ticker skipped'})
                continue
            try:
                groups = json.loads(r.get('groups_json') or '[]')
            except ValueError:
                groups = []
            instruments.append({'symbol': r.get('symbol'), 'name': r.get('name'), 'groups': groups, 'status': r.get('status') or 'watching',
                                'verified': bool(r.get('verified')), 'cik': r.get('cik')})
        settings = {}
        for r in select('settings', ['key', 'value']):
            try:
                settings[r['key']] = json.loads(r['value'])
            except (ValueError, TypeError):
                pass
        presets = {r['key']: r['value'] for r in select('ui_presets', ['key', 'value'])} if 'ui_presets' in tables else {}
        export = {'format': 'folio-export', 'version': 1, 'instruments': instruments,
                  'positions': [r for r in select('positions', ['symbol', 'quantity', 'avg_cost']) if 'quantity' in r and 'avg_cost' in r and isinstance(r.get('symbol'), str)],
                  'rules': select('rules', ['id', 'kind', 'target_type', 'target', 'enabled', 'threshold']),
                  'feeds': [f for f in select('feeds', ['symbol', 'url', 'label', 'enabled']) if str(f.get('url', '')).startswith(('http://', 'https://'))],
                  'settings': settings,
                  'ui_presets': {k: v for k, v in presets.items() if PRESET_KEY.match(k) and not PRESET_SECRET.search(k) and not PRESET_PRIVATE.match(k) and len(v) <= 20000}}
        return export, notes
    finally:
        c.close()


def apply_database(store, path, dry_run=True, overwrite_positions=False):
    export, notes = read_database(path, store.path)
    result = apply_export(store, export, dry_run, overwrite_positions)
    result['skipped'] = notes + result['skipped']
    return result
