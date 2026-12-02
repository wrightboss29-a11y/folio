"""Decode source-provided calendar dates without treating placeholders as times."""
import datetime as dt
from zoneinfo import ZoneInfo

def is_date_only_event(event):
    source = event.get('source', '')
    return source == 'Federal Reserve FOMC Calendar' or source.endswith(' (date only)')

def date_only_event_day(event, workspace_timezone):
    source = event.get('source', '')
    fixed_source_date = (source == 'Federal Reserve FOMC Calendar'
                         or source.startswith('BLS Economic Release Calendar')
                         or str(event.get('id') or '').startswith('featured:'))
    timezone = 'America/New_York' if fixed_source_date else workspace_timezone
    instant = dt.datetime.fromisoformat(event['occurs_at'].replace('Z', '+00:00'))
    return instant.astimezone(ZoneInfo(timezone)).date()
