import tempfile
import unittest
from pathlib import Path

from backend.store import Store


class InstrumentGroupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 't.sqlite3')

    def save(self, **kw):
        return self.s.save_instrument({'symbol': 'ZZZ', 'name': 'Z Co', 'status': 'watching', 'verified': True, **kw})

    def test_group_names_are_trimmed_and_case_duplicates_collapse(self):
        self.save(groups=['AI', 'ai', ' AI ', 'Chips'])
        self.assertEqual(self.s.instrument('ZZZ')['groups'], ['AI', 'Chips'])

    def test_group_errors_say_what_is_wrong(self):
        with self.assertRaisesRegex(ValueError, '25 groups'):
            self.save(groups=[f'g{i}' for i in range(26)])
        with self.assertRaisesRegex(ValueError, '90 characters'):
            self.save(groups=['x' * 91])
        with self.assertRaisesRegex(ValueError, 'company name'):
            self.save(name='')

    def test_a_group_with_only_archived_members_leaves_the_group_list(self):
        self.save(groups=['OnlyArch'], status='archived')
        self.assertNotIn('OnlyArch', self.s.snapshot()['groups'])
        self.save(groups=['OnlyArch'], status='watching')
        self.assertIn('OnlyArch', self.s.snapshot()['groups'])


if __name__ == '__main__':
    unittest.main()
