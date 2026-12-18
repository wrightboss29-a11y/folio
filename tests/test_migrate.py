import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from backend import extras, migrate
from backend.store import Store


def mk(root, name):
    return Store(Path(root) / name / 'folio.sqlite3')


def populate(s):
    s.save_instrument({'symbol': 'AAPL', 'name': 'Apple', 'groups': ['Core'], 'status': 'watching', 'verified': True, 'cik': '320193'})
    s.save_instrument({'symbol': 'OLD', 'name': 'Old Co', 'groups': ['Past'], 'status': 'sold', 'verified': True})
    s.save_instrument({'symbol': 'MAYBE', 'name': 'Maybe', 'groups': [], 'status': 'unverified', 'verified': False})
    s.save_position({'symbol': 'AAPL', 'quantity': 3, 'avg_cost': 100})
    s.save_rule({'id': 'r1', 'kind': 'price_above', 'target_type': 'symbol', 'target': 'AAPL', 'threshold': 250, 'enabled': True})
    with s.db() as c:
        c.execute('INSERT INTO feeds VALUES(?,?,?,?,?)', ('f1', 'AAPL', 'https://example.com/feed.xml', 'Example', 1))
    s.update_settings({'quiet_start': '21:00'})
    migrate.put_presets(s, {'folio-layout': '{"a":1}'})


class MigrateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src, self.dst = mk(self.tmp.name, 'a'), mk(self.tmp.name, 'b')
        populate(self.src)

    def test_muted_companies_travel_and_an_import_never_unmutes(self):
        with self.src.db() as c:
            c.execute("INSERT INTO alert_mutes(symbol,created_at) VALUES('AAPL','2026-01-01T00:00:00+00:00')")
        export = json.loads(json.dumps(extras.full_export(self.src)))
        self.assertEqual(export['alert_mutes'], ['AAPL'])
        export['alert_mutes'] += ['aapl', 'NOPE']
        dry = migrate.apply_export(self.dst, export, dry_run=True)
        self.assertEqual(dry['applied']['alert_mutes'], 1)
        self.assertEqual(self.dst.rows('SELECT * FROM alert_mutes'), [])  # a preview writes nothing
        r = migrate.apply_export(self.dst, export, dry_run=False)
        self.assertEqual(r['applied']['alert_mutes'], 1)
        self.assertIn({'section': 'alert_mutes', 'symbol': 'NOPE', 'reason': 'muted ticker not on this monitor'}, r['skipped'])
        self.assertEqual([m['symbol'] for m in self.dst.rows('SELECT symbol FROM alert_mutes')], ['AAPL'])
        export['alert_mutes'] = []
        migrate.apply_export(self.dst, export, dry_run=False)
        self.assertEqual(len(self.dst.rows('SELECT * FROM alert_mutes')), 1)
        with self.assertRaises(migrate.ImportProblems):
            migrate.apply_export(self.dst, {**export, 'alert_mutes': 'AAPL'}, dry_run=True)

    def test_round_trip_and_idempotent(self):
        export = json.loads(json.dumps(extras.full_export(self.src)))
        self.assertEqual({i['symbol'] for i in export['instruments']} >= {'AAPL', 'OLD', 'MAYBE'}, True)
        self.assertEqual(export['ui_presets'], {'folio-layout': '{"a":1}'})
        r = migrate.apply_export(self.dst, export, dry_run=False)
        self.assertGreaterEqual(r['applied']['instruments'], 3)
        self.assertEqual(r['applied']['positions'], 1)
        self.assertEqual(r['applied']['feeds'], 1)
        self.assertEqual(r['applied']['ui_presets'], 1)
        self.assertEqual(self.dst.instrument('OLD')['status'], 'sold')
        self.assertEqual(self.dst.instrument('AAPL')['cik'], '0000320193')
        self.assertEqual(self.dst.rows('SELECT quantity FROM positions')[0]['quantity'], 3)
        self.assertEqual(self.dst.settings()['quiet_start'], '21:00')
        self.assertEqual(migrate.get_presets(self.dst), {'folio-layout': '{"a":1}'})
        self.assertEqual(len([x for x in self.dst.rows('SELECT * FROM rules') if x['kind'] == 'price_above']), 1)
        again = migrate.apply_export(self.dst, export, dry_run=False)  # never duplicates
        self.assertEqual((again['applied']['rules'], again['applied']['feeds']), (0, 0))
        self.assertEqual(len(self.dst.rows('SELECT * FROM feeds WHERE url=?', ('https://example.com/feed.xml',))), 1)

    def test_imported_holding_keeps_the_activity_ledger_in_step(self):
        export = json.loads(json.dumps(extras.full_export(self.src)))
        migrate.apply_export(self.dst, export, dry_run=False)
        self.assertEqual(self.dst.reconcile_portfolio_activity()['issue_count'], 0)  # ledger matches the imported holding
        self.dst.post_portfolio_trade({'symbol': 'AAPL', 'side': 'buy', 'quantity': 2, 'unit_price': 100, 'fees': 0,
                                       'occurred_at': datetime.now(timezone.utc).isoformat(), 'request_id': 'import-then-trade-0001'})
        self.assertEqual(self.dst.rows('SELECT quantity FROM positions WHERE symbol=?', ('AAPL',))[0]['quantity'], 5)
        self.assertEqual(self.dst.reconcile_portfolio_activity()['issue_count'], 0)

    def test_dry_run_writes_nothing(self):
        export = extras.full_export(self.src)
        before = self.dst.instruments()
        r = migrate.apply_export(self.dst, export)
        self.assertTrue(r['dry_run'])
        self.assertGreaterEqual(r['applied']['instruments'], 3)
        self.assertEqual(self.dst.instruments(), before)
        self.assertIsNone(self.dst.instrument('OLD'))
        self.assertEqual(migrate.get_presets(self.dst), {})

    def test_bad_record_writes_nothing(self):
        export = extras.full_export(self.src)
        export['rules'].append({'id': 'bad', 'kind': 'price_above', 'target_type': 'all', 'target': '', 'threshold': -5})
        with self.assertRaises(migrate.ImportProblems):
            migrate.apply_export(self.dst, export, dry_run=False)
        self.assertIsNone(self.dst.instrument('OLD'))
        export = extras.full_export(self.src)
        export['ui_presets'] = {'bad key': 'x'}
        with self.assertRaises(migrate.ImportProblems):
            migrate.apply_export(self.dst, export, dry_run=False)
        self.assertIsNone(self.dst.instrument('OLD'))

    def test_merge_rules(self):
        export = extras.full_export(self.src)
        # local verified instrument kept; local unverified seed row replaced; local position kept
        self.dst.save_instrument({'symbol': 'AAPL', 'name': 'Local Apple', 'groups': ['X'], 'verified': True})
        self.dst.save_position({'symbol': 'AAPL', 'quantity': 9, 'avg_cost': 1})
        self.dst.save_instrument({'symbol': 'MAYBE', 'name': 'Seed', 'groups': [], 'status': 'unverified', 'verified': False})
        r = migrate.apply_export(self.dst, export, dry_run=False)
        self.assertIn({'section': 'instruments', 'symbol': 'AAPL', 'reason': 'local record kept'}, r['skipped'])
        self.assertEqual(self.dst.instrument('AAPL')['name'], 'Local Apple')
        self.assertEqual(self.dst.rows('SELECT quantity FROM positions')[0]['quantity'], 9)
        self.assertEqual(self.dst.instrument('MAYBE')['name'], 'Maybe')
        # overwrite_positions needs the instrument kept but position replaced
        r = migrate.apply_export(self.dst, export, dry_run=False, overwrite_positions=True)
        self.assertEqual(r['applied']['positions'], 1)
        self.assertEqual(self.dst.rows('SELECT quantity FROM positions')[0]['quantity'], 3)
        self.assertEqual(len(self.dst.rows('SELECT * FROM position_archive')), 1)

    def test_imported_choice_replaces_untouched_bollinger_seed_rules(self):
        with self.src.db() as c:c.execute("UPDATE rules SET enabled=0 WHERE id IN ('wright:bb_upper_cross','wright:bb_lower_cross')")
        migrate.apply_export(self.dst, extras.full_export(self.src), dry_run=False)
        for rid in ('wright:bb_upper_cross', 'wright:bb_lower_cross'):
            self.assertEqual(self.dst.rows("SELECT enabled FROM rules WHERE id=?", (rid,))[0]['enabled'], 0)

    def test_imported_choice_replaces_untouched_seed_rule(self):
        with self.src.db() as c:c.execute("UPDATE rules SET enabled=0 WHERE id='macro'")
        r = migrate.apply_export(self.dst, extras.full_export(self.src), dry_run=False)
        self.assertEqual(self.dst.rows("SELECT enabled FROM rules WHERE id='macro'")[0]['enabled'], 0)
        self.assertEqual(self.dst.rows("SELECT enabled FROM rules WHERE id='filing'")[0]['enabled'], 1)
        self.assertNotIn({'section': 'rules', 'symbol': None, 'reason': 'rule already present'}, [x for x in r['skipped'] if x.get('symbol') == 'macro'])

    def test_device_only_presets_are_not_stored_or_served(self):
        migrate.put_presets(self.dst, {'folio-ticker-notes-v1': '{"AAPL":"private"}', 'folio-theme': 'dark'})
        with self.dst.db() as c:c.execute("INSERT INTO ui_presets VALUES('folio-market-pinned-v1','[\"AAPL\"]','2026-01-01')")  # what an older build stored
        self.assertEqual(migrate.get_presets(self.dst), {'folio-theme': 'dark'})
        self.assertNotIn('folio-market-pinned-v1', extras.full_export(self.dst)['ui_presets'])

    def test_secrets_never_exported_or_imported(self):
        with self.src.db() as c:
            c.execute("INSERT INTO settings VALUES('alpaca_secret_key','\"s3cret\"')")
            c.execute("INSERT INTO sessions VALUES('h','2999-01-01')")
        text = json.dumps(extras.full_export(self.src))
        self.assertNotIn('s3cret', text)
        self.assertNotIn('token_hash', text)
        export = extras.full_export(self.src)
        export['settings']['alpaca_secret_key'] = 'x'
        export['settings']['not_a_setting'] = 1
        migrate.apply_export(self.dst, export, dry_run=False)
        self.assertFalse([r for r in self.dst.rows('SELECT key FROM settings') if r['key'] in ('alpaca_secret_key', 'not_a_setting')])
        self.assertEqual(self.dst.rows('SELECT * FROM sessions'), [])

    def test_presets_validation(self):
        s = self.dst
        self.assertEqual(migrate.put_presets(s, {'folio-a': 'x'}), 1)
        self.assertEqual(migrate.put_presets(s, {'folio-b': 'y'}), 1)
        self.assertEqual(migrate.get_presets(s), {'folio-a': 'x', 'folio-b': 'y'})  # upsert, no deletes
        for bad in ({'nope': 'x'}, {'folio-api-token': 'x'}, {'folio-a': 'x' * 20001}, {'folio-a': 5},
                    {f'folio-{n}': 'x' for n in range(101)}, {'folio-secret': 'x'}, {'folio-password': 'x'}):
            with self.assertRaises(ValueError):
                migrate.put_presets(s, bad)

    def old_db(self, name='old.sqlite3', full=False):
        p = Path(self.tmp.name) / name
        c = sqlite3.connect(p)
        c.executescript('''CREATE TABLE instruments(symbol TEXT PRIMARY KEY,name TEXT,groups_json TEXT,status TEXT);
            CREATE TABLE positions(symbol TEXT PRIMARY KEY,quantity REAL,avg_cost REAL);
            CREATE TABLE sessions(token_hash TEXT);
            INSERT INTO instruments VALUES('MSFT','Microsoft','["Core"]','watching');
            INSERT INTO instruments VALUES('GONE','Gone','[]','sold');
            INSERT INTO positions VALUES('MSFT',2,50);''')
        c.commit()
        c.close()
        return p

    def test_old_database_import_is_read_only_and_tolerant(self):
        p = self.old_db()
        before = p.read_bytes()
        r = migrate.apply_database(self.dst, p, dry_run=True)
        self.assertEqual(r['applied']['instruments'], 2)
        self.assertTrue(any('verified' in x['reason'] for x in r['skipped']))
        self.assertIsNone(self.dst.instrument('GONE'))
        # old schema has no verified column: imported unverified, so the holding is skipped, not a crash
        r = migrate.apply_database(self.dst, p, dry_run=False)
        self.assertEqual(self.dst.instrument('GONE')['status'], 'sold')
        self.assertEqual(r['applied']['positions'], 0)
        self.assertEqual(p.read_bytes(), before)

    def test_refuses_live_and_non_database_paths(self):
        for bad in (self.dst.path, Path(self.tmp.name) / 'missing.sqlite3', Path(self.tmp.name), self.tmp.name + '/x.txt'):
            with self.assertRaises(ValueError):
                migrate.apply_database(self.dst, bad)
        notdb = Path(self.tmp.name) / 'junk.db'
        notdb.write_text('hello world, not sqlite' * 10)
        with self.assertRaises(ValueError):
            migrate.apply_database(self.dst, notdb)
        other = Path(self.tmp.name) / 'other.sqlite3'
        sqlite3.connect(other).execute('CREATE TABLE t(a)').connection.close()
        with self.assertRaises(ValueError):
            migrate.apply_database(self.dst, other)


