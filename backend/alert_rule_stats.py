"""Read-only count of saved alerts per rule over a recent window (GET /api/alerts/by-rule)."""
import datetime as dt

from .store import UTC


def get_by_rule(store, query):
    """Alerts raised in the last `days` days, per rule. Only alerts with a recorded source rule are counted."""
    from .insights import _args, _int  # imported here: insights imports this module for its route table
    days = _int(_args(query, {'days'}).get('days'), 'a number of days', 30, 1, 365)
    cutoff = (dt.datetime.now(UTC) - dt.timedelta(days=days)).isoformat()
    # A bare rule_text next to MAX(created_at) is the text stored with the newest alert (documented SQLite behaviour).
    rules = store.rows('SELECT s.rule_id AS rule_id, s.rule_text AS rule_text, COUNT(*) AS count, MAX(a.created_at) AS latest_at '
                       'FROM alerts a JOIN alert_sources s ON s.alert_id=a.id WHERE a.created_at>=? '
                       'GROUP BY s.rule_id ORDER BY count DESC, latest_at DESC, rule_id', (cutoff,))
    return {'days': days, 'rules': rules}


GET_ROUTES = {'/api/alerts/by-rule': get_by_rule}
