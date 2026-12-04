import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import rounds, rounds2
from backend.store import Store


class ManualBackupCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.store = Store(self.dir / 'folio.sqlite3')

    def test_manual_snapshot_is_listed_checked_and_leaves_the_daily_file_alone(self):
        rounds.daily_backup(self.dir, self.store, today=dt.date(2026, 12, 4))
        name = rounds.manual_backup(self.dir, self.store, now=dt.datetime(2026, 12, 4, 10, 15, 0))
        self.assertEqual(name, 'folio-20261204-101500-manual.sqlite3')
        names = [b['name'] for b in rounds.list_backups(self.dir)]
        self.assertIn(name, names)
        self.assertIn('folio-20261204.sqlite3', names)
        self.assertTrue(rounds2.check_backup(self.dir, name)['ok'])

    def test_only_the_newest_manual_snapshots_are_kept_and_daily_ones_are_never_pruned(self):
        rounds.daily_backup(self.dir, self.store, today=dt.date(2026, 12, 1))
        for minute in range(4):
            rounds.manual_backup(self.dir, self.store, now=dt.datetime(2026, 12, 4, 10, minute, 0), keep=2)
        manual = sorted(n for n in os.listdir(self.dir / 'backups') if n.endswith('-manual.sqlite3'))
        self.assertEqual(manual, ['folio-20261204-100200-manual.sqlite3', 'folio-20261204-100300-manual.sqlite3'])
        self.assertTrue((self.dir / 'backups' / 'folio-20261201.sqlite3').exists())

    def test_refuses_when_it_would_leave_too_little_free_space(self):
        with patch('backend.rounds.shutil.disk_usage') as usage:
            usage.return_value.free = 10
            with self.assertRaises(ValueError):
                rounds.manual_backup(self.dir, self.store)
        self.assertEqual(rounds.list_backups(self.dir), [])
        self.assertEqual(os.listdir(self.dir / 'backups'), [])

    def test_same_second_twice_is_refused_not_overwritten(self):
        when = dt.datetime(2026, 12, 4, 10, 15, 0)
        rounds.manual_backup(self.dir, self.store, now=when)
        with self.assertRaises(ValueError):
            rounds.manual_backup(self.dir, self.store, now=when)


if __name__ == '__main__':
    unittest.main()
