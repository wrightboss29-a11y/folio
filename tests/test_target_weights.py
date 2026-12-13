import tempfile
import unittest
from pathlib import Path

from backend import target_weights as tw
from backend.store import Store


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'test.sqlite3')

    def hold(self, symbol, qty, close, date='2026-03-02'):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': 'watching', 'verified': True})
        if qty:
            self.s.save_position({'symbol': symbol, 'quantity': qty, 'avg_cost': 1})
        if close:
            self.s.put_bars(symbol, [{'date': date, 'close': close, 'volume': 1}])


class Save(Base):
    def test_saves_updates_and_keeps_the_total_at_or_below_100(self):
        self.hold('AAA', 1, 10)
        self.hold('BBB', 1, 10)
        tw.save(self.s, {'symbol': 'aaa', 'target_pct': 60, 'note': ' core '})
        tw.save(self.s, {'symbol': 'AAA', 'target_pct': 55})  # update, not a second row
        self.assertEqual([(r['symbol'], r['target_pct']) for r in tw.get_drift(self.s, '')['targets']], [('AAA', 55.0)])
        with self.assertRaisesRegex(ValueError, 'more than 100'):
            tw.save(self.s, {'symbol': 'BBB', 'target_pct': 46})
        tw.save(self.s, {'symbol': 'BBB', 'target_pct': 45})
        self.assertAlmostEqual(tw.get_drift(self.s, '')['targets_total'], 100.0)

    def test_rejects_bad_input_and_unconfirmed_names(self):
        self.hold('AAA', 1, 10)
        self.s.save_instrument({'symbol': 'NEW', 'name': 'New', 'groups': [], 'status': 'watching', 'verified': False})
        for bad in ({'symbol': 'AAA', 'target_pct': 0}, {'symbol': 'AAA', 'target_pct': 101}, {'symbol': 'AAA', 'target_pct': 'x'},
                    {'symbol': 'AAA', 'target_pct': 5, 'extra': 1}, {'symbol': 'NEW', 'target_pct': 5}, {'symbol': 'ZZZ', 'target_pct': 5},
                    {'symbol': 'AAA', 'target_pct': 5, 'note': 'x' * 301}):
            with self.assertRaises(ValueError, msg=bad):
                tw.save(self.s, bad)

    def test_delete_removes_only_that_target_and_leaves_weight_limits_alone(self):
        self.hold('AAA', 1, 10)
        self.hold('BBB', 1, 10)
        self.s.save_portfolio_weight_limit({'symbol': 'AAA', 'max_weight_pct': 70})
        tw.save(self.s, {'symbol': 'AAA', 'target_pct': 30})
        tw.save(self.s, {'symbol': 'BBB', 'target_pct': 30})
        tw.delete(self.s, 'aaa')
        self.assertEqual([r['symbol'] for r in tw.get_drift(self.s, '')['targets']], ['BBB'])
        self.assertEqual(len(self.s.portfolio_weight_limits()['items']), 1)


class Drift(Base):
    def test_hand_computed_drift_in_points_sorted_by_distance(self):
        self.hold('AAA', 6, 10)  # 60
        self.hold('BBB', 3, 10)  # 30
        self.hold('CCC', 1, 10)  # 10, no target
        tw.save(self.s, {'symbol': 'AAA', 'target_pct': 50})
        tw.save(self.s, {'symbol': 'BBB', 'target_pct': 35})
        self.hold('DDD', 0, None)  # a target on a name that is not held
        tw.save(self.s, {'symbol': 'DDD', 'target_pct': 10})
        out = tw.get_drift(self.s, '')
        rows = {r['symbol']: r for r in out['rows']}
        self.assertAlmostEqual(rows['AAA']['drift_pts'], 10.0)
        self.assertAlmostEqual(rows['BBB']['drift_pts'], -5.0)
        self.assertAlmostEqual(rows['DDD']['drift_pts'], -10.0)
        self.assertFalse(rows['DDD']['held'])
        self.assertIsNone(rows['CCC']['drift_pts'])
        self.assertEqual([r['symbol'] for r in out['rows']], ['AAA', 'DDD', 'BBB', 'CCC'])
        self.assertEqual(out['price_dates'], ['2026-03-02'])

    def test_reasons_instead_of_guesses(self):
        self.assertEqual(tw.get_drift(self.s, '')['reason'], 'no_targets')
        self.hold('AAA', 0, None)
        tw.save(self.s, {'symbol': 'AAA', 'target_pct': 50})
        self.assertEqual(tw.get_drift(self.s, '')['reason'], 'no_positions')
        self.hold('BBB', 5, None)  # held but no saved close
        out = tw.get_drift(self.s, '')
        self.assertEqual((out['reason'], out['missing']), ('incomplete_prices', ['BBB']))
        with self.assertRaises(ValueError):
            tw.get_drift(self.s, 'x=1')

    def test_different_price_dates_are_shown_not_hidden(self):
        self.hold('AAA', 1, 10, '2026-03-02')
        self.hold('BBB', 1, 10, '2026-03-03')
        tw.save(self.s, {'symbol': 'AAA', 'target_pct': 50})
        self.assertEqual(tw.get_drift(self.s, '')['price_dates'], ['2026-03-02', '2026-03-03'])


class Http(unittest.TestCase):
    def test_post_get_delete_over_http_need_sign_in(self):
        import json
        import threading
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer
        from backend.server import App, Handler
        with tempfile.TemporaryDirectory() as d:
            app = App(d, network=False)
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.app = app
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(lambda: (server.shutdown(), server.server_close(), app.close()))
            base = f'http://127.0.0.1:{server.server_address[1]}'
            app.store.save_instrument({'symbol': 'AAA', 'name': 'AAA Inc', 'groups': [], 'status': 'watching', 'verified': True})
            token = app.store.session()

            def call(path, method='GET', body=None, auth=True):
                req = urllib.request.Request(base + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                             headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if auth else {})})
                try:
                    with urllib.request.urlopen(req, timeout=5) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read())
            self.assertEqual(call('/api/portfolio/target-weights', auth=False)[0], 401)
            self.assertEqual(call('/api/portfolio/target-weights', 'POST', {'symbol': 'AAA', 'target_pct': 40})[0], 200)
            self.assertEqual(call('/api/portfolio/target-weights', 'POST', {'symbol': 'AAA', 'target_pct': 400})[0], 400)
            self.assertEqual(call('/api/portfolio/target-weights')[1]['reason'], 'no_positions')
            self.assertEqual(call('/api/portfolio/target-weights/AAA', 'DELETE')[0], 200)
            self.assertEqual(call('/api/portfolio/target-weights')[1]['reason'], 'no_targets')


if __name__ == '__main__':
    unittest.main()
