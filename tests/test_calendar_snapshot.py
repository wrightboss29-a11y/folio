import datetime as dt
from pathlib import Path
import tempfile
import unittest

from backend.store import Store, UTC


class CalendarSnapshotCase(unittest.TestCase):
    def test_calendar_dates_survive_news_cap_and_distant_future_dates(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'calendar.sqlite3')
            moment = dt.datetime(2026, 10, 1, tzinfo=UTC)
            rows = []
            for index in range(1105):
                stamp = (moment + dt.timedelta(days=index)).isoformat()
                rows.append((f'date-{index}', 'NVDA', 'earnings', 'Confirmed event', 'https://example.com/event', moment.isoformat(), stamp, 'Issuer calendar', ''))
                rows.append((f'news-{index}', 'NVDA', 'company', 'Company release', 'https://example.com/news', stamp, None, 'Company RSS', ''))
            with store.db() as connection:
                connection.executemany('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)', rows)
            events = store.snapshot()['events']
            dates = [event for event in events if event['occurs_at'] is not None]
            news = [event for event in events if event['occurs_at'] is None]
            self.assertEqual(len(dates), 1105)
            self.assertEqual(len(news), 1000)
            self.assertIn('date-0', {event['id'] for event in dates})
            self.assertIn('date-1104', {event['id'] for event in dates})
            self.assertNotIn('news-0', {event['id'] for event in news})
            self.assertIn('news-1104', {event['id'] for event in news})
            self.assertEqual(len({event['id'] for event in events}), len(events))


if __name__ == '__main__':
    unittest.main()
