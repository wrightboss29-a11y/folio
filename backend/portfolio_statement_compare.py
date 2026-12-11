"""Read-only holdings statement comparison; never imports or changes a position."""
from __future__ import annotations

import csv
import io
import re

from .indicators import finite

MAX_CSV_CHARS=1_000_000
MAX_ROWS=2_000
SYMBOL=re.compile(r'^[A-Z0-9][A-Z0-9.\-]{0,31}$')
QUANTITY_TOLERANCE=0.000001
COST_TOLERANCE=0.005


def compare_holdings_statement(store,payload):
    if not isinstance(payload,dict) or set(payload)!={'csv_text'}:raise ValueError('Choose a holdings statement CSV')
    text=payload['csv_text']
    if not isinstance(text,str) or not text.strip() or len(text)>MAX_CSV_CHARS:raise ValueError('CSV must contain up to 1 MB of text')
    try:reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff'),newline=''))
    except csv.Error as error:raise ValueError('Could not read the CSV file') from error
    headers=[str(value or '').strip().casefold() for value in (reader.fieldnames or [])]
    if len(headers)!=3 or set(headers)!={'symbol','quantity','avg_cost'}:raise ValueError('Use exactly these CSV columns: symbol, quantity, avg_cost')
    reader.fieldnames=headers
    # Read the company directory and saved positions in one SQLite snapshot so
    # an edit arriving between these reads cannot distort a comparison.
    with store.db() as connection:
        connection.execute('BEGIN')
        instruments={row['symbol']:dict(row) for row in connection.execute(
            'SELECT symbol,name,verified,status FROM instruments').fetchall()}
        folio={row['symbol']:dict(row) for row in connection.execute(
            'SELECT symbol,quantity,avg_cost FROM positions WHERE quantity>0').fetchall()}
    statement={};errors=[]
    try:
        for line,row in enumerate(reader,start=2):
            if line>MAX_ROWS+1:raise ValueError(f'Compare up to {MAX_ROWS} rows at a time')
            if row is None or not any(str(value or '').strip() for value in row.values()):continue
            symbol=str(row.get('symbol') or '').strip().upper()
            if None in row:errors.append({'row':line,'symbol':symbol,'message':'This row has more columns than the CSV header.'});continue
            if not SYMBOL.fullmatch(symbol):errors.append({'row':line,'symbol':symbol,'message':'Enter a valid ticker.'});continue
            if symbol in statement:errors.append({'row':line,'symbol':symbol,'message':'Ticker appears more than once.'});continue
            try:quantity=finite(str(row.get('quantity') or '').strip(),'quantity',0)
            except ValueError as error:errors.append({'row':line,'symbol':symbol,'message':str(error)});continue
            try:avg_cost=finite(str(row.get('avg_cost') or '').strip(),'average cost',0)
            except ValueError as error:errors.append({'row':line,'symbol':symbol,'message':str(error)});continue
            statement[symbol]={'quantity':quantity,'avg_cost':avg_cost,'row':line}
    except csv.Error as error:raise ValueError('The CSV contains a malformed row') from error
    if not statement and not errors:raise ValueError('The CSV has no holdings to compare')
    rows=[]
    for symbol,entry in statement.items():
        saved=folio.get(symbol);instrument=instruments.get(symbol)
        if not instrument:
            rows.append({'symbol':symbol,'name':None,'status':'instrument_not_saved','folio_quantity':None,'folio_avg_cost':None,'statement_quantity':entry['quantity'],'statement_avg_cost':entry['avg_cost'],'quantity_difference':None,'avg_cost_difference':None,'row':entry['row']})
            continue
        if not saved:
            rows.append({'symbol':symbol,'name':instrument['name'],'status':'only_in_statement','folio_quantity':0.0,'folio_avg_cost':None,'statement_quantity':entry['quantity'],'statement_avg_cost':entry['avg_cost'],'quantity_difference':entry['quantity'],'avg_cost_difference':None,'row':entry['row']})
            continue
        quantity_difference=entry['quantity']-float(saved['quantity']);cost_difference=entry['avg_cost']-float(saved['avg_cost'])
        status='match' if abs(quantity_difference)<=QUANTITY_TOLERANCE and abs(cost_difference)<=COST_TOLERANCE else 'mismatch'
        rows.append({'symbol':symbol,'name':instrument['name'],'status':status,'folio_quantity':float(saved['quantity']),'folio_avg_cost':float(saved['avg_cost']),
            'statement_quantity':entry['quantity'],'statement_avg_cost':entry['avg_cost'],'quantity_difference':quantity_difference,'avg_cost_difference':cost_difference,'row':entry['row']})
    for symbol,saved in folio.items():
        if symbol not in statement:
            instrument=instruments.get(symbol)
            rows.append({'symbol':symbol,'name':instrument['name'] if instrument else None,'status':'only_in_folio','folio_quantity':float(saved['quantity']),'folio_avg_cost':float(saved['avg_cost']),
                'statement_quantity':None,'statement_avg_cost':None,'quantity_difference':None,'avg_cost_difference':None,'row':None})
    priority={'mismatch':0,'only_in_statement':1,'instrument_not_saved':2,'only_in_folio':3,'match':4}
    rows.sort(key=lambda item:(priority[item['status']],item['symbol']))
    counts={status:sum(item['status']==status for item in rows) for status in priority}
    return {'rows':rows,'errors':errors,'counts':counts,'row_count':len(rows),'statement_rows':len(statement),
        'can_compare':not errors,'tolerances':{'shares':QUANTITY_TOLERANCE,'average_cost_usd':COST_TOLERANCE},
        'note':'Read-only comparison of the supplied CSV with Folio’s manually saved positions from one database snapshot. It does not verify the statement source, normalize broker-specific share classes, or change your portfolio. Review corporate actions, unsettled trades, and account currency differences separately.'}
