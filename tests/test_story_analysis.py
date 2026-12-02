import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from backend.store import Store,UTC
from backend.research.engine import Research

class StoryAnalysisTests(unittest.TestCase):
 def test_report_evidence_does_not_block_dedicated_story_review(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'folio.sqlite3');research=Research(store)
   research.save_config({'enabled':True,'auto_analyze':True,'model':'local-test'})
   store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['AI']})
   published=dt.datetime.now(UTC).isoformat()
   event={'id':'story-a','symbol':'NVDA','kind':'news','title':'NVIDIA new project','url':'https://example.com','published_at':published,'occurs_at':None,'source':'Issuer','summary':'The company announced specific delivery schedules and deployment commitments for its latest project.'}
   store.ingest_event(event,notify=False)
   evidence=research.event_evidence(event)
   research.enqueue('Market report',[evidence,dict(evidence,id='another')],'Summarize the entire market',job_id='report-a')
   result=research.post('news/visible',{'ids':['story-a']})
   self.assertEqual(result['count'],1);self.assertNotEqual(result['jobs'][0],'report-a')
   repeat=research.post('news/visible',{'ids':['story-a']});self.assertEqual(repeat['jobs'],result['jobs'])
   job=next(j for j in research.state()['jobs'] if j['id']==result['jobs'][0])
   self.assertEqual(job['story_evidence_id'],'story-a');self.assertEqual(job['status'],'queued')
   research.tick(dt.datetime.now(UTC),process=False)
   matches=[r for r in store.rows('SELECT payload FROM research_jobs') if any(e.get('id')=='story-a' for e in json.loads(r['payload']).get('evidence',[]))]
   self.assertEqual(len(matches),2)
if __name__=='__main__':unittest.main()
