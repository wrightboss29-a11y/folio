import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.store import Store,UTC
from backend.research.engine import Research

class NewsPriorityTests(unittest.TestCase):
 def test_explicit_story_precedes_background_without_interrupting_or_rerunning(self):
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'x.sqlite3');r=Research(s);r.save_config({'enabled':True,'model':'local-test'})
   background=r.enqueue('Background report',[{'id':'background','text':'Background evidence.'}],'test')
   now=dt.datetime.now(UTC).isoformat();event={'id':'story','symbol':'NVDA','kind':'news','title':'NVIDIA update','url':'https://example.com/story','published_at':now,'occurs_at':None,'source':'Issuer','summary':'A substantive source excerpt about an announced company update.'};s.ingest_event(event,notify=False)
   result=r.post('news/analyze',{'ids':['story']});requested=result['jobs'][0]
   with patch('backend.research.engine.ai.model_names',return_value=['local-test']),patch('backend.research.engine.ai.analyze',return_value={'facts':[],'reasoning':[],'uncertainties':[]}):r.process_one()
   self.assertEqual(s.rows('SELECT status FROM research_jobs WHERE id=?',(requested,))[0]['status'],'ready')
   self.assertEqual(s.rows('SELECT status FROM research_jobs WHERE id=?',(background,))[0]['status'],'queued')
   self.assertFalse(s.rows('SELECT * FROM research_priority WHERE job_id=?',(requested,)))
   r.post('news/analyze',{'ids':['story']})
   self.assertEqual(s.rows('SELECT status FROM research_jobs WHERE id=?',(requested,))[0]['status'],'ready')
   self.assertFalse(s.rows('SELECT * FROM research_priority'))
 def test_single_story_request_reuses_and_prioritizes_automatic_review(self):
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'x.sqlite3');r=Research(s);r.save_config({'enabled':True,'model':'local-test'})
   now=dt.datetime.now(UTC).isoformat();event={'id':'story','symbol':'NVDA','kind':'news','title':'NVIDIA update','url':'https://example.com/story','published_at':now,'occurs_at':None,'source':'Issuer','summary':'Substantive context from the issuer about a product update.'};s.ingest_event(event,notify=False)
   original=r.enqueue('Automatic story',[r.event_evidence(event)],'news')
   result=r.post('analyze',{'id':'story'})
   self.assertEqual(result,original);self.assertEqual(len(s.rows('SELECT * FROM research_jobs')),1)
   self.assertEqual(s.rows('SELECT job_id FROM research_priority')[0]['job_id'],original)
if __name__=='__main__':unittest.main()
