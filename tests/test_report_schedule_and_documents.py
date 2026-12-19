import tempfile
import unittest
from pathlib import Path

from backend.research.engine import Research
from backend.store import Store


class ReportScheduleAndDocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 't.sqlite3')
        self.research = Research(self.store)

    def test_saving_the_same_document_with_a_new_ticker_keeps_the_new_ticker(self):
        first = self.research.add_document({'title': 'T', 'text': 'x', 'symbol': 'AAPL'})
        second = self.research.add_document({'title': 'T', 'text': 'x', 'symbol': 'MSFT'})
        self.assertEqual(first, second)
        self.assertEqual(self.store.rows('SELECT symbol FROM research_documents WHERE id=?', (first,))[0]['symbol'], 'MSFT')
        self.research.add_document({'title': 'T', 'text': 'x', 'symbol': ''})  # a blank ticker never erases one
        self.assertEqual(self.store.rows('SELECT symbol FROM research_documents WHERE id=?', (first,))[0]['symbol'], 'MSFT')

    def test_state_reports_true_totals_for_the_capped_lists(self):
        for n in range(3):
            self.research.add_document({'title': f'T{n}', 'text': 'x'})
        totals = self.research.state()['totals']
        self.assertEqual(totals['documents'], 3)
        self.assertEqual(set(totals), {'runs', 'documents', 'diary'})

    def test_report_times_accept_ascii_digits_only(self):
        sid = self.research.schedules()[0]['id']
        with self.assertRaisesRegex(ValueError, 'valid report time'):
            self.research.update_schedule({'id': sid, 'times': ['11:00', '1\u0661:00']})  # Arabic-Indic one would be a second slot key for 11:00

    def test_schedule_day_must_match_the_report(self):
        schedules = {s['id']: s for s in self.research.schedules()}
        dayless = next(i for i, s in schedules.items() if s['day'] is None and i != 'season')
        dayed = next(i for i, s in schedules.items() if s['day'] is not None and i != 'season')
        with self.assertRaisesRegex(ValueError, 'does not use a day'):
            self.research.update_schedule({'id': dayless, 'day': 5})
        with self.assertRaisesRegex(ValueError, 'needs a day'):
            self.research.update_schedule({'id': dayed, 'day': None})
        self.research.update_schedule({'id': dayed, 'day': 5})


if __name__ == '__main__':
    unittest.main()
