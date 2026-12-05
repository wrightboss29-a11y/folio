import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import portfolio_monthly
from backend.store import Store


def month_start(months_back):
    d = dt.date.today().replace(day=1)
    for _ in range(months_back):
        d = (d - dt.timedelta(days=1)).replace(day=1)
    return d


class MonthlyCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')
        self.s.save_instrument({'symbol': 'AAA', 'name': 'AAA Inc', 'groups': [], 'status': 'watching', 'verified': True})
        # Hand-built test data, not prices. Dates relative to today (portfolio_history windows on today); day 1 of this month is never in the future.
        m2, m1, m0 = month_start(2), month_start(1), month_start(0)
        self.d = [m2.replace(day=10).isoformat(), m2.replace(day=20).isoformat(), m1.replace(day=5).isoformat(), m1.replace(day=20).isoformat(), m0.isoformat()]
        self.m = [m0.isoformat()[:7], m1.isoformat()[:7], m2.isoformat()[:7]]  # newest first

    def bars(self, symbol, closes):
        self.s.put_bars(symbol, [{'date': d, 'close': c, 'volume': 1} for d, c in zip(self.d, closes) if c is not None])

    def get(self, query='months=12'):
        return portfolio_monthly.get_monthly(self.s, query)

    def test_each_month_starts_at_the_previous_months_last_shared_close(self):
        self.s.save_position({'symbol': 'AAA', 'quantity': 2, 'avg_cost': 1})
        self.bars('AAA', [10, 11, 12, 15, 12])
        self.bars('SPY', [100, 110, 115, 121, 108.9])
        r = self.get()
        self.assertEqual((r['months'], r['benchmark']), (12, 'SPY'))
        self.assertNotIn('reason', r)
        self.assertEqual([x['month'] for x in r['rows']], self.m)
        now, last, first = r['rows']
        self.assertEqual((now['start'], now['end'], now['partial']), (self.d[3], self.d[4], False))
        self.assertAlmostEqual(now['portfolio_pct'], -20.0)
        self.assertEqual((now['to_date'], last['to_date']), (True, False))  # this month is still running
        self.assertAlmostEqual(now['benchmark_pct'], -10.0)
        self.assertEqual((last['start'], last['end'], last['partial']), (self.d[1], self.d[3], False))
        self.assertAlmostEqual(last['benchmark_pct'], 10.0)
        self.assertEqual((first['start'], first['end'], first['partial']), (self.d[0], self.d[1], True))  # no earlier close: starts mid-month
        self.assertAlmostEqual(first['portfolio_pct'], 10.0)
        self.assertIn('not a record of past performance', r['note'])
        self.assertEqual([x['month'] for x in self.get('months=1')['rows']], self.m[:1])

    def test_a_month_with_no_shared_close_breaks_the_anchor_and_this_month_is_to_date(self):
        self.s.save_position({'symbol': 'AAA', 'quantity': 1, 'avg_cost': 1})
        self.bars('AAA', [10, 11, None, None, 12])  # nothing saved for the month before this one
        self.bars('SPY', [100, 110, 115, 121, 108.9])
        rows = self.get()['rows']
        self.assertEqual([x['month'] for x in rows], [self.m[2]])  # this month has one close and no anchor in the month just before: no row
        self.assertEqual([x['to_date'] for x in rows], [False])
        self.assertEqual(self.get('months=24')['months'], 24)  # top of the range stays inside portfolio_history's 730 days

    def test_dates_missing_a_close_are_skipped(self):
        self.s.save_position({'symbol': 'AAA', 'quantity': 1, 'avg_cost': 1})
        self.bars('AAA', [10, 11, 12, 15, 12])
        self.bars('SPY', [100, 110, 115, None, 92])  # no SPY close on the last date of the previous month
        now, last, _ = self.get()['rows']
        self.assertEqual((last['start'], last['end']), (self.d[1], self.d[2]))
        self.assertEqual((now['start'], now['end']), (self.d[2], self.d[4]))
        self.assertAlmostEqual(now['portfolio_pct'], 0.0)  # 12 -> 12, not 15 -> 12
        self.assertAlmostEqual(now['benchmark_pct'], -20.0)

    def test_a_lone_first_close_is_not_a_month_but_anchors_the_next(self):
        self.s.save_position({'symbol': 'AAA', 'quantity': 1, 'avg_cost': 1})
        self.bars('AAA', [None, 10, 12, None, None])
        self.bars('SPY', [100, 100, 105, 110, 120])
        r = self.get()
        self.assertEqual(len(r['rows']), 1)
        self.assertEqual((r['rows'][0]['month'], r['rows'][0]['start'], r['rows'][0]['partial']), (self.m[1], self.d[1], False))
        self.assertAlmostEqual(r['rows'][0]['portfolio_pct'], 20.0)

    def test_missing_pieces_give_a_reason_not_a_number(self):
        self.assertEqual(self.get()['reason'], 'no_holdings')
        self.s.save_position({'symbol': 'AAA', 'quantity': 1, 'avg_cost': 1})
        self.assertEqual(self.get()['reason'], 'no_prices')
        self.bars('AAA', [10, 11, 12, 13, 14])
        r = self.get()
        self.assertEqual((r['reason'], r['rows']), ('no_benchmark', []))
        self.bars('SPY', [None, None, None, None, 500])
        self.assertEqual(self.get()['reason'], 'too_few_dates')

    def test_months_validation_and_the_route(self):
        for bad in ('months=0', 'months=25', 'months=x', 'days=30'):
            with self.assertRaises(ValueError, msg=bad):
                self.get(bad)
        self.assertEqual(self.get('')['months'], 12)
        self.assertIs(portfolio_monthly.GET_ROUTES['/api/portfolio/monthly'], portfolio_monthly.get_monthly)


if __name__ == '__main__':
    unittest.main()
