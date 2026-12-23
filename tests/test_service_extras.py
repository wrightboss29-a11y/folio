import datetime as dt
import gzip
import json
import os
import tempfile
import threading
import types
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from backend import extras
from backend.market_calendar import session_detail
from backend.push import PushService
from backend.server import App, Handler
from backend.store import Store

from test_backend_hardening import raw_request

UTC = dt.timezone.utc
NY = dt.timezone(dt.timedelta(hours=-5))  # fixed offset is enough: the test dates are in winter


def verified(store, symbol='ZZTEST'):
    store.save_instrument({'symbol': symbol, 'name': 'Test Co', 'groups': ['Test'], 'status': 'watching', 'verified': True})


class StoreExtras(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = Store(self.root / 'folio.sqlite3')

    def test_pragmas_are_wal_normal_with_busy_timeout(self):
        p = extras.pragmas(self.store)
        self.assertEqual((p['journal_mode'], p['synchronous'], p['foreign_keys']), ('wal', 'NORMAL', True))
        self.assertEqual(p['busy_timeout_ms'], 20000)

    def test_removed_holding_can_be_restored_once(self):
        verified(self.store)
        self.store.save_position({'symbol': 'ZZTEST', 'quantity': 5, 'avg_cost': 12.5})
        self.assertEqual(self.store.removed_positions(), [])
        self.store.save_position({'symbol': 'ZZTEST', 'quantity': 0, 'avg_cost': 0})
        self.assertEqual(self.store.rows('SELECT * FROM positions'), [])
        removed = self.store.removed_positions()
        self.assertEqual([(r['symbol'], r['quantity'], r['avg_cost']) for r in removed], [('ZZTEST', 5, 12.5)])
        self.assertEqual(self.store.restore_position('zztest')['quantity'], 5)
        self.assertEqual(self.store.rows('SELECT quantity,avg_cost FROM positions'), [{'quantity': 5.0, 'avg_cost': 12.5}])
        self.assertEqual(self.store.removed_positions(), [])
        with self.assertRaisesRegex(ValueError, 'already has a current holding'):
            self.store.restore_position('ZZTEST')

    def test_restore_without_a_removal_and_removing_nothing_leave_no_trace(self):
        verified(self.store)
        self.store.save_position({'symbol': 'ZZTEST', 'quantity': 0, 'avg_cost': 0})  # nothing to remove
        self.assertEqual(self.store.removed_positions(), [])
        with self.assertRaisesRegex(ValueError, 'no removed holding'):
            self.store.restore_position('ZZTEST')

    def test_export_has_no_credentials_and_roundtrips_through_the_dry_run(self):
        verified(self.store)
        self.store.save_position({'symbol': 'ZZTEST', 'quantity': 3, 'avg_cost': 10})
        with self.store.db() as c:
            c.execute('INSERT INTO settings VALUES(?,?)', ('alpaca_secret_key', json.dumps('SHOULD-NOT-LEAVE')))
            c.execute('INSERT INTO sessions VALUES(?,?)', ('hash', '2999-01-01T00:00:00+00:00'))
        data = extras.full_export(self.store)
        text = json.dumps(data)
        self.assertNotIn('SHOULD-NOT-LEAVE', text)
        self.assertNotIn('alpaca_secret_key', data['settings'])
        self.assertEqual(data['settings']['timezone'], 'America/New_York')
        self.assertEqual(data['positions'], [{'symbol': 'ZZTEST', 'quantity': 3.0, 'avg_cost': 10.0}])
        before = self.store.rows('SELECT COUNT(*) AS n FROM instruments')[0]['n']
        report = extras.validate_import(self.store, json.loads(text))
        self.assertTrue(report['ok'], report['errors'])
        self.assertEqual(report['summary']['instruments_new'], 0)
        self.assertEqual(self.store.rows('SELECT COUNT(*) AS n FROM instruments')[0]['n'], before)

    def test_import_dry_run_reports_each_problem_without_writing(self):
        payload = {'format': 'folio-export', 'version': 1,
                   'instruments': [{'symbol': 'new1', 'name': 'New One', 'groups': [], 'status': 'watching', 'verified': True},
                                   {'symbol': 'bad symbol', 'name': 'x'},
                                   {'symbol': 'NEW2', 'name': 'Two', 'status': 'delisted'}],
                   'positions': [{'symbol': 'NEW1', 'quantity': 2, 'avg_cost': 5},
                                 {'symbol': 'NEW1', 'quantity': -1, 'avg_cost': 5},
                                 {'symbol': 'NOPE', 'quantity': 1, 'avg_cost': 1},
                                 {'symbol': 'NEW1', 'quantity': 0, 'avg_cost': 0}],
                   'rules': [{'id': 'r1'}], 'feeds': [{'symbol': 'NEW1', 'url': 'ftp://x'}],
                   'settings': {'massive_api_key': 'k'}}
        report = extras.validate_import(self.store, payload)
        self.assertFalse(report['ok'])
        found = {(e['section'], e['index']) for e in report['errors']}
        self.assertEqual(found, {('instruments', 1), ('instruments', 2), ('positions', 1), ('positions', 2), ('rules', 0), ('feeds', 0)})
        self.assertEqual(report['summary']['instruments_new'], 1)
        messages = ' '.join(w['message'] for w in report['warnings'])
        self.assertIn('watch-only', messages)
        self.assertIn('looks like a credential', messages)
        self.assertIsNone(self.store.instrument('NEW1'))
        self.assertFalse(extras.validate_import(self.store, {'hello': 1})['ok'])

    def test_backup_rotation_keeps_n_newest_and_touches_nothing_else(self):
        folder = self.root / 'backups'
        folder.mkdir()
        (folder / 'notes.txt').write_text('mine')
        (folder / 'folio-2020-01-01.sqlite3.partial').write_text('x')
        days = [dt.datetime(2026, 12, d, 12, tzinfo=UTC) for d in (1, 2, 3, 4)]
        made = [extras.rotate_backup(self.store, folder, 2, day) for day in days]
        self.assertTrue(all(made))
        self.assertIsNone(extras.rotate_backup(self.store, folder, 2, days[-1]))  # already done today
        self.assertEqual(sorted(p.name for p in folder.glob('folio-*.sqlite3')), ['folio-2026-12-03.sqlite3', 'folio-2026-12-04.sqlite3'])
        self.assertTrue((folder / 'notes.txt').exists() and (folder / 'folio-2020-01-01.sqlite3.partial').exists())
        self.assertTrue(Store.verify_backup(folder / 'folio-2026-12-04.sqlite3')['ok'])

    def test_auto_backup_is_off_unless_asked(self):
        self.assertEqual(extras.auto_backup_keep({}), 0)
        self.assertEqual(extras.auto_backup_keep({'FOLIO_AUTO_BACKUP_KEEP': '7'}), 7)
        for bad in ('0', '61', '-1', 'x', '2.5', '²'):
            self.assertEqual(extras.auto_backup_keep({'FOLIO_AUTO_BACKUP_KEEP': bad}), 0)

    def test_state_etag_ignores_clock_fields_but_not_content(self):
        a = {'server_time': 'a', 'sources': [{'id': 1, 'last_success_age_seconds': 5}], 'n': 1}
        b = {'server_time': 'b', 'sources': [{'id': 1, 'last_success_age_seconds': 99}], 'n': 1}
        self.assertEqual(extras.state_etag(a), extras.state_etag(b))
        self.assertNotEqual(extras.state_etag(a), extras.state_etag({**a, 'n': 2}))
        self.assertTrue(extras.etag_matches('"x", W/' + extras.state_etag(a), extras.state_etag(b)))
        self.assertFalse(extras.etag_matches(None, '"x"'))

    def test_route_label_never_includes_tickers_ids_or_queries(self):
        self.assertEqual(extras.route_label('GET', '/api/history/NVDA'), 'GET /api/history')
        self.assertEqual(extras.route_label('POST', '/api/positions'), 'POST /api/positions')
        self.assertEqual(extras.slow_threshold_ms({}), 1000)
        self.assertEqual(extras.slow_threshold_ms({'FOLIO_SLOW_REQUEST_MS': '250'}), 250)
        self.assertEqual(extras.slow_threshold_ms({'FOLIO_SLOW_REQUEST_MS': 'x'}), 1000)

    def test_error_codes(self):
        self.assertEqual([extras.error_code(s) for s in (400, 401, 404, 429, 500, 502)],
                         ['bad_request', 'unauthorized', 'not_found', 'rate_limited', 'server_error', 'server_error'])


class PushDetection(unittest.TestCase):
    def test_missing_package_gives_a_reason(self):
        with tempfile.TemporaryDirectory() as d, patch.dict('sys.modules', {'pywebpush': None}):
            service = PushService(Store(Path(d) / 'f.sqlite3'), d)
            self.assertFalse(service.available)
            self.assertIn('pywebpush', service.reason)

    def test_a_broken_key_file_disables_push_instead_of_stopping_the_service(self):
        fake = types.SimpleNamespace(webpush=lambda **k: None)
        with tempfile.TemporaryDirectory() as d, patch.dict('sys.modules', {'pywebpush': fake}):
            (Path(d) / 'vapid-private.pem').write_text('not a key')
            service = PushService(Store(Path(d) / 'f.sqlite3'), d)
            self.assertFalse(service.available)
            self.assertIn('could not start', service.reason)


class SessionDetail(unittest.TestCase):
    class Calendar:
        def __init__(self, session_close):
            self.close = session_close

        def is_session(self, day):
            return True

        def session_close(self, day):
            return self.close

    def status(self, state, open_at, close_at, date='2026-12-03'):
        return {'exchange': 'XNYS', 'state': state, 'checked_at': None, 'session_date': date, 'open_at': open_at.isoformat(), 'close_at': close_at.isoformat()}

    def test_phases_and_early_close(self):
        o = dt.datetime(2026, 12, 3, 14, 30, tzinfo=UTC)
        c = dt.datetime(2026, 12, 3, 21, 0, tzinfo=UTC)
        pre = session_detail(dt.datetime(2026, 12, 3, 10, 0, tzinfo=UTC), self.status('pre_market', o, c))
        self.assertEqual((pre['phase'], pre['early_close']), ('pre_market', False))
        overnight = session_detail(dt.datetime(2026, 12, 3, 5, 0, tzinfo=UTC), self.status('pre_market', o, c))
        self.assertEqual(overnight['phase'], 'closed')
        self.assertEqual(session_detail(dt.datetime(2026, 12, 3, 15, 0, tzinfo=UTC), self.status('open', o, c))['phase'], 'open')
        half = dt.datetime(2026, 11, 27, 18, 0, tzinfo=UTC)  # 13:00 New York
        early = session_detail(dt.datetime(2026, 11, 27, 16, 0, tzinfo=UTC), self.status('open', dt.datetime(2026, 11, 27, 14, 30, tzinfo=UTC), half, '2026-11-27'))
        self.assertTrue(early['early_close'])

    def test_after_hours_uses_todays_own_close_and_ends_at_20_new_york(self):
        today_close = dt.datetime(2026, 12, 3, 21, 0, tzinfo=UTC)
        nxt = self.status('closed', dt.datetime(2026, 12, 4, 14, 30, tzinfo=UTC), dt.datetime(2026, 12, 4, 21, 0, tzinfo=UTC), '2026-12-04')
        cal = self.Calendar(today_close)
        after = session_detail(dt.datetime(2026, 12, 3, 22, 0, tzinfo=UTC), nxt, cal)
        self.assertEqual((after['phase'], after['next_open_at']), ('after_hours', nxt['open_at']))
        self.assertEqual(session_detail(dt.datetime(2026, 12, 4, 2, 0, tzinfo=UTC), nxt, cal)['phase'], 'closed')  # 21:00 New York

    def test_unavailable_calendar_is_not_guessed(self):
        out = session_detail(dt.datetime(2026, 12, 3, 22, 0, tzinfo=UTC),
                             {'exchange': 'XNYS', 'state': 'unavailable', 'checked_at': None, 'session_date': None, 'open_at': None, 'close_at': None})
        self.assertEqual((out['phase'], out['early_close']), ('unavailable', None))


class HttpExtras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = App(cls.tmp.name, network=False)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.app = cls.app
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_port
        _, _, body = raw_request(cls.port, b'POST /api/local-session HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}')
        cls.token = json.loads(body)['token']

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.app.close()
        cls.server.server_close()
        cls.tmp.cleanup()

    def get(self, path, extra=''):
        return raw_request(self.port, f'GET {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nAuthorization: Bearer {self.token}\r\n{extra}\r\n'.encode())

    def post(self, path, payload):
        body = json.dumps(payload).encode()
        return raw_request(self.port, (f'POST {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nAuthorization: Bearer {self.token}\r\nContent-Length: {len(body)}\r\n\r\n').encode() + body)

    def test_state_supports_conditional_get_and_gzip(self):
        status, headers, body = self.get('/api/state')
        self.assertIn('200', status)
        etag = headers['etag']
        self.assertNotIn('content-encoding', headers)
        full = json.loads(body)
        status, headers, body = self.get('/api/state', f'If-None-Match: {etag}\r\n')
        self.assertIn('304', status)
        self.assertEqual(body, b'')
        status, headers, body = self.get('/api/state', 'Accept-Encoding: gzip\r\n')
        self.assertEqual(headers['content-encoding'], 'gzip')
        self.assertEqual(json.loads(gzip.decompress(body))['groups'], full['groups'])
        self.post('/api/instruments', {'symbol': 'ZZETAG', 'name': 'Etag Co', 'groups': [], 'status': 'watching', 'verified': True})
        status, headers, _ = self.get('/api/state', f'If-None-Match: {etag}\r\n')
        self.assertIn('200', status)
        self.assertNotEqual(headers['etag'], etag)

    def test_errors_carry_a_code_and_small_replies_are_not_compressed(self):
        status, headers, body = self.get('/api/nope', 'Accept-Encoding: gzip\r\n')
        self.assertIn('404', status)
        self.assertNotIn('content-encoding', headers)
        self.assertEqual(json.loads(body)['code'], 'not_found')
        _, _, body = raw_request(self.port, b'GET /api/state HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n')
        self.assertEqual(json.loads(body), {'error': 'Sign in to your monitor', 'code': 'unauthorized'})

    def test_capabilities_explain_every_missing_piece(self):
        _, _, body = self.get('/api/capabilities')
        caps = json.loads(body)
        for name in ('push', 'article_extraction', 'pdf_text', 'market_calendar', 'local_ai'):
            feature = caps['features'][name]
            self.assertEqual(feature['available'], feature['reason'] is None, name)
        self.assertTrue(caps['auto_backup']['enabled'])  # start-up snapshots always run
        self.assertIn('each time the service starts', caps['auto_backup']['reason'])
        self.assertEqual(len(extras.startup_lines(caps)), len(caps['features']) + 1)

    def test_holding_removal_undo_and_import_check_over_http(self):
        self.post('/api/instruments', {'symbol': 'ZZUNDO', 'name': 'Undo Co', 'groups': [], 'status': 'watching', 'verified': True})
        self.post('/api/positions', {'symbol': 'ZZUNDO', 'quantity': 4, 'avg_cost': 2})
        self.post('/api/positions', {'symbol': 'ZZUNDO', 'quantity': 0, 'avg_cost': 0})
        removed = json.loads(self.get('/api/positions/removed')[2])['removed']
        self.assertEqual([r['symbol'] for r in removed], ['ZZUNDO'])
        status, _, body = self.post('/api/positions/restore', {'symbol': 'ZZUNDO'})
        self.assertEqual(json.loads(body)['result']['quantity'], 4)
        status, _, body = self.post('/api/positions/restore', {'symbol': 'ZZUNDO'})
        self.assertIn('400', status)
        status, headers, body = self.get('/api/export/full')
        exported = json.loads(body)
        self.assertIn('attachment', headers['content-disposition'])
        self.assertIn('ZZUNDO', [p['symbol'] for p in exported['positions']])
        _, _, body = self.post('/api/import/validate', exported)
        self.assertTrue(json.loads(body)['result']['ok'])
        _, _, body = self.get('/api/health/details')
        self.assertEqual(json.loads(body)['pragmas']['synchronous'], 'NORMAL')

    def test_market_session_endpoint_answers_even_without_the_calendar_package(self):
        status, _, body = self.get('/api/market/session')
        self.assertIn('200', status)
        self.assertIn(json.loads(body)['phase'], ('open', 'pre_market', 'after_hours', 'closed', 'unavailable'))


if __name__ == '__main__':
    unittest.main()
