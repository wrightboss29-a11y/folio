import datetime as dt
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend import insights
from backend.server import App, Handler
from backend.store import Store


def make_store(root):
    s = Store(Path(root) / 'folio.sqlite3')
    s.save_instrument({'symbol': 'AAPL', 'name': 'Apple Inc', 'groups': ['Core'], 'status': 'watching', 'verified': True})
    s.save_instrument({'symbol': 'MSFT', 'name': 'Microsoft', 'groups': [], 'status': 'watching', 'verified': True})
    return s


class InsightsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = make_store(self.tmp.name)

    def test_notes_and_tags_round_trip_and_clear(self):
        insights.save_note(self.s, {'symbol': 'aapl', 'note': ' Watch services margin ', 'tags': ['Long-term', 'long-term', 'ai']})
        notes = insights.get_notes(self.s, '')['notes']
        self.assertEqual(notes[0]['note'], 'Watch services margin')
        self.assertEqual(notes[0]['tags'], ['long-term', 'ai'])  # case-insensitive duplicate dropped
        self.assertEqual(insights.get_notes(self.s, 'tag=AI')['notes'][0]['symbol'], 'AAPL')
        self.assertEqual(insights.get_notes(self.s, 'tag=other')['notes'], [])
        self.assertTrue(insights.save_note(self.s, {'symbol': 'AAPL', 'note': '', 'tags': []})['removed'])
        self.assertEqual(insights.get_notes(self.s, '')['notes'], [])

    def test_notes_reject_unknown_tickers_and_bad_shapes(self):
        for bad in ({'symbol': 'ZZZZ', 'note': 'x'}, {'symbol': 'AAPL', 'note': 5}, {'symbol': 'AAPL', 'tags': ['x'] * 11}, {'symbol': None}):
            with self.assertRaises(ValueError, msg=bad):
                insights.save_note(self.s, bad)

    def test_saved_searches_are_limited_and_listed_newest_first(self):
        first = insights.save_search(self.s, {'name': 'Apple news', 'query': 'apple'})
        insights.save_search(self.s, {'name': 'Filings', 'query': '10-K', 'scope': 'events'})
        listed = insights.get_saved_searches(self.s, '')['searches']
        self.assertEqual(len(listed), 2)
        self.assertIn(first, [x['id'] for x in listed])
        with self.assertRaises(ValueError):
            insights.save_search(self.s, {'name': 'x', 'query': 'y', 'scope': 'everything'})
        with self.s.db() as c:
            for n in range(48):
                c.execute('INSERT INTO saved_searches VALUES(?,?,?,?,?)', (f'f{n}', 'n', 'q', 'all', '2026-01-01'))
        with self.assertRaises(ValueError):
            insights.save_search(self.s, {'name': 'one too many', 'query': 'y'})

    def test_search_covers_tickers_notes_events_and_alerts_and_escapes_wildcards(self):
        insights.save_note(self.s, {'symbol': 'MSFT', 'note': 'cloud growth 100% of plan', 'tags': []})
        self.s.create_alert('a1', None, 'AAPL', 'macro', 'Apple margin alert', '', 'u')
        self.s.ingest_event({'id': 'e1', 'symbol': 'AAPL', 'kind': 'news', 'title': 'Apple unveils margin update', 'url': 'https://example.com/e1',
                             'published_at': '2026-01-01T00:00:00+00:00', 'occurs_at': None, 'source': 'T', 'summary': ''}, notify=False)
        r = insights.search(self.s, 'q=apple')
        self.assertEqual([t['symbol'] for t in r['tickers']], ['AAPL'])
        self.assertEqual([e['id'] for e in r['events']], ['e1'])
        self.assertEqual([a['id'] for a in r['alerts']], ['a1'])
        self.assertEqual(insights.search(self.s, 'q=100%25')['notes'][0]['symbol'], 'MSFT')
        self.assertEqual(insights.search(self.s, 'q=c%25n')['notes'], [])  # % is text, not a wildcard between "c" and "n"
        self.assertEqual(insights.search(self.s, 'q=c_o')['notes'], [])
        self.assertNotIn('events', insights.search(self.s, 'q=apple&scope=tickers'))
        with self.assertRaises(ValueError):
            insights.search(self.s, 'q=')

    def test_digest_counts_saved_alerts_per_local_day_and_kind(self):
        self.s.create_alert('a1', None, 'AAPL', 'macro', 't', '', 'u')
        self.s.create_alert('a2', None, 'AAPL', 'price_above', 't', '', 'u')
        self.s.mark_alert('a2', 'read')
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).isoformat()
        with self.s.db() as c:
            c.execute('INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)', ('old', None, 'AAPL', 'macro', 't', '', 'u', old, None, None))
        digest = insights.alert_digest(self.s, 'days=3')
        self.assertEqual(len(digest['days']), 3)
        self.assertEqual(digest['total'], 2)  # the 30-day-old alert is outside the window
        self.assertEqual(digest['by_kind'], {'macro': 1, 'price_above': 1})
        self.assertEqual(sum(d['unread'] for d in digest['days']), 1)
        self.assertEqual([d['total'] for d in digest['days']][:2], [0, 0])  # empty days are real zeros
        with self.assertRaises(ValueError):
            insights.alert_digest(self.s, 'days=0')

    def test_portfolio_history_leaves_gaps_where_a_close_is_missing(self):
        today = dt.date.today()
        d1, d2, d3 = [(today - dt.timedelta(days=n)).isoformat() for n in (3, 2, 1)]
        self.s.save_position({'symbol': 'AAPL', 'quantity': 2, 'avg_cost': 1})
        self.s.save_position({'symbol': 'MSFT', 'quantity': 1, 'avg_cost': 1})
        self.s.put_bars('AAPL', [{'date': d, 'close': c, 'volume': 1} for d, c in ((d1, 10), (d2, 11), (d3, 12))])
        self.s.put_bars('MSFT', [{'date': d, 'close': c, 'volume': 1} for d, c in ((d1, 100), (d3, 102))])  # no close on d2
        result = insights.portfolio_history(self.s, 'days=10')
        by_date = {p['date']: p for p in result['points']}
        self.assertEqual(by_date[d1]['value'], 120)
        self.assertIsNone(by_date[d2]['value'])
        self.assertEqual(by_date[d2]['missing'], ['MSFT'])
        self.assertEqual(by_date[d3]['value'], 126)
        self.assertEqual(result['complete_points'], 2)

    def test_portfolio_history_without_holdings_is_empty(self):
        self.assertEqual(insights.portfolio_history(self.s, '')['points'], [])

    def test_csv_import_dry_run_then_apply_adds_unconfirmed_tickers_only(self):
        text = 'Symbol,Name,Groups\nNEWA,Newa Co,AI;Chips\nAAPL,Apple Changed,Other\nnewa,Again,\nNEWB,,\n'
        dry = insights.import_watchlist_csv(self.s, {'csv': text})
        self.assertTrue(dry['dry_run'])
        self.assertEqual([n['symbol'] for n in dry['new']], ['NEWA', 'NEWB'])
        self.assertEqual(dry['new'][0]['groups'], ['AI', 'Chips'])
        self.assertTrue(dry['new'][1]['name_missing'])
        self.assertEqual({s['symbol'] for s in dry['skipped']}, {'AAPL', 'NEWA'})
        self.assertIsNone(self.s.instrument('NEWB'))  # dry run wrote nothing
        done = insights.import_watchlist_csv(self.s, {'csv': text, 'dry_run': False})
        self.assertEqual(done['applied'], 2)
        nvda = self.s.instrument('NEWA')
        self.assertEqual((nvda['status'], nvda['verified']), ('unverified', False))
        self.assertEqual(self.s.instrument('AAPL')['name'], 'Apple Inc')  # an existing ticker is never changed

    def test_csv_import_accepts_other_delimiters_and_header_names_and_counts_all_errors(self):
        for text in ('Symbol;Name\nNEWA;Newa Co\n', 'Symbol\tName\nNEWA\tNewa Co\n', 'Ticker Symbol,Name\nNEWA,Newa Co\n', 'Tickers\nNEWA\n'):
            dry = insights.import_watchlist_csv(self.s, {'csv': text})
            self.assertEqual([n['symbol'] for n in dry['new']], ['NEWA'], text)
            self.assertEqual(dry['errors'], [], text)
        bad = 'symbol\n' + '\n'.join('bad ticker %d' % i for i in range(60)) + '\n'
        result = insights.import_watchlist_csv(self.s, {'csv': bad})
        self.assertEqual((len(result['errors']), result['error_count']), (50, 60))

    def test_csv_import_says_when_an_existing_ticker_is_archived(self):
        self.s.save_instrument({'symbol': 'OLDX', 'name': 'Old Co', 'status': 'archived', 'verified': True})
        skipped = insights.import_watchlist_csv(self.s, {'csv': 'symbol\nOLDX\nAAPL\n'})['skipped']
        reasons = {item['symbol']: item['reason'] for item in skipped}
        self.assertIn('archived', reasons['OLDX'])
        self.assertIn('left unchanged', reasons['AAPL'])

    def test_csv_without_header_uses_first_column_and_bad_rows_block_the_apply(self):
        self.assertEqual([n['symbol'] for n in insights.import_watchlist_csv(self.s, {'csv': 'NEWC\nNEWD,Advanced Micro\n'})['new']], ['NEWC', 'NEWD'])
        bad = 'ticker\nNEWE\nbad ticker!\n'
        self.assertEqual(insights.import_watchlist_csv(self.s, {'csv': bad})['errors'][0]['row'], 3)
        with self.assertRaises(ValueError):
            insights.import_watchlist_csv(self.s, {'csv': bad, 'dry_run': False})
        self.assertIsNone(self.s.instrument('NEWE'))
        with self.assertRaises(ValueError):
            insights.import_watchlist_csv(self.s, {'csv': 'x', 'dry_run': 'no'})

    def test_source_health_explains_each_state_in_plain_words(self):
        now = dt.datetime.now(dt.timezone.utc)
        old = (now - dt.timedelta(days=3)).isoformat()
        with self.s.db() as c:
            for id, status, success in (('a', 'ok', now.isoformat()), ('b', 'ok', old), ('c', 'error', old), ('d', 'setup', None), ('e', 'partial', now.isoformat())):
                c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)', (id, id.upper(), status, 'boom' if status == 'error' else '', success, now.isoformat()))
        result = insights.source_health(self.s, '')
        states = {r['id']: r['state'] for r in result['sources']}
        self.assertEqual((states['a'], states['b'], states['c'], states['d'], states['e']), ('healthy', 'stale', 'failing', 'waiting', 'degraded'))
        self.assertEqual(result['sources'][0]['id'], 'c')  # worst first
        self.assertIn('boom', result['sources'][0]['reason'])
        self.assertIn('3 days ago', next(r for r in result['sources'] if r['id'] == 'b')['reason'])

    def test_source_ok_without_a_recorded_success_is_not_called_healthy(self):
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        with self.s.db() as c:
            c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)', ('n', 'N', 'ok', '', None, now))
        row = next(r for r in insights.source_health(self.s, '')['sources'] if r['id'] == 'n')
        self.assertEqual((row['state'], row['severity']), ('unknown', 1))
        self.assertIn('no successful check is recorded', row['reason'])
        self.assertNotIn('never', row['reason'])

    def test_freshness_lists_missing_and_old_data_without_filling_it(self):
        old = (dt.date.today() - dt.timedelta(days=20)).isoformat()
        self.s.put_bars('AAPL', [{'date': old, 'close': 5, 'volume': 1}])
        result = insights.freshness(self.s, '')
        self.assertIn('MSFT', result['daily']['without_bars'])
        self.assertEqual(result['daily']['older_than_5_days'][0]['symbol'], 'AAPL')
        self.assertEqual(result['daily']['newest_bar'], old)
        self.assertEqual(result['live']['quotes'], 0)
        self.assertIsNone(result['live']['newest_quote_age_seconds'])

    def test_bulk_archive_and_restore_returns_the_exact_previous_state(self):
        self.s.save_instrument({'symbol': 'OLD', 'name': 'Old Co', 'groups': [], 'status': 'sold', 'verified': True})
        self.s.save_position({'symbol': 'AAPL', 'quantity': 1, 'avg_cost': 1})
        out = insights.bulk_instruments(self.s, {'action': 'archive', 'symbols': ['msft', 'OLD', 'AAPL', 'NOPE', 'MSFT']})
        self.assertEqual(out['changed'], ['MSFT', 'OLD'])
        self.assertEqual({s['symbol']: s['reason'] for s in out['skipped']}['AAPL'], 'has a current holding; remove it first')
        self.assertEqual(self.s.instrument('MSFT')['status'], 'archived')
        self.assertEqual([a['symbol'] for a in insights.archived_instruments(self.s, '')['archived']], ['MSFT', 'OLD'])
        back = insights.bulk_instruments(self.s, out['undo'])
        self.assertEqual(back['changed'], ['MSFT', 'OLD'])
        self.assertEqual((self.s.instrument('MSFT')['status'], self.s.instrument('OLD')['status']), ('watching', 'sold'))
        self.assertTrue(self.s.instrument('OLD')['verified'])
        again = insights.bulk_instruments(self.s, {'action': 'restore', 'symbols': ['MSFT']})
        self.assertEqual(again['skipped'][0]['reason'], 'not archived')

    def test_bulk_rejects_bad_requests(self):
        for bad in ({'action': 'delete', 'symbols': ['AAPL']}, {'action': 'archive', 'symbols': []}, {'action': 'archive', 'symbols': ['A'] * 101}, {'action': 'archive', 'symbols': [5]}):
            with self.assertRaises(ValueError, msg=bad):
                insights.bulk_instruments(self.s, bad)

    def test_muted_company_gets_no_new_alerts_and_unmute_restores_them(self):
        with self.assertRaisesRegex(ValueError, 'Unknown ticker'):
            insights.save_mute(self.s, {'symbol': 'ZZZZ', 'muted': True})
        with self.assertRaisesRegex(ValueError, 'true or false'):
            insights.save_mute(self.s, {'symbol': 'AAPL', 'muted': 'yes'})
        insights.save_mute(self.s, {'symbol': 'aapl', 'muted': True})
        self.assertEqual([m['symbol'] for m in insights.get_mutes(self.s, '')['mutes']], ['AAPL'])
        self.s.create_alert('a1', None, 'AAPL', 'price_above', 'muted', '', '')
        self.s.create_alert('m1', None, 'MSFT', 'price_above', 'not muted', '', '')
        self.assertEqual([a['id'] for a in self.s.rows('SELECT id FROM alerts')], ['m1'])
        insights.save_mute(self.s, {'symbol': 'AAPL', 'muted': False})
        self.assertEqual(insights.get_mutes(self.s, '')['mutes'], [])
        self.s.create_alert('a2', None, 'AAPL', 'price_above', 'back', '', '')
        self.assertEqual(sorted(a['id'] for a in self.s.rows('SELECT id FROM alerts')), ['a2', 'm1'])

    def test_a_temporary_mute_ends_by_itself_and_stays_out_of_exports(self):
        from backend import extras
        for bad in (0, 366, 1.5, True, '7'):
            with self.assertRaisesRegex(ValueError, 'days'):
                insights.save_mute(self.s, {'symbol': 'AAPL', 'muted': True, 'days': bad})
        r = insights.save_mute(self.s, {'symbol': 'AAPL', 'muted': True, 'days': 7})
        self.assertTrue(r['until'])
        self.assertEqual(insights.get_mutes(self.s, '')['mutes'][0]['until'], r['until'])
        self.s.create_alert('t1', None, 'AAPL', 'price_above', 'muted', '', '')
        self.assertEqual(self.s.rows('SELECT id FROM alerts'), [])
        self.assertEqual(extras.full_export(self.s)['alert_mutes'], [])  # a temporary mute is not exported
        with self.s.db() as c:  # the time passes
            c.execute("UPDATE alert_mutes SET until='2020-01-01T00:00:00+00:00'")
        self.assertEqual(insights.get_mutes(self.s, '')['mutes'], [])
        self.s.create_alert('t2', None, 'AAPL', 'price_above', 'back', '', '')
        self.assertEqual([a['id'] for a in self.s.rows('SELECT id FROM alerts')], ['t2'])
        insights.save_mute(self.s, {'symbol': 'AAPL', 'muted': True})  # muting again, now with no end date
        self.assertIsNone(insights.get_mutes(self.s, '')['mutes'][0]['until'])
        self.assertEqual(extras.full_export(self.s)['alert_mutes'], ['AAPL'])

    def test_csv_import_reads_a_bom_and_never_turns_other_letters_into_tickers(self):
        dry = insights.import_watchlist_csv(self.s, {'csv': '\ufeffSymbol,Name\nZZZQ,Zed\n'})
        self.assertEqual([n['symbol'] for n in dry['new']], ['ZZZQ'])
        bad = insights.import_watchlist_csv(self.s, {'csv': 'Symbol\n\u00df\n\u017fpy\n'})
        self.assertEqual(bad['new'], [])
        self.assertEqual(len(bad['errors']), 2)  # 'ss' and 'spy' would otherwise look like real tickers
        with self.assertRaises(ValueError):
            self.s.save_instrument({'symbol': '\u00df', 'name': 'x'})
        with self.assertRaisesRegex(ValueError, 'Add the instrument first'):
            self.s.save_position({'symbol': '\u00df', 'quantity': 1, 'avg_cost': 1})

    def test_tiny_share_counts_are_refused_instead_of_removing_the_holding(self):
        self.s.save_position({'symbol': 'AAPL', 'quantity': 2, 'avg_cost': 1})
        for q in ('1e-400', 1e-9, '1e-7'):
            with self.assertRaisesRegex(ValueError, 'too small'):
                self.s.save_position({'symbol': 'AAPL', 'quantity': q, 'avg_cost': 1})
        self.assertEqual(self.s.rows('SELECT quantity FROM positions')[0]['quantity'], 2)  # nothing was archived
        self.s.save_position({'symbol': 'AAPL', 'quantity': 0.000001, 'avg_cost': 1})
        self.s.save_position({'symbol': 'AAPL', 'quantity': '0e5', 'avg_cost': 1})  # an explicit zero still removes
        self.assertEqual(self.s.rows('SELECT * FROM positions'), [])

    def test_cooldown_setting_validates_and_removes(self):
        with self.assertRaises(ValueError):
            insights.save_cooldown(self.s, {'kind': 'nonsense', 'hours': 1})
        with self.assertRaises(ValueError):
            insights.save_cooldown(self.s, {'kind': 'price_above', 'hours': 1000})
        insights.save_cooldown(self.s, {'kind': 'price_above', 'hours': 6})
        self.assertEqual(insights.get_cooldowns(self.s, '')['cooldowns'][0]['hours'], 6)
        insights.save_cooldown(self.s, {'kind': 'price_above', 'hours': 0})
        self.assertEqual(insights.get_cooldowns(self.s, '')['cooldowns'], [])

    def test_unknown_query_options_are_refused(self):
        with self.assertRaises(ValueError):
            insights.alert_digest(self.s, 'days=3&surprise=1')
        with self.assertRaises(ValueError):
            insights.search(self.s, 'q=a&q=b')


class RoutesCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = App(cls.tmp.name, network=False)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.app = cls.app
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_port
        status, _, body = cls.call('POST', '/api/local-session', {})
        cls.token = json.loads(body)['token']

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.app.close()
        cls.server.server_close()
        cls.tmp.cleanup()

    @classmethod
    def call(cls, method, path, payload=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', cls.port, timeout=5)
        h = {'Host': 'localhost', **(headers or {})}
        if getattr(cls, 'token', None):
            h['Authorization'] = 'Bearer ' + cls.token
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            h['Content-Type'] = 'application/json'
        conn.request(method, path, body, h)
        r = conn.getresponse()
        data = r.read()
        out = (r.status, dict((k.lower(), v) for k, v in r.getheaders()), data)
        conn.close()
        return out

    def test_notes_route_and_etag_revalidation(self):
        self.app.store.save_instrument({'symbol': 'NVDA', 'name': 'Nvidia', 'groups': [], 'status': 'watching', 'verified': True})
        status, _, _ = self.call('POST', '/api/notes', {'symbol': 'NVDA', 'note': 'hello', 'tags': ['ai']})
        self.assertEqual(status, 200)
        status, headers, body = self.call('GET', '/api/notes?symbol=NVDA')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['notes'][0]['note'], 'hello')
        again = self.call('GET', '/api/notes?symbol=NVDA', headers={'If-None-Match': headers['etag']})
        self.assertEqual(again[0], 304)
        self.call('POST', '/api/notes', {'symbol': 'NVDA', 'note': 'changed'})
        self.assertEqual(self.call('GET', '/api/notes?symbol=NVDA', headers={'If-None-Match': headers['etag']})[0], 200)

    def test_saved_search_can_be_deleted(self):
        _, _, body = self.call('POST', '/api/saved-searches', {'name': 'n', 'query': 'q'})
        sid = json.loads(body)['result']
        self.assertEqual(self.call('DELETE', '/api/saved-searches/' + sid)[0], 200)
        self.assertEqual(json.loads(self.call('GET', '/api/saved-searches')[2])['searches'], [])

    def test_bad_input_is_a_400_with_a_message(self):
        status, _, body = self.call('GET', '/api/alerts/digest?days=500')
        self.assertEqual(status, 400)
        self.assertIn('error', json.loads(body))
        status, _, body = self.call('GET', '/api/alerts?since=yesterday')
        self.assertEqual(status, 400)

    def test_alerts_since_route(self):
        self.app.store.create_alert('s1', None, 'NVDA', 'macro', 'x', '', 'u')
        _, _, body = self.call('GET', '/api/alerts?since=2000-01-01T00:00:00Z')
        self.assertIn('s1', [a['id'] for a in json.loads(body)['alerts']])
        _, _, body = self.call('GET', '/api/alerts?since=2999-01-01T00:00:00Z')
        self.assertEqual(json.loads(body)['alerts'], [])

    def test_unsigned_requests_to_new_routes_are_refused(self):
        saved, type(self).token = self.token, None
        try:
            self.assertEqual(self.call('GET', '/api/search?q=a')[0], 401)
            self.assertEqual(self.call('POST', '/api/instruments/bulk', {'action': 'archive', 'symbols': ['AAPL']})[0], 401)
        finally:
            type(self).token = saved


if __name__ == '__main__':
    unittest.main()
