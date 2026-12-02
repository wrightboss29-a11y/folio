import contextlib
import io
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.server import main
from backend.store import Store

ROOT = Path(__file__).resolve().parents[1]


def run_main(*args):
    out = io.StringIO()
    with patch('sys.argv', ['folio', *args]), contextlib.redirect_stdout(out):
        try:
            main()
            code = 0
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


class CheckCommandTests(unittest.TestCase):
    def test_check_reports_schema_and_never_creates_a_database(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            empty = root / 'empty'
            empty.mkdir()
            code, _ = run_main('--data-dir', str(empty), '--check')
            self.assertIn('No Folio database', str(code))
            self.assertEqual(list(empty.iterdir()), [])
            Store(root / 'data' / 'folio.sqlite3')
            code, out = run_main('--data-dir', str(root / 'data'), '--check')
            self.assertEqual(code, 0)
            self.assertIn('integrity check', out)
            self.assertIn('source_url_identity_v1', out)


class GracefulShutdownTests(unittest.TestCase):
    @unittest.skipIf(os.name == 'nt', 'SIGTERM semantics differ on Windows')
    def test_sigterm_exits_cleanly_and_logs_schema_version(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as folder:
            proc = subprocess.Popen([sys.executable, '-m', 'backend.server', '--data-dir', folder, '--port', str(port), '--no-network'],
                                    cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                lines = []
                deadline = time.time() + 30
                while time.time() < deadline and not any('Folio is ready' in l for l in lines):
                    lines.append(proc.stdout.readline())
                self.assertTrue(any('Folio is ready' in l for l in lines), lines)
                proc.send_signal(signal.SIGTERM)
                out, _ = proc.communicate(timeout=20)
            finally:
                if proc.poll() is None:
                    proc.kill()
            text = ''.join(lines) + out
            self.assertEqual(proc.returncode, 0, text)
            self.assertIn('schema migrations applied', text)


if __name__ == '__main__':
    unittest.main()
