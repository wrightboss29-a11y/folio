import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import insights, portfolio_benchmark
from backend.store import Store


class VsBenchmarkCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')
        self.s.save_instrument({'symbol': 'AAA', 'name': 'AAA Inc', 'groups': [], 'status': 'watching', 'verified': True})
        # Dates relative to today because portfolio_history windows on today's date. Hand-built test data, not prices.
        self.d = [(dt.date.today() - dt.timedelta(days=n)).isoformat() for n in (4, 3, 2, 1)]

    def bars(self, symbol, closes):
        self.s.put_bars(symbol, [{'date': d, 'close': c, 'volume': 1} for d, c in zip(self.d, closes) if c is not None])

    def test_both_returns_cover_the_same_dates(self):
        self.s.save_position({'symbol': 'AAA', 'quantity': 2, 'avg_cost': 1})
        self.bars('AAA', [None, 10, 11, 12])  # no close on the first date
        self.bars('SPY', [400, 500, 505, 550])
        r = portfolio_benchmark.get_vs_benchmark(self.s, 'days=30')
        self.assertEqual((r['start'], r['end'], r['sessions']), (self.d[1], self.d[3], 3))
        self.assertAlmostEqual(r['portfolio_pct'], 20.0)
        self.assertAlmostEqual(r['benchmark_pct'], 10.0)  # 500 -> 550, not 400 -> 550: SPY's first date has no portfolio value
        self.assertEqual((r['portfolio_max_fall_pct'], r['benchmark_max_fall_pct']), (0.0, 0.0))  # both only rose over the shared dates

    def test_largest_fall_on_shared_dates_only(self):
        self.s.save_position({'symbol': 'AAA', 'quantity': 1, 'avg_cost': 1})
        self.bars('AAA', [10, 12, 9, 11])
        self.bars('SPY', [500, None, 450, 480])  # SPY's gap drops the 12 peak from both series
        r = portfolio_benchmark.get_vs_benchmark(self.s, 'days=30')
        self.assertAlmostEqual(r['portfolio_max_fall_pct'], -10.0)  # 10 -> 9, not 12 -> 9
        self.assertAlmostEqual(r['benchmark_max_fall_pct'], -10.0)
        self.assertEqual(portfolio_benchmark.max_fall([5, 4, 6, 3, 7]), -50.0)

    def test_each_holding_over_the_same_dates(self):
        self.s.save_instrument({'symbol': 'BBB', 'name': 'BBB Inc', 'groups': [], 'status': 'watching', 'verified': True})
        self.s.save_position({'symbol': 'AAA', 'quantity': 2, 'avg_cost': 1})
        self.s.save_position({'symbol': 'BBB', 'quantity': 1, 'avg_cost': 1})
        self.bars('AAA', [5, 10, 11, 9])
        self.bars('BBB', [None, 20, 21, 25])  # its gap moves the shared window to start on the second date
        self.bars('SPY', [400, 500, 505, 550])
        r = portfolio_benchmark.get_vs_benchmark(self.s, 'days=30')
        self.assertEqual([h['symbol'] for h in r['holdings']], ['BBB', 'AAA'])
        self.assertAlmostEqual(r['holdings'][0]['pct'], 25.0)
        self.assertAlmostEqual(r['holdings'][1]['pct'], -10.0)  # 10 -> 9, not 5 -> 9
        self.assertAlmostEqual(r['holdings'][0]['points'], 12.5)  # (25-20) / first value 40
        self.assertAlmostEqual(r['holdings'][1]['points'], -5.0)  # 2 x (9-10) / 40
        self.assertAlmostEqual(sum(h['points'] for h in r['holdings']), r['portfolio_pct'])  # the rows add up to the total: 7.5
        self.assertNotIn('holdings', portfolio_benchmark.get_vs_benchmark(Store(Path(self.tmp.name) / 'empty.sqlite3'), ''))

    def test_rows_are_ordered_by_what_they_add_not_by_percent(self):
        self.s.save_instrument({'symbol': 'BBB', 'name': 'BBB Inc', 'groups': [], 'status': 'watching', 'verified': True})
        self.s.save_position({'symbol': 'AAA', 'quantity': 100, 'avg_cost': 1})
        self.s.save_position({'symbol': 'BBB', 'quantity': 1, 'avg_cost': 1})
        self.bars('AAA', [10, 10, 10, 10.5])  # +5% on a large holding
        self.bars('BBB', [1, 1, 1, 1.2])  # +20% on a tiny one
        self.bars('SPY', [500, 500, 500, 505])
        r = portfolio_benchmark.get_vs_benchmark(self.s, 'days=30')
        self.assertEqual([h['symbol'] for h in r['holdings']], ['AAA', 'BBB'])
        self.assertAlmostEqual(sum(h['points'] for h in r['holdings']), r['portfolio_pct'])

    def test_missing_pieces_give_a_reason_not_a_number(self):
        self.assertEqual(portfolio_benchmark.get_vs_benchmark(self.s, '')['reason'], 'no_holdings')
        self.s.save_position({'symbol': 'AAA', 'quantity': 1, 'avg_cost': 1})
        self.assertEqual(portfolio_benchmark.get_vs_benchmark(self.s, '')['reason'], 'no_prices')
        self.bars('AAA', [10, 11, 12, 13])
        r = portfolio_benchmark.get_vs_benchmark(self.s, '')
        self.assertEqual((r['reason'], r['portfolio_pct'], r['benchmark_pct']), ('no_benchmark', None, None))
        self.bars('SPY', [None, None, None, 500])
        self.assertEqual(portfolio_benchmark.get_vs_benchmark(self.s, '')['reason'], 'too_few_dates')

    def test_days_validation_and_the_registered_route(self):
        for bad in ('days=0', 'days=731', 'days=x', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                portfolio_benchmark.get_vs_benchmark(self.s, bad)
        self.assertEqual(insights.GET_ROUTES['/api/portfolio/vs-benchmark'](self.s, 'days=30')['days'], 30)


if __name__ == '__main__':
    unittest.main()
