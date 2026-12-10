import datetime as dt
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from backend.research.engine import Research
from backend.store import Store, UTC, now


class SideIntegrationRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / 'folio.sqlite3')
        self.research = Research(self.store)

    def test_cancelled_review_can_be_found_and_explicitly_requeued(self):
        job = 'company-event:regression'
        with self.store.db() as c:
            c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',
                      (job, 'Review', 'queued', '{}', None, None, now(), now()))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.research.post('cancel', {'id': job}), range(2)))
        self.assertEqual(sum(result['cancelled'] for result in results), 1)
        self.assertEqual(self.research.queue_page(status='cancelled')['items'][0]['id'], job)
        self.assertTrue(self.research.post('retry', {'id': job}))
        self.assertFalse(self.research.post('retry', {'id': job}))
        self.assertEqual(self.research.queue_page(status='queued')['items'][0]['id'], job)

    def test_eia_reader_respects_source_pause_pacing_and_allowed_origin(self):
        moment = dt.datetime.now(UTC)
        with self.store.db() as c:
            c.execute('INSERT INTO research_feeds VALUES(?,?,?,?,?)',
                      ('eia', 'EIA Today in Energy', 'macro', 'https://www.eia.gov/rss/todayinenergy.xml', 1))
            for item_id, url in [('valid', 'https://www.eia.gov/todayinenergy/detail.php?id=1'),
                                 ('foreign', 'https://example.com/todayinenergy/detail.php?id=2')]:
                c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',
                          (item_id, 'macro', json.dumps({'url': url, 'source': 'EIA Today in Energy', 'title': 'Story'}), (moment - dt.timedelta(days=20)).isoformat()))
        with patch.object(self.research, 'read_saved_article', return_value={'status': 'available', 'source': 'publisher_page', 'text': 'Article'}) as read:
            self.assertTrue(self.research.auto_read_eia_article(moment))
            self.assertEqual(read.call_args.args[0]['id'], 'valid')
            self.assertFalse(self.research.auto_read_eia_article(moment))
            self.assertEqual(read.call_count, 1)
            with self.store.db() as c:
                c.execute('UPDATE research_feeds SET enabled=0 WHERE id=?', ('eia',))
            self.assertFalse(self.research.auto_read_eia_article(moment + dt.timedelta(hours=1)))

    def test_official_reader_finds_eligible_story_behind_other_feed_links(self):
        moment = dt.datetime.now(UTC)
        with self.store.db() as c:
            c.execute('INSERT INTO research_feeds VALUES(?,?,?,?,?)',
                      ('nasa', 'NASA releases', 'macro', 'https://www.nasa.gov/news-release/feed/', 1))
            for i in range(110):
                c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',
                          (f'other-{i:03}', 'macro', json.dumps({'url': f'https://science.nasa.gov/article/{i}', 'source': 'NASA releases'}), moment.isoformat()))
            c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',
                      ('eligible', 'macro', json.dumps({'url': 'https://www.nasa.gov/news-release/story/', 'source': 'NASA releases'}), (moment - dt.timedelta(minutes=1)).isoformat()))
        with patch.object(self.research, 'read_saved_article', return_value={'status': 'available', 'source': 'publisher_page'}) as read:
            self.assertTrue(self.research.auto_read_official_article(moment, 'https://www.nasa.gov/news-release/feed/', 'www.nasa.gov', '/news-release/', 'research:nasa-pages', 'NASA public article reader'))
            self.assertEqual(read.call_args.args[0]['id'], 'eligible')

    def test_official_reader_reports_publisher_spacing_reason(self):
        moment = dt.datetime.now(UTC)
        with self.store.db() as c:
            c.execute('INSERT INTO research_feeds VALUES(?,?,?,?,?)',
                      ('eia', 'EIA Today in Energy', 'macro', 'https://www.eia.gov/rss/todayinenergy.xml', 1))
            c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',
                      ('story', 'macro', json.dumps({'url': 'https://www.eia.gov/todayinenergy/detail.php?id=1', 'source': 'EIA Today in Energy'}), moment.isoformat()))
        with patch.object(self.research, 'read_saved_article', return_value={'status': 'unavailable', 'message': 'This publisher’s request spacing is 30 seconds. Try again shortly.'}):
            self.assertTrue(self.research.auto_read_eia_article(moment))
        row = self.store.rows('SELECT status,message FROM sources WHERE id=?', ('research:eia-pages',))[0]
        self.assertEqual(row['status'], 'partial')
        self.assertIn('request spacing', row['message'])

    def test_nist_feeds_share_a_host_interval_and_rotate(self):
        moment = dt.datetime.now(UTC)
        seen = []
        def read(at, feed, host, path, source_id, label):
            seen.append(source_id)
            self.store.source(source_id, label, 'ok', 'Checked', True)
            return True
        with patch.object(self.research, 'auto_read_official_article', side_effect=read):
            self.assertTrue(self.research.auto_read_nist_article(moment))
            self.assertFalse(self.research.auto_read_nist_article(moment + dt.timedelta(minutes=5)))
            self.assertTrue(self.research.auto_read_nist_article(moment + dt.timedelta(minutes=16)))
        self.assertEqual(len(seen), 2)
        self.assertNotEqual(seen[0], seen[1])

    def test_split_retries_are_atomic_and_reject_position_drift(self):
        self.store.save_instrument({'symbol': 'NVDA', 'name': 'NVIDIA', 'groups': [], 'status': 'watching', 'verified': True})
        self.store.save_position({'symbol': 'NVDA', 'quantity': 5, 'avg_cost': 120})
        payload = {'symbol': 'NVDA', 'ratio': 2, 'note': '', 'request_id': 'split-regression-123456'}
        other = Store(Path(self.temp.name) / 'folio.sqlite3')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda store: store.post_portfolio_split(payload), (self.store, other)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]['after'], {'quantity': 10, 'avg_cost': 60})
        self.assertEqual(self.store.reconcile_portfolio_activity()['status'], 'matched')
        with self.store.db() as c:
            c.execute('UPDATE positions SET quantity=11 WHERE symbol=?', ('NVDA',))
        with self.assertRaisesRegex(ValueError, 'differs from its activity history'):
            self.store.post_portfolio_split({**payload, 'request_id': 'split-regression-654321'})

    def test_waiting_delivery_count_covers_more_than_recent_outbox_page(self):
        with self.store.db() as c:
            c.executemany('INSERT INTO report_outbox VALUES(?,?,?)',
                          [(f'run-{i:03}', 'awaiting_bridge', now()) for i in range(120)])
            c.execute('INSERT INTO report_outbox VALUES(?,?,?)', ('copied', 'copied_unconfirmed', now()))
        state = self.research.state()
        self.assertEqual(len(state['outbox']), 100)
        self.assertEqual(state['outbox_waiting_count'], 120)

    def test_schedule_status_uses_latest_scheduled_run_not_newer_manual_run(self):
        with self.store.db() as c:
            c.executemany('INSERT INTO report_runs VALUES(?,?,?,?,?,?)', [
                ('scheduled', 'briefing', '2026-12-01T11:00', '2026-12-01T16:00:00+00:00', 'partial', json.dumps({'gaps': ['price', 'news']})),
                ('manual', 'briefing', 'manual:123', '2026-12-02T16:00:00+00:00', 'ready', json.dumps({'gaps': []})),
                ('startup', 'briefing', 'startup:2026-12-03', '2026-12-03T16:00:00+00:00', 'ready', json.dumps({'gaps': []})),
            ])
        latest = self.research.state()['latest_scheduled_runs']
        self.assertEqual(len(latest), 1)
        self.assertEqual((latest[0]['id'], latest[0]['status'], latest[0]['gap_count']), ('scheduled', 'partial', 2))

    def test_report_lookup_reads_saved_old_report_and_rejects_invalid_ids(self):
        report_id = self.research.make_report('diary', '2026-01-01T10:00')
        report = self.research.report_by_id(report_id)
        self.assertEqual(report['id'], report_id)
        self.assertEqual(report['body']['title'], 'Investment diary review')
        with self.assertRaises(ValueError):
            self.research.report_by_id('not-a-report')
        with self.assertRaises(ValueError):
            self.research.report_by_id('0' * 64)

    def test_financial_analysis_poll_is_scoped_to_exact_symbol(self):
        with self.store.db() as c:
            for job in ('earnings-facts:AI:2026-01-01:2026-02-01', 'earnings-facts:AIB:2026-01-01:2026-02-01'):
                c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',
                          (job, 'Quarter review', 'ready', '{}', json.dumps({'summary': 'Saved'}), None, now(), now()))
        jobs = self.research.financial_analysis_jobs('AI')['jobs']
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]['id'], 'earnings-facts:AI:2026-01-01:2026-02-01')
        self.assertEqual(jobs[0]['result']['summary'], 'Saved')
        with self.assertRaises(ValueError):
            self.research.financial_analysis_jobs('AI%')

    def test_overview_research_omits_full_report_ledger(self):
        report_id = self.research.make_report('briefing', '2026-12-01T11:00')
        state = self.research.overview_research()
        self.assertEqual(state['runs'][0]['id'], report_id)
        self.assertEqual(state['runs'][0]['body']['title'], 'Market & AI briefing')
        self.assertNotIn('evidence', state['runs'][0]['body'])
        self.assertIn('jobs', state)

    def test_overview_queue_count_is_not_limited_to_recent_jobs(self):
        with self.store.db() as c:
            c.executemany('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',
                          [(f'queued-{i:03}', 'Review', 'queued', '{}', None, None, now(), now()) for i in range(120)])
        state = self.research.overview_research()
        self.assertEqual(len(state['jobs']), 100)
        self.assertEqual(state['pending_count'], 120)


if __name__ == '__main__':
    unittest.main()
