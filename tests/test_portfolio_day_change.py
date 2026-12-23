import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend.store import Store

UTC = dt.timezone.utc
BARS = [{'date': d, 'close': c, 'open': c, 'high': c, 'low': c, 'volume': 100}
        for d, c in (('2026-03-02', 90.0), ('2026-03-03', 100.0))]


class DayChangeBaseCase(unittest.TestCase):
    def snapshot(self, quote_stamp):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 't.sqlite3')
            store.save_instrument({'symbol': 'NVDA', 'name': 'NVIDIA', 'status': 'watching', 'verified': True, 'groups': []})
            store.put_bars('NVDA', BARS)
            store.save_position({'symbol': 'NVDA', 'quantity': 10, 'avg_cost': 80})
            # No previous_close on the snapshot, so the day change needs a base from the daily bars.
            store.put_live_snapshot('NVDA', {'timestamp': quote_stamp.isoformat(), 'close': 110})
            moment = quote_stamp + dt.timedelta(minutes=1)
            return next(i for i in store.snapshot(moment=moment)['instruments'] if i['symbol'] == 'NVDA')['metrics']

    def test_quote_from_a_newer_session_is_measured_against_the_last_daily_close(self):
        # Wednesday 2026-03-04 10:00 in New York; the last saved daily bar is Tuesday's close of 100.
        metrics = self.snapshot(dt.datetime(2026, 3, 4, 15, 0, tzinfo=UTC))
        self.assertAlmostEqual(metrics['day_change'], (110 - 100) * 10)

    def test_quote_from_the_same_session_as_the_last_bar_uses_the_bar_before_it(self):
        # Tuesday 2026-03-03 15:00 in New York: today's bar already exists, so yesterday's close (90) is the base.
        metrics = self.snapshot(dt.datetime(2026, 3, 3, 20, 0, tzinfo=UTC))
        self.assertAlmostEqual(metrics['day_change'], (110 - 90) * 10)


class StalePricedCase(unittest.TestCase):
    def portfolio(self, minutes_later):
        stamp = dt.datetime(2026, 3, 4, 15, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 't.sqlite3')
            store.save_instrument({'symbol': 'NVDA', 'name': 'NVIDIA', 'status': 'watching', 'verified': True, 'groups': []})
            store.put_bars('NVDA', BARS)
            store.save_position({'symbol': 'NVDA', 'quantity': 10, 'avg_cost': 80})
            store.put_live_snapshot('NVDA', {'timestamp': stamp.isoformat(), 'close': 110, 'previous_close': 100})
            return store.snapshot(moment=stamp + dt.timedelta(minutes=minutes_later))['portfolio']

    def test_holdings_priced_from_an_old_quote_are_counted(self):
        self.assertEqual(self.portfolio(1)['stale_priced'], 0)
        old = self.portfolio(180)
        self.assertEqual((old['priced'], old['stale_priced']), (1, 1))
