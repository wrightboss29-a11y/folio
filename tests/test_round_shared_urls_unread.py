import json
import socket
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from backend import insights
from backend.server import App, Handler
from backend.store import Store


def post(port, path, token, payload):
    body = json.dumps(payload).encode()
    raw = f'POST {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nAuthorization: Bearer {token}\r\nContent-Length: {len(body)}\r\n\r\n'.encode() + body
    with socket.create_connection(('127.0.0.1', port), timeout=3) as s:
        s.sendall(raw)
        out = b''
        while chunk := s.recv(65536):
            out += chunk
    head, _, rest = out.partition(b'\r\n\r\n')
    return int(head.split(b' ', 2)[1]), rest


class SharedFeedUrlCase(unittest.TestCase):
    def test_the_same_address_for_a_second_company_is_refused_and_leaves_the_first_alone(self):
        with tempfile.TemporaryDirectory() as tmp, patch('backend.server.resolve_public', lambda url: url):
            app = App(tmp, network=False)
            self.addCleanup(app.close)
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.app = app
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            port = server.server_port
            raw = b'POST /api/local-session HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}'
            with socket.create_connection(('127.0.0.1', port), timeout=3) as s:
                s.sendall(raw)
                out = b''
                while chunk := s.recv(65536):
                    out += chunk
            token = json.loads(out.partition(b'\r\n\r\n')[2])['token']
            for sym in ('AAA', 'BBB'):
                app.store.save_instrument({'symbol': sym, 'name': sym, 'groups': [], 'status': 'watching', 'verified': True})
            url = 'https://news.example.com/rss.xml'
            self.assertEqual(post(port, '/api/feeds', token, {'symbol': 'AAA', 'url': url, 'label': 'AAA PR'})[0], 200)
            status, _ = post(port, '/api/feeds', token, {'symbol': 'BBB', 'url': url, 'label': 'BBB PR'})
            self.assertEqual(status, 400)
            row = app.store.rows('SELECT symbol,label FROM feeds WHERE url=?', (url,))[0]
            self.assertEqual((row['symbol'], row['label']), ('AAA', 'AAA PR'))
            self.assertEqual(post(port, '/api/feeds', token, {'symbol': 'AAA', 'url': url, 'label': 'AAA renamed'})[0], 200)


class UnreadCountCase(unittest.TestCase):
    def test_unread_count_covers_alerts_older_than_the_newest_500(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(Path(tmp) / 'folio.sqlite3')
            with s.db() as c:
                for n in range(501):
                    read = None if n == 0 else '2026-12-01T00:00:00+00:00'  # only the oldest alert is unread
                    c.execute('INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)', (f'a{n}', None, 'AAA', 'company', 't', 'b', 'https://example.com', f'2026-11-{1 + n // 24:02d}T{n % 24:02d}:00:00+00:00', read, None))
            snap = s.snapshot()
            self.assertEqual(len(snap['alerts']), 500)
            self.assertEqual(sum(1 for a in snap['alerts'] if not a['read_at']), 0)
            self.assertEqual(snap['unread_alerts'], 1)


class CsvRowNumberCase(unittest.TestCase):
    def test_error_row_is_the_real_line_even_with_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(Path(tmp) / 'folio.sqlite3')
            report = insights.import_watchlist_csv(s, {'csv': 'symbol,name\n\n\nAAPL,Apple\n!!!,Bad\n', 'dry_run': True})
            self.assertEqual([e['row'] for e in report['errors']], [5])


if __name__ == '__main__':
    unittest.main()
