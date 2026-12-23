import tempfile
import unittest
from pathlib import Path

from backend.store import Store


class AlertKindFilterTests(unittest.TestCase):
    def test_kind_filter_composes_with_cursor_and_rejects_junk(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 't.sqlite3')
            with store.db() as c:
                for n in range(5):
                    kind = 'rsi_below' if n % 2 == 0 else 'company'
                    c.execute('INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)',
                              (f'a{n}', None, 'NVDA', kind, 't', 'b', None, f'2026-01-0{n + 1}T00:00:00+00:00', None, None))
            first = store.alerts_page(2, kind='rsi_below')
            self.assertEqual([a['id'] for a in first['alerts']], ['a4', 'a2'])
            self.assertTrue(first['has_more'])
            second = store.alerts_page(2, first['next']['before_created_at'], first['next']['before_id'], kind='rsi_below')
            self.assertEqual([a['id'] for a in second['alerts']], ['a0'])
            self.assertEqual(len(store.alerts_page(10)['alerts']), 5)
            with self.assertRaises(ValueError):
                store.alerts_page(10, kind="x' OR 1=1")


if __name__ == '__main__':
    unittest.main()
