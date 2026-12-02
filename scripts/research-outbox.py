"""Read-only companion export. Does not send chat messages or mark delivery."""
import argparse
import json
from pathlib import Path
import sqlite3
p=argparse.ArgumentParser(description='Inspect pending Folio report metadata for an authorized companion.')
p.add_argument('--database',type=Path,default=Path(__file__).resolve().parents[1]/'data'/'folio.sqlite3')
a=p.parse_args()
c=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
config=json.loads(c.execute('SELECT body FROM research_config WHERE id=1').fetchone()[0])
rows=c.execute("SELECT r.id,r.created_at,r.status,r.body,o.status AS delivery_status FROM report_runs r JOIN report_outbox o ON o.run_id=r.id WHERE o.status IN ('awaiting_bridge','copied_unconfirmed') ORDER BY r.created_at").fetchall()
reports=[]
for r in rows:
 b=json.loads(r['body']);reports.append({'id':r['id'],'title':b['title'],'created_at':r['created_at'],'coverage':r['status'],'delivery_status':r['delivery_status'],'analysis_job':b.get('analysis_job')})
print(json.dumps({'chat_url':config.get('chat_url',''),'delivery':'not_connected','reports':reports},indent=2));c.close()
