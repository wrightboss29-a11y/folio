"""Read-only portfolio/market summaries, holdings CSV and daily database snapshots."""
import csv
import datetime as dt
import io
import logging
import os
import re
import shutil
import sqlite3
from zoneinfo import ZoneInfo

from .store import parse_time

log = logging.getLogger('folio.rounds')
UTC = dt.timezone.utc
BACKUP_RE = re.compile(r'folio-\d{8}\.sqlite3')  # startup snapshots; the only names daily_backup rotates
MANUAL_RE = re.compile(r'folio-\d{8}-\d{6}-manual\.sqlite3')  # "Back up now" snapshots; only manual_backup rotates these
LISTED_RE = re.compile(r'folio-(\d{8}|\d{4}-\d{2}-\d{2}|\d{8}-\d{6}-manual)\.sqlite3')  # plus extras.AutoBackup's dated files


def _as_of(items, oldest=False):
    stamps = [i['quote']['date'] for i in items if i.get('quote')]
    return (min if oldest else max)(stamps) if stamps else None


def _day(value):
    """Session day of a quote date: a date-only string as is, a timestamp converted to its New York day (as the UI does)."""
    s = str(value or '')
    if len(s) <= 10:return s
    try:return parse_time(s).astimezone(ZoneInfo('America/New_York')).date().isoformat()
    except ValueError:return s[:10]


def _latest_day(items):
    days = [_day(i['quote'].get('date')) for i in items if i.get('quote')]
    return max(days, default=None) or None


def day_pct(item, day):
    """daily_pct only when this ticker's quote is from the newest session day; an old bar's move is not today's."""
    quote = item.get('quote')
    if not day or not quote or _day(quote.get('date')) != day:return None
    return (item['indicators'] or {}).get('daily_pct')


def allocation(store):
    items = store.snapshot()['instruments']
    groups, unpriced, priced = {}, [], []
    for i in items:
        if not i['position']:continue
        value = (i['metrics'] or {}).get('value')
        if value is None:unpriced.append(i['symbol']);continue
        priced.append(i)
        g = groups.setdefault((i['groups'] or ['Ungrouped'])[0], {'value': 0.0, 'count': 0})
        g['value'] += value;g['count'] += 1
    total = sum(g['value'] for g in groups.values())
    out = [{'name': n, 'value': g['value'], 'weight': g['value'] / total if total else 0.0, 'count': g['count']} for n, g in groups.items()]
    out.sort(key=lambda g: -g['value'])
    return {'total_value': total, 'groups': out, 'unpriced': unpriced, 'as_of': _as_of(priced, oldest=True)}


def price_range(store, symbol, today=None):
    # Market dates are New York dates, whatever time zone the service runs in.
    today = today or dt.datetime.now(UTC).astimezone(ZoneInfo('America/New_York')).date()
    cutoff = (today - dt.timedelta(days=365)).isoformat()
    bars = [b for b in store.bars(symbol) if b['date'] >= cutoff and b['close'] is not None]
    result = {'symbol': symbol, 'high_52w': None, 'low_52w': None, 'last': None, 'from_high_pct': None, 'from_low_pct': None, 'bars': len(bars), 'as_of': None}
    if len(bars) < 20:return result
    high = max(b['high'] if b['high'] is not None else b['close'] for b in bars)
    low = min(b['low'] if b['low'] is not None else b['close'] for b in bars)
    last = bars[-1]['close']
    result.update(high_52w=high, low_52w=low, last=last, as_of=bars[-1]['date'],
                  from_high_pct=(last / high - 1) * 100 if high else None, from_low_pct=(last / low - 1) * 100 if low else None)
    return result


def alert_stats(store, days):
    days = max(1, min(90, days))
    zone = ZoneInfo(store.settings()['timezone'])
    today = dt.datetime.now(zone).date()
    start = today - dt.timedelta(days=days - 1)
    by_day = {(start + dt.timedelta(n)).isoformat(): 0 for n in range(days)}
    by_kind = {}
    floor = (dt.datetime.combine(start, dt.time(), zone) - dt.timedelta(days=1)).astimezone(UTC).isoformat()
    for row in store.rows('SELECT kind,created_at FROM alerts WHERE created_at>=?', (floor,)):
        try:day = parse_time(row['created_at']).astimezone(zone).date().isoformat()
        except (ValueError, TypeError):continue
        if day in by_day:
            by_day[day] += 1;by_kind[row['kind']] = by_kind.get(row['kind'], 0) + 1
    return {'days': days, 'total': sum(by_day.values()), 'by_kind': by_kind, 'by_day': [{'date': d, 'count': c} for d, c in by_day.items()]}


