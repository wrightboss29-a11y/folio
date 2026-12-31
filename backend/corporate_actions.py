"""Dividend calendar and split check for the stocks you hold (GET /api/dividend-calendar).

Source: Massive /stocks/v1/dividends and /stocks/v1/splits (the older /v3/reference ones are deprecated).
Fetch: one Massive request per collector turn (dividends or splits for one held ticker), on every 4th turn of the shared 13-second
price/news gate, so it adds no new pacing. Rows go into corporate_actions (created IF NOT EXISTS); nothing existing is touched.
Display only: expected amounts are the declared per-share cash times the shares you hold today, and the cash-record match just looks
for a dividend row you already recorded. This module never writes cash rows or positions."""
import datetime as dt
import urllib.parse

BASE = 'https://api.massive.com/stocks/v1/'
REFRESH_SECONDS = 20 * 3600
RETRY_SECONDS = 3600
LOOKAHEAD_DAYS = 120
LOOKBACK_DAYS = 90
SPLIT_LOOKBACK_DAYS = 120
PAY_MATCH_DAYS = 7


def ensure_table(store):
    with store.db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS corporate_actions(
            kind TEXT NOT NULL CHECK(kind IN ('dividend','split')),symbol TEXT NOT NULL,event_date TEXT NOT NULL,
            amount REAL,pay_date TEXT,record_date TEXT,frequency INTEGER,split_from REAL,split_to REAL,fetched_at TEXT NOT NULL,
            PRIMARY KEY(kind,symbol,event_date))''')


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v > 0 else None


def _date(v):
    try:
        return dt.date.fromisoformat(v).isoformat() if isinstance(v, str) else None
    except ValueError:
        return None


def parse(kind, data):
    """Rows from a Massive reference response; entries missing a valid date or amount/ratio are dropped, never guessed."""
    out = []
    for r in (data.get('results') if isinstance(data, dict) else None) or []:
        if not isinstance(r, dict):
            continue
        if kind == 'dividend':
            d, a = _date(r.get('ex_dividend_date')), _num(r.get('cash_amount'))
            if d and a:
                f = r.get('frequency')
                out.append({'event_date': d, 'amount': a, 'pay_date': _date(r.get('pay_date')), 'record_date': _date(r.get('record_date')),
                            'frequency': f if isinstance(f, int) and not isinstance(f, bool) else None})
        else:
            d, a, b = _date(r.get('execution_date')), _num(r.get('split_from')), _num(r.get('split_to'))
            if d and a and b:
                out.append({'event_date': d, 'split_from': a, 'split_to': b})
    return out


def _pending(store):
    """Held tickers first; a (symbol, kind) is due when its source row is missing, 20 h old after success, or 1 h old after a failure."""
    held = [r['symbol'] for r in store.rows('SELECT symbol FROM positions WHERE quantity>0 ORDER BY symbol')]
    for s in held:
        for kind in ('dividend', 'split'):
            row = store.rows('SELECT last_success,last_attempt FROM sources WHERE id=?', (f'corp-{kind}:{s}',))
            if not row or not row[0]['last_attempt']:
                return s, kind
            age = (_now() - dt.datetime.fromisoformat(row[0]['last_attempt'])).total_seconds()
            ok = row[0]['last_success'] and row[0]['last_success'] == row[0]['last_attempt']
            if age > (REFRESH_SECONDS if ok else RETRY_SECONDS):
                return s, kind
    return None


def fetch_one(store, key, get_json):
    """Make at most one request. Returns True when a request was made (the caller then skips its other work this turn)."""
    if not key:
        return False
    due = _pending(store)
    if not due:
        return False
    symbol, kind = due
    sid, label = f'corp-{kind}:{symbol}', f'{symbol} {kind}s'
    path = 'dividends' if kind == 'dividend' else 'splits'
    # These endpoints take sort=, not the old order=, which they silently ignore.
    params = urllib.parse.urlencode({'ticker': symbol, 'sort': 'ex_dividend_date.desc' if kind == 'dividend' else 'execution_date.desc', 'limit': 50})
    try:
        rows = parse(kind, get_json(f'{BASE}{path}?{params}', {'Authorization': 'Bearer ' + key}))
        ensure_table(store)
        stamp = _now().isoformat()
        if kind == 'dividend':  # regular and special dividends can share an ex-date
            merged = {}
            for r in rows:
                old = merged.get(r['event_date'])
                merged[r['event_date']] = {**r, 'amount': r['amount'] + old['amount']} if old else r
            rows = list(merged.values())
        with store.db() as c:
            if rows:  # provider cache only: replace it so a re-dated event does not linger
                c.execute('DELETE FROM corporate_actions WHERE kind=? AND symbol=?', (kind, symbol))
            for r in rows:
                c.execute('''INSERT INTO corporate_actions(kind,symbol,event_date,amount,pay_date,record_date,frequency,split_from,split_to,fetched_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(kind,symbol,event_date) DO UPDATE SET amount=excluded.amount,pay_date=excluded.pay_date,
                    record_date=excluded.record_date,frequency=excluded.frequency,split_from=excluded.split_from,split_to=excluded.split_to,fetched_at=excluded.fetched_at''',
                          (kind, symbol, r['event_date'], r.get('amount'), r.get('pay_date'), r.get('record_date'), r.get('frequency'),
                           r.get('split_from'), r.get('split_to'), stamp))
        store.source(sid, label, 'ok', f'{len(rows)} {kind} records saved for {symbol}.', True)
    except Exception as e:
        store.source(sid, label, 'error', f'Could not read {kind}s for {symbol}: {e}')
    return True


def _closes(store, symbol, start, end):
    return {r['date']: r['close'] for r in store.rows('SELECT date,close FROM bars WHERE symbol=? AND date>=? AND date<=? AND close>0 ORDER BY date', (symbol, start, end))}


def split_check(store, symbol, s, today):
    """Compare saved closes just before and on/after the split date. A one-day move close to the split ratio means the saved history
    looks unadjusted; a smooth series is reported as no jump. Missing closes on either side say so instead of guessing."""
    d = dt.date.fromisoformat(s['event_date'])
    c = _closes(store, symbol, (d - dt.timedelta(days=7)).isoformat(), (d + dt.timedelta(days=7)).isoformat())
    before = [x for x in sorted(c) if x < s['event_date']]
    after = [x for x in sorted(c) if x >= s['event_date']]
    ratio = s['split_to'] / s['split_from']
    out = {'symbol': symbol, 'date': s['event_date'], 'from': s['split_from'], 'to': s['split_to'], 'ratio': ratio}
    if abs(ratio - 1) < 0.3:  # stock dividends (e.g. 1 to 1.027): an ordinary day's move would look like the ratio
        return {**out, 'status': 'too_small', 'text': 'The ratio is too close to 1 for the saved closes to show whether it was applied.'}
    if not before or not after:
        return {**out, 'status': 'no_prices', 'text': 'No saved closes on both sides of this date, so the history could not be checked.'}
    move = c[after[0]] / c[before[-1]]
    out['move'] = move
    out['status'] = 'unadjusted' if abs(move * ratio - 1) < 0.2 else 'ok'
    out['text'] = (f'Saved close {"rose" if move > 1 else "fell"} from {c[before[-1]]:.2f} to {c[after[0]]:.2f} across the split date, about the size of the split: older history may not be adjusted.'
                   if out['status'] == 'unadjusted' else 'No one-day jump of the split size in the saved closes.')
    return out


def get_calendar(store, query):
    from .insights import _args
    _args(query, set())
    ensure_table(store)
    today = dt.date.today()
    iso = today.isoformat()
    held = {r['symbol']: r['quantity'] for r in store.rows('SELECT symbol,quantity FROM positions WHERE quantity>0')}
    out = {'as_of': iso, 'upcoming': [], 'recent': [], 'splits': [], 'held': len(held),
           'note': 'Declared dividends from Massive reference data, at the shares you hold today. Amounts are per-share cash before tax; dates can change. Not checked against your broker.'}
    if not held:
        out['reason'] = 'no_positions'
        return out
    ledger = [c for c in store.portfolio_cash_activity(500)['items'] if c['kind'] == 'dividend' and not c['reversed']]
    rows = store.rows("SELECT * FROM corporate_actions WHERE kind='dividend' AND event_date>=? AND event_date<=? ORDER BY event_date",
                      ((today - dt.timedelta(days=LOOKBACK_DAYS)).isoformat(), (today + dt.timedelta(days=LOOKAHEAD_DAYS)).isoformat()))
    for r in rows:
        if r['symbol'] not in held:
            continue
        item = {'symbol': r['symbol'], 'ex_date': r['event_date'], 'pay_date': r['pay_date'], 'per_share': r['amount'], 'frequency': r['frequency']}
        if r['event_date'] >= iso:
            item['expected'] = r['amount'] * held[r['symbol']]
            item['shares'] = held[r['symbol']]
            out['upcoming'].append(item)
        else:
            pay = r['pay_date'] or r['event_date']
            lo = (dt.date.fromisoformat(pay) - dt.timedelta(days=PAY_MATCH_DAYS)).isoformat()
            hi = (dt.date.fromisoformat(pay) + dt.timedelta(days=PAY_MATCH_DAYS)).isoformat()
            hit = [c for c in ledger if c['symbol'] == r['symbol'] and lo <= str(c['occurred_at'])[:10] <= hi]
            item['recorded'] = bool(hit)
            item['recorded_amount'] = sum(c['amount'] for c in hit) if hit else None
            out['recent'].append(item)
    out['recent'].reverse()
    sp = store.rows("SELECT * FROM corporate_actions WHERE kind='split' AND event_date>=? ORDER BY event_date DESC", ((today - dt.timedelta(days=SPLIT_LOOKBACK_DAYS)).isoformat(),))
    out['splits'] = [split_check(store, r['symbol'], r, today) for r in sp if r['symbol'] in held]
    got = {r['id'] for r in store.rows("SELECT id FROM sources WHERE id LIKE 'corp-dividend:%' AND last_success IS NOT NULL")}
    out['unfetched'] = sorted(s for s in held if f'corp-dividend:{s}' not in got)  # an empty list for these means "not known"
    if not rows and not sp:
        out['reason'] = 'nothing_saved'
    return out


GET_ROUTES = {'/api/dividend-calendar': get_calendar}
