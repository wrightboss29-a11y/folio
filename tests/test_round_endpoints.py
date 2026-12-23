import datetime as dt
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend import rounds
from backend.server import App, Handler


def day(offset):
    return (dt.date.today() - dt.timedelta(days=offset)).isoformat()


class RoundEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = App(cls.tmp.name, network=False)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.app = cls.app
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.token = cls.app.store.session()
        cls.base = f'http://127.0.0.1:{cls.server.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.app.close()
        cls.tmp.cleanup()

    def get(self, path, token=True):
        req = urllib.request.Request(self.base + path, headers={'Authorization': 'Bearer ' + self.token} if token else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode()

    def json(self, path):
        status, _, body = self.get(path)
        self.assertEqual(status, 200)
        return json.loads(body)

    def add(self, symbol, groups, quantity=None, closes=None, name=None):
        store = self.app.store
        store.save_instrument(dict(symbol=symbol, name=name or symbol + ' Inc', groups=groups, status='watching', verified=True))
        if closes:
            store.put_bars(symbol, [dict(date=day(len(closes) - n), close=c, high=c + 1, low=c - 1, volume=1) for n, c in enumerate(closes)])
        if quantity:
            store.save_position(dict(symbol=symbol, quantity=quantity, avg_cost=10))

    def test_feed_with_unresolvable_host_is_a_400_not_a_500(self):
        import socket
        from unittest.mock import patch
        self.add('DNSX', ['t'])
        req = urllib.request.Request(self.base + '/api/feeds', method='POST', headers={'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'},
                                     data=json.dumps({'symbol': 'DNSX', 'url': 'https://nodns.example/feed.xml', 'label': 'x'}).encode())
        with patch('backend.server.resolve_public', side_effect=socket.gaierror(-2, 'unknown')):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 400)

    def test_requires_sign_in(self):
        for path in ['/api/portfolio/allocation', '/api/alerts/stats', '/api/market/breadth', '/api/export/holdings.csv', '/api/backups']:
            self.assertEqual(self.get(path, token=False)[0], 401)

    def test_allocation_empty_then_priced_and_unpriced(self):
        self.assertEqual(self.json('/api/portfolio/allocation'), dict(total_value=0, groups=[], unpriced=[], as_of=None))
        self.add('ALOA', ['Chips'], 2, [100, 110])
        self.add('ALOB', [], 1, [50, 50])
        self.add('ALOC', ['Chips'], 5)  # held, no price: must not be valued
        out = self.json('/api/portfolio/allocation')
        self.assertEqual(out['unpriced'], ['ALOC'])
        self.assertEqual(out['total_value'], 270)
        groups = {g['name']: g for g in out['groups']}
        self.assertEqual(groups['Chips'], dict(name='Chips', value=220, weight=220 / 270, count=1))
        self.assertEqual(groups['Ungrouped']['count'], 1)
        self.assertAlmostEqual(sum(g['weight'] for g in out['groups']), 1)
        self.assertEqual(out['as_of'], day(1))

    def test_range(self):
        self.assertEqual(self.get('/api/instruments/NOPE/range')[0], 404)
        self.add('RNGA', [], closes=[10] * 5)
        short = self.json('/api/instruments/rnga/range')
        self.assertEqual((short['bars'], short['high_52w'], short['last'], short['as_of']), (5, None, None, None))
        self.add('RNGB', [], closes=[100] * 20 + [80])
        out = self.json('/api/instruments/RNGB/range')
        self.assertEqual((out['bars'], out['high_52w'], out['low_52w'], out['last'], out['as_of']), (21, 101, 79, 80, day(1)))
        self.assertAlmostEqual(out['from_high_pct'], (80 / 101 - 1) * 100)
        self.assertAlmostEqual(out['from_low_pct'], (80 / 79 - 1) * 100)

    def test_alert_stats(self):
        out = self.json('/api/alerts/stats?days=500')
        self.assertEqual((out['days'], out['total'], out['by_kind'], len(out['by_day'])), (90, 0, {}, 90))
        self.assertEqual(self.json('/api/alerts/stats?days=0')['days'], 1)
        self.app.store.create_alert('st1', None, None, 'price', 't', 'b', '')
        out = self.json('/api/alerts/stats?days=3')
        self.assertEqual((out['total'], out['by_kind']), (1, {'price': 1}))
        self.assertEqual([d['count'] for d in out['by_day']], [0, 0, 1])
        self.assertEqual(self.get('/api/alerts/stats?days=x')[0], 400)

    def test_breadth(self):
        base = self.json('/api/market/breadth')
        self.assertEqual(base['up'] + base['down'] + base['flat'] + base['unpriced'], base['total'])
        self.add('BRDU', [], closes=[10, 11])
        self.add('BRDD', [], closes=[10, 9])
        self.add('BRDF', [], closes=[10, 10])
        self.add('BRDN', [])
        out = self.json('/api/market/breadth')
        self.assertEqual(
            {k: out[k] - base[k] for k in ['up', 'down', 'flat', 'unpriced', 'total']},
            dict(up=1, down=1, flat=1, unpriced=1, total=4))
        self.assertEqual(out['as_of'], day(1))

    def test_holdings_csv(self):
        self.add('CSVA', [], 2, [10, 12])
        self.add('CSVB', [], 3)
        status, headers, body = self.get('/api/export/holdings.csv')
        self.assertEqual(status, 200)
        self.assertTrue(headers['Content-Type'].startswith('text/csv'))
        self.assertEqual(headers['Content-Disposition'], f'attachment; filename="folio-holdings-{dt.date.today().isoformat()}.csv"')
        lines = body.splitlines()
        self.assertEqual(lines[0], 'symbol,shares,cost_basis,price,value')
        self.assertIn('CSVA,2.0,20.0,12.0,24.0', lines)
        self.assertIn('CSVB,3.0,30.0,,', lines)

    def test_csv_formula_guard_and_empty(self):
        class Empty:
            def snapshot(self):
                return {'instruments': [dict(symbol='=1+1', position=dict(quantity=1, avg_cost=1), metrics=None, quote=None)]}
        self.assertEqual(rounds.holdings_csv(Empty()).splitlines()[1], "'=1+1,1,1,,")
        Empty.snapshot = lambda self: {'instruments': [dict(symbol='AAA', position=dict(quantity=3, avg_cost=0.1), metrics=None, quote=None)]}
        self.assertEqual(rounds.holdings_csv(Empty()).splitlines()[1], 'AAA,3,0.3,,')
        Empty.snapshot = lambda self: {'instruments': []}
        self.assertEqual(rounds.holdings_csv(Empty()), 'symbol,shares,cost_basis,price,value\r\n')


