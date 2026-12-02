import datetime as dt
import tempfile
import unittest
from pathlib import Path
from backend.store import Store,UTC
from backend.research.engine import Research

class HistoricalNewsTests(unittest.TestCase):
 def test_explicit_batch_can_analyze_old_source_but_auto_scroll_cannot(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'x.sqlite3');research=Research(store);research.save_config({'enabled':True,'auto_analyze':True,'model':'test'})
   store.save_instrument({'symbol':'AMD','name':'AMD','status':'watching','verified':True,'groups':['AI']})
   event={'id':'amd-old','symbol':'AMD','kind':'company','title':'AMD release','url':'https://example.com','published_at':(dt.datetime.now(UTC)-dt.timedelta(days=14)).isoformat(),'occurs_at':None,'source':'AMD Investor Relations','summary':'The company described its product platform and gave detailed plans for customer availability and launch.'}
   store.ingest_event(event,notify=False)
   with self.assertRaises(ValueError):research.post('news/visible',{'ids':['amd-old']})
   result=research.post('news/analyze',{'ids':['amd-old']});self.assertEqual(result['count'],1)
   self.assertEqual(research.post('news/analyze',{'ids':['amd-old']})['jobs'],result['jobs'])
if __name__=='__main__':unittest.main()
