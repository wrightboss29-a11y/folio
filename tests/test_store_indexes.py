import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.store import Store


class IndexCase(unittest.TestCase):
    def plan(self, store, query):
        with store.db() as c:
            return ' | '.join(row[3] for row in c.execute('EXPLAIN QUERY PLAN ' + query))

    def test_hot_queries_use_indexes_instead_of_scanning_or_sorting(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 't.sqlite3')
            recent = self.plan(store, 'SELECT * FROM alerts ORDER BY created_at DESC LIMIT 500')
            self.assertIn('USING INDEX', recent)
            self.assertNotIn('TEMP B-TREE', recent)
            self.assertIn('USING INDEX', self.plan(store, "DELETE FROM alerts WHERE event_id='x'"))
            self.assertIn('USING INDEX', self.plan(store, 'SELECT * FROM events WHERE occurs_at IS NOT NULL'))
            self.assertIn('USING INDEX', self.plan(store, "DELETE FROM sessions WHERE expires_at<'x'"))

    def test_indexes_are_added_to_an_existing_database_without_touching_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 't.sqlite3'
            store = Store(path)
            store.create_alert('a1', None, 'NVDA', 'company', 'Title', 'Body', 'https://example.com')
            with sqlite3.connect(path) as c:
                for name in ('alerts_created_idx', 'alerts_event_idx', 'events_occurs_idx', 'sessions_expires_idx'):
                    c.execute(f'DROP INDEX {name}')
            reopened = Store(path)
            names = {row['name'] for row in reopened.rows("SELECT name FROM sqlite_master WHERE type='index'")}
            self.assertTrue({'alerts_created_idx', 'alerts_event_idx', 'events_occurs_idx', 'sessions_expires_idx'} <= names)
            self.assertEqual([row['id'] for row in reopened.rows('SELECT id FROM alerts')], ['a1'])


if __name__ == '__main__':
    unittest.main()
