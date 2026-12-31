"""Daily after-close snapshot: one small JSON file (plus a short Markdown copy) of the watchlist, written to a folder the user chooses.

Read-only on Folio's data: built only from saved daily bars and saved events/filings, no network calls, nothing invented.
Off by default. The automatic write happens once per closed session; GET /api/daily-snapshot shows the state and
POST /api/daily-snapshot/run writes it now. Settings: daily_snapshot_enabled (bool), daily_snapshot_folder (absolute path)."""
import datetime as dt
import json
import math
import os
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from . import market_calendar, price_extremes

SCHEMA = 'folio.daily_snapshot.v1'
SOURCE_ID = 'daily-snapshot'
SETTLE = dt.timedelta(minutes=45)  # wait after the close so the day's bars have a chance to be saved
BAR_LIMIT = 260
AVG_VOLUME_SESSIONS = 20
UPCOMING_DAYS = 14
FILING_DAYS = 3
MAX_GAP_DAYS = 4  # a change across a longer gap is not one session
NY = ZoneInfo('America/New_York')
NOISE_FORMS = ('3', '4', '5', '3/A', '4/A', '5/A')  # insider forms are left to the insider panels


def check_folder(folder, data_dir):
    """Return the folder as a Path, or raise ValueError. Must be absolute and outside Folio's own data folder."""
    if not isinstance(folder, str) or not folder.strip() or len(folder) > 500 or '\x00' in folder:
        raise ValueError('Choose a folder for the daily snapshot')
    path = Path(folder.strip())
    if not path.is_absolute():
        raise ValueError('Use the full path of the snapshot folder, for example /Users/you/Drive/Folio')
    resolved, data = path.resolve(), Path(data_dir).resolve()
    if resolved == data or data in resolved.parents:
        raise ValueError("Choose a folder outside Folio's own data folder")
    return path


def last_closed_session(moment, settle=SETTLE):
    """ISO date of the newest XNYS session that closed at least `settle` before `moment`, or None when the calendar can't say."""
    try:
        calendar = market_calendar._calendar()
        today = moment.astimezone(NY).date()
        for session in reversed(calendar.sessions_in_range((today - dt.timedelta(days=10)).isoformat(), today.isoformat())):
            close = calendar.session_close(session)
            close = close.to_pydatetime() if hasattr(close, 'to_pydatetime') else close
            if moment >= close + settle:
                return str(session)[:10]
    except Exception:  # optional calendar package or bounds: never guess a session
        return None
    return None


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _row(symbol, name, groups, held, bars, session_date):
    """One watchlist line from saved bars (oldest first, dicts with date/close/volume/source), or None when there is no close."""
    closes = [(b['date'], b['close']) for b in bars if _num(b['close']) and b['close'] > 0]
    if not closes:
        return None
    date, close = closes[-1]
    prev = closes[-2] if len(closes) > 1 else None
    gap_ok = False
    if prev:
        sessions, _, known = market_calendar.sessions_between(prev[0], date)  # a missing bar between them is not one session
        gap_ok = len(sessions) <= 2 if known else (dt.date.fromisoformat(date) - dt.date.fromisoformat(prev[0])).days <= MAX_GAP_DAYS
    last = bars[-1] if bars[-1]['date'] == date else next(b for b in bars if b['date'] == date)
    volume = last['volume'] if _num(last.get('volume')) and last['volume'] > 0 else None
    earlier = [b['volume'] for b in bars if b['date'] < date and _num(b.get('volume')) and b['volume'] > 0][-AVG_VOLUME_SESSIONS:]
    avg = sum(earlier) / len(earlier) if len(earlier) >= 10 else None
    hit = price_extremes.extreme(closes) if len(closes) >= price_extremes.WINDOWS[-1] else None
    return {'symbol': symbol, 'name': name, 'groups': groups, 'held': held, 'price_date': date, 'close': close,
            'previous_close': prev[1] if gap_ok else None,
            'change_pct': round((close / prev[1] - 1) * 100, 2) if gap_ok else None,
            'volume': volume, 'avg_volume_20': round(avg) if avg else None,
            'volume_vs_avg': round(volume / avg, 2) if volume and avg else None,
            'new_high_low': {'kind': hit[0], 'sessions': hit[1]} if hit else None,
            'behind_session': bool(session_date and date < session_date), 'source': last.get('source')}