if __name__ == '__main__':
    unittest.main()


class HardeningCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dst = mk(self.tmp.name, 'dst')

    def export_with(self, **extra):
        base = {'format': 'folio-export', 'version': 1, 'instruments': [{'symbol': 'AAPL', 'name': 'Apple', 'groups': [], 'status': 'watching', 'verified': True}],
                'positions': [], 'rules': [], 'feeds': [], 'settings': {}, 'ui_presets': {}}
        base.update(extra)
        return base

    def test_presets_that_steer_requests_or_look_secret_are_refused(self):
        for key in ('folio-server', 'folio-session', 'folio-api-url', 'folio-auth-state', 'folio-credential-x', 'folio-x\n'):
            with self.assertRaises(ValueError, msg=key):
                migrate.check_presets({key: 'https://evil.example'})
        self.assertEqual(migrate.check_presets({'folio-theme': 'light'}), {'folio-theme': 'light'})

    def test_feeds_to_private_or_plain_http_addresses_are_skipped(self):
        feeds = [{'symbol': 'AAPL', 'url': u, 'label': 'x', 'enabled': 1} for u in
                 ('http://169.254.169.254/latest', 'https://127.0.0.1:443/api', 'https://localhost/x', 'https://news.example.com/rss.xml')]
        result = migrate.apply_export(self.dst, self.export_with(feeds=feeds), dry_run=False)
        self.assertEqual(result['applied']['feeds'], 1)
        urls = [r['url'] for r in self.dst.rows('SELECT url FROM feeds')]
        self.assertEqual(urls, ['https://news.example.com/rss.xml'])
        self.assertEqual(len([s for s in result['skipped'] if s['section'] == 'feeds']), 3)

    def test_database_path_with_uri_characters_opens_only_that_file(self):
        folder = Path(self.tmp.name) / 'odd#name?x=1'
        folder.mkdir()
        old = Store(folder / 'folio.sqlite3')
        old.save_instrument({'symbol': 'ZZ', 'name': 'Zed', 'groups': [], 'status': 'watching', 'verified': True})
        result = migrate.apply_database(self.dst, str(folder / 'folio.sqlite3'), dry_run=True)
        self.assertGreaterEqual(result['applied']['instruments'], 1)
