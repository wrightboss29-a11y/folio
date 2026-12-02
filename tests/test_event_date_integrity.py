import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from backend.store import Store
from backend.research.engine import Research
from backend.event_dates import date_only_event_day

class DateIntegrity(unittest.TestCase):
 def test_date_only_ai_queue_and_existing_job_repair(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');research=Research(store)
   store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
   event={'id':'event:nvda:test','symbol':'NVDA','kind':'earnings','title':'Results','url':'https://example.com','published_at':'2026-10-01T00:00:00+00:00','occurs_at':'2026-10-28T16:00:00+00:00','source':'Company (date only)','summary':'No time given'}
   store.ingest_event(event,notify=False)
   research.save_config({'enabled':True,'model':'test'})
   moment=dt.datetime.fromisoformat('2026-10-29T02:00:00+00:00')
   self.assertEqual(research.auto_analyze_upcoming_events(moment),1)
   row=store.rows('SELECT * FROM research_jobs')[0];payload=json.loads(row['payload'])
   self.assertIn('2026-10-28 (date only',payload['task'])
   self.assertIn('No event time was supplied',payload['evidence'][0]['text'])
   payload['task']=payload['task'].replace('2026-10-28 (date only; no event time supplied)',event['occurs_at'])
   payload['evidence'][0]['text']='Manually confirmed event time: '+event['occurs_at']
   with store.db() as c:c.execute('UPDATE research_jobs SET payload=? WHERE id=?',(json.dumps(payload),row['id']))
   Research(store);fixed=json.loads(store.rows('SELECT payload FROM research_jobs')[0]['payload'])
   self.assertIn('No event time was supplied',fixed['evidence'][0]['text'])
   self.assertIn('date only',fixed['task'])
   Research(store);self.assertEqual(fixed,json.loads(store.rows('SELECT payload FROM research_jobs')[0]['payload']))
 def test_fed_date_uses_source_timezone(self):
  event={'source':'Federal Reserve FOMC Calendar','occurs_at':'2026-10-28T04:00:00+00:00'}
  self.assertEqual(date_only_event_day(event,'America/Los_Angeles').isoformat(),'2026-10-28')
if __name__=='__main__':unittest.main()
