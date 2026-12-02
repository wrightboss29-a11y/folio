"""Dated events checked against the organizer or issuer on November 30, 2026."""
import datetime as dt
from zoneinfo import ZoneInfo

FEATURED_EVENTS = (
    ('gtc-dc-2026', 'NVDA', 'company', '2026-11-30', 'NVIDIA GTC Washington, D.C. conference',
     'NVIDIA GTC', 'https://www.nvidia.com/gtc/dc/', 'Conference runs November 30–December 3. See the organizer for keynote and session times.'),
    ('cost-q1-2027', 'COST', 'earnings', '2026-12-10', 'Costco fiscal Q1 2027 earnings',
     'Costco Investor Relations', 'https://investor.costco.com/events-and-presentations/default.aspx',
     'The company lists its results and earnings call on the same date. Check the issuer calendar for times.'),
    ('orcl-q2-2027', 'ORCL', 'earnings', '2026-12-14', 'Oracle fiscal Q2 2027 earnings',
     'Oracle Investor Relations', 'https://investor.oracle.com/faq/default.aspx?print=1',
     'The issuer FAQ lists the release date. Check the issuer for the call time or schedule changes.'),
    ('ces-2027', 'MARKET', 'company', '2027-01-06', 'CES 2027 technology conference',
     'Consumer Technology Association', 'https://www.ces.tech/about-ces/about-ces/',
     'The show runs January 6–9. Individual launches and announcements have their own schedules.'),
    ('gtc-2027', 'NVDA', 'company', '2027-03-15', 'NVIDIA GTC San Jose conference',
     'NVIDIA GTC', 'https://www.nvidia.com/gtc/',
     'NVIDIA lists March 15–18 for the main conference. Check the organizer for workshops and keynote times.'),
)


def add_featured_events(connection):
    """Seed the schedule once, leaving later edits and dismissals intact."""
    migration = 'featured_events_2026_11_30'
    if connection.execute('SELECT 1 FROM schema_migrations WHERE version=?', (migration,)).fetchone():
        return
    checked = '2026-11-30T12:00:00+00:00'
    for key, symbol, kind, day, title, source, url, summary in FEATURED_EVENTS:
        begins = dt.datetime.combine(dt.date.fromisoformat(day), dt.time(12), ZoneInfo('America/New_York'))
        # Keep the earlier entry when an issuer already supplies this earnings date.
        if kind == 'earnings':
            scheduled = connection.execute(
                'SELECT occurs_at FROM events WHERE symbol=? AND kind=? AND occurs_at IS NOT NULL',
                (symbol, kind),
            )
            if any(str(row[0])[:10] == day for row in scheduled):
                continue
        connection.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?)',
                           ('featured:' + key, symbol, kind, title, url, checked,
                            begins.astimezone(dt.timezone.utc).isoformat(), source + ' (date only)', summary))
    connection.execute('INSERT INTO schema_migrations VALUES(?,?)', (migration, checked))
