from .event_dates import date_only_event_day
import contextlib
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import sqlite3
import threading
from zoneinfo import ZoneInfo
from .indicators import calculate, calculate_intraday, position, finite
from .universe import seed_instruments, RESEARCH_TOPICS
from .company_alerts import COMPANY_ALERT_LABELS, company_alert_topics
from .source_url_identity import source_url_identity
from .market_price_feeds import MARKET_BENCHMARKS, PRICE_FEEDS, price_feed

UTC=dt.timezone.utc
def now():return dt.datetime.now(UTC).isoformat()
def parse_time(value):
    result=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo is None:raise ValueError('Include a timezone in the date')
    return result
def in_quiet(settings, moment=None):
    if not settings.get('quiet_enabled',True):return False
    local=(moment or dt.datetime.now(UTC)).astimezone(ZoneInfo(settings['timezone']))
    t=local.strftime('%H:%M');a=settings['quiet_start'];b=settings['quiet_end']
    return a<=t<b if a<b else t>=a or t<b if a!=b else False

DEFAULTS={'timezone':'America/New_York','quiet_enabled':True,'quiet_start':'22:00','quiet_end':'07:00',
          'sec_user_agent':'','reminder_hours':[24,1],'push_enabled':False,'source_interval_minutes':5,
          'alpaca_price_feed':'iex'}

