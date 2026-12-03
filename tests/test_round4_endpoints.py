import datetime as dt
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from backend import insights
from backend.server import App, Handler


def days(n, start='2025-01-01'):
    d = dt.date.fromisoformat(start)
    return [(d + dt.timedelta(k)).isoformat() for k in range(n)]


class Round4Endpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='folio-r4-')
        self.app = App(self.tmp.name, network=False)
        self.store = self.app.store
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.app = self.app
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.token = self.store.session()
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

    def add(self, symbol, groups=(), closes=()):
        """Test data only: daily closes with high=close+1, low=close-1."""
        self.store.save_instrument(dict(symbol=symbol, name=symbol + ' Inc', groups=list(groups), status='watching', verified=True))
        if closes:self.store.put_bars(symbol, [dict(date=d, close=c, high=c + 1, low=c - 1, volume=1) for d, c in zip(days(len(closes)), closes)])

    def test_requires_sign_in(self):
        for path in ['/api/groups/performance', '/api/notes/export.md']:
            self.assertEqual(self.get(path, token=False)[0], 401)

    def test_group_performance(self):
        self.add('GPUP', ['R4 Chips', 'R4 Tech'], [100, 110])
        self.add('GPDN', ['R4 Chips'], [100, 95])
        self.add('GPNO', ['R4 Chips'])
        self.add('GPSOLO', [], [50, 50])
        status, _, body = self.get('/api/groups/performance')
        self.assertEqual(status, 200, body)
        out = json.loads(body)
        by = {g['name']: g for g in out['groups']}
        self.assertEqual([g['name'] for g in out['groups']], sorted(by))
        chips = by['R4 Chips']
        self.assertEqual((chips['count'], chips['priced']), (3, 2))
        self.assertAlmostEqual(chips['avg_change_pct'], 2.5)
        self.assertEqual(chips['best']['symbol'], 'GPUP')
        self.assertAlmostEqual(chips['best']['change_pct'], 10.0)
        self.assertEqual(chips['worst']['symbol'], 'GPDN')
        self.assertAlmostEqual(chips['worst']['change_pct'], -5.0)
        self.assertEqual(by['R4 Tech']['count'], 1)
        self.assertIn('Ungrouped', by)

    def test_notes_export(self):
        status, headers, body = self.get('/api/notes/export.md')
        self.assertEqual(status, 200)
        self.assertIn('text/markdown', headers['Content-Type'])
        self.assertIn(f'filename="folio-notes-{dt.date.today().isoformat()}.md"', headers['Content-Disposition'])
        self.assertIn('No notes saved.', body)
        self.add('NTA');self.add('NTB')
        insights.save_note(self.store, {'symbol': 'NTA', 'note': 'first note', 'tags': ['alpha']})
        insights.save_note(self.store, {'symbol': 'NTB', 'note': 'second note', 'tags': []})
        with self.store.db() as c:c.execute("UPDATE ticker_notes SET updated_at='2020-01-01T00:00:00+00:00' WHERE symbol='NTA'")
        body = self.get('/api/notes/export.md')[2]
        self.assertLess(body.index('## NTB'), body.index('## NTA'))
        self.assertIn('Tags: alpha', body)
        self.assertIn('first note', body)
        self.assertNotIn('No notes saved.', body)


class RangeAlerts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='folio-r4a-')
        self.app = App(self.tmp.name, network=False)
        self.store = self.app.store

    def tearDown(self):
        self.app.close()
        self.tmp.cleanup()

    def setup_symbol(self, symbol, closes):
        """Test data only."""
        self.store.save_instrument(dict(symbol=symbol, name=symbol, groups=[], status='watching', verified=True))
        self.store.put_bars(symbol, [dict(date=d, close=c, high=c + 1, low=c - 1, volume=1) for d, c in zip(days(len(closes)), closes)])
        for kind in ('range_high_52w', 'range_low_52w'):
            self.store.save_rule({'kind': kind, 'target_type': 'symbol', 'target': symbol, 'threshold': 5})

    def alerts(self, symbol, kind):
        return self.store.rows('SELECT * FROM alerts WHERE symbol=? AND kind=?', (symbol, kind))

    def test_rule_saves_without_threshold(self):
        self.setup_symbol('RGT', [10])
        rules = self.store.rows("SELECT * FROM rules WHERE target='RGT'")
        self.assertEqual({r['kind'] for r in rules}, {'range_high_52w', 'range_low_52w'})
        self.assertTrue(all(r['threshold'] is None for r in rules))

    def test_new_high_fires_once(self):
        self.setup_symbol('RGH', [100] * 129 + [101])  # 101 >= highest high 101
        self.store.technical_alerts('RGH')
        self.store.technical_alerts('RGH')
        got = self.alerts('RGH', 'range_high_52w')
        self.assertEqual(len(got), 1)
        self.assertIn('closed at a new 52-week high', got[0]['title'])
        self.assertEqual(self.alerts('RGH', 'range_low_52w'), [])

    def test_too_few_bars(self):
        self.setup_symbol('RGF', [100] * 118 + [200])
        self.store.technical_alerts('RGF')
        self.assertEqual(self.alerts('RGF', 'range_high_52w'), [])

    def test_new_low(self):
        self.setup_symbol('RGL', [100] * 299 + [99])
        self.store.technical_alerts('RGL')
        self.assertEqual(len(self.alerts('RGL', 'range_low_52w')), 1)
        self.assertEqual(self.alerts('RGL', 'range_high_52w'), [])

    def test_inside_range_does_not_fire(self):
        self.setup_symbol('RGI', [100] * 129 + [100.5])
        self.store.technical_alerts('RGI')
        self.assertEqual(self.store.rows("SELECT * FROM alerts WHERE symbol='RGI' AND kind LIKE 'range_%'"), [])


if __name__ == '__main__':
    unittest.main()
