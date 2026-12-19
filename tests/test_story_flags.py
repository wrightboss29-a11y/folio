import datetime as dt
import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend.push import push_test_report
from backend.server import App, Handler
from backend.store import Store


class StoryFlagStoreTests(unittest.TestCase):
    def test_flags_set_clear_and_list(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Store(Path(folder) / 't.sqlite3')
            self.assertEqual(s.story_flags(), [])
            flag = s.set_story_flag('e1', read=True)
            self.assertEqual((flag['read'], flag['saved']), (True, False))
            flag = s.set_story_flag('e1', saved=True)  # omitted field unchanged
            self.assertEqual((flag['read'], flag['saved']), (True, True))
            flag = s.set_story_flag('e1', read=False)
            self.assertEqual((flag['read'], flag['saved']), (False, True))
            s.set_story_flag('e2', read=True)
            s.set_story_flag('e3', saved=False)  # nothing true: not listed
            self.assertEqual({f['story_id'] for f in s.story_flags()}, {'e1', 'e2'})
            self.assertEqual(len(s.story_flags(1)), 1)

    def test_read_many_and_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Store(Path(folder) / 't.sqlite3')
            self.assertEqual(s.mark_stories_read(['a', 'b', 'a']), 2)
            self.assertTrue(all(f['read'] for f in s.story_flags()))
            for bad in ('x', ['a'] * 501, [''], [5], ['x' * 201]):
                with self.assertRaises(ValueError):
                    s.mark_stories_read(bad)
            for args in (('', True, None), (None, True, None), ('x' * 201, True, None), ('a', 'yes', None), ('a', None, 1)):
                with self.assertRaises(ValueError):
                    s.set_story_flag(*args)
            for limit in (0, 2001, '5'):
                with self.assertRaises(ValueError):
                    s.story_flags(limit)

    def test_table_is_added_to_an_existing_database_without_touching_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 't.sqlite3'
            Store(path)
            with sqlite3.connect(path) as c:
                c.execute('DROP TABLE story_flags')
                c.execute("INSERT INTO settings VALUES('probe','1')")
            Store(path)
            with sqlite3.connect(path) as c:
                self.assertEqual(c.execute("SELECT value FROM settings WHERE key='probe'").fetchone()[0], '1')
                self.assertEqual(c.execute('SELECT COUNT(*) FROM story_flags').fetchone()[0], 0)


class AlertUnsnoozeTests(unittest.TestCase):
    def test_unsnooze_clears_only_the_snooze(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Store(Path(folder) / 't.sqlite3')
            s.create_alert('a1', None, 'NVDA', 'company', 't', 'b', None)
            s.mark_alert('a1', 'snooze', 168)
            self.assertIsNotNone(s.rows('SELECT snoozed_until FROM alerts')[0]['snoozed_until'])
            s.mark_alert('a1', 'unsnooze')
            row = s.rows('SELECT read_at,snoozed_until FROM alerts')[0]
            self.assertEqual((row['read_at'], row['snoozed_until']), (None, None))


class PushTestReportTests(unittest.TestCase):
    base = {'push_enabled': True, 'quiet_enabled': False, 'timezone': 'America/New_York', 'quiet_start': '22:00', 'quiet_end': '07:00'}

    def test_never_claims_delivery_and_names_every_blocker(self):
        ok = push_test_report(self.base, True, 1)
        self.assertEqual((ok['queued'], ok['delivered'], ok['blockers']), (True, False, []))
        bad = push_test_report({**self.base, 'push_enabled': False}, False, 0)
        self.assertEqual(len(bad['blockers']), 3)
        quiet = push_test_report({**self.base, 'quiet_enabled': True}, True, 2, dt.datetime(2026, 1, 6, 5, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(len(quiet['blockers']), 1)


class StoryFlagApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = App(cls.tmp.name, network=False)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.app = cls.app
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_port
        cls.token = cls.call('POST', '/api/local-session', {}, token=None)[1]['token']

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.app.close()
        cls.server.server_close()
        cls.tmp.cleanup()

    @classmethod
    def call(cls, method, path, payload=None, token=True):
        token = cls.token if token is True else token
        headers = {'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})}
        conn = http.client.HTTPConnection('127.0.0.1', cls.port, timeout=5)
        conn.request(method, path, json.dumps(payload) if payload is not None else None, headers)
        response = conn.getresponse()
        body = json.loads(response.read())
        conn.close()
        return response.status, body

    def test_api_contract(self):
        self.assertEqual(self.call('GET', '/api/stories/flags', token=None)[0], 401)
        self.assertEqual(self.call('POST', '/api/stories/flag', {'story_id': 'x', 'read': True}, token=None)[0], 401)
        code, body = self.call('POST', '/api/stories/flag', {'story_id': 'api-1', 'saved': True})
        self.assertEqual(code, 200)
        self.assertEqual((body['story_id'], body['read'], body['saved']), ('api-1', False, True))
        self.assertEqual(body['result']['story_id'], 'api-1')
        self.assertEqual(self.call('POST', '/api/stories/flag', {'story_id': 5})[0], 400)
        self.assertEqual(self.call('POST', '/api/stories/flag', {'story_id': 'x', 'read': 'yes'})[0], 400)
        code, body = self.call('POST', '/api/stories/flags/read-many', {'story_ids': ['api-2', 'api-3']})
        self.assertEqual((code, body['result']), (200, 2))
        self.assertEqual(self.call('POST', '/api/stories/flags/read-many', {'story_ids': 'x'})[0], 400)
        flags = {f['story_id']: f for f in self.call('GET', '/api/stories/flags')[1]['flags']}
        self.assertTrue(flags['api-2']['read'] and flags['api-1']['saved'])
        self.assertEqual(len(self.call('GET', '/api/stories/flags?limit=1')[1]['flags']), 1)
        self.assertEqual(self.call('GET', '/api/stories/flags?limit=0')[0], 400)
        self.assertEqual(self.call('GET', '/api/stories/flags?limit=abc')[0], 400)


if __name__ == '__main__':
    unittest.main()
