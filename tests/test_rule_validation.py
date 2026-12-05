import tempfile
import unittest
from pathlib import Path

from backend.store import Store


class RuleValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 't.sqlite3')

    def rule(self, **kw):
        base = {'kind': 'price_below', 'target_type': 'symbol', 'target': 'AAOI', 'threshold': 100, 'enabled': True}
        return {**base, **kw}

    def test_zero_threshold_is_refused_for_price_volume_and_move_rules(self):
        for kind in ('price_above', 'price_below', 'volume', 'daily_move'):
            with self.assertRaises(ValueError, msg=kind):
                self.s.save_rule(self.rule(kind=kind, threshold=0))

    def test_duplicate_rule_is_refused_but_edit_and_switch_off_still_work(self):
        first = self.s.save_rule(self.rule())
        with self.assertRaisesRegex(ValueError, 'already have'):
            self.s.save_rule(self.rule())
        self.assertEqual(self.s.save_rule(self.rule(id=first, enabled=False)), first)  # same rule, switched off
        self.assertEqual(self.s.save_rule(self.rule(id=first, threshold=90)), first)  # a new value on the same rule

    def test_an_old_zero_rule_can_still_be_switched_off(self):
        with self.s.db() as c:
            c.execute("INSERT INTO rules VALUES('old0','daily_move','all','',1,0)")
        self.s.save_rule({'id': 'old0', 'kind': 'daily_move', 'target_type': 'all', 'target': '', 'threshold': 0, 'enabled': False})
        self.assertEqual(self.s.rows("SELECT enabled FROM rules WHERE id='old0'")[0]['enabled'], 0)

    def test_a_caller_id_cannot_change_the_type_of_an_existing_rule(self):
        with self.assertRaisesRegex(ValueError, 'cannot change'):
            self.s.save_rule({'id': 'macro', 'kind': 'price_above', 'target_type': 'all', 'target': '', 'threshold': 5})

    def test_thresholds_are_plain_ascii_numbers_and_macro_rules_apply_to_all(self):
        for bad in ('\u0665', '1_0', 'nan', 'inf'):
            with self.assertRaisesRegex(ValueError, 'threshold'):
                self.s.save_rule({'kind': 'price_above', 'target_type': 'all', 'target': '', 'threshold': bad})
        self.assertTrue(self.s.save_rule({'kind': 'price_above', 'target_type': 'all', 'target': '', 'threshold': ' 7.5 '}))
        with self.assertRaisesRegex(ValueError, 'all companies'):
            self.s.save_rule({'id': 'm2', 'kind': 'macro', 'target_type': 'symbol', 'target': 'AAOI'})

    def test_an_alert_records_the_one_rule_that_raised_it(self):
        rid = self.s.save_rule(self.rule(kind='price_above', threshold=100))
        rule = next(r for r in self.s.rows('SELECT * FROM rules') if r['id'] == rid)
        self.s.create_alert('with-rule', None, 'AAOI', 'price_above', 't', '', 'u', rule)
        self.s.create_alert('no-rule', None, 'AAOI', 'volume', 't', '', 'u')
        self.s.create_alert('with-rule', None, 'AAOI', 'price_above', 't', '', 'u', rule)  # a repeat id changes nothing
        texts = {a['id']: a['rule_text'] for a in self.s.alerts_page()['alerts']}
        self.assertEqual(texts, {'with-rule': 'price above 100 · AAOI', 'no-rule': None})
        self.assertEqual({a['id']: a['rule_text'] for a in self.s.snapshot()['alerts']}, texts)

    def test_mark_alert_reports_whether_anything_matched(self):
        self.assertFalse(self.s.mark_alert('nope', 'read'))
        self.assertFalse(self.s.mark_alert('nope', 'snooze', 1))


if __name__ == '__main__':
    unittest.main()
