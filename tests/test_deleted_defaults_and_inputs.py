import json
import socket
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend import extras
from backend.server import App, Handler
from backend.store import Store
from backend.tracking import seed_official_feeds


def request(port, method, path, token, payload=None):
    body = json.dumps(payload).encode() if payload is not None else b''
    auth = f'Authorization: Bearer {token}\r\n' if token else ''
    raw = f'{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\n{auth}Content-Length: {len(body)}\r\n\r\n'.encode() + body
    with socket.create_connection(('127.0.0.1', port), timeout=3) as s:
        s.sendall(raw)
        out = b''
        while chunk := s.recv(65536):
            out += chunk
    head, _, rest = out.partition(b'\r\n\r\n')
    return int(head.split(b' ', 2)[1]), rest


class DeletedDefaultsCase(unittest.TestCase):
    def test_deleted_default_rules_stay_deleted_after_a_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(Path(tmp) / 'folio.sqlite3')
            self.assertTrue(s.rows("SELECT 1 FROM rules WHERE id='wright:bb_upper_cross'"))
            with s.db() as c:
                c.execute("DELETE FROM rules WHERE id LIKE 'wright:bb%'")
            self.assertEqual(s.rows("SELECT id FROM rules WHERE id LIKE 'wright:bb%'"), [])
            s2 = Store(Path(tmp) / 'folio.sqlite3')  # the next start
            self.assertEqual(s2.rows("SELECT id FROM rules WHERE id LIKE 'wright:bb%'"), [])

    def test_macro_and_nuclear_rules_are_seeded_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, network=False)
            self.assertTrue(app.store.rows("SELECT 1 FROM rules WHERE id='macro'"))
            with app.store.db() as c:
                c.execute("DELETE FROM rules WHERE id IN ('macro','nuclear-sector-milestones')")
            app.close()
            again = App(tmp, network=False)
            self.addCleanup(again.close)
            self.assertEqual(again.store.rows("SELECT id FROM rules WHERE id IN ('macro','nuclear-sector-milestones')"), [])

    def test_a_removed_official_feed_is_not_put_back_and_bad_alert_requests_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, network=False)
            self.addCleanup(app.close)
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.app = app
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            port = server.server_port
            _, body = request(port, 'POST', '/api/local-session', None, {})
            token = json.loads(body)['token']
            app.store.save_instrument({'symbol': 'NVDA', 'name': 'NVIDIA', 'groups': [], 'status': 'watching', 'verified': True})
            seed_official_feeds(app.store)
            feeds = app.store.rows("SELECT id FROM feeds WHERE symbol='NVDA'")
            self.assertEqual(len(feeds), 1)
            status, _ = request(port, 'DELETE', '/api/feeds/' + feeds[0]['id'], token)
            self.assertEqual(status, 200)
            seed_official_feeds(app.store)
            self.assertEqual(app.store.rows("SELECT id FROM feeds WHERE symbol='NVDA'"), [])
            for bad in ({'action': 'read'}, {'action': 'bogus', 'ids': []}, {'action': 'read', 'ids': [5]}, {'action': 'read', 'ids': ['']}):
                self.assertEqual(request(port, 'POST', '/api/alerts/action', token, bad)[0], 400, bad)
            self.assertEqual(request(port, 'POST', '/api/alerts/action', token, {'action': 'read', 'ids': []})[0], 200)
            status, text = request(port, 'GET', '/api/alerts/stats?days=abc', token)
            self.assertEqual(status, 400)
            self.assertNotIn(b'literal', text)


class ImportNameCase(unittest.TestCase):
    def test_a_name_that_is_not_text_is_refused_not_saved_as_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(Path(tmp) / 'folio.sqlite3')
            for name in (None, 123, []):
                export = {'format': 'folio-export', 'version': 1, 'instruments': [{'symbol': 'ZZZ', 'name': name, 'groups': [], 'status': 'watching', 'verified': True}],
                          'positions': [], 'rules': [], 'feeds': [], 'settings': {}, 'ui_presets': {}}
                self.assertFalse(extras.validate_import(s, export)['ok'], name)


if __name__ == '__main__':
    unittest.main()
