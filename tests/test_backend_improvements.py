import datetime as dt
import hashlib
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from backend import extras, migrate
from backend.store import Store


def mk(root, name='a'):
    return Store(Path(root) / name / 'folio.sqlite3')


def export_with(**extra):
    base = {'format': 'folio-export', 'version': 1, 'instruments': [{'symbol': 'AAPL', 'name': 'Apple', 'groups': [], 'status': 'watching', 'verified': True}],
            'positions': [], 'rules': [], 'feeds': [], 'settings': {}, 'ui_presets': {}}
    base.update(extra)
    return base


class StoreImprovements(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = mk(self.tmp.name)
        self.s.save_instrument({'symbol': 'AAPL', 'name': 'Apple', 'groups': ['Core'], 'status': 'watching', 'verified': True})
        self.s.save_instrument({'symbol': 'MSFT', 'name': 'Microsoft', 'groups': [], 'status': 'watching', 'verified': True})

    def test_instrument_lookup_matches_the_list_row(self):
        listed = next(i for i in self.s.instruments() if i['symbol'] == 'AAPL')
        self.assertEqual(self.s.instrument('AAPL'), listed)
        self.assertIsNone(self.s.instrument('NOPE'))
        self.assertIsNone(self.s.instrument(['AAPL']))

    def test_two_simultaneous_restores_apply_once(self):
        self.s.save_position({'symbol': 'AAPL', 'quantity': 5, 'avg_cost': 10})
        self.s.save_position({'symbol': 'AAPL', 'quantity': 0, 'avg_cost': 0})
        results = []

        def restore():
            try:
                results.append(self.s.restore_position('AAPL'))
            except ValueError as e:
                results.append(e)
        threads = [threading.Thread(target=restore) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sum(isinstance(r, dict) for r in results), 1)
        self.assertEqual(self.s.rows('SELECT quantity FROM positions WHERE symbol=?', ('AAPL',))[0]['quantity'], 5)

    def test_portfolio_reports_the_oldest_price_used(self):
        self.s.save_position({'symbol': 'AAPL', 'quantity': 1, 'avg_cost': 10})
        self.s.save_position({'symbol': 'MSFT', 'quantity': 1, 'avg_cost': 10})
        self.s.put_bars('AAPL', [{'date': '2026-03-03', 'close': 11, 'volume': 1}])
        self.s.put_bars('MSFT', [{'date': '2026-03-02', 'close': 12, 'volume': 1}])
        self.assertEqual(self.s.snapshot()['portfolio']['oldest_price_at'], '2026-03-02')
        self.assertEqual(self.s.snapshot()['portfolio']['newest_price_at'], '2026-03-03')

    def test_portfolio_without_prices_has_no_oldest_price(self):
        self.assertIsNone(self.s.snapshot()['portfolio']['oldest_price_at'])

    def test_since_returns_only_newer_alerts_and_events(self):
        self.s.create_alert('a1', None, 'AAPL', 'macro', 'First', '', 'https://example.com')
        marker = self.s.rows('SELECT created_at FROM alerts WHERE id=?', ('a1',))[0]['created_at']
        self.s.create_alert('a2', None, 'AAPL', 'macro', 'Second', '', 'https://example.com')
        page = self.s.alerts_page(50, since=marker)
        self.assertEqual([a['id'] for a in page['alerts']], ['a2'])
        # Z and +00:00 spellings of the same instant mean the same thing.
        self.assertEqual([a['id'] for a in self.s.alerts_page(50, since=marker.replace('+00:00', 'Z'))['alerts']], ['a2'])
        with self.assertRaises(ValueError):
            self.s.alerts_page(50, since='yesterday')
        self.assertEqual(self.s.events_page(50, since='2999-01-01T00:00:00Z')['events'], [])

    def test_cooldown_holds_back_repeats_for_the_same_ticker_and_kind(self):
        with self.s.db() as c:
            c.execute('INSERT INTO alert_cooldowns VALUES(?,?,?)', ('price_above', 6, 'x'))
        self.s.create_alert('x1', None, 'AAPL', 'price_above', 'one', '', 'u')
        self.s.create_alert('x2', None, 'AAPL', 'price_above', 'two', '', 'u')
        self.s.create_alert('x3', None, 'MSFT', 'price_above', 'other ticker', '', 'u')
        self.s.create_alert('x4', None, 'AAPL', 'price_below', 'other kind', '', 'u')
        self.assertEqual(sorted(r['id'] for r in self.s.rows('SELECT id FROM alerts')), ['x1', 'x3', 'x4'])


class ImportImprovements(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dst = mk(self.tmp.name, 'dst')

    def test_null_symbol_is_an_error_not_the_ticker_none(self):
        report = extras.validate_import(self.dst, export_with(instruments=[{'symbol': None, 'name': 'Ghost', 'groups': [], 'status': 'watching', 'verified': True}]))
        self.assertFalse(report['ok'])
        self.assertEqual(report['errors'][0]['message'], 'Invalid ticker.')

    def test_feed_id_collision_is_skipped_and_not_counted(self):
        url = 'https://news.example.com/rss.xml'
        collide = hashlib.sha256(('AAPL' + url).encode()).hexdigest()[:20]
        self.dst.save_instrument({'symbol': 'AAPL', 'name': 'Apple', 'groups': [], 'status': 'watching', 'verified': True})
        with self.dst.db() as c:
            c.execute('INSERT INTO feeds VALUES(?,?,?,?,?)', (collide, 'AAPL', 'https://other.example.com/x.xml', 'Other', 1))
        result = migrate.apply_export(self.dst, export_with(feeds=[{'symbol': 'AAPL', 'url': url, 'label': 'x', 'enabled': 1}]), dry_run=False)
        self.assertEqual(result['applied']['feeds'], 0)
        self.assertIn('feed id already present', [s['reason'] for s in result['skipped']])
        self.assertEqual(len(self.dst.rows('SELECT * FROM feeds')), 1)

    def test_changed_notification_and_contact_settings_are_listed_as_warnings(self):
        result = migrate.apply_export(self.dst, export_with(settings={'push_enabled': True, 'sec_user_agent': 'someone@example.com'}))
        text = ' '.join(result['warnings'])
        self.assertIn('notifications', text)
        self.assertIn('SEC contact', text)
        self.assertEqual(self.dst.settings()['push_enabled'], False)  # dry run changed nothing
        quiet = migrate.apply_export(self.dst, export_with(settings={'push_enabled': False}))
        self.assertEqual(quiet['warnings'], [])

    def test_old_database_rows_without_a_ticker_are_skipped_with_a_note(self):
        path = Path(self.tmp.name) / 'old.sqlite3'
        db = sqlite3.connect(path)
        db.executescript('CREATE TABLE instruments(symbol TEXT,name TEXT,groups_json TEXT,status TEXT,verified INTEGER,cik TEXT);'
                         'CREATE TABLE positions(symbol TEXT,quantity REAL,avg_cost REAL,updated_at TEXT);'
                         "INSERT INTO instruments VALUES(NULL,'Ghost','[]','watching',1,NULL);"
                         "INSERT INTO instruments VALUES('IBM','IBM Corp','[]','watching',0,NULL);"
                         'INSERT INTO positions VALUES(NULL,1,1,NULL);')
        db.commit()
        db.close()
        result = migrate.apply_database(self.dst, str(path), dry_run=False)
        self.assertEqual(result['applied']['instruments'], 1)
        self.assertTrue(any(n.get('reason') == 'row without a ticker skipped' for n in result['skipped']))
        self.assertIsNone(self.dst.instrument('NONE'))

    def test_apply_holds_the_store_lock(self):
        held = []
        original = self.dst.instruments

        def spy():
            held.append(self.dst.lock._is_owned())
            return original()
        self.dst.instruments = spy
        migrate.apply_export(self.dst, export_with())
        self.assertTrue(held and all(held))


class BackupPruning(unittest.TestCase):
    def test_future_dated_backup_does_not_push_out_real_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mk(tmp)
            folder = Path(tmp) / 'backups'
            folder.mkdir()
            for day in ('2026-01-01', '2026-01-02', '2026-01-03', '2099-01-01'):
                (folder / f'folio-{day}.sqlite3').write_bytes(b'x')
            moment = dt.datetime(2026, 1, 4, tzinfo=dt.timezone.utc)
            extras.rotate_backup(store, folder, 2, moment)
            names = sorted(p.name for p in folder.iterdir())
            self.assertEqual(names, ['folio-2026-01-03.sqlite3', 'folio-2026-01-04.sqlite3', 'folio-2099-01-01.sqlite3'])


if __name__ == '__main__':
    unittest.main()
