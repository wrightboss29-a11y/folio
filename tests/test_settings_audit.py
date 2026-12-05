import datetime as dt
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend import insights, rounds
from backend.server import App, Handler
from backend.store import Store


class SettingsAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 't.sqlite3')

    def test_quiet_hours_reject_non_ascii_digits(self):
        for bad in ('２２:００', '٢٢:٠٠'):
            with self.assertRaises(ValueError, msg=bad):
                self.s.update_settings({'quiet_start': bad})
        self.s.update_settings({'quiet_start': '21:30'})
        self.assertEqual(self.s.settings()['quiet_start'], '21:30')

    def test_sec_identity_must_be_header_safe(self):
        for bad in ('山田 a@b.com', 'a@b.com\x00', 'a@b.com\tx'):
            with self.assertRaises(ValueError, msg=bad):
                self.s.update_settings({'sec_user_agent': bad})
        self.s.update_settings({'sec_user_agent': 'José Núñez j@example.com'})
        self.assertEqual(self.s.settings()['sec_user_agent'], 'José Núñez j@example.com')

    def test_search_matches_non_ascii_letters_in_any_case(self):
        self.s.save_instrument({'symbol': 'NSRGY', 'name': 'Nestlé', 'groups': [], 'status': 'watching'})
        for q in ('NESTLÉ', 'nestlé', 'Nestlé'):
            self.assertEqual([t['symbol'] for t in insights.search(self.s, 'q=' + q + '&scope=tickers')['tickers']], ['NSRGY'], q)
        self.assertEqual(insights.search(self.s, 'q=100%25&scope=tickers')['tickers'], [])  # '%' is a literal, not a wildcard

    def test_daily_backup_ignores_future_dated_files_when_pruning(self):
        store = self.s
        folder = Path(self.tmp.name, 'backups')
        folder.mkdir()
        future = folder / 'folio-29990101.sqlite3'
        future.write_bytes(b'x')
        for n in range(1, 10):
            rounds.daily_backup(self.tmp.name, store, today=dt.date(2026, 12, n))
        names = sorted(p.name for p in folder.iterdir())
        self.assertIn(future.name, names)
        self.assertEqual(sum(n.startswith('folio-2026') for n in names), 7)
        self.assertIn('folio-20261209.sqlite3', names)

    def test_import_that_changes_the_price_feed_clears_cached_quotes(self):
        app = App(self.tmp.name + '-app', network=False)
        self.addCleanup(app.close)
        with app.store.db() as c:
            c.execute("INSERT INTO live_quotes(symbol,close,timestamp,feed,updated_at) VALUES('AAPL',1.0,'t','iex','t')")
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.app = app
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(path, payload, token=None):
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            h = {'Host': 'localhost', 'Content-Type': 'application/json'}
            if token:
                h['Authorization'] = 'Bearer ' + token
            conn.request('POST', path, json.dumps(payload).encode(), h)
            r = conn.getresponse()
            return r.status, json.loads(r.read())

        token = post('/api/local-session', {})[1]['token']
        self.assertEqual(len(app.store.live_quotes()), 1)
        same = app.store.settings().get('alpaca_price_feed', 'iex')
        post('/api/import/apply', {'export': {'format': 'folio-export', 'version': 1, 'settings': {'alpaca_price_feed': same}}, 'dry_run': False}, token)
        self.assertEqual(len(app.store.live_quotes()), 1)  # same feed: quotes stay
        other = 'sip' if same != 'sip' else 'iex'
        status, _ = post('/api/import/apply', {'export': {'format': 'folio-export', 'version': 1, 'settings': {'alpaca_price_feed': other}}, 'dry_run': False}, token)
        self.assertEqual(status, 200)
        self.assertEqual(app.store.settings()['alpaca_price_feed'], other)
        self.assertEqual(app.store.live_quotes(), {})


if __name__ == '__main__':
    unittest.main()
