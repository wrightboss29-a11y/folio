import pathlib
import tempfile
import unittest
from backend import insights
from backend.store import Store


class NotesSearchTests(unittest.TestCase):
    def test_unicode_tag_found_and_json_punctuation_ignored(self):
        store = Store(pathlib.Path(tempfile.mkdtemp()) / 't.sqlite3')
        insights.save_note(store, {'symbol': 'AAOI', 'note': 'plain', 'tags': ['café']})
        insights.save_note(store, {'symbol': 'ABB', 'note': 'other', 'tags': ['x']})
        hit = insights.search(store, 'q=CAF%C3%89&scope=notes')['notes']
        self.assertEqual([n['symbol'] for n in hit], ['AAOI'])
        self.assertEqual(insights.search(store, 'q=%5B&scope=notes')['notes'], [])
        self.assertEqual(insights.search(store, 'q=%22&scope=notes')['notes'], [])


if __name__ == '__main__':
    unittest.main()
