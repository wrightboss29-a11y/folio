import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import theme_baskets
from backend.store import Store

LAST = dt.date(2026, 3, 9)  # fixed: windows are relative to the newest SPY bar


class BasketCase(unittest.TestCase):
    """Hand-built test closes, not market data. Day i is LAST - (399 - i) days, i = 0..399."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'test.sqlite3')

    def add(self, symbol, closes, groups=(), status='watching', last=LAST):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': list(groups), 'status': status, 'verified': True})
        n = len(closes)
        self.s.put_bars(symbol, [{'date': (last - dt.timedelta(days=n - 1 - i)).isoformat(), 'close': c, 'volume': 1} for i, c in enumerate(closes)])

    def test_windows_use_spy_sessions_and_report_missing_history(self):
        dates = [(LAST - dt.timedelta(days=d)).isoformat() for d in range(400, -1, -1) if (LAST - dt.timedelta(days=d)).weekday() < 5]
        w = {k: (s, e) for k, s, e in theme_baskets.window_dates(dates)}
        self.assertEqual(w['1W'], ('2026-03-02', '2026-03-09'))
        self.assertEqual(w['1M'][0], '2026-02-06')
        self.assertEqual(w['1Y'][0], '2025-03-07')  # 2025-03-09 is a Sunday: the session before
        short = theme_baskets.window_dates(dates[-20:])
        self.assertIsNone(dict((k, s) for k, s, e in short)['1Y'])

    def test_equal_weight_basket_contributors_and_benchmarks(self):
        self.add('SPY', [100] * 399 + [110])
        self.add('SMH', [100] * 399 + [130])
        self.add('AAA', [100] * 399 + [150], ['AI'])
        self.add('BBB', [100] * 399 + [90], ['AI'])
        self.add('CCC', [100] * 399 + [100], ['AI'])
        self.add('LONE', [100] * 400, ['Solo'])  # one member: not a basket
        self.add('GONE', [100] * 400, ['AI'], status='sold')
        out = self.get()
        self.assertEqual([b['name'] for b in out['baskets']], ['AI'])
        self.assertAlmostEqual(out['benchmarks']['SPY']['1W'], 10.0)
        self.assertAlmostEqual(out['benchmarks']['SMH']['1Y'], 30.0)
        ai = out['baskets'][0]['windows']['1W']
        self.assertAlmostEqual(ai['pct'], (50 - 10 + 0) / 3)
        self.assertEqual((ai['used'], ai['skipped']), (3, []))
        self.assertEqual([t['symbol'] for t in ai['top']], ['AAA'])
        self.assertEqual([t['symbol'] for t in ai['bottom']], ['BBB'])
        self.assertAlmostEqual(sum(t['points'] for t in ai['top'] + ai['bottom']), (50 - 10) / 3)  # CCC (0%) is in neither list

    def test_member_without_a_close_on_both_dates_is_skipped_not_filled(self):
        self.add('SPY', [100] * 399 + [110])
        self.add('AAA', [100] * 399 + [120], ['AI'])
        self.add('BBB', [100] * 399 + [140], ['AI'])
        self.add('LATE', [100] * 200 + [130] * 100, ['AI'], last=LAST - dt.timedelta(days=100))  # stopped 100 days ago
        ai = self.get()['baskets'][0]['windows']
        self.assertEqual(ai['1W']['skipped'], ['LATE'])
        self.assertAlmostEqual(ai['1W']['pct'], 30.0)
        self.add('NEW', [100] * 5 + [100], ['Thin'])
        self.add('NEW2', [100] * 5 + [100], ['Thin'])
        thin = [b for b in self.get()['baskets'] if b['name'] == 'Thin'][0]['windows']
        self.assertEqual(thin['1M']['reason'], 'too_few_priced')

    def test_no_spy_and_bad_query(self):
        self.add('AAA', [100] * 10, ['AI'])
        self.assertEqual(self.get()['reason'], 'no_spy')
        with self.assertRaises(ValueError):
            theme_baskets.get_theme_baskets(self.s, 'x=1')

    def get(self):
        return theme_baskets.get_theme_baskets(self.s, '')


if __name__ == '__main__':
    unittest.main()