class Backups(unittest.TestCase):
    def test_startup_snapshot_listing_and_pruning(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, network=False)
            app.close()
            self.assertEqual([b['name'] for b in rounds.list_backups(tmp)], [f"folio-{dt.date.today():%Y%m%d}.sqlite3"])
            before = rounds.list_backups(tmp)
            rounds.daily_backup(tmp, app.store)  # same day: no second snapshot
            self.assertEqual(rounds.list_backups(tmp), before)
            other = Path(tmp, 'backups', 'notes.txt')
            other.write_text('keep me')
            for n in range(1, 8):
                rounds.daily_backup(tmp, app.store, today=dt.date.today() + dt.timedelta(days=n))
            names = [b['name'] for b in rounds.list_backups(tmp)]
            self.assertEqual(len(names), 7)
            self.assertNotIn(f"folio-{dt.date.today():%Y%m%d}.sqlite3", names)
            self.assertEqual(names, sorted(names, reverse=True))
            self.assertTrue(other.exists())
            if os.name != 'nt':
                self.assertEqual(Path(tmp, 'backups', names[0]).stat().st_mode & 0o777, 0o600)

    def test_unwritable_directory_does_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'backups').write_text('a file, not a folder')
            from backend.store import Store
            rounds.daily_backup(tmp, Store(Path(tmp) / 'x.sqlite3'))
            self.assertEqual(rounds.list_backups(tmp), [])

    def test_backups_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, network=False)
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.app = app
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                req = urllib.request.Request(f'http://127.0.0.1:{server.server_address[1]}/api/backups', headers={'Authorization': 'Bearer ' + app.store.session()})
                with urllib.request.urlopen(req, timeout=5) as r:
                    out = json.load(r)
            finally:
                server.shutdown()
                server.server_close()
                app.close()
            self.assertEqual(len(out), 1)
            self.assertEqual(set(out[0]), {'name', 'bytes', 'created'})
            self.assertNotIn('/', out[0]['name'])


if __name__ == '__main__':
    unittest.main()