def breadth(store):
    items = [i for i in store.snapshot()['instruments'] if i['status'] == 'watching']
    out = {'up': 0, 'down': 0, 'flat': 0, 'unpriced': 0, 'total': len(items)}
    day = _latest_day(items)
    for i in items:
        pct = day_pct(i, day)
        if pct is None:out['unpriced'] += 1
        else:out['up' if pct > 0 else 'down' if pct < 0 else 'flat'] += 1
    out['as_of'] = _as_of(items)
    return out


def _text_cell(value):
    value = str(value)
    return "'" + value if value[:1] in ('=', '+', '-', '@') else value


def holdings_csv(store):
    buf = io.StringIO();w = csv.writer(buf, lineterminator='\r\n')
    w.writerow(['symbol', 'shares', 'cost_basis', 'price', 'value'])
    for i in store.snapshot()['instruments']:
        p = i['position']
        if not p:continue
        value = (i['metrics'] or {}).get('value')
        price = i['quote']['close'] if value is not None and i.get('quote') else None
        w.writerow([_text_cell(i['symbol']), p['quantity'], round(p['quantity'] * p['avg_cost'], 6), '' if price is None else price, '' if value is None else value])
    return buf.getvalue()


def daily_backup(directory, store, today=None, keep=7):
    """One online-backup snapshot per calendar day; prunes only our own files. Never raises."""
    try:
        folder = os.path.join(directory, 'backups');os.makedirs(folder, exist_ok=True)
        try:os.chmod(folder, 0o700)
        except OSError:pass
        day = (today or dt.date.today()).strftime('%Y%m%d')
        final = os.path.join(folder, f"folio-{day}.sqlite3")
        if not os.path.exists(final):
            tmp = final + '.tmp'
            if os.path.exists(tmp):os.remove(tmp)  # leftover from a crash; a corrupt one would block today's snapshot
            with store.db() as c:
                dest = sqlite3.connect(tmp)
                try:c.backup(dest)
                finally:dest.close()
            try:os.chmod(tmp, 0o600)
            except OSError:pass
            os.replace(tmp, final)
        # A future-dated file (clock moved back) must not count toward `keep` or it would evict real backups.
        for name in sorted(n for n in os.listdir(folder) if BACKUP_RE.fullmatch(n) and n[6:14] <= day)[:-keep]:
            os.remove(os.path.join(folder, name))
    except Exception as e:
        log.warning('Daily backup skipped: %s', type(e).__name__)


def manual_backup(directory, store, now=None, keep=5, free_floor=1 << 30):
    """Snapshot on request, named by time so it never touches today's daily file. Keeps the newest `keep` manual ones.
    Raises ValueError (shown to the user) rather than fill the disk: at least `free_floor` bytes must remain afterwards."""
    folder = os.path.join(directory, 'backups');os.makedirs(folder, exist_ok=True)
    try:os.chmod(folder, 0o700)
    except OSError:pass
    if shutil.disk_usage(folder).free - os.path.getsize(store.path) < free_floor:raise ValueError('Not enough free disk space for a backup')
    final = os.path.join(folder, f"folio-{(now or dt.datetime.now()).strftime('%Y%m%d-%H%M%S')}-manual.sqlite3")
    if os.path.exists(final):raise ValueError('A backup was just made; wait a moment and try again')
    tmp = final + '.tmp'
    if os.path.exists(tmp):os.remove(tmp)
    try:
        with store.db() as c:
            dest = sqlite3.connect(tmp)
            try:c.backup(dest)
            finally:dest.close()
        try:os.chmod(tmp, 0o600)
        except OSError:pass
        os.replace(tmp, final)
    finally:
        if os.path.exists(tmp):os.remove(tmp)
    for name in sorted(n for n in os.listdir(folder) if MANUAL_RE.fullmatch(n))[:-keep]:
        os.remove(os.path.join(folder, name))
    return os.path.basename(final)


def list_backups(directory):
    folder = os.path.join(directory, 'backups')
    if not os.path.isdir(folder):return []
    out = []
    for name in sorted((n for n in os.listdir(folder) if LISTED_RE.fullmatch(n)), key=lambda n: n.replace('-', ''), reverse=True):
        try:st = os.stat(os.path.join(folder, name))
        except FileNotFoundError:continue  # rotated away between the listing and the stat
        out.append({'name': name, 'bytes': st.st_size, 'created': dt.datetime.fromtimestamp(st.st_mtime, UTC).isoformat()})
    return out