def build(store, moment, session_date=None):
    """The snapshot dict. `session_date` is the closed session it is for; rows whose latest saved close is older are flagged."""
    session_date = session_date or last_closed_session(moment, dt.timedelta(0))
    watched = store.rows("SELECT symbol,name,groups_json FROM instruments WHERE verified=1 AND status='watching' ORDER BY symbol")
    held = {r['symbol'] for r in store.rows('SELECT symbol FROM positions WHERE quantity>0')}
    marks = ','.join('?' for _ in watched)
    by_symbol = {}
    if watched:
        for b in store.rows(f'SELECT symbol,date,close,volume,source FROM (SELECT symbol,date,close,volume,source,ROW_NUMBER() OVER '
                            f'(PARTITION BY symbol ORDER BY date DESC) n FROM bars WHERE symbol IN ({marks})) WHERE n<=? ORDER BY symbol,date',
                            (*[w['symbol'] for w in watched], BAR_LIMIT)):
            by_symbol.setdefault(b['symbol'], []).append(b)
    rows, missing = [], []
    for w in watched:
        row = _row(w['symbol'], w['name'], json.loads(w['groups_json']), w['symbol'] in held, by_symbol.get(w['symbol'], []), session_date)
        (rows.append(row) if row else missing.append(w['symbol']))
    base = dt.date.fromisoformat(session_date) if session_date else moment.astimezone(NY).date()
    syms = [w['symbol'] for w in watched]
    upcoming = store.rows(f"SELECT symbol,kind,title,url,occurs_at,source FROM events WHERE occurs_at IS NOT NULL AND substr(occurs_at,1,10)>=? AND substr(occurs_at,1,10)<=? "
                          f"AND symbol IN ({marks}) ORDER BY occurs_at,symbol LIMIT 200", (base.isoformat(), (base + dt.timedelta(days=UPCOMING_DAYS)).isoformat(), *syms)) if syms else []
    filings = store.rows(f"SELECT symbol,title,url,published_at FROM events WHERE kind='filing' AND substr(published_at,1,10)>=? "
                         f"AND symbol IN ({marks}) ORDER BY published_at DESC LIMIT 200", ((base - dt.timedelta(days=FILING_DAYS)).isoformat(), *syms)) if syms else []
    filings = [f for f in filings if f['title'].rsplit(' filed ', 1)[-1] not in NOISE_FORMS]
    return {'schema': SCHEMA, 'generated_at': moment.astimezone(dt.timezone.utc).isoformat(timespec='seconds'), 'session_date': session_date,
            'timezone': 'America/New_York', 'read_only': True,
            'note': 'Built from Folio\'s saved daily closes, events and SEC filings only. Closes are as the price source adjusted them. A name with no saved close is listed under no_close, never filled in. Describes the past, not advice.',
            'counts': {'watched': len(watched), 'priced': len(rows), 'behind_session': sum(r['behind_session'] for r in rows), 'no_close': len(missing)},
            'rows': rows, 'no_close': missing, 'upcoming_events': upcoming,
            'new_filings': [{**f, 'form': f['title'].rsplit(' filed ', 1)[-1]} for f in filings]}


def to_markdown(snap):
    c = snap['counts']
    rows = [r for r in snap['rows'] if not r['behind_session']]  # an older close is not this session's move
    pct = lambda r: '—' if r['change_pct'] is None else f"{r['change_pct']:+.2f}%"
    lines = [f"# Folio snapshot, session {snap['session_date'] or 'unknown'}", '',
             f"{c['priced']} of {c['watched']} watched names have a saved close; {c['behind_session']} are behind this session; {c['no_close']} have none. Generated {snap['generated_at']}. Saved data only; not advice.", '']
    movers = sorted([r for r in rows if r['change_pct'] is not None], key=lambda r: -abs(r['change_pct']))[:10]
    if movers:
        lines += ['## Biggest moves', '', '| Symbol | Close | Change | Volume vs avg |', '| --- | --- | --- | --- |']
        lines += [f"| {r['symbol']} | {r['close']} | {pct(r)} | {'—' if r['volume_vs_avg'] is None else str(r['volume_vs_avg']) + 'x'} |" for r in movers] + ['']
    for kind, title in (('high', 'New highs'), ('low', 'New lows')):
        hits = [r for r in rows if r['new_high_low'] and r['new_high_low']['kind'] == kind]
        if hits:
            lines += [f'## {title}', ''] + [f"- {r['symbol']}: {r['close']}, highest/lowest of {r['new_high_low']['sessions']} saved sessions".replace('highest/lowest', 'highest' if kind == 'high' else 'lowest') for r in hits] + ['']
    heavy = sorted([r for r in rows if r['volume_vs_avg'] and r['volume_vs_avg'] >= 1.5], key=lambda r: -r['volume_vs_avg'])[:10]
    if heavy:
        lines += ['## Heavy volume (1.5x or more of the 20-session average)', ''] + [f"- {r['symbol']}: {r['volume_vs_avg']}x" for r in heavy] + ['']
    if snap['upcoming_events']:
        lines += [f'## Next {UPCOMING_DAYS} days', ''] + [f"- {e['occurs_at'][:10]} {e['symbol']}: {e['title']}" for e in snap['upcoming_events'][:30]] + ['']
    if snap['new_filings']:
        lines += ['## New SEC filings', ''] + [f"- {f['published_at'][:10]} {f['symbol']}: Form {f['form']}" for f in snap['new_filings'][:30]] + ['']
    if snap['no_close']:
        lines += ['## No saved close', '', ', '.join(snap['no_close']), '']
    return '\n'.join(lines)


