import datetime as dt
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from backend.server import App, Handler


class Round3Endpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='folio-r3-')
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
        self.assertEqual(status, 200, body)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        return json.loads(body)

    def add(self, symbol, bars=()):
        """bars: (iso date, close) pairs, test data only."""
        store = self.app.store
        store.save_instrument(dict(symbol=symbol, name=symbol + ' Inc', groups=[], status='watching', verified=True))
        if bars:store.put_bars(symbol, [dict(date=d, close=c, high=c + 1, low=c - 1, volume=1) for d, c in bars])

    def test_requires_sign_in(self):
        for path in ['/api/instruments/AAPL/returns', '/api/compare?symbols=A,B', '/api/portfolio/upcoming']:
            self.assertEqual(self.get(path, token=False)[0], 401)

    def test_returns(self):
        self.assertEqual(self.get('/api/instruments/NOPEZZ/returns')[0], 404)
        self.add('RTNO')
        self.assertEqual(self.json('/api/instruments/RTNO/returns'),
                         dict(symbol='RTNO', as_of=None, last=None, returns={'1w': None, '1m': None, '3m': None, 'ytd': None, '1y': None}))
        # 6 bars: enough for 1w only; ytd base is the last close of 2025.
        self.add('RTSH', [('2025-12-30', 90), ('2025-12-31', 100), ('2026-01-02', 101), ('2026-01-05', 102), ('2026-01-06', 103), ('2026-01-07', 110)])
        out = self.json('/api/instruments/rtsh/returns')
        self.assertEqual((out['symbol'], out['as_of'], out['last']), ('RTSH', '2026-01-07', 110))
        self.assertAlmostEqual(out['returns']['1w'], (110 / 90 - 1) * 100)
        self.assertAlmostEqual(out['returns']['ytd'], 10)
        self.assertEqual([out['returns'][k] for k in ['1m', '3m', '1y']], [None, None, None])
        # All in one year: no prior-year close, so ytd is null rather than guessed.
        self.add('RTYR', [('2026-03-0' + str(n), 100 + n) for n in range(1, 7)])
        self.assertIsNone(self.json('/api/instruments/RTYR/returns')['returns']['ytd'])

    def test_compare(self):
        self.add('CMPA', [('2026-01-02', 50), ('2026-01-05', 55), ('2026-01-06', 60)])
        self.add('CMPB', [('2026-01-02', 200), ('2026-01-06', 100)])  # no 01-05 bar
        self.add('CMPC')
        out = self.json('/api/compare?symbols=CMPA,CMPB,CMPC&days=30')
        self.assertEqual(out['days'], 30)
        for series in out['series']:
            for p in series['points']:p['value'] = round(p['value'], 9)
        a, b, c = out['series']
        self.assertEqual(a, dict(symbol='CMPA', points=[dict(date='2026-01-02', value=100), dict(date='2026-01-05', value=110), dict(date='2026-01-06', value=120)]))
        self.assertEqual(b, dict(symbol='CMPB', points=[dict(date='2026-01-02', value=100), dict(date='2026-01-06', value=50)]))
        self.assertEqual(c, dict(symbol='CMPC', points=[]))
        self.assertEqual(self.json('/api/compare?symbols=CMPA,CMPB')['days'], 90)
        self.assertEqual(self.json('/api/compare?symbols=CMPA,CMPB&days=1')['days'], 20)
        self.assertEqual(self.json('/api/compare?symbols=CMPA,CMPB&days=9999')['days'], 365)
        # Window rebases to the first bar inside it.
        self.add('CMPD', [('2025-01-02', 10), ('2026-01-02', 20), ('2026-01-06', 30)])
        self.assertEqual(self.json('/api/compare?symbols=CMPD,CMPA&days=20')['series'][0]['points'][0], dict(date='2026-01-02', value=100))
        for bad in ['?symbols=CMPA', '?symbols=CMPA,NOPEZZ', '?symbols=cmpa,CMPB', '?symbols=CMPA,CMPA', '?symbols=CMPA,CMPB&days=x',
                    '?symbols=CMPA,CMPB,CMPC,CMPD,CMPA,CMPB', '', '?symbols=CMPA,CMPB&foo=1']:
            self.assertEqual(self.get('/api/compare' + bad)[0], 400, bad)

    def test_upcoming(self):
        self.assertEqual(self.json('/api/portfolio/upcoming'), dict(days=30, items=[]))
        store = self.app.store
        self.add('UPH', [('2026-01-02', 10)])
        self.add('UPW')
        store.save_position(dict(symbol='UPH', quantity=3, avg_cost=10))
        now = dt.datetime.now(dt.timezone.utc)
        for sym, title, offset in [('UPH', 'UPH later', 10), ('UPH', 'UPH soon', 2), ('UPW', 'Watch only', 3), ('UPH', 'UPH far', 60)]:
            store.save_event(dict(symbol=sym, title=title, url='https://example.com/' + title.replace(' ', ''), occurs_at=(now + dt.timedelta(days=offset)).isoformat(), kind='earnings'))
        out = self.json('/api/portfolio/upcoming')
        self.assertEqual([(i['symbol'], i['title'], i['kind']) for i in out['items']], [('UPH', 'UPH soon', 'earnings'), ('UPH', 'UPH later', 'earnings')])
        self.assertEqual(out['items'], sorted(out['items'], key=lambda i: i['date']))
        self.assertEqual(len(self.json('/api/portfolio/upcoming?days=90')['items']), 3)
        self.assertEqual(self.json('/api/portfolio/upcoming?days=0')['days'], 1)
        self.assertEqual(self.json('/api/portfolio/upcoming?days=500')['days'], 90)
        for bad in ['?days=x', '?days=1&days=2', '?foo=1']:
            self.assertEqual(self.get('/api/portfolio/upcoming' + bad)[0], 400, bad)


if __name__ == '__main__':
    unittest.main()
