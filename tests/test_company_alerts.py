from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from backend.company_alerts import company_alert_topics, setup_focused_company_rules
from backend.store import Store


def release(id, title, **changes):
    return {'id': id, 'symbol': 'NVDA', 'kind': 'company', 'title': title,
            'summary': 'Issuer-provided release.', 'published_at': '2026-10-26T12:00:00+00:00',
            'occurs_at': None, 'source': 'Issuer RSS', 'url': 'https://example.com/release', **changes}


class CompanyHeadlineTopics(unittest.TestCase):
    def test_headline_topics_are_explicit_and_can_overlap(self):
        cases = {
            'Company announces quarterly financial results and dividend': ['company_results', 'company_capital'],
            'Company reports third-quarter fiscal 2026 results': ['company_results'],
            'Company announces Q3 2026 results': ['company_results'],
            'Company reports third-quarter production update': [],
            'Company to acquire technology business': ['company_deals'],
            'Company wins a $50 million multi-year contract': ['company_deals'],
            'Company secures major government contract': ['company_deals'],
            'Company discusses contract opportunities': [],
            'Company fails to win contract': [],
            'Company did not win contract': [],
            'Company was not awarded a contract': [],
            'Company plans to secure major contract': [],
            'Company appoints Jane Doe as chief financial officer': ['company_leadership'],
            'Company announces FDA approval': ['company_risks'],
            'Company receives FDA clearance for medical device': ['company_risks'],
            'NRC grants construction permit to company': ['company_risks'],
            'Company receives NRC construction permit': ['company_risks'],
            'Company discusses NRC application': [],
            'NVIDIA advances robotics platform for AI infrastructure': ['company_ai_infrastructure'],
            'Company publishes a community update': [],
            'CEO introduces a new product': [],
        }
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(company_alert_topics(release('x', title)), expected)

    def test_publisher_news_and_dated_calendar_events_are_not_classified_as_issuer_releases(self):
        self.assertEqual(company_alert_topics(release('news', 'Company announces earnings', kind='news')), [])
        self.assertEqual(company_alert_topics(release('date', 'Company announces earnings', occurs_at='2026-11-01T20:00:00+00:00')), [])


class FocusedRuleCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'folio.sqlite3')
        item = self.store.instrument('NVDA')
        self.store.save_instrument({**item, 'verified': True, 'status': 'watching'})

    def add_rule(self, kind, target_type='all', target=''):
        self.store.save_rule({'id': 'focused:' + kind, 'kind': kind, 'target_type': target_type, 'target': target, 'enabled': True})

    def disable_broad(self):
        rule = self.store.rows("SELECT * FROM rules WHERE id='company'")[0]
        self.store.save_rule({**rule, 'enabled': False})

    def test_broad_and_overlapping_focused_rules_create_one_source_linked_alert(self):
        self.add_rule('company_results')
        self.add_rule('company_capital')
        self.store.ingest_event(release('r1', 'Company announces financial results and dividend'))
        self.store.ingest_event(release('r1', 'Company announces financial results and dividend'))
        alerts = self.store.snapshot()['alerts']
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]['kind'], 'company_results')
        self.assertIn('Earnings and guidance', alerts[0]['body'])
        self.assertIn('Dividends and capital actions', alerts[0]['body'])
        self.assertEqual(alerts[0]['url'], 'https://example.com/release')

    def test_focused_rules_work_independently_when_broad_release_alerts_are_paused(self):
        self.disable_broad()
        self.add_rule('company_results')
        self.store.ingest_event(release('result', 'Company announces earnings'))
        self.store.ingest_event(release('community', 'Company publishes a community update'))
        self.assertEqual([item['event_id'] for item in self.store.snapshot()['alerts']], ['result'])
        self.assertEqual(len(self.store.snapshot()['events']), 2)

    def test_initial_baseline_and_unverified_or_sold_instruments_stay_quiet(self):
        self.add_rule('company_results')
        self.store.ingest_event(release('baseline', 'Company announces earnings'), notify=False)
        self.store.ingest_event(release('sold', 'Company announces earnings', symbol='INTW'))
        self.store.ingest_event(release('unknown', 'Company announces earnings', symbol='NOTFOUND'))
        self.assertEqual(self.store.snapshot()['alerts'], [])

    def test_group_scopes_and_disabled_rules_are_respected(self):
        self.disable_broad()
        self.add_rule('company_results', 'group', 'Nuclear focus')
        self.store.ingest_event(release('not-in-group', 'Company announces earnings'))
        self.assertEqual(self.store.snapshot()['alerts'], [])
        self.store.save_rule({'id': 'nvda', 'kind': 'company_results', 'target_type': 'symbol', 'target': 'NVDA', 'enabled': False})
        self.store.ingest_event(release('disabled', 'Company announces earnings'))
        self.assertEqual(self.store.snapshot()['alerts'], [])

    def test_one_time_setup_preserves_existing_and_paused_rules(self):
        self.store.save_rule({'id': 'mine', 'kind': 'company_results', 'target_type': 'all', 'target': '', 'enabled': False})
        self.assertEqual(setup_focused_company_rules(self.store), 6)
        self.assertEqual(setup_focused_company_rules(self.store), 0)
        self.assertEqual(self.store.rows("SELECT enabled FROM rules WHERE id='mine'")[0]['enabled'], 0)
        self.assertEqual(self.store.rows("SELECT enabled FROM rules WHERE id='company'")[0]['enabled'], 1)
        self.assertEqual(len(self.store.rows("SELECT * FROM rules WHERE kind='company_results'")), 1)

    def test_setup_command_uses_existing_database_and_is_idempotent(self):
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'setup-focused-company-alerts.py'
        command = [sys.executable, str(script), '--data-dir', self.tmp.name]
        first = subprocess.run(command, capture_output=True, text=True, timeout=20)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn('Added 7 focused company alert rules.', first.stdout)
        second = subprocess.run(command, capture_output=True, text=True, timeout=20)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn('Added 0 focused company alert rules.', second.stdout)
        missing = Path(self.tmp.name) / 'missing'
        result = subprocess.run([sys.executable, str(script), '--data-dir', str(missing)], capture_output=True, text=True, timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((missing / 'folio.sqlite3').exists())


if __name__ == '__main__':
    unittest.main()
