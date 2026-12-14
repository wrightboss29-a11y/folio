"""Batch 5 backend: HTTP-level fixes and features (login table pruning, DELETE fault status, cash limit, integrity check,
space report, static gzip/ETag/HEAD, more ETag routes, New York dates). All data is TEST data in a temporary folder."""
import datetime as dt
import gzip
import json
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from backend import extras, insights, rounds, server
from backend.server import App, FolioHTTPServer, Handler


class Http(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='folio-b5s-')
        self.app = App(self.tmp.name, network=False)
        self.server = FolioHTTPServer(('127.0.0.1', 0), Handler)
        self.server.app = self.app
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.token = self.app.store.session()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.close()
        self.tmp.cleanup()

    def call(self, path, method='GET', body=None, headers=None, auth=True):
        h = {'Authorization': 'Bearer ' + self.token} if auth else {}
        h.update(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h['Content-Type'] = 'application/json'
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()


class ServerFixes(Http):
    def test_login_failure_table_forgets_old_addresses(self):
        old = time.monotonic() - 600
        for n in range(50):
            self.app.failures[f'203.0.113.{n}'] = [old]
        status, _, _ = self.call('/api/login', 'POST', {'key': 'wrong'}, auth=False)
        self.assertEqual(status, 401)
        self.assertEqual(list(self.app.failures), ['127.0.0.1'])
        status, _, _ = self.call('/api/login', 'POST', {'key': self.app.secret}, auth=False)
        self.assertEqual(status, 200)

    def test_delete_database_fault_is_a_server_error(self):
        def broken():
            raise sqlite3.OperationalError('disk I/O error')
        with mock.patch.object(self.app.store, 'db', broken):
            status, _, _ = self.call('/api/rules/x', 'DELETE')
        self.assertEqual(status, 500)

    def test_bulk_alert_action_over_http(self):
        for n in range(2):
            self.app.store.create_alert(f'TEST{n}', None, 'TSTA', 'daily_move', 'TEST', 'TEST', '/')
        status, _, _ = self.call('/api/alerts/action', 'POST', {'action': 'read', 'ids': ['TEST0', 'TEST1']})
        self.assertEqual(status, 200)
        self.assertEqual(self.app.store.rows('SELECT COUNT(*) n FROM alerts WHERE read_at IS NULL')[0]['n'], 0)
        status, _, _ = self.call('/api/alerts/action', 'POST', {'action': 'read', 'ids': ['missing']})
        self.assertEqual(status, 400)

    def test_portfolio_history_cutoff_uses_new_york_date(self):
        store = self.app.store
        store.save_instrument({'symbol': 'TSTA', 'name': 'TEST A', 'groups': [], 'status': 'watching', 'verified': True})
        store.put_bars('TSTA', [{'date': '2026-03-10', 'close': 10, 'volume': 0}])
        store.save_position({'symbol': 'TSTA', 'quantity': 1, 'avg_cost': 1})
        with mock.patch.object(insights, 'market_today', return_value=dt.date(2026, 3, 11)):
            self.assertEqual([p['date'] for p in insights.portfolio_history(store, 'days=1')['points']], ['2026-03-10'])
        with mock.patch.object(insights, 'market_today', return_value=dt.date(2026, 3, 12)):
            self.assertEqual(insights.portfolio_history(store, 'days=1')['points'], [])

    def test_backup_list_skips_a_file_removed_mid_listing(self):
        (Path(self.tmp.name) / 'backups').mkdir(exist_ok=True)
        with mock.patch.object(rounds.os, 'listdir', return_value=['folio-20260101.sqlite3']):
            self.assertEqual(rounds.list_backups(self.tmp.name), [])


class ServerFeatures(Http):
    def test_cash_activity_limit(self):
        status, _, body = self.call('/api/portfolio/cash?limit=2')
        self.assertEqual(status, 200)
        self.assertIn('items', json.loads(body))
        for bad in ('0', '501', 'x', '1&limit=2'):
            self.assertEqual(self.call('/api/portfolio/cash?limit=' + bad)[0], 400, bad)

    def test_integrity_check_and_space_report(self):
        status, _, body = self.call('/api/diagnostics/integrity')
        result = json.loads(body)
        self.assertEqual((status, result['ok'], result['problems']), (200, True, []))
        self.assertEqual(self.call('/api/diagnostics/integrity', auth=False)[0], 401)
        details = json.loads(self.call('/api/health/details')[2])
        self.assertEqual(details['reclaimable_bytes'], details['page_size'] * details['freelist_pages'])
        self.assertEqual(details['started_at'], self.app.started_at)

    def test_more_read_routes_revalidate(self):
        status, headers, _ = self.call('/api/calendar/week')
        self.assertEqual(status, 200)
        self.assertEqual(self.call('/api/calendar/week', headers={'If-None-Match': headers['ETag']})[0], 304)

    def test_static_gzip_etag_and_head(self):
        root = Path(self.tmp.name) / 'site'
        (root / 'dist' / 'assets').mkdir(parents=True)
        (root / 'dist' / 'index.html').write_text('<!doctype html><title>TEST</title>')
        script = 'console.log("TEST");\n' * 400
        (root / 'dist' / 'assets' / 'app.js').write_text(script)
        with mock.patch.object(server, 'ROOT', root):
            status, headers, body = self.call('/assets/app.js', auth=False, headers={'Accept-Encoding': 'gzip, br'})
            self.assertEqual((status, headers.get('Content-Encoding')), (200, 'gzip'))
            self.assertEqual(gzip.decompress(body).decode(), script)
            self.assertEqual(self.call('/assets/app.js', auth=False, headers={'If-None-Match': headers['ETag']})[0], 304)
            status, headers, body = self.call('/assets/app.js', auth=False, headers={'Accept-Encoding': 'gzip;q=0'})
            self.assertEqual((headers.get('Content-Encoding'), body.decode()), (None, script))
            status, headers, body = self.call('/assets/app.js', 'HEAD', auth=False)
            self.assertEqual((status, body, headers['Content-Length']), (200, b'', str(len(script))))
            self.assertEqual(self.call('/api/health', 'HEAD', auth=False)[0], 501)
            # A failed HEAD must not send a body: on a kept-alive connection it would be read as the next response.
            import socket, time
            with socket.create_connection(self.server.server_address, timeout=10) as sock:
                sock.sendall(b'HEAD /nope.png HTTP/1.1\r\nHost: test\r\n\r\n')
                time.sleep(0.3)
                reply = sock.recv(65536)
            self.assertTrue(reply.startswith(b'HTTP/1.1 404'))
            self.assertTrue(reply.endswith(b'\r\n\r\n'), reply[-60:])

    def test_accepts_gzip(self):
        self.assertTrue(extras.accepts_gzip('gzip, deflate, br'))
        self.assertTrue(extras.accepts_gzip('*'))
        self.assertFalse(extras.accepts_gzip('br'))
        self.assertFalse(extras.accepts_gzip('gzip;q=0'))
        self.assertFalse(extras.accepts_gzip(None))


if __name__ == '__main__':
    unittest.main()
