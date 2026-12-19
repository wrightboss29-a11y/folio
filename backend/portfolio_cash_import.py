"""Preview-first, duplicate-safe import for manual portfolio cash activity."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import secrets
import threading
import time
from collections import OrderedDict

from .indicators import finite
from .store import UTC, now, parse_time

MAX_CSV_CHARS=1_000_000
MAX_IMPORT_ROWS=2_000
PREVIEW_TTL_SECONDS=600
MAX_PENDING_PREVIEWS=10
_HEADERS={'date','kind','amount','symbol','note','external_id'}
_SIGNS={'deposit':1,'withdrawal':-1,'dividend':1,'interest':1,'fee':-1}


class PortfolioCashCsvImporter:
    def __init__(self,store):
        self.store=store;self.lock=threading.RLock();self.pending=OrderedDict()

    def _purge(self,moment=None):
        stamp=moment if moment is not None else time.monotonic()
        for token,(expires,_) in list(self.pending.items()):
            if expires<=stamp:self.pending.pop(token,None)

    @staticmethod
    def _key(row):
        external=str(row.get('external_id') or '').strip()
        identity='external:'+external if external else 'row:'+('|'.join((row['date'],row['kind'],format(row['amount'],'.12g'),row['symbol'] or '',row['note'].strip())))
        return hashlib.sha256(identity.encode('utf-8')).hexdigest()

    def preview(self,payload):
        if not isinstance(payload,dict) or set(payload)!={'csv_text'}:raise ValueError('Choose a cash activity CSV file')
        text=payload['csv_text']
        if not isinstance(text,str) or not text.strip() or len(text)>MAX_CSV_CHARS:raise ValueError('CSV must contain up to 1 MB of text')
        try:reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff'),newline=''))
        except csv.Error as error:raise ValueError('Could not read the CSV file') from error
        headers=[str(name or '').strip().casefold() for name in (reader.fieldnames or [])]
        if len(headers)!=len(_HEADERS) or set(headers)!=_HEADERS:raise ValueError('Use exactly these CSV columns: date, kind, amount, symbol, note, external_id')
        reader.fieldnames=headers
        # Pin eligibility, ledger start, and duplicate detection to one database
        # state so a transaction arriving during preview cannot split the result.
        with self.store.db() as connection:
            connection.execute('BEGIN')
            instruments={row['symbol']:dict(row) for row in connection.execute(
                'SELECT symbol,verified FROM instruments').fetchall()}
            start=connection.execute('SELECT started_at FROM portfolio_cash_state WHERE id=1').fetchone()
            ledger_start=parse_time(start['started_at']).astimezone(UTC) if start else None
            known={row['import_key']:(row['kind'],float(row['amount']),row['occurred_at'],row['symbol'] or '')
                   for row in connection.execute('SELECT import_key,kind,amount,occurred_at,symbol FROM portfolio_cash_activity WHERE import_key IS NOT NULL').fetchall()}
        seen={};rows=[]
        try:
            for line,raw in enumerate(reader,start=2):
                if line>MAX_IMPORT_ROWS+1:raise ValueError(f'Import up to {MAX_IMPORT_ROWS} cash rows at a time')
                if raw is None or not any(str(value or '').strip() for value in raw.values()):continue
                errors=[];kind=str(raw.get('kind') or '').strip().casefold();symbol=str(raw.get('symbol') or '').strip().upper();note=str(raw.get('note') or '').strip();external=str(raw.get('external_id') or '').strip()
                if None in raw:errors.append('This row has more columns than the CSV header.')
                if kind not in {*_SIGNS,'adjustment'}:errors.append('Use deposit, withdrawal, dividend, interest, fee, or adjustment.')
                try:
                    amount=finite(str(raw.get('amount') or '').strip(),'amount',-1_000_000_000_000)
                    if abs(amount)>1_000_000_000_000 or amount==0 or (kind!='adjustment' and amount<0):raise ValueError('Use a non-zero signed adjustment or a positive movement amount.')
                except ValueError as error:amount=None;errors.append(str(error))
                try:
                    date_value=str(raw.get('date') or '').strip();occurred=parse_time(date_value).astimezone(UTC)
                    if ledger_start is None or occurred<ledger_start:raise ValueError('Date is before the cash ledger began.')
                    if occurred.timestamp()>time.time()+300:raise ValueError('Date cannot be more than five minutes in the future.')
                    occurred_at=occurred.isoformat()
                except (ValueError,TypeError,AttributeError) as error:occurred_at='';errors.append(str(error) or 'Enter a date with its timezone.')
                if symbol and (symbol not in instruments or not instruments[symbol]['verified']):errors.append('Ticker must be a confirmed saved company.')
                if kind=='dividend' and not symbol:errors.append('Dividend rows need a confirmed ticker.')
                if len(note)>500:errors.append('Note must be no longer than 500 characters.')
                if len(external)>250 or any(ord(char)<32 for char in external):errors.append('External ID must be plain text under 250 characters.')
                item={'row':line,'kind':kind,'amount':amount,'symbol':symbol or None,'note':note,'external_id':external,'occurred_at':occurred_at,'errors':errors}
                if amount is not None and occurred_at:item['import_key']=self._key({'date':occurred_at,'kind':kind,'amount':amount,'symbol':symbol,'note':note,'external_id':external})
                key=item.get('import_key')
                item['duplicate']=False
                if key:
                    signed_amount=float(amount)*_SIGNS[kind] if kind in _SIGNS else float(amount)
                    signature=(kind,signed_amount,occurred_at,symbol or '')
                    prior=known.get(key,seen.get(key))
                    if prior is not None:
                        if prior!=signature:errors.append('This import ID already belongs to a different cash entry. Check the statement ID, ticker, date, and amount.')
                        else:item['duplicate']=True
                    else:seen[key]=signature
                rows.append(item)
        except csv.Error as error:raise ValueError('The CSV contains a malformed row') from error
        if not rows:raise ValueError('The CSV has no cash activity rows to import')
        errors=[{'row':item['row'],'message':message} for item in rows for message in item['errors']]
        accepted=sum(not item['errors'] and not item['duplicate'] for item in rows)
        token=None
        if not errors:
            token=secrets.token_urlsafe(24)
            with self.lock:
                self._purge();self.pending[token]=(time.monotonic()+PREVIEW_TTL_SECONDS,[{k:v for k,v in item.items() if k!='errors'} for item in rows]);self.pending.move_to_end(token)
                while len(self.pending)>MAX_PENDING_PREVIEWS:self.pending.popitem(last=False)
        display=[{k:v for k,v in item.items() if k not in ('import_key','external_id')} for item in rows]
        return {'preview_id':token,'can_import':bool(token),'rows':display,'errors':errors,'accepted_count':accepted,
                'duplicate_count':sum(bool(item['duplicate']) for item in rows),'message':f'{accepted} new cash row(s) will be recorded; duplicates will be skipped.'}

    def commit(self,payload):
        if not isinstance(payload,dict) or set(payload)!={'preview_id'}:raise ValueError('Review a cash CSV preview before importing')
        token=payload['preview_id']
        if not isinstance(token,str) or len(token)>100:raise ValueError('Review a valid cash CSV preview before importing')
        with self.lock:
            self._purge();entry=self.pending.pop(token,None)
        if not entry:raise ValueError('This preview expired or was already used. Preview the file again.')
        _,rows=entry;count=0;duplicates=0
        with self.store.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.store.assert_cash_arithmetic(conn)
            start=conn.execute('SELECT started_at FROM portfolio_cash_state WHERE id=1').fetchone()
            ledger_start=parse_time(start['started_at']).astimezone(UTC) if start else None
            for row in rows:
                amount=float(row['amount'])*_SIGNS[row['kind']] if row['kind'] in _SIGNS else float(row['amount'])
                existing=conn.execute('SELECT kind,amount,occurred_at,symbol FROM portfolio_cash_activity WHERE import_key=?',(row['import_key'],)).fetchone()
                if existing:
                    prior=(existing['kind'],float(existing['amount']),existing['occurred_at'],existing['symbol'] or '')
                    current=(row['kind'],amount,row['occurred_at'],row['symbol'] or '')
                    if prior!=current:raise ValueError('A statement transaction ID changed after preview. Preview the CSV again and resolve the conflicting entry before importing.')
                    duplicates+=1;continue
                occurred=parse_time(row['occurred_at']).astimezone(UTC)
                if ledger_start is None or occurred<ledger_start:raise ValueError('This transaction is now before the cash ledger start date. Preview the CSV again.')
                if occurred.timestamp()>time.time()+300:raise ValueError('This transaction date is now too far in the future. Preview the CSV again.')
                if row['symbol']:
                    instrument=conn.execute('SELECT verified FROM instruments WHERE symbol=?',(row['symbol'],)).fetchone()
                    if not instrument or not instrument['verified']:raise ValueError(f"{row['symbol']} is no longer a confirmed company. Preview the CSV again.")
                try:
                    self.store.record_cash_activity(conn,row['kind'],amount,row['symbol'],None,row['occurred_at'],row['note'],row['import_key'])
                except Exception as error:
                    if 'UNIQUE constraint failed' in str(error):duplicates+=1;continue
                    raise
                count+=1
        return {'count':count,'duplicate_count':duplicates}
