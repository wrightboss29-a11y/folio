import contextlib
import io
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.server import main
from backend.store import Store


def run_main(*args):
    out = io.StringIO()
    with patch('sys.argv', ['folio', *args]), contextlib.redirect_stdout(out):
        try:
            main()
            code = 0
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


class BackupCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = Store(self.root / 'data' / 'folio.sqlite3')
        self.store.create_alert('a1', None, 'NVDA', 'company', 'T', 'B', 'https://example.com')

    def test_backup_goes_into_new_folders_is_private_and_verifiable(self):
        target = self.root / 'backups' / 'nested' / 'copy.sqlite3'
        self.store.backup(target)
        report = Store.verify_backup(target)
        self.assertTrue(report['ok'])
        self.assertEqual(report['rows']['alerts'], 1)
        self.assertEqual(report['rows']['instruments'], len(self.store.instruments()))
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual([p.name for p in target.parent.iterdir()], ['copy.sqlite3'])

    def test_backup_refuses_to_overwrite_the_live_database(self):
        with self.assertRaises(ValueError):
            self.store.backup(self.store.path)
        self.assertEqual(len(self.store.rows('SELECT id FROM alerts')), 1)

    def test_failed_backup_keeps_the_previous_good_copy(self):
        target = self.root / 'copy.sqlite3'
        self.store.backup(target)
        before = target.read_bytes()
        with patch.object(Store, 'verify_backup', side_effect=ValueError('bad copy')):
            with self.assertRaises(ValueError):
                self.store.backup(target)
        self.assertEqual(target.read_bytes(), before)
        self.assertFalse(Path(str(target) + '.partial').exists())

    def test_verify_rejects_missing_and_corrupt_files(self):
        with self.assertRaises(ValueError):
            Store.verify_backup(self.root / 'missing.sqlite3')
        junk = self.root / 'junk.sqlite3'
        junk.write_bytes(b'this is not a database' * 100)
        with self.assertRaises(ValueError):
            Store.verify_backup(junk)

    def test_command_line_does_not_create_a_database_in_a_wrong_data_dir(self):
        empty = self.root / 'wrong'
        empty.mkdir()
        code, _ = run_main('--data-dir', str(empty), '--backup', str(self.root / 'x.sqlite3'))
        self.assertIn('No Folio database', str(code))
        self.assertEqual(list(empty.iterdir()), [])
        self.assertFalse((self.root / 'x.sqlite3').exists())

    def test_command_line_backup_then_verify(self):
        target = self.root / 'cli.sqlite3'
        code, out = run_main('--data-dir', str(self.root / 'data'), '--backup', str(target))
        self.assertEqual(code, 0)
        self.assertIn('verified', out)
        code, out = run_main('--verify-backup', str(target))
        self.assertEqual(code, 0)
        self.assertIn('alerts 1', out)
        code, _ = run_main('--verify-backup', str(self.root / 'nope.sqlite3'))
        self.assertIn('Backup check failed', str(code))


if __name__ == '__main__':
    unittest.main()
