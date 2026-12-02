import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend.store import Store

UTC = dt.timezone.utc
STAMP = dt.datetime(2026, 3, 4, 15, 0, tzinfo=UTC)  # a Wednesday, 10:00 in New York


class QuoteFreshnessCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 't.sqlite3')
        self.store.save_instrument({'symbol': 'NVDA', 'name': 'NVIDIA', 'status': 'watching', 'verified': True, 'groups': []})
        # Saved readings are in the past relative to the real clock; the fixed moment below is what the test measures against.
        self.store.put_live_snapshot('NVDA', {'timestamp': STAMP.isoformat(), 'close': 110, 'previous_close': 100})
        self.store.put_market_benchmark_quote('SPY', {'timestamp': STAMP.isoformat(), 'close': 500, 'previous_close': 495})

    def quote(self, moment):
        snapshot = self.store.snapshot(moment=moment)
        company = next(i for i in snapshot['instruments'] if i['symbol'] == 'NVDA')['market_quote']
        benchmark = next(b for b in snapshot['market_benchmarks'] if b['symbol'] == 'SPY')
        return company, benchmark

    def test_recent_reading_is_marked_fresh_with_its_age(self):
        company, benchmark = self.quote(STAMP + dt.timedelta(minutes=2))
        self.assertEqual((company['age_seconds'], company['fresh']), (120, True))
        self.assertEqual((benchmark['age_seconds'], benchmark['fresh']), (120, True))

    def test_reading_past_the_feed_window_is_not_fresh(self):
        company, benchmark = self.quote(STAMP + dt.timedelta(minutes=16))
        self.assertEqual((company['age_seconds'], company['fresh']), (960, False))
        self.assertFalse(benchmark['fresh'])

    def test_previous_session_reading_is_not_fresh_even_if_minutes_old(self):
        # 03:00 New York the next day is 13 hours later; within a 15-minute window of nothing, and on a different day.
        company, _ = self.quote(STAMP + dt.timedelta(hours=13))
        self.assertFalse(company['fresh'])

    def test_missing_benchmark_reading_stays_missing(self):
        with self.store.db() as c:
            c.execute('DELETE FROM market_benchmark_quotes')
        benchmark = next(b for b in self.store.snapshot(moment=STAMP)['market_benchmarks'] if b['symbol'] == 'SPY')
        self.assertIsNone(benchmark['age_seconds'])
        self.assertIsNone(benchmark['fresh'])

    def test_snapshot_without_a_moment_still_uses_the_real_clock(self):
        company = next(i for i in self.store.snapshot()['instruments'] if i['symbol'] == 'NVDA')['market_quote']
        self.assertFalse(company['fresh'])
        self.assertGreater(company['age_seconds'], 0)


    def test_sources_report_age_since_last_check_and_success_without_inventing_either(self):
        stamp = '2026-03-04T15:00:00+00:00'
        with self.store.db() as c:
            c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)', ('t:ok', 'Checked', 'ok', '', stamp, stamp))
            c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)', ('t:never', 'Never succeeded', 'error', 'failed', None, stamp))
            c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)', ('t:blank', 'Pending', 'pending', '', None, None))
        rows = {r['id']: r for r in self.store.snapshot(moment=STAMP + dt.timedelta(seconds=90))['sources']}
        self.assertEqual((rows['t:ok']['last_success_age_seconds'], rows['t:ok']['last_attempt_age_seconds']), (90, 90))
        self.assertEqual((rows['t:never']['last_success_age_seconds'], rows['t:never']['last_attempt_age_seconds']), (None, 90))
        self.assertEqual((rows['t:blank']['last_success_age_seconds'], rows['t:blank']['last_attempt_age_seconds']), (None, None))


if __name__ == '__main__':
    unittest.main()


class FutureStampCase(unittest.TestCase):
    def test_reading_stamped_in_the_future_is_not_fresh(self):
        moment = STAMP - dt.timedelta(minutes=5)
        result = Store.quote_freshness(STAMP.isoformat(), 'iex', moment)
        self.assertFalse(result['fresh'])
        self.assertEqual(result['age_seconds'], 0)