def _atomic(path, text):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.folio-snapshot-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write(store, folder, data_dir, moment, session_date=None):
    """Write dated and 'latest' JSON + Markdown copies; return the dated file names. Raises ValueError (bad folder) or OSError."""
    path = check_folder(folder, data_dir)
    path.mkdir(parents=True, exist_ok=True)
    snap = build(store, moment, session_date)
    stem = f"folio-snapshot-{snap['session_date'] or moment.astimezone(NY).date().isoformat()}"
    text, md = json.dumps(snap, indent=1, ensure_ascii=False) + '\n', to_markdown(snap) + '\n'
    for name, body in ((stem + '.json', text), (stem + '.md', md), ('folio-snapshot-latest.json', text), ('folio-snapshot-latest.md', md)):
        _atomic(path / name, body)
    return [stem + '.json', stem + '.md']


def _settings(store):
    s = store.settings()
    return bool(s.get('daily_snapshot_enabled', False)), str(s.get('daily_snapshot_folder', '') or '')


def run_now(store, data_dir, moment=None):
    """Manual write (needs a folder; the switch only controls the automatic one). Returns the status dict."""
    moment = moment or dt.datetime.now(dt.timezone.utc)
    _, folder = _settings(store)
    try:
        names = write(store, folder, data_dir, moment, last_closed_session(moment, dt.timedelta(0)))
    except (ValueError, OSError) as e:
        store.source(SOURCE_ID, 'Daily snapshot', 'error', f'Could not write the snapshot: {e}'[:300])
        raise ValueError(str(e)) if isinstance(e, ValueError) else ValueError('Could not write to that folder. Check that it exists and is writable.') from None
    store.source(SOURCE_ID, 'Daily snapshot', 'ok', f'Wrote {names[0]} and {names[1]}.', success=True)
    return status(store, data_dir, moment)


def maybe_write(store, data_dir, moment=None):
    """Called from the monitor loop: writes once per closed session when switched on. Returns True when it wrote."""
    moment = moment or dt.datetime.now(dt.timezone.utc)
    enabled, folder = _settings(store)
    if not enabled or not folder:
        return False
    session = last_closed_session(moment)
    if not session:
        return False
    try:
        # The day's bar can arrive hours after the close: write once it has, and rewrite while names are still behind.
        now_counts = build(store, moment, session)['counts']
        if now_counts['priced'] and now_counts['behind_session'] == now_counts['priced']:
            return False
        saved = check_folder(folder, data_dir) / f'folio-snapshot-{session}.json'
        if saved.exists():
            old = json.loads(saved.read_text(encoding='utf-8'))['counts']
            if (now_counts['behind_session'], now_counts['no_close']) >= (old['behind_session'], old['no_close']):
                return False
        names = write(store, folder, data_dir, moment, session)
    except (ValueError, OSError) as e:
        store.source(SOURCE_ID, 'Daily snapshot', 'error', ('Could not write the snapshot: ' + str(e) if isinstance(e, ValueError) else 'Could not write to the snapshot folder. Check that it exists and is writable.')[:300])
        return False
    store.source(SOURCE_ID, 'Daily snapshot', 'ok', f'Wrote {names[0]} and {names[1]}.', success=True)
    return True


def status(store, data_dir, moment=None):
    """GET /api/daily-snapshot: the settings, the session due next, and the last write result."""
    moment = moment or dt.datetime.now(dt.timezone.utc)
    enabled, folder = _settings(store)
    row = next(iter(store.rows('SELECT status,message,last_success,last_attempt FROM sources WHERE id=?', (SOURCE_ID,))), None)
    return {'enabled': enabled, 'folder': folder, 'last_closed_session': last_closed_session(moment), 'last': row}


def get_status(store, query):
    return status(store, Path(store.path).parent)


GET_ROUTES = {'/api/daily-snapshot': get_status}
