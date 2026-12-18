"""Preview-first CSV import for manually entered portfolio positions."""
from __future__ import annotations

import csv
import io
import re
import secrets
import threading
import time
from collections import OrderedDict

from .indicators import finite
from .store import now

MAX_CSV_CHARS=1_000_000
MAX_IMPORT_ROWS=2_000
PREVIEW_TTL_SECONDS=600
MAX_PENDING_PREVIEWS=10
_SYMBOL=re.compile(r'^[A-Z0-9][A-Z0-9.\-]{0,31}$')


class PortfolioCsvImporter:
    def __init__(self,store):
        self.store=store;self.lock=threading.RLock();self.pending=OrderedDict()

    def _purge(self,moment=None):
        stamp=moment if moment is not None else time.monotonic()
        for token,(expires,_) in list(self.pending.items()):
            if expires<=stamp:self.pending.pop(token,None)

    def preview(self,payload):
        if not isinstance(payload,dict) or set(payload)!={'csv_text'}:raise ValueError('Choose a holdings CSV file')
        text=payload['csv_text']
        if not isinstance(text,str) or not text.strip() or len(text)>MAX_CSV_CHARS:raise ValueError('CSV must contain up to 1 MB of text')
        try:reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff'),newline=''))
        except csv.Error as error:raise ValueError('Could not read the CSV file') from error
        headers=[str(name or '').strip().casefold() for name in (reader.fieldnames or [])]
        required=['symbol','quantity','avg_cost']
        if len(headers)!=3 or set(headers)!=set(required):raise ValueError('Use exactly these CSV columns: symbol, quantity, avg_cost')
        reader.fieldnames=headers
        # Keep names/confirmation and current holdings from the same database moment.
        with self.store.db() as connection:
            connection.execute('BEGIN')
            instruments={row['symbol']:dict(row) for row in connection.execute(
                'SELECT symbol,name,status,verified FROM instruments').fetchall()}
            positions={row['symbol']:dict(row) for row in connection.execute(
                'SELECT symbol,quantity,avg_cost FROM positions').fetchall()}
        rows=[];seen={}
        try:
            for line,row in enumerate(reader,start=2):
                if line>MAX_IMPORT_ROWS+1:raise ValueError(f'Import up to {MAX_IMPORT_ROWS} rows at a time')
                if row is None or not any(str(value or '').strip() for value in row.values()):continue
                row_errors=[];symbol=str(row.get('symbol') or '').strip().upper()
                if None in row:row_errors.append('This row has more columns than the CSV header.')
                if not _SYMBOL.fullmatch(symbol):row_errors.append('Enter a valid saved ticker.')
                elif symbol in seen:
                    first_line,first_index=seen[symbol]
                    row_errors.append(f'Duplicate ticker; it first appears on row {first_line}.')
                    rows[first_index]['errors'].append(f'Duplicate ticker also appears on row {line}.')
                else:seen[symbol]=(line,len(rows))
                instrument=instruments.get(symbol)
                if symbol and not instrument:row_errors.append('Add this company to Folio before importing a position.')
                elif instrument and (not instrument['verified'] or instrument['status']!='watching'):
                    row_errors.append('Confirm and activate this company before importing a position.')
                try:
                    quantity=finite(str(row.get('quantity') or '').strip(),'quantity',0)
                    if quantity<=0:raise ValueError('Share quantity must be greater than zero.')
                except ValueError as error:quantity=None;row_errors.append(str(error))
                try:avg_cost=finite(str(row.get('avg_cost') or '').strip(),'average cost',0)
                except ValueError as error:avg_cost=None;row_errors.append(str(error))
                prior=positions.get(symbol)
                rows.append({'row':line,'symbol':symbol,'name':instrument['name'] if instrument else '',
                    'quantity':quantity,'avg_cost':avg_cost,'current_quantity':prior['quantity'] if prior else None,
                    'current_avg_cost':prior['avg_cost'] if prior else None,'errors':row_errors})
        except csv.Error as error:raise ValueError('The CSV contains a malformed row') from error
        if not rows:raise ValueError('The CSV has no position rows to import')
        errors=[{'row':item['row'],'symbol':item['symbol'],'message':message} for item in rows for message in item['errors']]
        accepted=sum(not item['errors'] for item in rows)
        token=None
        if not errors:
            token=secrets.token_urlsafe(24);pending=[{k:v for k,v in row.items() if k!='errors'} for row in rows]
            with self.lock:
                self._purge();self.pending[token]=(time.monotonic()+PREVIEW_TTL_SECONDS,pending);self.pending.move_to_end(token)
                while len(self.pending)>MAX_PENDING_PREVIEWS:self.pending.popitem(last=False)
        return {'preview_id':token,'can_import':bool(token),'rows':rows,'errors':errors,'accepted_count':accepted,
                'message':f'This will update {accepted} position(s). Holdings not listed in the file will stay unchanged.'}

    def commit(self,payload):
        if not isinstance(payload,dict) or set(payload)!={'preview_id'}:raise ValueError('Review a valid CSV preview before importing')
        token=payload['preview_id']
        if not isinstance(token,str) or len(token)>100:raise ValueError('Review a valid CSV preview before importing')
        with self.lock:
            self._purge();entry=self.pending.pop(token,None)
        if not entry:raise ValueError('This preview expired or was already used. Preview the CSV again.')
        _,rows=entry;stamp=now();before_positions={};changed=[];unchanged=[]
        with self.store.db() as c:
            c.execute('BEGIN IMMEDIATE')
            for row in rows:
                instrument=c.execute('SELECT verified,status FROM instruments WHERE symbol=?',(row['symbol'],)).fetchone()
                if not instrument or not instrument['verified'] or instrument['status']!='watching':raise ValueError(f"{row['symbol']} is no longer a confirmed active company. Preview the CSV again.")
                prior=c.execute('SELECT quantity,avg_cost FROM positions WHERE symbol=?',(row['symbol'],)).fetchone()
                actual=(float(prior['quantity']),float(prior['avg_cost'])) if prior else None
                expected=(row['current_quantity'],row['current_avg_cost']) if row['current_quantity'] is not None else None
                if actual!=expected:raise ValueError(f"The {row['symbol']} holding changed after preview. Preview the CSV again.")
                before_positions[row['symbol']]={'quantity':actual[0],'avg_cost':actual[1]} if actual else None
            batch=self.store.prepare_portfolio_activity_batch(c)
            for row in rows:
                before=before_positions[row['symbol']];after={'quantity':row['quantity'],'avg_cost':row['avg_cost']}
                if self.store.record_position_change(c,row['symbol'],before,after,'csv_import',stamp):
                    self.store.record_portfolio_adjustment(c,row['symbol'],before,after,'csv_import',stamp,'Holdings imported from CSV',batch=batch)
                    changed.append(row)
                else:unchanged.append(row['symbol'])
            c.executemany('INSERT OR REPLACE INTO positions VALUES(?,?,?,?)',[(row['symbol'],row['quantity'],row['avg_cost'],stamp) for row in changed])
        return {'count':len(changed),'unchanged_count':len(unchanged),'symbols':[row['symbol'] for row in changed],'unchanged_symbols':unchanged}
