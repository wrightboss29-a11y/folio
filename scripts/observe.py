"""Read-only seven-day observation helper. Run separately on the service computer."""
import argparse
import datetime as dt
import json
from pathlib import Path
import time
import urllib.request
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8766');p.add_argument('--days',type=float,default=7);p.add_argument('--output',default='data/observation.jsonl');a=p.parse_args()
if a.days<=0 or a.days>30:raise SystemExit('Days must be between 0 and 30')
path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);end=time.monotonic()+a.days*86400
try:
 while time.monotonic()<end:
  row={'at':dt.datetime.now(dt.timezone.utc).isoformat()}
  try:
   with urllib.request.urlopen(a.url+'/api/health',timeout=10) as r:row['health']=json.load(r)
  except Exception as e:row['error']=type(e).__name__
  with path.open('a') as f:f.write(json.dumps(row)+'\n')
  print(row,flush=True);time.sleep(min(300,max(0,end-time.monotonic())))
except KeyboardInterrupt:print('Observation stopped; existing records were preserved.')
