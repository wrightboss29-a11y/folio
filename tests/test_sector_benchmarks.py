import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from backend.market_price_feeds import MARKET_BENCHMARKS, SECTOR_BENCHMARKS
from backend.providers import Collector
from backend.store import Store, UTC


class SectorBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 't.sqlite3')
        self.stamp = dt.datetime.now(UTC) - dt.timedelta(minutes=1)

    def test_backdrop_set_is_unchanged_and_disjoint(self):
        self.assertEqual(list(MARKET_BENCHMARKS), ['SPY', 'QQQ', 'SMH'])
        self.assertEqual(len(SECTOR_BENCHMARKS), 11)
        self.assertFalse(set(MARKET_BENCHMARKS) & set(SECTOR_BENCHMARKS))

    def test_snapshot_exposes_sector_quotes_and_leaves_missing_null(self):
        self.store.put_market_benchmark_quote('XLK', {'timestamp': self.stamp.isoformat(), 'close': 220, 'previous_close': 200})
        snap = self.store.snapshot()
        sectors = {b['symbol']: b for b in snap['sector_benchmarks']}
        self.assertEqual(set(sectors), set(SECTOR_BENCHMARKS))
        self.assertAlmostEqual(sectors['XLK']['change_pct'], 10)
        self.assertIn('fresh', sectors['XLK'])
        self.assertIsNone(sectors['XLE']['close'])
        self.assertIsNone(sectors['XLE']['fresh'])
        self.assertEqual([b['symbol'] for b in snap['market_benchmarks']], ['SPY', 'QQQ', 'SMH'])

    def test_unknown_symbol_still_rejected(self):
        with self.assertRaises(ValueError):
            self.store.put_market_benchmark_quote('ZZZZ', {'timestamp': self.stamp.isoformat(), 'close': 1})

    def test_daily_closes_collected_after_tracked_tickers(self):
        i = self.store.instrument('NVDA')
        i['verified'] = True
        i['status'] = 'watching'
        self.store.save_instrument(i)
        collector = Collector(self.store)
        collector.key = 'fixture-key'
        yesterday = dt.datetime.now(UTC).astimezone(ZoneInfo('America/New_York')).date() - dt.timedelta(days=1)
        stamp = int(dt.datetime.combine(yesterday, dt.time(12), ZoneInfo('America/New_York')).timestamp() * 1000)
        bar = {'results': [{'t': stamp, 'c': 100, 'o': 99, 'h': 102, 'l': 98, 'v': 1000}]}
        with patch('backend.providers.get_json', return_value=bar):
            collector.price_one()  # tracked ticker first
            collector.price_one()  # then a sector ETF
        self.assertTrue(self.store.bars('NVDA'))
        self.assertTrue(any(self.store.bars(s) for s in SECTOR_BENCHMARKS))
        marks = ','.join('?' * len(SECTOR_BENCHMARKS))
        self.assertFalse(self.store.rows(f'SELECT 1 FROM alerts WHERE symbol IN ({marks})', tuple(SECTOR_BENCHMARKS)))


if __name__ == '__main__':
    unittest.main()
