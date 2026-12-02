"""One-time setup for the existing personal Folio database."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.company_alerts import setup_focused_company_rules
from backend.store import Store


parser = argparse.ArgumentParser()
parser.add_argument('--data-dir', required=True)
arguments = parser.parse_args()
database = Path(arguments.data_dir) / 'folio.sqlite3'
if not database.is_file():
    raise SystemExit('Existing Folio database not found; no setup was performed.')
print(f'Added {setup_focused_company_rules(Store(database))} focused company alert rules.')
