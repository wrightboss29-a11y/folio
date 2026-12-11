import datetime as dt
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend.server import App, Handler


def day(offset):
    return (dt.date.today() - dt.timedelta(days=offset)).isoformat()


class Round2Endpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='folio-r2-')
        self.app = App(self.tmp.name, network=False)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.app = self.app
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.token = self.app.store.session()
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.close()
        self.tmp.cleanup()

    def get(self, path, token=True):
        req = urllib.request.Request(self.base + path, headers={'Authorization': 'Bearer ' + self.token} if token else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode()

    def json(self, path):
        status, headers, body = self.get(path)
        self.assertEqual(status, 200)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        return json.loads(body)

    def add(self, symbol, closes=None, status='watching'):
        store = self.app.store
        store.save_instrument(dict(symbol=symbol, name=symbol + ' Inc', groups=[], status=status, verified=True))
        if closes:
            store.put_bars(symbol, [dict(date=day(len(closes) - n), close=c, high=c + 1, low=c - 1, volume=1) for n, c in enumerate(closes)])

    def test_requires_sign_in(self):
        for path in ['/api/watchlist/movers', '/api/calendar/week', '/api/diagnostics', '/api/backups/folio-20240101.sqlite3/check']:
            self.assertEqual(self.get(path, token=False)[0], 401)

    def test_movers_empty_and_invalid_window(self):
        seeded = len([i for i in self.app.store.instruments() if i['status'] == 'watching'])  # seeded watchlist has no prices
        for w in ['1d', '5d', '1m']:
            self.assertEqual(self.json('/api/watchlist/movers?window=' + w),
                             dict(window=w, as_of=None, gainers=[], losers=[], gainers_total=0, losers_total=0, unpriced=seeded))
        self.assertEqual(self.json('/api/watchlist/movers')['window'], '1d')
        for bad in ['?window=1y', '?window=', '?window=1d&window=5d', '?foo=1']:
            self.assertEqual(self.get('/api/watchlist/movers' + bad)[0], 400)

    def test_movers_1d(self):
        base = self.json('/api/watchlist/movers')['unpriced']
        self.add('MVUP', [100, 110])
        self.add('MVDN', [100, 90])
        self.add('MVFL', [100, 100])
        self.add('MVNO')  # no bars: unpriced, never invented
        self.add('MVOLD', [100, 200], status='archived')  # not watching: ignored
        out = self.json('/api/watchlist/movers')
        self.assertEqual([g['symbol'] for g in out['gainers']], ['MVUP'])
        self.assertEqual([g['symbol'] for g in out['losers']], ['MVDN'])
        self.assertAlmostEqual(out['gainers'][0]['change_pct'], 10)
        self.assertEqual((out['gainers'][0]['last'], out['gainers'][0]['name']), (110, 'MVUP Inc'))
        self.assertEqual((out['unpriced'] - base, out['as_of']), (1, day(1)))

    def test_movers_5d_and_1m_use_bar_history(self):
        base = self.json('/api/watchlist/movers?window=1m')['unpriced']
        self.add('MVLONG', [100] * 16 + [50, 60, 70, 80, 90, 120])  # 22 bars: 5 back = 50, 21 back = 100
        self.add('MVSHORT', [100] * 6 + [50])  # 7 bars: enough for 5d (100 -> 50) but not for 1m
        five = self.json('/api/watchlist/movers?window=5d')
        self.assertAlmostEqual({g['symbol']: g['change_pct'] for g in five['gainers']}['MVLONG'], 140)
        self.assertEqual([g['symbol'] for g in five['losers']], ['MVSHORT'])
        month = self.json('/api/watchlist/movers?window=1m')
        self.assertAlmostEqual(month['gainers'][0]['change_pct'], 20)
        self.assertEqual((month['losers'], month['unpriced'] - base - 0, month['as_of']), ([], 1, day(1)))

    def test_movers_limit_and_order(self):
        for n in range(7):
            self.add(f'MVG{n}', [100, 101 + n])
        out = self.json('/api/watchlist/movers')
        self.assertEqual([g['symbol'] for g in out['gainers']], [f'MVG{n}' for n in range(6, 1, -1)])

    def test_calendar_week_empty_and_events(self):
        out = self.json('/api/calendar/week')
        self.assertEqual((len(out['days']), out['total']), (7, 0))
        self.assertTrue(all(d['events'] == [] for d in out['days']))
        self.assertEqual((out['from'], out['to']), (out['days'][0]['date'], out['days'][6]['date']))
        self.assertEqual(out['days'][0]['weekday'], dt.date.fromisoformat(out['from']).strftime('%A'))
        self.add('CALA')
        when = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2)
        self.app.store.save_event(dict(symbol='CALA', title='CALA earnings', url='https://example.com/x', occurs_at=when.isoformat(), kind='earnings'))
        far = when + dt.timedelta(days=30)
        self.app.store.save_event(dict(symbol='CALA', title='Too far', url='https://example.com/y', occurs_at=far.isoformat(), kind='company'))
        out = self.json('/api/calendar/week')
        self.assertEqual(out['total'], 1)
        hit = [d for d in out['days'] if d['events']][0]
        self.assertEqual(hit['events'], [dict(symbol='CALA', title='CALA earnings', kind='earnings')])

    def test_diagnostics_empty_and_counts(self):
        out = self.json('/api/diagnostics')
        seeded = out['counts']['instruments']  # seeded official instruments only
        self.assertEqual(out['counts']['holdings'], 0)
        self.assertEqual(out['data_dir_name'], Path(self.tmp.name).name)
        self.assertGreater(out['db_bytes'], 0)
        self.assertEqual(out['price_feed'], dict(configured=False, provider=None))
        self.assertLessEqual({'app_version', 'python', 'platform', 'data_dir_name', 'db_bytes', 'counts', 'price_feed', 'sources', 'backups', 'generated_at'}, set(out))  # the support summary's fields sit beside the worker and storage details
        self.assertEqual(out['backups'], 1)  # App() writes today's snapshot
        self.add('DIAA')
        self.assertEqual(self.json('/api/diagnostics')['counts']['instruments'], seeded + 1)

    def test_diagnostics_leaks_nothing(self):
        secret = 'FAKE-SECRET-KEY-9f3a1c'
        with self.app.store.db() as c:
            c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', ('massive_api_key', json.dumps(secret)))
            c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', ('note', json.dumps('private note ' + secret)))
        self.app.collector.alpaca_key = secret
        self.app.collector.alpaca_secret = secret + '2'
        status, _, text = self.get('/api/diagnostics')
        self.assertEqual(status, 200)
        self.assertNotIn(secret, text)
        self.assertNotIn(self.tmp.name, text)
        self.assertNotIn(self.token, text)
        self.assertEqual(json.loads(text)['price_feed'], dict(configured=True, provider='alpaca'))

    def test_backup_check(self):
        snap = Path(self.tmp.name) / 'backups'
        name = sorted(os.listdir(snap))[0]
        self.add('BAKA')
        path = snap / name
        before = path.read_bytes()
        out = self.json(f'/api/backups/{name}/check')
        self.assertEqual(out, dict(name=name, ok=True, message=out['message'], instruments=out['instruments']))  # snapshot predates BAKA
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(sorted(os.listdir(snap)), [name])  # no -wal/-shm/journal sidecars left behind
        with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as c:
            self.assertEqual(out['instruments'], c.execute('SELECT COUNT(*) FROM instruments').fetchone()[0])

    def test_backup_check_names_and_damage(self):
        for bad in ['..%2F..%2Ffolio.sqlite3', '%2E%2E%2Ffolio-20240101.sqlite3', 'folio-2024.sqlite3', 'x', 'folio-20240101.sqlite3%00',
                    'folio-%D9%A1%D9%A2%D9%A3%D9%A4%D9%A5%D9%A6%D9%A7%D9%A8.sqlite3', 'folio-20240101.sqlite3.tmp', 'folio-20240101.sqlite3'  # last: well formed but absent
                    ]:
            self.assertEqual(self.get(f'/api/backups/{bad}/check')[0], 404, bad)
        self.assertEqual(self.get('/api/backups/../check')[0], 404)
        broken = Path(self.tmp.name) / 'backups' / 'folio-20240102.sqlite3'
        broken.write_bytes(b'this is not a sqlite database' * 50)
        before = broken.read_bytes()
        out = self.json('/api/backups/folio-20240102.sqlite3/check')
        self.assertEqual((out['ok'], out['instruments']), (False, None))
        self.assertTrue(out['message'])
        self.assertEqual(broken.read_bytes(), before)
        empty = Path(self.tmp.name) / 'backups' / 'folio-20240103.sqlite3'
        sqlite3.connect(empty).close()  # valid file, no instruments table
        self.assertFalse(self.json('/api/backups/folio-20240103.sqlite3/check')['ok'])


if __name__ == '__main__':
    unittest.main()
