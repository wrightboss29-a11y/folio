import json
import socket
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from backend.server import App, Handler, problem


def raw_request(port, data, wait=3):
    """Send raw bytes and return (status line, headers dict, body bytes); status is None on a stall."""
    with socket.create_connection(('127.0.0.1', port), timeout=wait) as s:
        s.sendall(data)
        out = b''
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                out += chunk
        except socket.timeout:
            return None, {}, out
    head, _, body = out.partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    headers = {k.lower(): v for k, v in (line.split(': ', 1) for line in lines[1:] if ': ' in line)}
    return lines[0], headers, body


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = App(cls.tmp.name, network=False)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.app = cls.app
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_port
        cls.token = cls.session()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.app.close()
        cls.server.server_close()
        cls.tmp.cleanup()

    @classmethod
    def session(cls):
        _, _, body = raw_request(cls.port, b'POST /api/local-session HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}')
        return json.loads(body)['token']

    def post(self, path, payload, token=True, wait=3):
        body = json.dumps(payload).encode()
        auth = f'Authorization: Bearer {self.token}\r\n' if token else ''
        return raw_request(self.port, (f'POST {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\n{auth}Content-Length: {len(body)}\r\n\r\n').encode() + body, wait)

    def test_unsigned_post_is_refused_before_its_body_is_read(self):
        # Declares a 6 MB document upload but never sends it: must answer 401 at once, not wait for the body.
        request = b'POST /api/research/document/pdf HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: 6000000\r\n\r\n{}'
        status, _, body = raw_request(self.port, request, wait=2)
        self.assertIsNotNone(status, 'server waited for an unauthenticated request body')
        self.assertIn('401', status)
        self.assertIn('error', json.loads(body))

    def test_stalled_signed_in_request_times_out_with_408(self):
        request = (f'POST /api/instruments HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nAuthorization: Bearer {self.token}\r\nContent-Length: 100\r\n\r\n{{').encode()
        with patch.object(Handler, 'timeout', 0.5):
            status, _, body = raw_request(self.port, request, wait=3)
        self.assertIsNotNone(status, 'a stalled body kept the connection open')
        self.assertIn('408', status)
        self.assertIn('error', json.loads(body))

    def test_protocol_level_errors_are_json(self):
        for method in (b'TRACE', b'HEAD', b'PATCH'):
            status, headers, body = raw_request(self.port, method + b' /api/health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            self.assertIn('501', status)
            self.assertEqual(headers.get('content-type'), 'application/json')
            if method != b'HEAD':
                self.assertIn('error', json.loads(body))
        status, headers, body = raw_request(self.port, b'GET /' + b'a' * 70000 + b' HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n')
        self.assertIn('414', status)
        self.assertEqual(headers.get('content-type'), 'application/json')

    def test_null_byte_path_is_not_found(self):
        status, _, body = raw_request(self.port, b'GET /%00 HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n')
        self.assertIn('404', status)
        self.assertNotIn('lstat', body.decode())

    def test_bad_json_and_missing_fields_get_plain_messages(self):
        status, _, body = raw_request(self.port, f'POST /api/rules HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nAuthorization: Bearer {self.token}\r\nContent-Length: 3\r\n\r\n{{x}}'.encode())
        self.assertIn('400', status)
        self.assertEqual(json.loads(body)['error'], 'Send valid JSON')
        self.assertEqual(problem(KeyError('occurs_at')), 'Missing field: occurs_at')

    def test_non_ascii_access_key_is_a_normal_wrong_key(self):
        self.app.failures['127.0.0.1'] = []
        status, _, body = self.post('/api/login', {'key': 'caf\u00e9\u00a0key'}, token=False)
        self.assertIn('401', status)
        self.assertEqual(json.loads(body)['error'], 'The access key is incorrect.')
        self.app.failures['127.0.0.1'] = []

    def test_settings_errors_do_not_leak_python_text(self):
        for payload in ({'timezone': 'Mars/Base'}, {'timezone': 5}, {'quiet_start': 'late'}, {'quiet_start': '8:0'}, {'quiet_end': 7}):
            status, _, body = self.post('/api/settings', payload)
            self.assertIn('400', status)
            message = json.loads(body)['error']
            self.assertNotIn('PathLike', message)
            self.assertNotIn('strptime', message)
            self.assertNotIn("'No time zone", message)
            self.assertNotIn('does not match format', message)

    def test_login_lockout_says_when_to_retry(self):
        self.app.failures['127.0.0.1'] = []
        try:
            for _ in range(10):
                self.post('/api/login', {'key': 'wrong'}, token=False)
            status, headers, _ = self.post('/api/login', {'key': 'wrong'}, token=False)
            self.assertIn('429', status)
            self.assertTrue(1 <= int(headers['retry-after']) <= 300)
            # The locked-out address is also where proxied/rebound requests come from; this machine can still sign in.
            status, _, _ = raw_request(self.port, b'POST /api/local-session HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}')
            self.assertIn('200', status)
        finally:
            self.app.failures.clear()


    def get(self, path, token=True):
        auth = f'Authorization: Bearer {self.token}\r\n' if token else ''
        status, headers, body = raw_request(self.port, f'GET {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n{auth}\r\n'.encode())
        return status, json.loads(body)

    def test_health_details_need_sign_in_and_report_only_recorded_facts(self):
        self.assertIn('401', self.get('/api/health/details', token=False)[0])
        self.assertNotIn('database_bytes', self.get('/api/health', token=False)[1])
        status, details = self.get('/api/health/details')
        self.assertIn('200', status)
        self.assertGreater(details['database_bytes'], 0)
        self.assertIn('source_url_identity_v1', details['migrations'])
        self.assertEqual(details['counts']['bars'], 0)
        self.assertIsNone(details['newest_daily_bar'])
        self.assertIsNone(details['newest_live_quote'])
        self.assertFalse(details['network'])
        self.app.store.source('test:one', 'Test source', 'ok', 'fine', True)
        details = self.get('/api/health/details')[1]
        self.assertGreaterEqual(details['sources_by_status']['ok'], 1)
        self.assertIsNotNone(details['last_source_success'])


    def test_alert_history_pages_past_the_snapshot_limit_without_gaps_or_repeats(self):
        with self.app.store.db() as c:
            c.execute("DELETE FROM alerts WHERE id LIKE 'page-%'")
            for i in range(120):  # pairs share a timestamp to exercise the tie-break
                c.execute('INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)', (f'page-{i:03d}', None, 'NVDA' if i % 2 else 'AMD', 'company', 'T', 'B', 'https://example.com', f'2030-01-01T{i // 2 // 60:02d}:{i // 2 % 60:02d}:00+00:00', 'x' if i % 3 == 0 else None, None))
        try:
            seen, query = [], '/api/alerts?limit=50'
            while True:
                status, page = self.get(query)
                self.assertIn('200', status)
                seen += [a['id'] for a in page['alerts']]
                if not page['has_more']:
                    self.assertIsNone(page['next'])
                    break
                query = '/api/alerts?limit=50&before_created_at=' + page['next']['before_created_at'].replace('+', '%2B') + '&before_id=' + page['next']['before_id']
            self.assertEqual(len(seen), len(set(seen)))
            self.assertEqual([a for a in seen if a.startswith('page-')], sorted((a for a in seen if a.startswith('page-')), reverse=True))
            self.assertEqual(len([a for a in seen if a.startswith('page-')]), 120)
            self.assertEqual({a['symbol'] for a in self.get('/api/alerts?limit=200&symbol=nvda')[1]['alerts']}, {'NVDA'})
            unread = self.get('/api/alerts?limit=200&unread=1')[1]['alerts']
            self.assertTrue(unread and all(a['read_at'] is None for a in unread))
        finally:
            with self.app.store.db() as c:
                c.execute("DELETE FROM alerts WHERE id LIKE 'page-%'")

    def test_alert_history_rejects_bad_queries(self):
        for query in ('limit=0', 'limit=201', 'limit=x', 'before_id=a', 'symbol=%24%24', 'unread=2', 'bogus=1', 'limit=1&limit=2'):
            self.assertIn('400', self.get('/api/alerts?' + query)[0], query)
        self.assertIn('401', self.get('/api/alerts', token=False)[0])


    def test_wrongly_typed_ids_are_400_not_500(self):
        for path in ('feed/pause', 'feed/resume', 'filing/analyze', 'outbox/copied', 'retry'):
            for bad in ({'a': 1}, [1]):
                status, _, body = self.post('/api/research/' + path, {'id': bad})
                self.assertIn('400', status, path)
                self.assertEqual(json.loads(body)['error'], 'A field in the request has the wrong type.')


    def test_history_endpoints_accept_a_bounded_limit_and_keep_the_default(self):
        store = self.app.store
        store.put_bars('NVDA', [{'date': f'2020-01-{day:02d}', 'close': 100 + day, 'volume': 1} for day in range(1, 31)])
        with store.db() as c:
            for minute in range(10):
                c.execute("INSERT OR REPLACE INTO intraday_bars VALUES('NVDA',?,1,2,1,1.5,10,'iex')", (f'2020-01-02T14:{minute:02d}:00+00:00',))
        try:
            self.assertEqual(len(self.get('/api/history/NVDA')[1]['bars']), 30)
            latest = self.get('/api/history/NVDA?limit=5')[1]['bars']
            self.assertEqual([b['date'] for b in latest], [f'2020-01-{day:02d}' for day in range(26, 31)])
            self.assertEqual(len(self.get('/api/intraday/NVDA')[1]['bars']), 10)
            recent = self.get('/api/intraday/NVDA?limit=3')[1]['bars']
            self.assertEqual([b['date'][11:16] for b in recent], ['14:07', '14:08', '14:09'])
            for query in ('/api/history/NVDA?limit=0', '/api/history/NVDA?limit=5001', '/api/history/NVDA?limit=x', '/api/history/NVDA?days=5',
                          '/api/intraday/NVDA?limit=0', '/api/intraday/NVDA?limit=2001', '/api/intraday/NVDA?limit=x'):
                self.assertIn('400', self.get(query)[0], query)
        finally:
            with store.db() as c:
                c.execute("DELETE FROM bars WHERE symbol='NVDA'")
                c.execute("DELETE FROM intraday_bars WHERE symbol='NVDA'")


    def test_absurd_position_sizes_are_refused_before_they_break_the_state(self):
        self.app.store.save_instrument({'symbol': 'BIGP', 'name': 'Big position fixture', 'status': 'watching', 'verified': True, 'groups': []})
        self.app.store.put_bars('BIGP', [{'date': '2026-01-02', 'close': 1e9, 'volume': 1}, {'date': '2026-01-05', 'close': 1e9, 'volume': 1}])
        try:
            for payload in ({'quantity': 1e300, 'avg_cost': 1e300}, {'quantity': 1e13, 'avg_cost': 1}, {'quantity': 1, 'avg_cost': 1e10}):
                status, _, body = self.post('/api/positions', {'symbol': 'BIGP', **payload})
                self.assertIn('400', status, payload)
            status, _, _ = self.post('/api/positions', {'symbol': 'BIGP', 'quantity': 1234.5678, 'avg_cost': 99999})
            self.assertIn('200', status)
            self.assertIn('200', self.get('/api/state')[0])
        finally:
            self.post('/api/positions', {'symbol': 'BIGP', 'quantity': 0, 'avg_cost': 0})
            with self.app.store.db() as c:
                c.execute("DELETE FROM bars WHERE symbol='BIGP'")


if __name__ == '__main__':
    unittest.main()