class Store:
    def __init__(self,path):
        self.path=str(path);Path(path).parent.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock();self._url_identity_ready=False
        with self.db() as c:
            c.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS instruments(symbol TEXT PRIMARY KEY,name TEXT NOT NULL,groups_json TEXT NOT NULL,status TEXT NOT NULL,verified INTEGER DEFAULT 0,cik TEXT);
            CREATE TABLE IF NOT EXISTS positions(symbol TEXT PRIMARY KEY REFERENCES instruments(symbol),quantity REAL NOT NULL,avg_cost REAL NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_activity_state(id INTEGER PRIMARY KEY CHECK(id=1),started_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_cash_state(id INTEGER PRIMARY KEY CHECK(id=1),started_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_cash_activity(
                id TEXT PRIMARY KEY,kind TEXT NOT NULL CHECK(kind IN ('deposit','withdrawal','dividend','interest','fee','adjustment','trade_buy','trade_sell')),
                amount REAL NOT NULL,balance_after REAL NOT NULL,symbol TEXT,related_activity_id TEXT,
                occurred_at TEXT NOT NULL,recorded_at TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',import_key TEXT);
            CREATE INDEX IF NOT EXISTS portfolio_cash_date ON portfolio_cash_activity(occurred_at DESC,id DESC);
            CREATE UNIQUE INDEX IF NOT EXISTS portfolio_cash_import_key ON portfolio_cash_activity(import_key) WHERE import_key IS NOT NULL;
            CREATE TABLE IF NOT EXISTS portfolio_cash_requests(request_id TEXT PRIMARY KEY,fingerprint TEXT NOT NULL,response TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_cash_reversals(original_id TEXT PRIMARY KEY REFERENCES portfolio_cash_activity(id),reversal_id TEXT NOT NULL UNIQUE REFERENCES portfolio_cash_activity(id),reversed_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_trade_requests(request_id TEXT PRIMARY KEY,fingerprint TEXT NOT NULL,response TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_weight_limits(symbol TEXT PRIMARY KEY REFERENCES instruments(symbol),max_weight_pct REAL NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_weight_observations(symbol TEXT NOT NULL REFERENCES instruments(symbol),observed_date TEXT NOT NULL,price_date TEXT NOT NULL,weight_pct REAL NOT NULL,max_weight_pct REAL NOT NULL,breached INTEGER NOT NULL,observed_at TEXT NOT NULL,PRIMARY KEY(symbol,observed_date));
            CREATE INDEX IF NOT EXISTS portfolio_weight_observations_date ON portfolio_weight_observations(observed_date DESC,symbol);
            CREATE TABLE IF NOT EXISTS portfolio_split_requests(request_id TEXT PRIMARY KEY,fingerprint TEXT NOT NULL,response TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS portfolio_activity(
                id TEXT PRIMARY KEY,symbol TEXT NOT NULL REFERENCES instruments(symbol),action TEXT NOT NULL CHECK(action IN ('opening','buy','sell','adjustment')),
                quantity REAL NOT NULL,unit_price REAL,fees REAL NOT NULL,realized_pl REAL,
                before_quantity REAL NOT NULL,before_avg_cost REAL NOT NULL,after_quantity REAL NOT NULL,after_avg_cost REAL NOT NULL,
                occurred_at TEXT NOT NULL,recorded_at TEXT NOT NULL,source TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',
                previous_hash TEXT NOT NULL DEFAULT '',row_hash TEXT NOT NULL DEFAULT '');
            CREATE INDEX IF NOT EXISTS portfolio_activity_symbol_date ON portfolio_activity(symbol,occurred_at DESC,id DESC);
            CREATE INDEX IF NOT EXISTS portfolio_activity_date ON portfolio_activity(occurred_at DESC,id DESC);
            CREATE TABLE IF NOT EXISTS trade_reversals(original_activity_id TEXT PRIMARY KEY REFERENCES portfolio_activity(id),reversal_activity_id TEXT NOT NULL UNIQUE REFERENCES portfolio_activity(id),reversed_at TEXT NOT NULL,note TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS position_change_history(id INTEGER PRIMARY KEY AUTOINCREMENT,symbol TEXT NOT NULL,changed_at TEXT NOT NULL,source TEXT NOT NULL,before_quantity REAL,before_avg_cost REAL,after_quantity REAL,after_avg_cost REAL);
            CREATE INDEX IF NOT EXISTS position_change_history_symbol_time ON position_change_history(symbol,changed_at DESC,id DESC);
            CREATE TABLE IF NOT EXISTS bars(symbol TEXT,date TEXT,close REAL,open REAL,high REAL,low REAL,volume REAL,source TEXT,updated_at TEXT,PRIMARY KEY(symbol,date));
            CREATE TABLE IF NOT EXISTS live_quotes(symbol TEXT PRIMARY KEY,close REAL NOT NULL,previous_close REAL,open REAL,high REAL,low REAL,volume REAL,timestamp TEXT NOT NULL,feed TEXT NOT NULL,updated_at TEXT NOT NULL,bid REAL,ask REAL,bid_size REAL,ask_size REAL,quote_timestamp TEXT,bid_exchange TEXT,ask_exchange TEXT);
            CREATE TABLE IF NOT EXISTS market_benchmark_quotes(symbol TEXT PRIMARY KEY,close REAL NOT NULL,previous_close REAL,timestamp TEXT NOT NULL,feed TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS intraday_bars(symbol TEXT NOT NULL,timestamp TEXT NOT NULL,open REAL NOT NULL,high REAL NOT NULL,low REAL NOT NULL,close REAL NOT NULL,volume REAL NOT NULL,feed TEXT NOT NULL DEFAULT 'iex',PRIMARY KEY(symbol,timestamp));
            CREATE TABLE IF NOT EXISTS iex_trade_checks(id INTEGER PRIMARY KEY AUTOINCREMENT,symbol TEXT NOT NULL,checked_at TEXT NOT NULL,traded_at TEXT NOT NULL,price REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_iex_trade_checks_symbol_time ON iex_trade_checks(symbol,checked_at DESC,id DESC);
            CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,symbol TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,url TEXT NOT NULL,published_at TEXT NOT NULL,occurs_at TEXT,source TEXT NOT NULL,summary TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS event_publication_precision(event_id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,precision TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS event_article_content(event_id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,article_text TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS event_url_identities(event_id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,identity TEXT NOT NULL,needs_normalization INTEGER NOT NULL DEFAULT 1);
            CREATE INDEX IF NOT EXISTS idx_event_url_identities_identity ON event_url_identities(identity,event_id);
            CREATE INDEX IF NOT EXISTS idx_event_url_identities_pending ON event_url_identities(needs_normalization,event_id);
            CREATE TRIGGER IF NOT EXISTS event_url_identity_insert AFTER INSERT ON events BEGIN
                INSERT INTO event_url_identities(event_id,identity,needs_normalization) VALUES(NEW.id,NEW.url,1)
                ON CONFLICT(event_id) DO UPDATE SET identity=excluded.identity,needs_normalization=1;
            END;
            CREATE TRIGGER IF NOT EXISTS event_url_identity_update AFTER UPDATE OF url ON events BEGIN
                INSERT INTO event_url_identities(event_id,identity,needs_normalization) VALUES(NEW.id,NEW.url,1)
                ON CONFLICT(event_id) DO UPDATE SET identity=excluded.identity,needs_normalization=1;
            END;
            CREATE TABLE IF NOT EXISTS event_versions(event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,revision INTEGER NOT NULL,observed_at TEXT,body TEXT NOT NULL,change_kind TEXT NOT NULL,PRIMARY KEY(event_id,revision));
            CREATE INDEX IF NOT EXISTS events_published_id_idx ON events(published_at DESC,id);
            CREATE INDEX IF NOT EXISTS events_symbol_kind_published_idx ON events(symbol,kind,published_at DESC);
            CREATE INDEX IF NOT EXISTS events_kind_published_idx ON events(kind,published_at DESC);
            CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY,event_id TEXT,symbol TEXT,kind TEXT,title TEXT,body TEXT,url TEXT,created_at TEXT,read_at TEXT,snoozed_until TEXT);
            CREATE TABLE IF NOT EXISTS rules(id TEXT PRIMARY KEY,kind TEXT NOT NULL,target_type TEXT NOT NULL,target TEXT NOT NULL,enabled INTEGER NOT NULL,threshold REAL);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,label TEXT,status TEXT,message TEXT,last_success TEXT,last_attempt TEXT);
            CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY,applied_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS feeds(id TEXT PRIMARY KEY,symbol TEXT,url TEXT UNIQUE,label TEXT,enabled INTEGER DEFAULT 1);
            CREATE TABLE IF NOT EXISTS company_newsroom_sources(feed_id TEXT PRIMARY KEY REFERENCES feeds(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS company_sitemap_sources(feed_id TEXT PRIMARY KEY REFERENCES feeds(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS company_json_feed_sources(feed_id TEXT PRIMARY KEY REFERENCES feeds(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS company_wordpress_sources(feed_id TEXT PRIMARY KEY REFERENCES feeds(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS company_wordpress_pages(
                feed_id TEXT PRIMARY KEY REFERENCES company_wordpress_sources(feed_id) ON DELETE CASCADE,
                page INTEGER NOT NULL, depth INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS company_json_feed_pages(
                feed_id TEXT PRIMARY KEY REFERENCES company_json_feed_sources(feed_id) ON DELETE CASCADE,
                next_url TEXT NOT NULL, depth INTEGER NOT NULL, seen TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS company_sitemap_index_state(
                feed_id TEXT PRIMARY KEY REFERENCES company_sitemap_sources(feed_id) ON DELETE CASCADE,
                children TEXT NOT NULL, cursor INTEGER NOT NULL DEFAULT 0, capped INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS feed_polling(source_id TEXT PRIMARY KEY,etag TEXT,last_modified TEXT,failures INTEGER NOT NULL DEFAULT 0,next_attempt_at TEXT,last_published_at TEXT);
            CREATE TABLE IF NOT EXISTS push_subscriptions(endpoint TEXT PRIMARY KEY,subscription TEXT NOT NULL,created_at TEXT);
            CREATE TABLE IF NOT EXISTS push_deliveries(alert_id TEXT,endpoint TEXT,delivered_at TEXT,PRIMARY KEY(alert_id,endpoint));
            CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,expires_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS instrument_profiles(symbol TEXT PRIMARY KEY REFERENCES instruments(symbol),body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS financial_facts(
                symbol TEXT NOT NULL REFERENCES instruments(symbol), metric TEXT NOT NULL,
                period_end TEXT NOT NULL, period_type TEXT NOT NULL, period_start TEXT NOT NULL,
                filed TEXT NOT NULL, form TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL,
                tag TEXT NOT NULL, accession TEXT NOT NULL, source_url TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY(symbol,metric,period_end,period_type));
            ''')
            if c.execute("SELECT 1 FROM schema_migrations WHERE version='source_url_identity_upsert_v2'").fetchone() is None:
                for name,operation in [('event_url_identity_insert','INSERT'),('event_url_identity_update','UPDATE OF url')]:
                    c.execute(f'DROP TRIGGER IF EXISTS {name}')
                    c.execute(f'''CREATE TRIGGER {name} AFTER {operation} ON events BEGIN
                        INSERT INTO event_url_identities(event_id,identity,needs_normalization) VALUES(NEW.id,NEW.url,1)
                        ON CONFLICT(event_id) DO UPDATE SET identity=excluded.identity,needs_normalization=1;
                    END''')
                c.execute('INSERT INTO schema_migrations VALUES(?,?)',('source_url_identity_upsert_v2',now()))
            if c.execute("SELECT 1 FROM schema_migrations WHERE version='source_url_identity_v1'").fetchone() is None:
                c.execute('INSERT OR IGNORE INTO event_url_identities(event_id,identity,needs_normalization) SELECT id,url,1 FROM events')
                c.execute('INSERT INTO schema_migrations VALUES(?,?)',('source_url_identity_v1',now()))
            c.execute('UPDATE event_url_identities SET identity=COALESCE(folio_source_url_identity(identity),identity),needs_normalization=0 WHERE needs_normalization=1')
            self._url_identity_ready=True
            if c.execute("SELECT 1 FROM settings WHERE key='initialized'").fetchone() is None:
                for i in seed_instruments():
                    c.execute('INSERT OR IGNORE INTO instruments VALUES(?,?,?,?,?,?)',(i['symbol'],i['name'],json.dumps(i['groups']),i['status'],0,None))
                for k,v in DEFAULTS.items():c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',(k,json.dumps(v)))
                for kind in ['filing','company','earnings','macro']:
                    c.execute('INSERT OR IGNORE INTO rules VALUES(?,?,?,?,?,?)',(kind,kind,'all','',1,None))
                c.execute('INSERT INTO settings VALUES(?,?)',('initialized','true'))
            c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('alpaca_price_feed',json.dumps(DEFAULTS['alpaca_price_feed'])))
            if not c.execute('SELECT 1 FROM portfolio_activity_state WHERE id=1').fetchone():
                started=now();c.execute('INSERT INTO portfolio_activity_state VALUES(1,?)',(started,))
                for holding in c.execute('SELECT symbol,quantity,avg_cost FROM positions WHERE quantity>0 ORDER BY symbol').fetchall():
                    self.record_portfolio_activity(c,holding['symbol'],'opening',holding['quantity'],None,0,None,None,
                        {'quantity':float(holding['quantity']),'avg_cost':float(holding['avg_cost'])},started,'opening_snapshot',
                        'Opening balance captured; actual acquisition date is unknown.',activity_id='opening:'+holding['symbol'],recorded_at=started)
            c.execute('INSERT OR IGNORE INTO portfolio_cash_state VALUES(1,?)',(now(),))
            intraday_columns={row['name'] for row in c.execute('PRAGMA table_info(intraday_bars)')}
            if 'feed' not in intraday_columns:
                c.execute("ALTER TABLE intraday_bars ADD COLUMN feed TEXT NOT NULL DEFAULT 'iex'")
            live_quote_columns={row['name'] for row in c.execute('PRAGMA table_info(live_quotes)')}
            for column,definition in [('bid','REAL'),('ask','REAL'),('bid_size','REAL'),('ask_size','REAL'),('quote_timestamp','TEXT'),('bid_exchange','TEXT'),('ask_exchange','TEXT')]:
                if column not in live_quote_columns:c.execute(f'ALTER TABLE live_quotes ADD COLUMN {column} {definition}')
            # Add new built-in technical alerts to existing databases without
            # changing any rule the user has already edited or disabled.
            for kind in ['bb_upper_cross','bb_lower_cross']:
                c.execute('INSERT OR IGNORE INTO rules VALUES(?,?,?,?,?,?)',('wright:'+kind,kind,'all','',1,None))
            # Earlier collectors misclassified several 4xx forms as Form 4.
            # Preserve those filings and attempt timestamps, but resolve errors
            # unless the linked filing is exactly Form 4 or Form 4/A.
            filing_events=c.execute("SELECT id,title FROM events WHERE kind='filing'").fetchall()
            for event in filing_events:
                title=event['title'] or ''
                if title.endswith((' filed 4',' filed 4/A')):continue
                source_id='insider-form4:'+hashlib.sha256(event['id'].encode()).hexdigest()[:24]
                c.execute("UPDATE sources SET status='resolved', message=? WHERE id=? AND status='error'",
                          ('This filing is not Form 4 or Form 4/A; Folio resolved the earlier enrichment attempt. The original filing remains available.',source_id))
    @contextlib.contextmanager
    def db(self):
        with self.lock:
            c=sqlite3.connect(self.path,timeout=20);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
            c.create_function('folio_source_url_identity',1,source_url_identity,deterministic=True)
            try:
                if self._url_identity_ready and c.execute('SELECT 1 FROM event_url_identities WHERE needs_normalization=1 LIMIT 1').fetchone():
                    c.execute('UPDATE event_url_identities SET identity=COALESCE(folio_source_url_identity(identity),identity),needs_normalization=0 WHERE needs_normalization=1')
                    c.commit()
                yield c;c.commit()
            except Exception:
                c.rollback();raise
            finally:c.close()
    def rows(self,query,args=()):
        with self.db() as c:return [dict(x) for x in c.execute(query,args).fetchall()]
    def settings(self):return {r['key']:json.loads(r['value']) for r in self.rows('SELECT * FROM settings') if r['key']!='initialized'}
    def update_settings(self,values):
        old=self.settings();new={**old,**{k:v for k,v in values.items() if k in DEFAULTS}}
        ZoneInfo(new['timezone'])
        for k in ['quiet_start','quiet_end']:
            dt.datetime.strptime(new[k],'%H:%M')
        for k in ['quiet_enabled','push_enabled']:
            if not isinstance(new[k],bool):raise ValueError('Switches must be true or false')
        if not isinstance(new['sec_user_agent'],str) or len(new['sec_user_agent'])>250 or '\n' in new['sec_user_agent'] or '\r' in new['sec_user_agent']:raise ValueError('Invalid SEC contact identity')
        hours=new['reminder_hours']
        if not isinstance(hours,list) or len(hours)>6 or any(isinstance(x,bool) or not isinstance(x,int) or x<1 or x>720 for x in hours):raise ValueError('Reminders must be whole hours between 1 and 720')
        if new['source_interval_minutes']!=5:raise ValueError('Source polling interval is 5 minutes in this version')
        selected_feed=new.get('alpaca_price_feed','iex')
        if not isinstance(selected_feed,str) or selected_feed not in PRICE_FEEDS:raise ValueError('Choose a supported market-data feed')
        with self.db() as c:
            for k in DEFAULTS:c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,json.dumps(new[k])))
    def instruments(self):
        out=self.rows('SELECT * FROM instruments ORDER BY symbol')
        profiles={r['symbol']:json.loads(r['body']) for r in self.rows('SELECT * FROM instrument_profiles')}
        for x in out:x['groups']=json.loads(x.pop('groups_json'));x['verified']=bool(x['verified']);x['tracking']=profiles.get(x['symbol'])
        return out
    def instrument(self,symbol):return next((x for x in self.instruments() if x['symbol']==symbol),None)
    def save_instrument(self,payload):
        import re
        symbol=str(payload.get('symbol','')).strip().upper()
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,31}',symbol):raise ValueError('Use a ticker or a short unresolved identifier')
        name=str(payload.get('name','')).strip()
        groups=payload.get('groups',[]);status=payload.get('status','watching')
        if not name or len(name)>180 or not isinstance(groups,list) or len(groups)>25 or any(not isinstance(g,str) or not g.strip() or len(g)>90 for g in groups):raise ValueError('Provide a name and valid groups')
        if status not in ['watching','sold','unverified','archived']:raise ValueError('Invalid status')
        verified=payload.get('verified',False)
        if not isinstance(verified,bool):raise ValueError('Verification must be true or false')
        if status=='unverified':verified=False
        cik=str(payload.get('cik') or '').strip()
        if cik and (not cik.isdigit() or len(cik)>10):raise ValueError('CIK must contain at most ten digits')
        existing=self.instrument(symbol)
        with self.db() as c:
            if status in ['sold','archived'] and c.execute('SELECT 1 FROM positions WHERE symbol=? AND quantity>0',(symbol,)).fetchone():raise ValueError('Remove the current position before marking this instrument sold or archived')
            c.execute('INSERT INTO instruments VALUES(?,?,?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET name=excluded.name,groups_json=excluded.groups_json,status=excluded.status,verified=excluded.verified,cik=excluded.cik',
                (symbol,name,json.dumps(list(dict.fromkeys(groups))),status,int(verified),cik.zfill(10) if cik else existing['cik'] if existing else None))
        return symbol
    def save_position(self,p):
        symbol=str(p.get('symbol','')).upper()
        q=finite(p.get('quantity'),'quantity',0);cost=finite(p.get('avg_cost'),'average cost',0)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            i=c.execute('SELECT status,verified FROM instruments WHERE symbol=?',(symbol,)).fetchone()
            if not i:raise ValueError('Add the instrument first')
            if q>0 and i['status'] in ['sold','archived','unverified']:raise ValueError('Verify and reactivate this instrument before adding a holding')
            if q>0 and not i['verified']:raise ValueError('Confirm the instrument identity before adding a holding')
            old=c.execute('SELECT quantity,avg_cost FROM positions WHERE symbol=?',(symbol,)).fetchone()
            before={'quantity':old['quantity'],'avg_cost':old['avg_cost']} if old else None
            after={'quantity':q,'avg_cost':cost} if q>0 else None
            stamp=now()
            if self.record_position_change(c,symbol,before,after,'manual',stamp):
                self.record_portfolio_adjustment(c,symbol,before,after,'manual',stamp,'Manual position adjustment')
            if q==0:c.execute('DELETE FROM positions WHERE symbol=?',(symbol,))
            else:c.execute('INSERT OR REPLACE INTO positions VALUES(?,?,?,?)',(symbol,q,cost,now()))
    def record_position_change(self,c,symbol,before,after,source,changed_at=None):
        """Record observed adjustments, not inferred trades or historical holdings."""
        if source not in ('manual','csv_import','trade','corporate_action'):raise ValueError('Invalid portfolio history source')
        if before==after:return False
        c.execute('''INSERT INTO position_change_history(symbol,changed_at,source,before_quantity,before_avg_cost,after_quantity,after_avg_cost)
            VALUES(?,?,?,?,?,?,?)''',(symbol,changed_at or now(),source,before.get('quantity') if before else None,
            before.get('avg_cost') if before else None,after.get('quantity') if after else None,after.get('avg_cost') if after else None))
        return True
    @staticmethod
    def _activity_hash_payload(row,previous_hash):
        fields=('id','symbol','action','quantity','unit_price','fees','realized_pl','before_quantity','before_avg_cost',
                'after_quantity','after_avg_cost','occurred_at','recorded_at','source','note')
        return {**{field:row[field] for field in fields},'previous_hash':previous_hash}
    @classmethod
    def _activity_hash(cls,row,previous_hash):
        body=json.dumps(cls._activity_hash_payload(row,previous_hash),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
        return hashlib.sha256(body.encode('utf-8')).hexdigest()
    @classmethod
    def _verify_portfolio_activity_rows(cls,rows):
        previous='';checked=0;first_invalid=None
        for row in rows:
            checked+=1;expected=cls._activity_hash(row,previous)
            if (row['previous_hash'] or '')!=previous or (row['row_hash'] or '')!=expected:
                if first_invalid is None:first_invalid=row['id']
            previous=expected
        return {'ok':first_invalid is None,'checked_rows':checked,'first_invalid_id':first_invalid,'checked_at':now()}
    def prepare_portfolio_activity_batch(self,c):
        """Verify a chain once under the caller's reserved write transaction."""
        if not c.in_transaction:raise ValueError('Portfolio batch needs an active transaction')
        existing=c.execute('SELECT rowid,* FROM portfolio_activity ORDER BY rowid').fetchall()
        if not self._verify_portfolio_activity_rows(existing)['ok']:raise ValueError('Portfolio activity integrity check failed; restore a verified private backup')
        return {'connection':c,'last_hash':existing[-1]['row_hash'] if existing else ''}
    def record_portfolio_activity(self,c,symbol,action,quantity,unit_price,fees,realized_pl,before,after,occurred_at,source,note='',activity_id=None,recorded_at=None,batch=None):
        if batch is None:
            existing=c.execute('SELECT rowid,* FROM portfolio_activity ORDER BY rowid').fetchall()
            if not self._verify_portfolio_activity_rows(existing)['ok']:raise ValueError('Portfolio activity integrity check failed; restore a verified private backup')
            prior=existing[-1]['row_hash'] if existing else ''
        else:
            if batch.get('connection') is not c or not c.in_transaction:raise ValueError('Invalid portfolio batch transaction')
            last=c.execute('SELECT row_hash FROM portfolio_activity ORDER BY rowid DESC LIMIT 1').fetchone()
            prior=last['row_hash'] if last else ''
            if prior!=batch.get('last_hash'):raise ValueError('Portfolio activity changed during import; preview again')
        old=before or {'quantity':0.0,'avg_cost':0.0};new=after or {'quantity':0.0,'avg_cost':0.0}
        body={'id':activity_id or secrets.token_hex(16),'symbol':symbol,'action':action,'quantity':float(quantity),
            'unit_price':float(unit_price) if unit_price is not None else None,'fees':float(fees),
            'realized_pl':float(realized_pl) if realized_pl is not None else None,'before_quantity':float(old['quantity']),'before_avg_cost':float(old['avg_cost']),
            'after_quantity':float(new['quantity']),'after_avg_cost':float(new['avg_cost']),'occurred_at':occurred_at,
            'recorded_at':recorded_at or now(),'source':source,'note':str(note or '')[:500]}
        digest=self._activity_hash(body,prior)
        c.execute('''INSERT INTO portfolio_activity
            (id,symbol,action,quantity,unit_price,fees,realized_pl,before_quantity,before_avg_cost,after_quantity,after_avg_cost,occurred_at,recorded_at,source,note,previous_hash,row_hash)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (body['id'],symbol,action,quantity,unit_price,fees,realized_pl,body['before_quantity'],body['before_avg_cost'],body['after_quantity'],
             body['after_avg_cost'],occurred_at,body['recorded_at'],source,body['note'],prior,digest))
        if batch is not None:batch['last_hash']=digest
        return body['id']
    def record_portfolio_adjustment(self,c,symbol,before,after,source,stamp,note='',batch=None):
        self.record_portfolio_activity(c,symbol,'adjustment',abs(float((after or {}).get('quantity',0))-float((before or {}).get('quantity',0))),
            None,0,None,before,after,stamp,source,note,batch=batch)
    def assert_cash_arithmetic(self,c):
        """Refuse appends when recorded running balances are inconsistent."""
        prior=0.0
        for index,row in enumerate(c.execute('SELECT amount,balance_after FROM portfolio_cash_activity ORDER BY rowid'),1):
            if index>100000:raise ValueError('Cash ledger exceeds the safe write-check limit')
            try:amount=float(row['amount']);balance=float(row['balance_after'])
            except (TypeError,ValueError,OverflowError):raise ValueError('Cash ledger has an invalid value; check the ledger before adding entries') from None
            if not math.isfinite(amount) or not math.isfinite(balance) or not math.isclose(prior+amount,balance,rel_tol=1e-9,abs_tol=1e-6):
                raise ValueError('Cash ledger arithmetic does not match; check the ledger before adding entries')
            prior=balance
    def record_cash_activity(self,c,kind,amount,symbol=None,related_activity_id=None,occurred_at=None,note='',import_key=None):
        allowed={'deposit','withdrawal','dividend','interest','fee','adjustment','trade_buy','trade_sell'}
        if kind not in allowed:raise ValueError('Invalid cash activity type')
        amount=float(amount)
        if not math.isfinite(amount):raise ValueError('Cash amount must be finite')
        if kind in ('deposit','dividend','interest') and amount<0:raise ValueError('Cash credits must be zero or positive')
        if kind in ('withdrawal','fee','trade_buy') and amount>0:raise ValueError('Cash debits must be zero or negative')
        if symbol and not c.execute('SELECT 1 FROM instruments WHERE symbol=?',(symbol,)).fetchone():raise ValueError('Choose a saved ticker')
        prior=c.execute('SELECT balance_after FROM portfolio_cash_activity ORDER BY rowid DESC LIMIT 1').fetchone()
        balance=(float(prior['balance_after']) if prior else 0.0)+amount
        if import_key is not None and (not isinstance(import_key,str) or not re.fullmatch(r'[a-f0-9]{64}',import_key)):raise ValueError('Invalid cash import key')
        c.execute('''INSERT INTO portfolio_cash_activity(id,kind,amount,balance_after,symbol,related_activity_id,occurred_at,recorded_at,note,import_key)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',(secrets.token_hex(16),kind,amount,balance,symbol,related_activity_id,occurred_at or now(),now(),str(note or '')[:500],import_key))
        return balance
    def post_portfolio_cash_activity(self,p):
        if not isinstance(p,dict) or set(p)-{'kind','amount','symbol','occurred_at','note','request_id'}:raise ValueError('Use a type, amount, optional ticker, date, and note')
        request_id=p.get('request_id')
        if not isinstance(request_id,str) or not re.fullmatch(r'[A-Za-z0-9-]{16,80}',request_id):raise ValueError('Invalid cash entry reference')
        if not p.get('occurred_at'):raise ValueError('Include the cash entry date')
        kind=p.get('kind');amount=finite(p.get('amount'),'amount',-1_000_000_000_000)
        if abs(amount)>1_000_000_000_000:raise ValueError('Cash amount exceeds the supported limit')
        signs={'deposit':1,'withdrawal':-1,'dividend':1,'interest':1,'fee':-1}
        if kind not in {*signs,'adjustment'}:raise ValueError('Choose deposit, withdrawal, dividend, interest, fee, or adjustment')
        if (kind=='adjustment' and amount==0) or (kind!='adjustment' and amount<=0):raise ValueError('Enter a non-zero adjustment or a positive movement amount')
        symbol=str(p.get('symbol') or '').strip().upper() or None
        if kind=='dividend' and not symbol:raise ValueError('Choose the company that paid the dividend')
        note=p.get('note','')
        if not isinstance(note,str) or len(note)>500 or any(ord(char)<32 and char not in '\t\n\r' for char in note):raise ValueError('Cash note must be plain text under 500 characters')
        occurred=parse_time(p.get('occurred_at') or now()).astimezone(UTC);stamp=occurred.isoformat()
        if occurred>dt.datetime.now(UTC)+dt.timedelta(minutes=5):raise ValueError('Cash entry date cannot be in the future')
        signed=amount*signs[kind] if kind in signs else amount
        fingerprint=hashlib.sha256(json.dumps({'kind':kind,'amount':signed,'symbol':symbol,'occurred_at':stamp,'note':note},sort_keys=True,allow_nan=False).encode()).hexdigest()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            previous=c.execute('SELECT fingerprint,response FROM portfolio_cash_requests WHERE request_id=?',(request_id,)).fetchone()
            if previous:
                if previous['fingerprint']!=fingerprint:raise ValueError('This cash entry reference was already used for different details')
                return json.loads(previous['response'])
            self.assert_cash_arithmetic(c)
            if symbol:
                instrument=c.execute('SELECT verified FROM instruments WHERE symbol=?',(symbol,)).fetchone()
                if not instrument or not instrument['verified']:raise ValueError('Choose a confirmed saved ticker')
            state=c.execute('SELECT started_at FROM portfolio_cash_state WHERE id=1').fetchone()
            if not state or occurred<parse_time(state['started_at']).astimezone(UTC):raise ValueError('Cash entry date is before this cash ledger began')
            balance=self.record_cash_activity(c,kind,signed,symbol,None,stamp,note)
            result={'kind':kind,'amount':signed,'balance':balance,'symbol':symbol}
            c.execute('INSERT INTO portfolio_cash_requests VALUES(?,?,?)',(request_id,fingerprint,json.dumps(result,allow_nan=False)))
        return result
    def portfolio_cash_activity(self,limit=100):
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=500:raise ValueError('Choose between 1 and 500 cash activity entries')
        with self.db() as connection:
            connection.execute('BEGIN')
            state=connection.execute('SELECT started_at FROM portfolio_cash_state WHERE id=1').fetchall()
            items=[dict(row) for row in connection.execute('''SELECT a.*,
                EXISTS(SELECT 1 FROM portfolio_cash_reversals r WHERE r.original_id=a.id) AS reversed,
                CASE WHEN a.related_activity_id IS NULL AND NOT EXISTS(SELECT 1 FROM portfolio_cash_reversals r WHERE r.original_id=a.id OR r.reversal_id=a.id) THEN 1 ELSE 0 END AS can_reverse
                FROM portfolio_cash_activity a ORDER BY a.rowid DESC LIMIT ?''', (limit,)).fetchall()]
            last=connection.execute('SELECT balance_after FROM portfolio_cash_activity ORDER BY rowid DESC LIMIT 1').fetchall()
            totals=dict(connection.execute("SELECT COALESCE(SUM(CASE WHEN kind='dividend' AND NOT EXISTS(SELECT 1 FROM portfolio_cash_reversals r WHERE r.original_id=portfolio_cash_activity.id) THEN amount ELSE 0 END),0) dividends,COALESCE(SUM(CASE WHEN amount>0 THEN amount ELSE 0 END),0) credits,COALESCE(SUM(CASE WHEN amount<0 THEN -amount ELSE 0 END),0) debits FROM portfolio_cash_activity").fetchone())
        return {'started_at':state[0]['started_at'] if state else None,'tracked_balance':float(last[0]['balance_after']) if last else 0.0,
                'dividends_since_start':float(totals['dividends']),'credits_since_start':float(totals['credits']),'debits_since_start':float(totals['debits']),
                'items':items,'basis':'Cash movements recorded since the Folio cash ledger started; earlier account cash is unknown.'}
    def recorded_dividend_summary(self):
        """Summarize unreversed recorded dividends; never infer missing payments."""
        with self.db() as c:
            c.execute('BEGIN')
            state=c.execute('SELECT started_at FROM portfolio_cash_state WHERE id=1').fetchone()
            rows=c.execute('''SELECT a.symbol,a.amount,a.occurred_at FROM portfolio_cash_activity a
                WHERE a.kind='dividend' AND NOT EXISTS(SELECT 1 FROM portfolio_cash_reversals r WHERE r.original_id=a.id)
                ORDER BY a.occurred_at DESC,a.id DESC LIMIT 100001''').fetchall()
        if len(rows)>100000:return {'status':'too_many_rows','count':0,'total':None,'symbols':[],'started_at':state['started_at'] if state else None}
        groups={};invalid=0
        for row in rows:
            try:
                amount=float(row['amount']);parse_time(row['occurred_at'])
                if not math.isfinite(amount) or amount<0 or not row['symbol']:raise ValueError('Invalid dividend')
            except (TypeError,ValueError,OverflowError):invalid+=1;continue
            item=groups.setdefault(row['symbol'],{'symbol':row['symbol'],'count':0,'total':0.0})
            item['count']+=1;item['total']+=amount
        total=sum(item['total'] for item in groups.values())
        if not math.isfinite(total) or any(not math.isfinite(item['total']) for item in groups.values()):
            return {'status':'invalid_total','count':0,'total':None,'symbols':[],'started_at':state['started_at'] if state else None}
        return {'status':'partial' if invalid else 'complete','count':sum(item['count'] for item in groups.values()),
            'total':total,'symbols':sorted(groups.values(),key=lambda item:(-item['total'],item['symbol'])),
            'invalid_records':invalid,'started_at':state['started_at'] if state else None}
    def reverse_portfolio_cash(self,entry_id):
        """Offset a manual cash entry once, retaining both audit records."""
        if not isinstance(entry_id,str) or not re.fullmatch(r'[a-f0-9]{32}',entry_id):raise ValueError('Choose a valid cash entry')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            existing=c.execute('SELECT reversal_id FROM portfolio_cash_reversals WHERE original_id=?',(entry_id,)).fetchone()
            if existing:return {'reversal_id':existing['reversal_id'],'already_reversed':True}
            row=c.execute('SELECT * FROM portfolio_cash_activity WHERE id=?',(entry_id,)).fetchone()
            if not row or row['related_activity_id'] is not None or c.execute('SELECT 1 FROM portfolio_cash_reversals WHERE reversal_id=?',(entry_id,)).fetchone():raise ValueError('Choose an unreversed manual cash entry')
            prior=0.0
            for entry in c.execute('SELECT amount,balance_after FROM portfolio_cash_activity ORDER BY rowid'):
                amount=float(entry['amount']);balance=float(entry['balance_after'])
                if not math.isfinite(amount) or not math.isfinite(balance) or not math.isclose(prior+amount,balance,rel_tol=1e-9,abs_tol=1e-6):raise ValueError('Cash ledger arithmetic does not match; check the ledger before correcting it')
                prior=balance
            stamp=now();self.record_cash_activity(c,'adjustment',-float(row['amount']),row['symbol'],None,stamp,f'Reversal of cash entry {entry_id}')
            reversal_id=c.execute('SELECT id FROM portfolio_cash_activity ORDER BY rowid DESC LIMIT 1').fetchone()['id']
            c.execute('INSERT INTO portfolio_cash_reversals VALUES(?,?,?)',(entry_id,reversal_id,stamp))
            return {'reversal_id':reversal_id,'already_reversed':False}
    def reconcile_portfolio_cash_activity(self):
        """Read-only replay of Folio cash balances and linked trade cash effects."""
        with self.db() as connection:
            connection.execute('BEGIN')
            rows=[dict(row) for row in connection.execute('SELECT rowid,* FROM portfolio_cash_activity ORDER BY rowid LIMIT 100001').fetchall()]
            checked_at=now()
            if len(rows)<=100000:
                state=[dict(row) for row in connection.execute('SELECT started_at FROM portfolio_cash_state WHERE id=1').fetchall()]
                trades={row['id']:dict(row) for row in connection.execute("SELECT id,symbol,action,quantity,unit_price,fees FROM portfolio_activity WHERE action IN ('buy','sell')").fetchall()}
            else:
                state=[];trades={}
        if len(rows)>100000:
            return {'status':'too_many_rows','checked_rows':0,'issue_count':0,'issues':[],'checked_at':checked_at,
                'note':'The cash ledger exceeds this bounded audit window. Folio did not claim that the full cash balance reconciles.'}
        issues=[];issue_count=0;prior=0.0;recorded_last=0.0;linked_trade_ids=set()
        def add(kind,row,**details):
            nonlocal issue_count
            issue_count+=1
            if len(issues)<100:issues.append({'kind':kind,'row_id':row['id'],'row_number':row['rowid'],'movement':row['kind'],**details})
        def same(a,b):return math.isclose(float(a),float(b),rel_tol=1e-9,abs_tol=1e-6)
        for row in rows:
            try:amount=float(row['amount']);balance=float(row['balance_after'])
            except (ValueError,TypeError,OverflowError):
                add('invalid_amount_or_balance',row);continue
            if not math.isfinite(amount) or not math.isfinite(balance):
                add('invalid_amount_or_balance',row);continue
            expected=prior+amount
            if not same(expected,balance):add('balance_chain_mismatch',row,expected_balance=expected,recorded_balance=balance)
            if (row['kind'] in ('deposit','dividend','interest','trade_sell') and amount<0) or (row['kind'] in ('withdrawal','fee','trade_buy') and amount>0):
                add('movement_sign_mismatch',row,recorded_amount=amount)
            if row['kind'] in ('trade_buy','trade_sell'):
                activity=trades.get(row['related_activity_id'])
                expected_action='buy' if row['kind']=='trade_buy' else 'sell'
                if not activity or activity['symbol']!=row['symbol'] or activity['action']!=expected_action:
                    add('trade_link_mismatch',row,related_activity_id=row['related_activity_id'])
                else:
                    if activity['id'] in linked_trade_ids:add('duplicate_trade_cash_link',row,related_activity_id=activity['id'])
                    linked_trade_ids.add(activity['id'])
                    quantity=float(activity['quantity']);price=float(activity['unit_price'] or 0);fees=float(activity['fees'] or 0)
                    linked=-((quantity*price)+fees) if expected_action=='buy' else quantity*price-fees
                    if not same(linked,amount):add('trade_cash_amount_mismatch',row,expected_amount=linked,recorded_amount=amount)
            prior=balance;recorded_last=balance
        for activity in trades.values():
            if activity['id'] not in linked_trade_ids:
                add('missing_trade_cash_link',{'id':activity['id'],'rowid':None,'kind':'trade_buy' if activity['action']=='buy' else 'trade_sell'},
                    related_activity_id=activity['id'],symbol=activity['symbol'])
        expected_net=sum(float(row['amount']) for row in rows if isinstance(row['amount'],(int,float)) and math.isfinite(float(row['amount'])))
        if not math.isfinite(expected_net):
            if rows:add('invalid_total',rows[-1])
        elif rows and not same(expected_net,recorded_last):add('ending_balance_mismatch',rows[-1],expected_balance=expected_net,recorded_balance=recorded_last)
        return {'status':'matched' if not issue_count else 'mismatch','started_at':state[0]['started_at'] if state else None,
            'checked_at':checked_at,'checked_rows':len(rows),'issue_count':issue_count,'issues':issues,
            'computed_balance':round(expected_net,8),'recorded_balance':recorded_last,
            'note':'This audit checks Folio’s cash-ledger arithmetic, movement signs, and buy/sell cash links. It is not a broker balance or statement reconciliation.'}
    def portfolio_weight_limits(self):
        items=self.rows('SELECT l.*,i.name FROM portfolio_weight_limits l JOIN instruments i ON i.symbol=l.symbol ORDER BY l.symbol')
        observations=self.rows('SELECT o.*,i.name FROM portfolio_weight_observations o JOIN instruments i ON i.symbol=o.symbol WHERE o.breached=1 ORDER BY o.observed_date DESC,o.symbol LIMIT 30')
        return {'items':items,'recent_breaches':observations,'policy':'Weights are checked only when every saved holding has a positive daily close from the same recent price date.'}
    def save_portfolio_weight_limit(self,p):
        if not isinstance(p,dict) or set(p)-{'symbol','max_weight_pct','enabled','note'}:raise ValueError('Use a ticker, maximum portfolio weight, enabled state, and optional note')
        symbol=str(p.get('symbol') or '').strip().upper()
        maximum=finite(p.get('max_weight_pct'),'maximum weight',0.1)
        if maximum>100:raise ValueError('Maximum weight cannot exceed 100 percent')
        enabled=p.get('enabled',True)
        if not isinstance(enabled,bool):raise ValueError('Enabled must be true or false')
        note=p.get('note','')
        if not isinstance(note,str) or len(note)>300:raise ValueError('Limit note must be under 300 characters')
        stamp=now()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            instrument=c.execute('SELECT verified,status FROM instruments WHERE symbol=?',(symbol,)).fetchone()
            if not instrument or not instrument['verified'] or instrument['status']!='watching':raise ValueError('Choose a confirmed active company')
            c.execute('''INSERT INTO portfolio_weight_limits(symbol,max_weight_pct,enabled,note,created_at,updated_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET max_weight_pct=excluded.max_weight_pct,enabled=excluded.enabled,note=excluded.note,updated_at=excluded.updated_at''',
                (symbol,maximum,int(enabled),note.strip(),stamp,stamp))
        return symbol
    def delete_portfolio_weight_limit(self,symbol):
        symbol=str(symbol or '').strip().upper()
        with self.db() as c:c.execute('DELETE FROM portfolio_weight_limits WHERE symbol=?',(symbol,))
        return symbol
    def evaluate_portfolio_weight_limits(self,moment=None):
        stamp=parse_time(moment or now()).astimezone(UTC)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            settings={row['key']:json.loads(row['value']) for row in c.execute('SELECT key,value FROM settings').fetchall() if row['key']!='initialized'}
            local=stamp.astimezone(ZoneInfo(settings.get('timezone','America/New_York')));observed_date=local.date().isoformat()
            limits=c.execute('SELECT * FROM portfolio_weight_limits WHERE enabled=1 ORDER BY symbol').fetchall()
            if not limits:return {'status':'no_limits','items':[]}
            positions=c.execute('SELECT p.symbol,p.quantity,i.verified,i.status FROM positions p LEFT JOIN instruments i ON i.symbol=p.symbol WHERE p.quantity>0 ORDER BY p.symbol').fetchall()
            if any(not row['verified'] or row['status']!='watching' for row in positions):return {'status':'unverified_positions','items':[]}
            if not positions:return {'status':'no_positions','items':[]}
            marked=[]
            for position_row in positions:
                bar=c.execute('SELECT date,close FROM bars WHERE symbol=? ORDER BY date DESC LIMIT 1',(position_row['symbol'],)).fetchone()
                if not bar or float(bar['close'])<=0:return {'status':'incomplete_prices','items':[]}
                marked.append((position_row,bar))
            price_dates={bar['date'] for _,bar in marked}
            if len(price_dates)!=1:return {'status':'unaligned_prices','items':[]}
            price_date=next(iter(price_dates))
            try:lag=(local.date()-dt.date.fromisoformat(price_date)).days
            except ValueError:return {'status':'invalid_price_date','items':[]}
            if lag<0 or lag>4:return {'status':'stale_prices','price_date':price_date,'items':[]}
            values={row['symbol']:float(row['quantity'])*float(bar['close']) for row,bar in marked};total=sum(values.values())
            if not math.isfinite(total) or total<=0:return {'status':'invalid_valuation','items':[]}
            if any(limit['symbol'] not in values for limit in limits):return {'status':'limit_without_current_position','price_date':price_date,'items':[]}
            outcomes=[];alerts=[]
            for limit in limits:
                weight=values.get(limit['symbol'],0)/total*100;maximum=float(limit['max_weight_pct']);breached=weight>maximum
                same=c.execute('SELECT breached FROM portfolio_weight_observations WHERE symbol=? AND observed_date=?',(limit['symbol'],observed_date)).fetchone()
                prior=same or c.execute('SELECT breached FROM portfolio_weight_observations WHERE symbol=? AND observed_date<? ORDER BY observed_date DESC LIMIT 1',(limit['symbol'],observed_date)).fetchone()
                c.execute('''INSERT INTO portfolio_weight_observations(symbol,observed_date,price_date,weight_pct,max_weight_pct,breached,observed_at)
                    VALUES(?,?,?,?,?,?,?) ON CONFLICT(symbol,observed_date) DO UPDATE SET price_date=excluded.price_date,weight_pct=excluded.weight_pct,
                    max_weight_pct=excluded.max_weight_pct,breached=excluded.breached,observed_at=excluded.observed_at''',
                    (limit['symbol'],observed_date,price_date,weight,maximum,int(breached),stamp.isoformat()))
                if breached and (not prior or not bool(prior['breached'])):
                    alerts.append((f'portfolio-weight:{limit["symbol"]}:{observed_date}',None,limit['symbol'],'portfolio_weight_limit',
                        f'{limit["symbol"]} above your weight limit',f'Observed daily-close weight {weight:.2f}% exceeded your {maximum:.2f}% limit on {price_date}. All saved holdings had aligned recent closes. This is a portfolio concentration notice, not a trade instruction.',
                        f'https://www.nasdaq.com/market-activity/stocks/{limit["symbol"].lower()}',stamp.isoformat(),None,None))
                outcomes.append({'symbol':limit['symbol'],'weight_pct':weight,'max_weight_pct':maximum,'breached':breached,'price_date':price_date})
            if alerts:c.executemany('INSERT OR IGNORE INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)',alerts)
        return {'status':'checked','price_date':price_date,'observed_date':observed_date,'items':outcomes}
    def post_portfolio_split(self,p):
        """Record a user-confirmed stock split locally, with retry protection."""
        if not isinstance(p,dict) or set(p)-{'symbol','ratio','note','request_id'}:raise ValueError('Invalid split details')
        symbol=str(p.get('symbol') or '').strip().upper();request_id=p.get('request_id')
        if not isinstance(request_id,str) or not re.fullmatch(r'[A-Za-z0-9-]{16,80}',request_id):raise ValueError('Invalid split entry reference')
        ratio=finite(p.get('ratio'),'split ratio',0.000001)
        if ratio>1000 or ratio==1:raise ValueError('Choose a split ratio other than 1, up to 1,000')
        note=p.get('note','')
        if not isinstance(note,str) or len(note)>400 or any(ord(char)<32 and char not in '\t\n\r' for char in note):raise ValueError('Split note must be plain text under 400 characters')
        fingerprint=hashlib.sha256(json.dumps({'symbol':symbol,'ratio':ratio,'note':note},sort_keys=True,allow_nan=False).encode()).hexdigest()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            prior=c.execute('SELECT fingerprint,response FROM portfolio_split_requests WHERE request_id=?',(request_id,)).fetchone()
            if prior:
                if prior['fingerprint']!=fingerprint:raise ValueError('This split reference was already used for different details')
                return json.loads(prior['response'])
            instrument=c.execute('SELECT verified,status FROM instruments WHERE symbol=?',(symbol,)).fetchone()
            if not instrument or not instrument['verified'] or instrument['status']!='watching':raise ValueError('Choose a confirmed active company')
            current=c.execute('SELECT quantity,avg_cost FROM positions WHERE symbol=?',(symbol,)).fetchone()
            if not current or current['quantity']<=0:raise ValueError('Choose a current holding')
            before={'quantity':float(current['quantity']),'avg_cost':float(current['avg_cost'])}
            latest=c.execute('SELECT after_quantity,after_avg_cost FROM portfolio_activity WHERE symbol=? ORDER BY rowid DESC LIMIT 1',(symbol,)).fetchone()
            if not latest or not math.isclose(latest['after_quantity'],before['quantity'],rel_tol=1e-9,abs_tol=1e-7) or not math.isclose(latest['after_avg_cost'],before['avg_cost'],rel_tol=1e-9,abs_tol=1e-7):raise ValueError('Saved holding differs from its activity history; check holdings before recording a split')
            after={'quantity':before['quantity']*ratio,'avg_cost':before['avg_cost']/ratio}
            if not all(math.isfinite(value) for value in after.values()) or after['quantity']<=0 or after['avg_cost']<0:raise ValueError('Split values are outside the supported range')
            stamp=now();detail=f'Stock split: {ratio:g} new shares per old share. {note}'.strip()
            self.record_position_change(c,symbol,before,after,'corporate_action',stamp)
            self.record_portfolio_activity(c,symbol,'adjustment',abs(after['quantity']-before['quantity']),None,0,None,before,after,stamp,'corporate_split',detail)
            c.execute('UPDATE positions SET quantity=?,avg_cost=?,updated_at=? WHERE symbol=?',(after['quantity'],after['avg_cost'],stamp,symbol))
            result={'symbol':symbol,'ratio':ratio,'before':before,'after':after}
            c.execute('INSERT INTO portfolio_split_requests VALUES(?,?,?)',(request_id,fingerprint,json.dumps(result,allow_nan=False)))
        return result
    def post_portfolio_trade(self,p):
        """Record a completed trade locally; never submit a broker order."""
        if not isinstance(p,dict) or set(p)-{'symbol','side','quantity','unit_price','fees','occurred_at','note','request_id'}:raise ValueError('Invalid trade details')
        symbol=str(p.get('symbol') or '').strip().upper();side=p.get('side');request_id=p.get('request_id')
        if side not in ('buy','sell'):raise ValueError('Choose buy or sell')
        if not isinstance(request_id,str) or not re.fullmatch(r'[A-Za-z0-9-]{16,80}',request_id):raise ValueError('Invalid trade entry reference')
        if not p.get('occurred_at'):raise ValueError('Include the trade date')
        quantity=finite(p.get('quantity'),'shares',0);price=finite(p.get('unit_price'),'share price',0);fees=finite(p.get('fees',0),'fees',0)
        if quantity<=0 or price<=0:raise ValueError('Shares and share price must be greater than zero')
        note=p.get('note','')
        if not isinstance(note,str) or len(note)>500 or any(ord(char)<32 and char not in '\t\n\r' for char in note):raise ValueError('Trade note must be plain text under 500 characters')
        occurred=parse_time(p['occurred_at']).astimezone(UTC);stamp=occurred.isoformat()
        if occurred>dt.datetime.now(UTC)+dt.timedelta(minutes=5):raise ValueError('Trade date cannot be in the future')
        normalized={'symbol':symbol,'side':side,'quantity':quantity,'unit_price':price,'fees':fees,'occurred_at':stamp,'note':note}
        fingerprint=hashlib.sha256(json.dumps(normalized,sort_keys=True,allow_nan=False).encode()).hexdigest()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            prior=c.execute('SELECT fingerprint,response FROM portfolio_trade_requests WHERE request_id=?',(request_id,)).fetchone()
            if prior:
                if prior['fingerprint']!=fingerprint:raise ValueError('This trade reference was already used for different details')
                return json.loads(prior['response'])
            instrument=c.execute('SELECT verified,status FROM instruments WHERE symbol=?',(symbol,)).fetchone()
            if not instrument or not instrument['verified'] or instrument['status']!='watching':raise ValueError('Choose a confirmed active company')
            for table in ('portfolio_activity_state','portfolio_cash_state'):
                state=c.execute(f'SELECT started_at FROM {table} WHERE id=1').fetchone()
                if not state or occurred<parse_time(state['started_at']).astimezone(UTC):raise ValueError('Trade date is before the portfolio and cash ledgers began')
            current=c.execute('SELECT quantity,avg_cost FROM positions WHERE symbol=?',(symbol,)).fetchone()
            before={'quantity':float(current['quantity']),'avg_cost':float(current['avg_cost'])} if current else None
            latest=c.execute('SELECT after_quantity,after_avg_cost FROM portfolio_activity WHERE symbol=? ORDER BY rowid DESC LIMIT 1',(symbol,)).fetchone()
            latest_quantity=float(latest['after_quantity']) if latest else 0.0
            latest_cost=float(latest['after_avg_cost']) if latest else 0.0
            if not math.isclose(latest_quantity,before['quantity'] if before else 0.0,rel_tol=1e-9,abs_tol=1e-7) or not math.isclose(latest_cost,before['avg_cost'] if before else 0.0,rel_tol=1e-9,abs_tol=1e-7):raise ValueError('Saved holding differs from its activity history; check holdings against history before recording a trade')
            self.assert_cash_arithmetic(c)
            old_quantity=before['quantity'] if before else 0.0;old_cost=before['avg_cost'] if before else 0.0
            if side=='buy':
                new_quantity=old_quantity+quantity;new_cost=(old_quantity*old_cost+quantity*price+fees)/new_quantity;realized=0.0
            else:
                if quantity>old_quantity:raise ValueError('You cannot sell more shares than the saved position')
                if fees>quantity*price:raise ValueError('Fees cannot exceed the sale proceeds')
                new_quantity=old_quantity-quantity;new_cost=old_cost if new_quantity else 0.0;realized=quantity*(price-old_cost)-fees
            if not all(math.isfinite(x) for x in (new_quantity,new_cost,realized,quantity*price)):raise ValueError('Trade values are outside the supported range')
            after={'quantity':new_quantity,'avg_cost':new_cost} if new_quantity>0 else None
            self.record_position_change(c,symbol,before,after,'trade',stamp)
            activity_id=self.record_portfolio_activity(c,symbol,side,quantity,price,fees,realized,before,after,stamp,'manual_trade',note)
            cash_amount=-(quantity*price+fees) if side=='buy' else quantity*price-fees
            self.record_cash_activity(c,'trade_buy' if side=='buy' else 'trade_sell',cash_amount,symbol,activity_id,stamp,'Cash effect of recorded trade')
            if after:c.execute('INSERT OR REPLACE INTO positions VALUES(?,?,?,?)',(symbol,new_quantity,new_cost,now()))
            else:c.execute('DELETE FROM positions WHERE symbol=?',(symbol,))
            result={'symbol':symbol,'side':side,'quantity':quantity,'unit_price':price,'fees':fees,'realized_pl':realized,'position':after}
            c.execute('INSERT INTO portfolio_trade_requests VALUES(?,?,?)',(request_id,fingerprint,json.dumps(result,allow_nan=False)))
        return result
    def reverse_portfolio_trade(self,activity_id):
        """Undo the latest recorded trade for a ticker with linked audit entries."""
        if not isinstance(activity_id,str) or not re.fullmatch(r'[a-f0-9]{32}',activity_id):raise ValueError('Choose a valid recorded trade')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            prior_reversal=c.execute('SELECT reversal_activity_id FROM trade_reversals WHERE original_activity_id=?',(activity_id,)).fetchone()
            if prior_reversal:return {'reversal_activity_id':prior_reversal['reversal_activity_id'],'already_reversed':True}
            target=c.execute('SELECT rowid,* FROM portfolio_activity WHERE id=?',(activity_id,)).fetchone()
            if not target or target['action'] not in ('buy','sell'):raise ValueError('Choose a recorded buy or sell')
            latest=c.execute('SELECT id FROM portfolio_activity WHERE symbol=? ORDER BY rowid DESC LIMIT 1',(target['symbol'],)).fetchone()
            if not latest or latest['id']!=activity_id:raise ValueError('Only the latest position activity for this ticker can be reversed')
            if not self._verify_portfolio_activity_rows(c.execute('SELECT * FROM portfolio_activity ORDER BY rowid').fetchall())['ok']:raise ValueError('Portfolio activity integrity failed; restore a verified backup')
            self.assert_cash_arithmetic(c)
            current_row=c.execute('SELECT quantity,avg_cost FROM positions WHERE symbol=?',(target['symbol'],)).fetchone()
            current={'quantity':float(current_row['quantity']),'avg_cost':float(current_row['avg_cost'])} if current_row else None
            expected={'quantity':float(target['after_quantity']),'avg_cost':float(target['after_avg_cost'])} if target['after_quantity']>0 else None
            if current!=expected:raise ValueError('The current holding no longer matches this trade')
            cash=c.execute("SELECT kind,amount,symbol FROM portfolio_cash_activity WHERE related_activity_id=? AND kind IN ('trade_buy','trade_sell')",(activity_id,)).fetchall()
            kind='trade_buy' if target['action']=='buy' else 'trade_sell'
            expected_cash=-(target['quantity']*target['unit_price']+target['fees']) if target['action']=='buy' else target['quantity']*target['unit_price']-target['fees']
            if len(cash)!=1 or cash[0]['kind']!=kind or cash[0]['symbol']!=target['symbol'] or not math.isclose(cash[0]['amount'],expected_cash,rel_tol=1e-9,abs_tol=1e-6):raise ValueError('Trade cash link is missing or inconsistent; check the cash ledger')
            before={'quantity':float(target['before_quantity']),'avg_cost':float(target['before_avg_cost'])} if target['before_quantity']>0 else None
            stamp=now();self.record_position_change(c,target['symbol'],current,before,'trade',stamp)
            reversed_realized=-float(target['realized_pl'] or 0)
            if reversed_realized==0:reversed_realized=0.0
            reversal_id=self.record_portfolio_activity(c,target['symbol'],'adjustment',target['quantity'],None,0,reversed_realized,current,before,stamp,'trade_reversal',f'Reversal of recorded trade {activity_id}')
            if before:c.execute('INSERT OR REPLACE INTO positions VALUES(?,?,?,?)',(target['symbol'],before['quantity'],before['avg_cost'],stamp))
            else:c.execute('DELETE FROM positions WHERE symbol=?',(target['symbol'],))
            self.record_cash_activity(c,'adjustment',-float(cash[0]['amount']),target['symbol'],activity_id,stamp,f'Reversal of recorded trade {activity_id}')
            c.execute('INSERT INTO trade_reversals VALUES(?,?,?,?)',(activity_id,reversal_id,stamp,''))
            return {'reversal_activity_id':reversal_id,'already_reversed':False}
    def reconcile_portfolio_activity(self):
        with self.db() as connection:
            connection.execute('BEGIN')
            rows=[dict(row) for row in connection.execute('SELECT rowid,* FROM portfolio_activity ORDER BY rowid LIMIT 100001').fetchall()]
            if len(rows)>100000:
                return {'status':'too_many_rows','activity_rows':0,'symbols_checked':0,'issue_count':0,'issues':[],
                    'integrity':{'ok':False,'checked_rows':0},'checked_at':now(),
                    'note':'The activity history exceeds this check’s limit; Folio did not claim that positions reconcile.'}
            integrity=self._verify_portfolio_activity_rows(rows)
            current_rows=[dict(row) for row in connection.execute('SELECT symbol,quantity,avg_cost FROM positions').fetchall()]
        states={};issues=[]
        def same(a,b):return math.isclose(float(a or 0),float(b or 0),rel_tol=1e-9,abs_tol=1e-7)
        for row in rows:
            symbol=row['symbol'];prior=states.get(symbol,{'quantity':0.0,'avg_cost':0.0})
            if not same(prior['quantity'],row['before_quantity']) or not same(prior['avg_cost'],row['before_avg_cost']):
                issues.append({'kind':'activity_discontinuity','symbol':symbol,'activity_id':row['id'],'expected_before':prior,
                    'recorded_before':{'quantity':row['before_quantity'],'avg_cost':row['before_avg_cost']}})
            states[symbol]={'quantity':float(row['after_quantity'] or 0),'avg_cost':float(row['after_avg_cost'] or 0)}
        current={row['symbol']:{'quantity':float(row['quantity']),'avg_cost':float(row['avg_cost'])} for row in current_rows}
        for symbol in sorted(set(states)|set(current)):
            expected=states.get(symbol,{'quantity':0.0,'avg_cost':0.0});actual=current.get(symbol,{'quantity':0.0,'avg_cost':0.0})
            if not same(expected['quantity'],actual['quantity']) or not same(expected['avg_cost'],actual['avg_cost']):
                issues.append({'kind':'position_mismatch','symbol':symbol,'ledger_position':expected,'current_position':actual})
        status='integrity_failed' if not integrity['ok'] else 'mismatch' if issues else 'matched'
        return {'status':status,'activity_rows':len(rows),'symbols_checked':len(set(states)|set(current)),'issue_count':len(issues),
                'issues':issues[:100],'integrity':integrity,'checked_at':now(),
                'note':'This compares saved positions to Folio ledger entries only; it does not reconcile against a broker or statement.'}
    def portfolio_activity_view(self):
        """Return a bounded history and whole-ledger integrity from one snapshot."""
        with self.db() as c:
            c.execute('BEGIN')
            start=c.execute('SELECT started_at FROM portfolio_activity_state WHERE id=1').fetchone()
            rows=c.execute('SELECT rowid,* FROM portfolio_activity ORDER BY rowid').fetchall()
            integrity=self._verify_portfolio_activity_rows(rows)
            reversed_ids={row['original_activity_id'] for row in c.execute('SELECT original_activity_id FROM trade_reversals')}
            latest={row['symbol']:row['id'] for row in rows}
            items=[{**{key:row[key] for key in ('id','symbol','action','before_quantity','before_avg_cost','after_quantity','after_avg_cost','occurred_at','source','note')},'reversed':row['id'] in reversed_ids,'can_reverse':row['action'] in ('buy','sell') and row['id']==latest[row['symbol']] and row['id'] not in reversed_ids} for row in reversed(rows[-200:])]
        return {'started_at':start['started_at'] if start else None,'items':items,'total':len(rows),'integrity':integrity}
    def bars(self,symbol):return self.rows('SELECT * FROM bars WHERE symbol=? ORDER BY date',(symbol,))
    def bars_for_symbols(self,symbols):
        """Load several companies' histories in one indexed read for a dashboard snapshot."""
        symbols=tuple(dict.fromkeys(symbols))
        if not symbols:return {}
        grouped={symbol:[] for symbol in symbols}
        placeholders=','.join('?' for _ in symbols)
        with self.db() as c:
            rows=c.execute(f'SELECT * FROM bars WHERE symbol IN ({placeholders}) ORDER BY symbol,date',symbols).fetchall()
        for row in rows:grouped[row['symbol']].append(dict(row))
        return grouped
    def market_data_history_audit(self,moment=None):
        from .market_data_audit import audit_daily_price_history,audit_price_jumps
        instruments=self.rows("SELECT symbol,name FROM instruments WHERE verified=1 AND status='watching' ORDER BY symbol LIMIT 500")
        symbols=[item['symbol'] for item in instruments];by_symbol={symbol:[] for symbol in symbols}
        if symbols:
            marks=','.join('?' for _ in symbols)
            rows=self.rows(f'''WITH ranked AS (
                SELECT symbol,date,close,open,high,low,volume,source,
                       COUNT(*) OVER(PARTITION BY symbol) AS stored_count,
                       ROW_NUMBER() OVER(PARTITION BY symbol ORDER BY date DESC) AS rank
                FROM bars WHERE symbol IN ({marks}))
                SELECT symbol,date,close,open,high,low,volume,source,stored_count
                FROM ranked WHERE rank<=1000 ORDER BY symbol,date''',symbols)
            for row in rows:by_symbol[row['symbol']].append({**row,'_stored_count':row['stored_count']})
        result=audit_daily_price_history(instruments,by_symbol,self.settings()['timezone'],moment)
        result['universe_truncated']=max(0,self.rows("SELECT COUNT(*) AS n FROM instruments WHERE verified=1 AND status='watching'")[0]['n']-len(instruments))
        result['large_close_changes']=audit_price_jumps(by_symbol)
        return result
    def portfolio_return_correlation(self,sessions=60,symbols=None):
        from .portfolio_correlation import interval_returns,correlation
        if isinstance(sessions,bool) or not isinstance(sessions,int) or sessions not in (20,60,120,252):raise ValueError('Choose 20, 60, 120, or 252 trading sessions')
        # Select the eligible holdings and every price series from one database
        # snapshot so a new holding or bar cannot shift only part of the matrix.
        with self.db() as connection:
            connection.execute('BEGIN')
            available=connection.execute('SELECT p.symbol FROM positions p JOIN instruments i ON i.symbol=p.symbol WHERE p.quantity>0 AND i.verified=1 AND i.status=\'watching\' ORDER BY p.symbol').fetchall()
            available_symbols=[row['symbol'] for row in available]
            if symbols is None:chosen=available_symbols[:12]
            else:
                if not isinstance(symbols,list) or len(symbols)>12 or any(not isinstance(symbol,str) for symbol in symbols):raise ValueError('Select up to 12 current holdings')
                chosen=list(dict.fromkeys(symbol.strip().upper() for symbol in symbols))
                if any(symbol not in available_symbols for symbol in chosen):raise ValueError('Every correlation ticker must be a confirmed current holding')
            series={};coverage=[]
            if len(chosen)>=2:
                for symbol in chosen:
                    bars=[dict(row) for row in connection.execute('SELECT date,close FROM bars WHERE symbol=? ORDER BY date DESC LIMIT ?', (symbol,sessions+1)).fetchall()][::-1]
                    returns=interval_returns(bars);series[symbol]=returns
                    coverage.append({'symbol':symbol,'bar_count':len(bars),'return_intervals':len(returns),'first_date':bars[0]['date'] if bars else None,'latest_date':bars[-1]['date'] if bars else None})
        if len(chosen)<2:return {'sessions':sessions,'symbols':chosen,'available_symbols':available_symbols,'matrix':[],'coverage':[],'minimum_observations':20,'note':'Select at least two current holdings.'}
        matrix=[]
        for left in chosen:
            row=[]
            for right in chosen:row.append(correlation(series[left],series[right],expected_observations=sessions))
            matrix.append(row)
        dates={entry['latest_date'] for entry in coverage if entry['latest_date']}
        return {'sessions':sessions,'symbols':chosen,'available_symbols':available_symbols,'matrix':matrix,'coverage':coverage,
                'minimum_observations':20,'latest_dates_aligned':len(dates)==1 and all(entry['latest_date'] for entry in coverage),'as_of':min(dates) if dates and all(entry['latest_date'] for entry in coverage) else None,
                'note':'Pairwise Pearson correlation of matching close-to-close date intervals. Missing interval pairs are excluded; fewer than 20 shared returns shows no coefficient. Historical correlation is descriptive and can change.'}
    def portfolio_historical_risk(self):
        from .market_calendar import sessions_between
        from .portfolio_risk import summarize_portfolio_risk
        with self.db() as connection:
            connection.execute('BEGIN')
            positions=[dict(row) for row in connection.execute('''SELECT p.symbol,p.quantity FROM positions p
                JOIN instruments i ON i.symbol=p.symbol
                WHERE p.quantity>0 AND i.verified=1 AND i.status='watching' ORDER BY p.symbol''').fetchall()]
            if not positions:
                return summarize_portfolio_risk([],{},[],False)
            rows=connection.execute('''WITH ranked AS (
                SELECT b.symbol,b.date,b.close,b.source,
                       ROW_NUMBER() OVER(PARTITION BY b.symbol ORDER BY b.date DESC) AS rank
                FROM bars b JOIN positions p ON p.symbol=b.symbol
                JOIN instruments i ON i.symbol=p.symbol
                WHERE p.quantity>0 AND i.verified=1 AND i.status='watching'
            ) SELECT symbol,date,close,source FROM ranked WHERE rank<=253 ORDER BY symbol,date''').fetchall()
        bars_by_symbol={position['symbol']:[] for position in positions}
        for row in rows:
            bars_by_symbol.setdefault(row['symbol'],[]).append(dict(row))
        all_dates=[row['date'] for values in bars_by_symbol.values() for row in values]
        if not all_dates:
            return summarize_portfolio_risk(positions,bars_by_symbol,[],True)
        session_dates,_,calendar_verified=sessions_between(min(all_dates),max(all_dates))
        return summarize_portfolio_risk(positions,bars_by_symbol,session_dates,calendar_verified)
    def put_bars(self,symbol,bars,source='Massive · end of day'):
        clean=[]
        for b in bars:
            dt.date.fromisoformat(b['date']);close=finite(b['close'],'close',0)
            if close<=0:raise ValueError('Closing price must be positive')
            clean.append((symbol,b['date'],close,finite(b.get('open',close),'open',0),finite(b.get('high',close),'high',0),finite(b.get('low',close),'low',0),finite(b['volume'],'volume',0),source,now()))
        with self.db() as c:c.executemany('INSERT OR REPLACE INTO bars VALUES(?,?,?,?,?,?,?,?,?)',clean)
    def live_quotes(self):return {r['symbol']:r for r in self.rows('SELECT * FROM live_quotes')}
    def put_market_benchmark_quote(self,symbol,quote):
        """Persist a market reference separately from tracked companies and alerts."""
        if symbol not in MARKET_BENCHMARKS:raise ValueError('Unknown market reference')
        stamp=parse_time(quote['timestamp']).astimezone(UTC)
        if stamp>dt.datetime.now(UTC)+dt.timedelta(minutes=3):raise ValueError('Market timestamp is unexpectedly in the future')
        close=finite(quote['close'],'benchmark price',0)
        if close<=0:raise ValueError('Benchmark price must be positive')
        previous=finite(quote['previous_close'],'benchmark previous close',0) if quote.get('previous_close') is not None else None
        if previous is not None and previous<=0:raise ValueError('Benchmark previous close must be positive')
        feed=str(quote.get('feed') or 'iex')
        if feed not in PRICE_FEEDS:raise ValueError('Unsupported price feed')
        with self.db() as c:
            old=c.execute('SELECT timestamp FROM market_benchmark_quotes WHERE symbol=?',(symbol,)).fetchone()
            if old and parse_time(old['timestamp'])>stamp:return False
            c.execute('INSERT OR REPLACE INTO market_benchmark_quotes VALUES(?,?,?,?,?,?)',
                      (symbol,close,previous,stamp.isoformat(),feed,now()))
        return True
    def market_benchmark_quotes(self):
        saved={row['symbol']:row for row in self.rows('SELECT * FROM market_benchmark_quotes')}
        result=[]
        for symbol,name in MARKET_BENCHMARKS.items():
            row=saved.get(symbol)
            close=row['close'] if row else None;previous=row['previous_close'] if row else None
            change=100*(close/previous-1) if close is not None and previous is not None and previous>0 else None
            result.append({'symbol':symbol,'name':name,'close':close,'previous_close':previous,
                           'change_pct':change,'timestamp':row['timestamp'] if row else None,
                           'feed':row['feed'] if row else None,'updated_at':row['updated_at'] if row else None})
        return result
    def clear_live_quotes(self):
        """Drop the current-quote cache when the selected feed changes."""
        with self.db() as c:c.execute('DELETE FROM live_quotes')
    def intraday_bars(self,symbol,limit=390,feed=None,session=None):
        limit=max(1,min(int(limit),2000))
        if feed not in PRICE_FEEDS:feed=None
        query='SELECT timestamp AS date,open,high,low,close,volume,feed FROM intraday_bars WHERE symbol=?'
        args=[symbol]
        if feed:
            query+=' AND feed=?';args.append(feed)
        if session is not None:
            day=dt.date.fromisoformat(session)
            market_zone=ZoneInfo('America/New_York')
            start=dt.datetime.combine(day,dt.time.min,tzinfo=market_zone).astimezone(UTC).isoformat()
            end=dt.datetime.combine(day+dt.timedelta(days=1),dt.time.min,tzinfo=market_zone).astimezone(UTC).isoformat()
            query+=' AND timestamp>=? AND timestamp<?';args.extend((start,end))
        rows=self.rows(query+' ORDER BY timestamp DESC LIMIT ?',(*args,limit))[::-1]
        for row in rows:
            row['source']=price_feed(row.get('feed'))['bar_source']
            row.pop('feed',None)
        return rows
    def record_iex_trade_checks(self,quotes,checked_at=None):
        """Persist bounded IEX samples for confirmed companies and market references."""
        if not isinstance(quotes,dict):return 0
        checked=parse_time(checked_at or now()).astimezone(UTC)
        rows=[]
        for symbol,quote in quotes.items():
            if not isinstance(symbol,str) or not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,9}',symbol) or not isinstance(quote,dict):continue
            try:
                price=finite(quote.get('price'),'trade price',0)
                traded=parse_time(quote.get('traded_at')).astimezone(UTC)
                if price<=0 or traded>checked+dt.timedelta(minutes=1):continue
            except (TypeError,ValueError,AttributeError):continue
            rows.append((symbol,checked.isoformat(),traded.isoformat(),price))
        if not rows:return 0
        cutoff=(checked-dt.timedelta(days=35)).isoformat()
        with self.db() as c:
            active={row['symbol'] for row in c.execute("SELECT symbol FROM instruments WHERE verified=1 AND status='watching'").fetchall()}|set(MARKET_BENCHMARKS)
            rows=[row for row in rows if row[0] in active]
            if not rows:return 0
            c.executemany('INSERT INTO iex_trade_checks(symbol,checked_at,traded_at,price) VALUES(?,?,?,?)',rows)
            c.execute('DELETE FROM iex_trade_checks WHERE checked_at<?',(cutoff,))
        return len(rows)
    def iex_trade_history(self,symbol,days=30):
        """Return bounded saved IEX samples for one confirmed active company."""
        if isinstance(days,bool) or not isinstance(days,int) or not 1<=days<=35:
            raise ValueError('Choose a history window from 1 to 35 days')
        cutoff=(dt.datetime.now(UTC)-dt.timedelta(days=days)).isoformat()
        return self.rows('SELECT checked_at,traded_at,price FROM iex_trade_checks WHERE symbol=? AND checked_at>=? ORDER BY checked_at ASC,id ASC LIMIT 500',(symbol,cutoff))
    def iex_trade_pair(self,symbol,from_checked_at,to_checked_at):
        """Return an exact persisted pair; never accept client-supplied prices."""
        try:
            start=parse_time(from_checked_at).astimezone(UTC).isoformat();end=parse_time(to_checked_at).astimezone(UTC).isoformat()
        except (TypeError,ValueError,AttributeError):return None
        if start>=end:return None
        rows=self.rows('SELECT checked_at,traded_at,price FROM iex_trade_checks WHERE symbol=? AND checked_at IN (?,?) ORDER BY checked_at',(symbol,start,end))
        if len(rows)!=2:return None
        previous,current=rows
        try:
            if previous['checked_at']!=start or current['checked_at']!=end or parse_time(current['traded_at'])<=parse_time(previous['traded_at']):return None
            if previous['price']<=0 or current['price']<=0:return None
            change=(current['price']/previous['price']-1)*100
            elapsed=max(0,(parse_time(current['checked_at'])-parse_time(previous['checked_at'])).total_seconds()/3600)
        except (TypeError,ValueError,KeyError,ZeroDivisionError):return None
        return {'previous_price':previous['price'],'previous_checked_at':previous['checked_at'],'previous_traded_at':previous['traded_at'],
            'current_price':current['price'],'current_checked_at':current['checked_at'],'current_traded_at':current['traded_at'],
            'change_pct':round(change,2),'elapsed_hours':round(elapsed,2)}
    def put_live_snapshot(self,symbol,quote,minute=None):
        stamp=parse_time(quote['timestamp']).astimezone(UTC)
        if stamp>dt.datetime.now(UTC)+dt.timedelta(minutes=3):raise ValueError('Market timestamp is unexpectedly in the future')
        close=finite(quote['close'],'live price',0)
        if close<=0:raise ValueError('Live price must be positive')
        feed=str(quote.get('feed') or 'iex')
        if feed not in PRICE_FEEDS:raise ValueError('Unsupported price feed')
        feed_name=price_feed(feed)['name']
        def optional(name):
            value=quote.get(name)
            return finite(value,name.replace('_',' '),0) if value is not None else None
        previous=optional('previous_close');opening=optional('open');high=optional('high');low=optional('low');volume=optional('volume')
        if previous is not None and previous<=0:raise ValueError('Previous close must be positive')
        if high is not None and low is not None and high<low:raise ValueError('Live high cannot be below the low')
        def quote_optional(name):
            try:return optional(name)
            except (TypeError,ValueError,OverflowError):return None
        bid=quote_optional('bid');ask=quote_optional('ask');bid_size=quote_optional('bid_size');ask_size=quote_optional('ask_size')
        quote_stamp=None
        if quote.get('quote_timestamp'):
            try:
                candidate=parse_time(quote['quote_timestamp']).astimezone(UTC)
                if candidate<=dt.datetime.now(UTC)+dt.timedelta(minutes=3):quote_stamp=candidate
            except (TypeError,ValueError,AttributeError):pass
        if bid is not None and bid<=0:bid=None;bid_size=None
        if ask is not None and ask<=0:ask=None;ask_size=None
        if quote_stamp is None:bid=ask=bid_size=ask_size=None
        if bid is not None and ask is not None and ask<bid:bid=ask=bid_size=ask_size=None
        def exchange(name):
            value=quote.get(name)
            if not isinstance(value,str):return None
            value=value.upper()
            return value if re.fullmatch(r'[A-Z0-9]{1,8}',value) else None
        bid_exchange=exchange('bid_exchange') if bid is not None else None
        ask_exchange=exchange('ask_exchange') if ask is not None else None
        old_close=None;old_stamp=None;old_high=None
        with self.db() as c:
            old=c.execute('SELECT close,timestamp,feed,high,quote_timestamp,bid,ask,bid_size,ask_size,bid_exchange,ask_exchange FROM live_quotes WHERE symbol=?',(symbol,)).fetchone()
            if old and parse_time(old['timestamp'])>stamp:return False
            if old and old['feed']==feed:
                old_close=old['close'];old_high=old['high'];old_stamp=parse_time(old['timestamp']).astimezone(UTC)
                try:old_quote_stamp=parse_time(old['quote_timestamp']).astimezone(UTC) if old['quote_timestamp'] else None
                except (TypeError,ValueError):old_quote_stamp=None
                if old_quote_stamp and (quote_stamp is None or old_quote_stamp>quote_stamp):
                    bid,ask,bid_size,ask_size=old['bid'],old['ask'],old['bid_size'],old['ask_size']
                    bid_exchange,ask_exchange=old['bid_exchange'],old['ask_exchange'];quote_stamp=old_quote_stamp
            c.execute('INSERT OR REPLACE INTO live_quotes(symbol,close,previous_close,open,high,low,volume,timestamp,feed,updated_at,bid,ask,bid_size,ask_size,quote_timestamp,bid_exchange,ask_exchange) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (symbol,close,previous,opening,high,low,volume,stamp.isoformat(),feed,now(),bid,ask,bid_size,ask_size,quote_stamp.isoformat() if quote_stamp else None,bid_exchange,ask_exchange))
            if minute:
                try:
                    barstamp=parse_time(minute['timestamp']).astimezone(UTC).isoformat()
                    op=finite(minute['open'],'minute open',0);hi=finite(minute['high'],'minute high',0);lo=finite(minute['low'],'minute low',0);cl=finite(minute['close'],'minute close',0);vol=finite(minute.get('volume',0),'minute volume',0)
                    if min(op,hi,lo,cl)<=0 or hi<max(op,lo,cl) or lo>min(op,hi,cl):raise ValueError('Invalid minute bar range')
                    c.execute('INSERT OR REPLACE INTO intraday_bars(symbol,timestamp,open,high,low,close,volume,feed) VALUES(?,?,?,?,?,?,?,?)',(symbol,barstamp,op,hi,lo,cl,vol,feed))
                except (KeyError,TypeError,ValueError):pass
            cutoff=(dt.datetime.now(UTC)-dt.timedelta(days=8)).isoformat()
            c.execute('DELETE FROM intraday_bars WHERE timestamp<?',(cutoff,))
        # A delayed or previous-session snapshot must not masquerade as a live signal.
        current=dt.datetime.now(UTC)
        market_zone=ZoneInfo('America/New_York')
        freshness=dt.timedelta(minutes=price_feed(feed)['freshness_minutes'])
        fresh=(dt.timedelta(0)<=current-stamp<=freshness
               and stamp.astimezone(market_zone).date()==current.astimezone(market_zone).date())
        same_session=old_stamp is not None and old_stamp.astimezone(ZoneInfo('America/New_York')).date()==stamp.astimezone(ZoneInfo('America/New_York')).date()
        observed_crossing=fresh and same_session and dt.timedelta(0)<stamp-old_stamp<=dt.timedelta(minutes=15)
        if old_close is not None and old_close!=close and observed_crossing:
            day=stamp.astimezone(ZoneInfo(self.settings()['timezone'])).date().isoformat()
            for kind,direction in [('price_above','above'),('price_below','below')]:
                for rule in self.matching_rules(symbol,kind):
                    if not self.rule_value(rule,old_close) and self.rule_value(rule,close):
                        threshold=rule['threshold']
                        self.create_alert(f'live:{symbol}:{rule["id"]}:{day}',None,symbol,kind,
                            f'{symbol} crossed {direction} ${threshold:,.2f} on {price_feed(feed)["alert_label"]}',
                            f'Price snapshot: ${close:,.4f} at {stamp.isoformat()} from {feed_name}. Price data alone does not establish the cause.',
                            f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        day=stamp.astimezone(ZoneInfo(self.settings()['timezone'])).date().isoformat()
        if (observed_crossing and old_high is not None and old_close is not None
                and old_high>=old_close>0 and high is not None and high>=close>old_high
                and self.rule_matches(symbol,'intraday_high')):
            market_day=stamp.astimezone(market_zone).date().isoformat()
            self.create_alert(f'intraday-high:{symbol}:{market_day}',None,symbol,'intraday_high',
                f'{symbol} moved above its prior observed session high',
                f'Snapshot of ${close:,.4f} above the previously reported session high of ${old_high:,.4f}. '
                f'Provider: {feed_name}. Observation time: {stamp.isoformat()}.',
                f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        if previous is not None and fresh:
            move=(close/previous-1)*100
            if self.rule_matches(symbol,'daily_move',abs(move)):
                self.create_alert(f'technical:{symbol}:daily_move:{day}',None,symbol,'daily_move',
                    f'{symbol} live move {move:+.2f}%',
                    f'Price snapshot at {stamp.isoformat()}: ${close:,.4f} versus prior close ${previous:,.4f} ({move:+.2f}%). This is an intraday reading, not a completed daily close. Source: {feed_name}. Price data alone does not establish the cause.',
                    f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        if fresh:
            pace_rules=self.matching_rules(symbol,'intraday_volume_pace')
            if pace_rules:
                from .market_screen_volume import symbol_intraday_volume_pace
                pace=symbol_intraday_volume_pace(self,symbol,stamp,feed)
                if pace is not None:
                    for rule in pace_rules:
                        if self.rule_value(rule,pace['ratio']):
                            self.create_alert(
                                f'intraday-volume-pace:{symbol}:{pace["session"]}:{rule["id"]}',None,symbol,
                                'intraday_volume_pace',
                                f'{symbol} 15-minute volume pace reached {pace["ratio"]:.2f}× its same-time average',
                                f'Completed regular-session bucket {pace["bucket_start"]}–{pace["bucket_end"]} ET: '
                                f'{pace["current_volume"]:,.0f} shares versus a {pace["average_volume"]:,.0f}-share '
                                f'average across {pace["baseline_sessions"]} prior saved sessions. '
                                f'Feed: {feed_name}. Latest bar: {pace["as_of"]}. This is a trade-volume activity '
                                f'signal; it does not establish price direction, cause, or expected return.',
                                f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        return True
    def put_financial_facts(self,symbol,facts):
        allowed={'revenue','operating_income','net_income','diluted_eps','operating_cash_flow','capital_expenditures','cash_and_equivalents','short_term_debt','long_term_debt','total_assets','shareholders_equity'}
        rows=[]
        for f in facts:
            if f.get('symbol')!=symbol or f.get('metric') not in allowed or f.get('period_type') not in {'quarter','annual','instant'}:continue
            period=dt.date.fromisoformat(f['period_end']).isoformat()
            filed=dt.date.fromisoformat(f['filed']).isoformat()
            value=finite(f['value'],'reported value')
            rows.append((symbol,f['metric'],period,f['period_type'],f.get('period_start',''),filed,str(f['form'])[:12],value,str(f['unit'])[:30],str(f['tag'])[:100],str(f['accession'])[:30],str(f['source_url'])[:500],now()))
        with self.db() as c:
            c.executemany('''INSERT INTO financial_facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(symbol,metric,period_end,period_type) DO UPDATE SET
                period_start=excluded.period_start,filed=excluded.filed,form=excluded.form,value=excluded.value,
                unit=excluded.unit,tag=excluded.tag,accession=excluded.accession,source_url=excluded.source_url,updated_at=excluded.updated_at
                WHERE excluded.filed>=financial_facts.filed''',rows)
            cutoff=(dt.date.today()-dt.timedelta(days=365*12)).isoformat()
            c.execute('DELETE FROM financial_facts WHERE symbol=? AND period_end<?',(symbol,cutoff))
    def financial_facts(self,symbol):
        return self.rows('SELECT metric,period_end,period_type,period_start,filed,form,value,unit,tag,source_url,updated_at FROM financial_facts WHERE symbol=? ORDER BY period_end DESC,metric',(symbol,))
    def source(self,id,label,status,message='',success=False):
        stamp=now()
        with self.db() as c:
            old=c.execute('SELECT last_success FROM sources WHERE id=?',(id,)).fetchone()
            c.execute('INSERT OR REPLACE INTO sources VALUES(?,?,?,?,?,?)',(id,label,status,message,stamp if success else old[0] if old else None,stamp))
    def matching_rules(self,symbol,kind):
        if symbol=='MACRO':
            return [r for r in self.rows('SELECT * FROM rules WHERE enabled=1 AND kind=? AND target_type=\'all\'',(kind,))]
        i=self.instrument(symbol)
        if not i or i['status'] in ['sold','archived','unverified'] or not i['verified']:return []
        matches=[]
        for r in self.rows('SELECT * FROM rules WHERE enabled=1 AND kind=?',(kind,)):
            match=r['target_type']=='all' or r['target_type']=='symbol' and r['target']==symbol or r['target_type']=='group' and r['target'] in i['groups']
            if match:matches.append(r)
        return matches
    def rule_matches(self,symbol,kind,value=None):
        return any(self.rule_value(r,value) for r in self.matching_rules(symbol,kind))
    @staticmethod
    def rule_value(r,value):
        return r['threshold'] is None or value is not None and (value<=r['threshold'] if r['kind'] in ['rsi_below','price_below','drawdown'] else value>=r['threshold'])
    def save_rule(self,r):
        kind=r.get('kind');typ=r.get('target_type');target=str(r.get('target',''))
        if kind not in ['filing','company','earnings','macro','rsi_below','rsi_above','daily_move','intraday_high','intraday_volume_pace','high52','low52','price_above','price_below','volume','drawdown','sma20_cross','sma50_cross','sma252_cross','macd_bullish_cross','macd_bearish_cross','bb_upper_cross','bb_lower_cross',*COMPANY_ALERT_LABELS]:raise ValueError('Unknown alert type')
        if typ not in ['all','symbol','group']:raise ValueError('Unknown rule target')
        if typ=='symbol' and not self.instrument(target):raise ValueError('Unknown ticker')
        if typ=='group' and target not in {g for i in self.instruments() for g in i['groups']}:raise ValueError('Unknown group')
        threshold=r.get('threshold')
        if kind in ['rsi_below','rsi_above','daily_move','price_above','price_below','volume','drawdown','intraday_volume_pace']:
            threshold=finite(threshold,'threshold')
            if kind in ['rsi_below','rsi_above'] and not 0<=threshold<=100 or kind=='drawdown' and not -100<=threshold<=0 or kind in ['price_above','price_below','volume','daily_move'] and threshold<0 or kind=='intraday_volume_pace' and not 1<=threshold<=100:raise ValueError('Threshold is outside the allowed range')
        else:threshold=None
        if not isinstance(r.get('enabled',True),bool):raise ValueError('Enabled must be true or false')
        id=str(r.get('id') or secrets.token_hex(8))[:100]
        with self.db() as c:c.execute('INSERT OR REPLACE INTO rules VALUES(?,?,?,?,?,?)',(id,kind,typ,target,int(r.get('enabled',True)),threshold))
        return id
    def create_alert(self,id,event_id,symbol,kind,title,body,url):
        with self.db() as c:c.execute('INSERT OR IGNORE INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)',(id,event_id,symbol,kind,title,body,url,now(),None,None))
    @staticmethod
    def _event_version_body(event):
        return {key:event.get(key) for key in ('id','symbol','kind','title','url','published_at','occurs_at','source','summary')}
    @staticmethod
    def _event_version_signature(event):
        def normalized(value):return re.sub(r'\s+',' ',str(value or '')).strip()
        def timestamp(value):
            try:return parse_time(value).astimezone(UTC).isoformat()
            except (ValueError,TypeError,AttributeError):return normalized(value)
        return (normalized(event.get('title')),normalized(event.get('summary')),
                normalized(event.get('url')),normalized(event.get('source')),
                timestamp(event.get('published_at')),timestamp(event.get('occurs_at')))
    @classmethod
    def _record_event_revision(cls,c,event_id,before,after,observed_at=None):
        latest=c.execute('SELECT MAX(revision) AS revision FROM event_versions WHERE event_id=?',(event_id,)).fetchone()['revision']
        if latest is None:
            c.execute('INSERT INTO event_versions VALUES(?,?,?,?,?)',(event_id,1,None,json.dumps(before,ensure_ascii=False),'initial'))
            latest=1
        before_signature=cls._event_version_signature(before);after_signature=cls._event_version_signature(after)
        if before_signature==after_signature:return False
        change_kind='content' if before_signature[:2]!=after_signature[:2] else 'metadata'
        c.execute('INSERT INTO event_versions VALUES(?,?,?,?,?)',
                  (event_id,latest+1,observed_at or now(),json.dumps(after,ensure_ascii=False),change_kind))
        return True
    def ingest_event(self,event,notify=True):
        with self.db() as c:
            prior=c.execute('SELECT * FROM events WHERE id=?',(event['id'],)).fetchone()
            cur=c.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?)',tuple(event.get(k) for k in ['id','symbol','kind','title','url','published_at','occurs_at','source','summary']))
            fresh=cur.rowcount>0
            if fresh:
                c.execute('INSERT INTO event_versions VALUES(?,?,?,?,?)',
                          (event['id'],1,now(),json.dumps(self._event_version_body(event),ensure_ascii=False),'initial'))
            elif prior:
                before=self._event_version_body(dict(prior))
                after=self._event_version_body({**before,**{key:(event.get(key) if event.get(key) is not None else before.get(key)) for key in before}})
                # The stable item identity keeps its original company and event kind.
                after['symbol']=before['symbol'];after['kind']=before['kind'];after['id']=before['id']
                if self._record_event_revision(c,event['id'],before,after):
                    c.execute('UPDATE events SET title=?,url=?,published_at=?,occurs_at=?,source=?,summary=? WHERE id=?',
                              tuple(after[key] for key in ('title','url','published_at','occurs_at','source','summary'))+(event['id'],))
            precision=event.get('source_date_precision')
            if precision in ('day','instant'):
                c.execute('INSERT INTO event_publication_precision VALUES(?,?) ON CONFLICT(event_id) DO UPDATE SET precision=excluded.precision',(event['id'],precision))
            elif prior and event.get('published_at') is not None and event['published_at']!=prior['published_at']:
                # A different source may replace the timestamp without reporting its precision.
                c.execute('DELETE FROM event_publication_precision WHERE event_id=?',(event['id'],))
            article_text=str(event.get('article_text') or '').strip()[:12000]
            if article_text and not event.get('occurs_at') and event.get('kind') in ('news','company'):
                saved=c.execute('SELECT article_text FROM event_article_content WHERE event_id=?',(event['id'],)).fetchone()
                if not saved or saved['article_text']!=article_text:
                    c.execute('INSERT INTO event_article_content VALUES(?,?,?) ON CONFLICT(event_id) DO UPDATE SET article_text=excluded.article_text,updated_at=excluded.updated_at',
                              (event['id'],article_text,now()))
            if fresh and notify and not event.get('occurs_at'):
                topics=[kind for kind in company_alert_topics(event) if self.rule_matches(event['symbol'],kind)]
                broad=self.rule_matches(event['symbol'],'company' if event['kind']=='news' else event['kind'])
                if topics or broad:
                    kind=topics[0] if topics else event['kind']
                    body=str(event.get('summary') or '')
                    if topics:body='Headline topics: '+', '.join(COMPANY_ALERT_LABELS[topic] for topic in topics)+'. Review the original release for context.\n'+body
                    c.execute('INSERT OR IGNORE INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)',('event:'+event['id'],event['id'],event['symbol'],kind,event['title'],body,event['url'],now(),None,None))
        return fresh
    def enrich_feed_excerpt(self,event):
        """Fill an empty saved issuer-feed excerpt without changing alert history."""
        summary=str(event.get('summary') or '').strip()[:5000]
        if not summary or event.get('occurs_at') or event.get('kind') not in ('news','company'):
            return False
        with self.db() as c:
            rows=c.execute("""SELECT * FROM events WHERE id=? AND symbol=? AND kind=? AND url=? AND source=?
                AND occurs_at IS NULL AND (summary IS NULL OR TRIM(summary)='')""",
                (event['id'],event['symbol'],event['kind'],event['url'],event['source'])).fetchall()
            if not rows:return False
            before=self._event_version_body(dict(rows[0]));after={**before,'summary':summary}
            self._record_event_revision(c,event['id'],before,after)
            changed=c.execute('UPDATE events SET summary=? WHERE id=?',(summary,event['id'])).rowcount
        return changed>0
    def update_filing_summary(self,event_id,summary):
        """Enrich a saved filing and its unread alert with deterministic source facts."""
        summary=str(summary or '').strip()[:5000]
        if not summary:return False
        with self.db() as c:
            rows=c.execute("SELECT * FROM events WHERE id=? AND kind='filing'",(event_id,)).fetchall()
            updated=0
            if rows and str(rows[0]['summary'] or '')!=summary:
                before=self._event_version_body(dict(rows[0]));after={**before,'summary':summary}
                self._record_event_revision(c,event_id,before,after)
                updated=c.execute("UPDATE events SET summary=? WHERE id=? AND kind='filing'",(summary,event_id)).rowcount
            if updated:c.execute("UPDATE alerts SET body=? WHERE event_id=? AND kind='filing' AND read_at IS NULL",(summary,event_id))
        return updated>0
    def save_event(self,e):
        from .providers import public_url
        symbol=str(e.get('symbol','')).upper();i=self.instrument(symbol)
        if not i or not i['verified'] or i['status']!='watching':raise ValueError('Choose a confirmed active ticker')
        title=str(e.get('title','')).strip();url=public_url(e.get('url',''))
        if not title or len(title)>400:raise ValueError('Provide a title under 400 characters')
        occurs=parse_time(e['occurs_at']).astimezone(UTC).isoformat()
        kind=e.get('kind','earnings')
        if kind not in ['earnings','company']:raise ValueError('Choose earnings or company event')
        event={'id':secrets.token_hex(12),'symbol':symbol,'kind':kind,'title':title,'url':url,'published_at':now(),'occurs_at':occurs,'source':'Manually confirmed','summary':str(e.get('summary',''))[:1000]}
        self.ingest_event(event,notify=False)
        return event['id']
    def reminders(self,moment=None):
        t=moment or dt.datetime.now(UTC)
        for e in self.rows('SELECT * FROM events WHERE occurs_at IS NOT NULL'):
            event_time=parse_time(e['occurs_at'])
            if e['source']=='Federal Reserve FOMC Calendar':
                local_event=date_only_event_day(e,self.settings()['timezone'])
                local_now=t.astimezone(ZoneInfo(self.settings()['timezone'])).date()
                if local_now==local_event and self.rule_matches('MACRO','macro'):
                    self.create_alert(f"reminder:{e['id']}:date",e['id'],'MACRO','macro',e['title'],'Scheduled meeting date is today. The source does not specify an announcement time; check the official calendar.',e['url'])
                continue
            if e['source'].endswith(' (date only)'):
                local_event=date_only_event_day(e,self.settings()['timezone'])
                local_now=t.astimezone(ZoneInfo(self.settings()['timezone'])).date()
                reminder_hours=self.settings()['reminder_hours']
                if reminder_hours and self.rule_matches(e['symbol'],e['kind']):
                    # A source date with no event time supports calendar-day
                    # reminders only. Never turn the configured 1-hour reminder
                    # into an invented clock time.
                    for hours in sorted({h for h in reminder_hours if h>=24 and h%24==0},reverse=True):
                        days=hours//24
                        if local_event-dt.timedelta(days=days)==local_now:
                            day_label='day' if days==1 else 'days'
                            note=f"About {days} calendar {day_label} before the issuer-announced event date; the source does not specify an event time."
                            self.create_alert(f"reminder:{e['id']}:date:{hours}",e['id'],e['symbol'],e['kind'],e['title'],note,e['url'])
                if local_now==local_event and self.rule_matches(e['symbol'],e['kind']):
                    if reminder_hours:
                        note='Scheduled release date is today; the source does not specify a release time.' if e['symbol']=='MACRO' else 'Issuer-announced event date is today; the source does not specify an event time.'
                        self.create_alert(f"reminder:{e['id']}:date",e['id'],e['symbol'],e['kind'],e['title'],note,e['url'])
                continue
            if event_time<t:continue
            for hours in sorted(self.settings()['reminder_hours']):
                if event_time-dt.timedelta(hours=hours)<=t and self.rule_matches(e['symbol'],e['kind']):
                    self.create_alert(f"reminder:{e['id']}:{hours}",e['id'],e['symbol'],e['kind'],e['title'],f"Within {hours} hour(s) · {event_time.astimezone(ZoneInfo(self.settings()['timezone'])).strftime('%b %d, %I:%M %p %Z')}",e['url'])
                    break # A restart inside one hour must not send both missed lead times.
    def technical_alerts(self,symbol):
        bars=self.bars(symbol)
        if len(bars)<2:return
        current=calculate(bars);prior=calculate(bars[:-1]);stamp=bars[-1]['date'];close=bars[-1]['close'];prev=bars[-2]['close']
        readings={'rsi_below':current['rsi14'],'rsi_above':current['rsi14'],'price_above':close,'price_below':close,'volume':current['volume_ratio'],'drawdown':current['drawdown20']}
        for kind,value in readings.items():
            if value is None:continue
            # Fire when crossing a rule threshold, not every day spent beyond it.
            old={'rsi_below':prior['rsi14'],'rsi_above':prior['rsi14'],'price_above':prev,'price_below':prev,'volume':prior['volume_ratio'],'drawdown':prior['drawdown20']}[kind]
            crossed=[r for r in self.matching_rules(symbol,kind) if self.rule_value(r,value) and (old is None or not self.rule_value(r,old))]
            if crossed:
                description='Initial available reading meets threshold(s)' if old is None else 'Crossed threshold(s)'
                self.create_alert(f'technical:{symbol}:{kind}:{stamp}',None,symbol,kind,f'{symbol} · {kind.replace("_"," ")}',f'Daily close reading: {value:.2f}. {description}: {", ".join(str(r["threshold"]) for r in crossed)}. Data date {stamp}.',f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        move=current['daily_pct']
        if move is not None and self.rule_matches(symbol,'daily_move',abs(move)):
            self.create_alert(f'technical:{symbol}:daily_move:{stamp}',None,symbol,'daily_move',f'{symbol} daily move {move:+.2f}%',f'Completed daily close, {stamp}. The move is observed; its cause is not established by price data.','https://www.nasdaq.com/market-activity/stocks/'+symbol.lower())
        if len(bars)>=252:
            previous=bars[-252:-1]
            for kind,key,extreme in [('high52','high',max),('low52','low',min)]:
                boundary=extreme(b[key] for b in previous);value=bars[-1][key]
                new_extreme=value>boundary if kind=='high52' else value<boundary
                if new_extreme and self.rule_matches(symbol,kind):
                    self.create_alert(f'technical:{symbol}:{kind}:{stamp}',None,symbol,kind,f'{symbol} new 252-session {"high" if kind=="high52" else "low"}',f'{stamp}: {value:.2f}. Based on a 252-session rolling window, not calendar-day or intraday live coverage.','https://www.nasdaq.com/market-activity/stocks/'+symbol.lower())
        average=current['sma252'];previous_average=prior['sma252']
        if average is not None and previous_average is not None and ((prev<=previous_average and close>average) or (prev>=previous_average and close<average)) and self.rule_matches(symbol,'sma252_cross'):
            relation='above' if close>average else 'below'
            self.create_alert(f'technical:{symbol}:sma252_cross:{stamp}',None,symbol,'sma252_cross',f'{symbol} closed {relation} its 52-week average',f'Daily close {close:.2f} · 252-session average {average:.2f} · {close/average*100-100:+.2f}% · {stamp}.',f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        for period in [20,50]:
            a=current[f'sma{period}'];b=prior[f'sma{period}'];kind=f'sma{period}_cross'
            if a is not None and b is not None and (prev<=b and close>a or prev>=b and close<a) and self.rule_matches(symbol,kind):
                self.create_alert(f'technical:{symbol}:{kind}:{stamp}',None,symbol,kind,f'{symbol} crossed its {period}-day average',f'Daily close {close:.2f} · SMA {a:.2f} · {stamp}',f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        macd_values=(prior['macd'],prior['macd_signal'],current['macd'],current['macd_signal'])
        if all(value is not None for value in macd_values):
            old_line,old_signal,new_line,new_signal=macd_values
            cross='macd_bullish_cross' if old_line<=old_signal and new_line>new_signal else 'macd_bearish_cross' if old_line>=old_signal and new_line<new_signal else None
            if cross and self.rule_matches(symbol,cross):
                direction='bullish' if cross=='macd_bullish_cross' else 'bearish'
                self.create_alert(f'technical:{symbol}:{cross}:{stamp}',None,symbol,cross,
                    f'{symbol} MACD {direction} crossover',
                    f'Daily close signal: MACD {new_line:.4f} crossed its 9-period signal {new_signal:.4f} on {stamp}. Technical context only; this is not a price forecast.',
                    f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
        for kind,key,direction,condition in [
            ('bb_upper_cross','bb_upper20','above',lambda p,c,old,new: p<=old and c>new),
            ('bb_lower_cross','bb_lower20','below',lambda p,c,old,new: p>=old and c<new),
        ]:
            old_band=prior[key];new_band=current[key]
            if old_band is not None and new_band is not None and condition(prev,close,old_band,new_band) and self.rule_matches(symbol,kind):
                pct_b=current['bb_pct_b20']
                pct_text=f' · %B {pct_b:.1f}' if pct_b is not None else ''
                self.create_alert(f'technical:{symbol}:{kind}:{stamp}',None,symbol,kind,
                    f'{symbol} daily close moved {direction} the 20-session Bollinger band',
                    f'Daily close {close:.2f} crossed {direction} the 20-session band at {new_band:.2f}{pct_text} on {stamp}. Bands use a 20-session average and two population standard deviations; this describes volatility context, not a forecast.',
                    f'https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}')
    def snapshot(self):
        instruments=self.instruments();bars_by_symbol=self.bars_for_symbols(i['symbol'] for i in instruments)
        positions={p['symbol']:p for p in self.rows('SELECT * FROM positions')};live=self.live_quotes();total=0;priced=0;cost=0;unrealized=0;daily=0;day_count=0
        for i in instruments:
            bars=bars_by_symbol.get(i['symbol'],[]);latest=bars[-1] if bars else None;prev=bars[-2]['close'] if len(bars)>1 else None
            i['daily_quote']=latest
            i['daily_indicators']=calculate(bars)
            quote=live.get(i['symbol'])
            # A saved intraday snapshot from an earlier session must never replace
            # a newer completed daily close in price, technicals, or portfolio math.
            if quote and latest:
                quote_day=parse_time(quote['timestamp']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
                if quote_day<latest['date']:quote=None
            if quote:
                quote=dict(quote)
                quote['feed']=quote.get('feed') if quote.get('feed') in PRICE_FEEDS else 'iex'
            i['market_quote']=quote
            if quote:
                source=price_feed(quote['feed'])['bar_source']
                i['quote']={'date':quote['timestamp'],'close':quote['close'],'volume':quote['volume'] or 0,'source':source,'updated_at':quote['updated_at']}
            else:i['quote']=latest
            if quote:
                session_date=parse_time(quote['timestamp']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
                i['indicators']=calculate_intraday(bars,quote,session_date)
            else:i['indicators']=i['daily_indicators']
            i['position']=positions.get(i['symbol']);i['metrics']=None
            i['close_comparison']=None
            if i['position'] and len(bars)>=2:
                try:
                    first,last=bars[-2],bars[-1]
                    start,end=dt.date.fromisoformat(first['date']),dt.date.fromisoformat(last['date'])
                    a,b=float(first['close']),float(last['close'])
                    if start<end and math.isfinite(a) and math.isfinite(b) and a>0 and b>0:
                        i['close_comparison']={'from_date':start.isoformat(),'to_date':end.isoformat(),'from_close':a,'to_close':b,
                                               'from_source':first.get('source') or '', 'to_source':last.get('source') or ''}
                except (TypeError,ValueError,KeyError,OverflowError):pass
            if i['position']:
                p=i['position'];m=position(p['quantity'],p['avg_cost'],quote['close'] if quote else latest['close'] if latest else None,quote['previous_close'] if quote and quote['previous_close'] else prev);i['metrics']=m
                if m['value'] is not None:
                    total+=m['value'];priced+=1;cost+=p['quantity']*p['avg_cost'];unrealized+=m['unrealized']
                    if m['day_change'] is not None:daily+=m['day_change'];day_count+=1
        for i in instruments:
            if i['metrics']:i['metrics']['weight']=i['metrics']['value']/total*100 if total and i['metrics']['value'] is not None else None
        alerts=self.rows('SELECT * FROM alerts ORDER BY created_at DESC LIMIT 500')
        # Topic hints are computed for the saved issuer headline only. This does
        # not change historical alerts, their delivery state, or their rules.
        issuer_events={e['id']:e for e in self.rows("""SELECT e.* FROM events e JOIN alerts a ON a.event_id=e.id
            WHERE a.id IN (SELECT id FROM alerts ORDER BY created_at DESC LIMIT 500)
            AND (a.kind='company' OR substr(a.kind,1,8)='company_') AND e.kind='company' AND e.occurs_at IS NULL""")}
        for alert in alerts:
            event=issuer_events.get(alert['event_id'])
            alert['headline_topics']=company_alert_topics(event) if event else []
        return {'workspace_mode':self.settings().get('workspace_mode','personal'),'instruments':instruments,'market_benchmarks':self.market_benchmark_quotes(),'groups':sorted({g for i in instruments for g in i['groups']}),'topics':RESEARCH_TOPICS,
                'portfolio':{'value':total if priced else None,'unrealized':unrealized if priced else None,'unrealized_pct':unrealized/cost*100 if cost else None,'day_change':daily if day_count else None,'priced':priced,'positions':len(positions),'complete':priced==len(positions) and priced>0,'day_complete':day_count==len(positions) and day_count>0},
                'alerts':alerts,'events':self.rows('''SELECT e.*,a.article_text,a.updated_at AS article_updated_at,(SELECT precision FROM event_publication_precision p WHERE p.event_id=e.id) AS source_date_precision FROM events e
                    LEFT JOIN event_article_content a ON a.event_id=e.id
                    WHERE e.occurs_at IS NOT NULL OR e.id IN
                    (SELECT id FROM events WHERE occurs_at IS NULL ORDER BY published_at DESC,id LIMIT 1000)
                    ORDER BY COALESCE(e.occurs_at,e.published_at) DESC,e.id'''),
                'rules':self.rows('SELECT * FROM rules'),'feeds':self.rows("SELECT f.*,CASE WHEN w.feed_id IS NOT NULL THEN 'wordpress' WHEN j.feed_id IS NOT NULL THEN 'jsonfeed' WHEN s.feed_id IS NOT NULL THEN 'sitemap' WHEN n.feed_id IS NOT NULL THEN 'newsroom' ELSE 'feed' END AS mode FROM feeds f LEFT JOIN company_newsroom_sources n ON n.feed_id=f.id LEFT JOIN company_sitemap_sources s ON s.feed_id=f.id LEFT JOIN company_json_feed_sources j ON j.feed_id=f.id LEFT JOIN company_wordpress_sources w ON w.feed_id=f.id"),'settings':self.settings(),
                'sources':self.rows('SELECT * FROM sources'),'server_time':now()}
    def register_push_subscription(self, endpoint, subscription):
        """Start a new device at a quiet baseline; preserve existing delivery history."""
        stamp=now()
        with self.db() as c:
            existing=c.execute('SELECT 1 FROM push_subscriptions WHERE endpoint=?',(endpoint,)).fetchone()
            c.execute('INSERT INTO push_subscriptions VALUES(?,?,?) ON CONFLICT(endpoint) DO UPDATE SET subscription=excluded.subscription',
                      (endpoint,json.dumps(subscription),stamp))
            if not existing:
                c.execute('INSERT OR IGNORE INTO push_deliveries SELECT id,?,? FROM alerts',(endpoint,stamp))

    def mark_alert(self,id,action,hours=1):
        with self.db() as c:
            if action=='read':c.execute('UPDATE alerts SET read_at=?,snoozed_until=NULL WHERE id=?',(now(),id))
            elif action=='unread':c.execute('UPDATE alerts SET read_at=NULL WHERE id=?',(id,))
            elif action=='snooze':
                hours=finite(hours,'hours',0.01)
                if hours>720:raise ValueError('Snooze must be under 30 days')
                c.execute('UPDATE alerts SET snoozed_until=? WHERE id=?',((dt.datetime.now(UTC)+dt.timedelta(hours=hours)).isoformat(),id))
                c.execute('DELETE FROM push_deliveries WHERE alert_id=?',(id,))
            else:raise ValueError('Unknown alert action')
    def session(self):
        token=secrets.token_urlsafe(32)
        with self.db() as c:
            c.execute('DELETE FROM sessions WHERE expires_at<?',(now(),))
            c.execute('INSERT INTO sessions VALUES(?,?)',(hashlib.sha256(token.encode()).hexdigest(),(dt.datetime.now(UTC)+dt.timedelta(days=30)).isoformat()))
        return token
    def valid_session(self,token):return bool(self.rows('SELECT 1 FROM sessions WHERE token_hash=? AND expires_at>?',(hashlib.sha256(token.encode()).hexdigest(),now())))
    def backup(self,target):
        with self.db() as c:
            dest=sqlite3.connect(target)
            try:c.backup(dest)
            finally:dest.close()
