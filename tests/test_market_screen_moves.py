import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend.market_screen_moves import hourly_moves
from backend.store import Store, UTC


class MarketScreenMoves(unittest.TestCase):
    def test_only_fresh_matching_feed_and_session_are_compared(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'folio.sqlite3')
            for symbol in ('NVDA', 'AMD'):
                item = store.instrument(symbol)
                store.save_instrument({**item, 'verified': True, 'status': 'watching'})
            now = dt.datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
            with store.db() as connection:
                connection.executemany('INSERT INTO live_quotes(symbol,close,previous_close,open,high,low,volume,timestamp,feed,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)', [
                    ('NVDA', 110, 100, 100, 110, 100, 10, now.isoformat(), 'iex', now.isoformat()),
                    ('AMD', 100, 100, 100, 100, 100, 10, (now-dt.timedelta(hours=1)).isoformat(), 'iex', now.isoformat()),
                ])
                connection.executemany('INSERT INTO intraday_bars VALUES(?,?,?,?,?,?,?,?)', [
                    ('NVDA', (now-dt.timedelta(hours=1)).isoformat(), 100, 100, 100, 100, 1, 'iex'),
                    ('NVDA', (now-dt.timedelta(hours=2)).isoformat(), 80, 80, 80, 80, 1, 'iex'),
                    ('AMD', (now-dt.timedelta(hours=2)).isoformat(), 80, 80, 80, 80, 1, 'iex'),
                ])
            result = hourly_moves(store, now)
            self.assertEqual([item['symbol'] for item in result['items']], ['NVDA'])
            self.assertAlmostEqual(result['items'][0]['moves']['1']['percent'], 10)
            self.assertAlmostEqual(result['items'][0]['moves']['2']['percent'], 37.5)

    def test_does_not_cross_session_or_use_distant_baseline(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'folio.sqlite3')
            item = store.instrument('NVDA')
            store.save_instrument({**item, 'verified': True, 'status': 'watching'})
            now = dt.datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
            with store.db() as connection:
                connection.execute('INSERT INTO live_quotes(symbol,close,previous_close,open,high,low,volume,timestamp,feed,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    ('NVDA',110,100,100,110,100,10,now.isoformat(),'iex',now.isoformat()))
                connection.execute('INSERT INTO intraday_bars VALUES(?,?,?,?,?,?,?,?)',
                    ('NVDA',(now-dt.timedelta(hours=1, minutes=11)).isoformat(),100,100,100,100,1,'iex'))
            self.assertEqual(hourly_moves(store, now)['items'], [])

    def test_future_quote_and_other_feed_bars_are_not_compared(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'folio.sqlite3')
            for symbol in ('NVDA', 'AMD'):
                store.save_instrument({**store.instrument(symbol), 'verified': True, 'status': 'watching'})
            now = dt.datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
            with store.db() as connection:
                connection.executemany('INSERT INTO live_quotes(symbol,close,previous_close,open,high,low,volume,timestamp,feed,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)', [
                    ('NVDA',110,100,100,110,100,10,(now+dt.timedelta(seconds=1)).isoformat(),'iex',now.isoformat()),
                    ('AMD',110,100,100,110,100,10,now.isoformat(),'iex',now.isoformat()),
                ])
                connection.executemany('INSERT INTO intraday_bars VALUES(?,?,?,?,?,?,?,?)', [
                    ('NVDA',(now-dt.timedelta(hours=1)).isoformat(),100,100,100,100,1,'iex'),
                    ('AMD',(now-dt.timedelta(hours=1)).isoformat(),100,100,100,100,1,'sip'),
                ])
            result = hourly_moves(store, now)
            self.assertEqual(result['items'], [])
            self.assertEqual(result['fresh_quote_count'], 1)


if __name__ == '__main__':
    unittest.main()
