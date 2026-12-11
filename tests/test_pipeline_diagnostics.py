import json
from pathlib import Path
import tempfile
import unittest

from backend.diagnostics import build
from backend.store import Store, now


class PipelineDiagnosticsTests(unittest.TestCase):
    def test_queue_counts_are_redacted_and_missing_tables_are_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / 'folio.sqlite3')
            with store.db() as connection:
                connection.execute('CREATE TABLE research_jobs (status TEXT, payload TEXT)')
                connection.executemany('INSERT INTO research_jobs VALUES (?, ?)', [
                    ('queued', 'private article'), ('queued', 'private key'),
                    ('ready', 'private result'), ('unexpected private status', 'hidden'),
                ])
            result = build(store, True, now())
            jobs = result['pipeline']['research_jobs']
            self.assertTrue(jobs['available'])
            self.assertEqual(jobs['counts']['queued'], 2)
            self.assertEqual(jobs['counts']['ready'], 1)
            self.assertFalse(result['pipeline']['article_reads']['available'])
            self.assertNotIn('private', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
