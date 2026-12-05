import datetime as dt
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend import alert_rule_stats, insights
from backend.server import App, Handler
from backend.store import Store


def ago(**kw):
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(**kw)).isoformat()


def seed(s):
    """Rule A: 2 alerts (newest 2 min ago). Rule B: 2 alerts (newest 1 min ago) plus one 60 days old. One alert has no rule."""
    s.save_instrument({'symbol': 'AAPL', 'name': 'Apple Inc', 'groups': [], 'status': 'watching', 'verified': True})
    a = s.save_rule({'kind': 'price_above', 'target_type': 'symbol', 'target': 'AAPL', 'threshold': 100})
    b = s.save_rule({'kind': 'drawdown', 'target_type': 'all', 'threshold': -33})
    rules = {r['id']: r for r in s.rows('SELECT * FROM rules')}
    s.create_alert('a1', None, 'AAPL', 'price_above', 't', '', 'u', rule=rules[a])
    s.create_alert('b1', None, 'AAPL', 'macro', 't', '', 'u', rule=rules[b])
    s.create_alert('n1', None, 'AAPL', 'rsi_above', 't', '', 'u')  # no rule recorded: never counted
    with s.db() as c:
        for id, kind, rule, when in (('a2', 'price_above', a, ago(days=5)), ('b2', 'macro', b, ago(days=1)), ('old', 'macro', b, ago(days=60))):
            c.execute('INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)', (id, None, 'AAPL', kind, 't', '', 'u', when, None, None))
            c.execute('INSERT INTO alert_sources VALUES(?,?,?)', (id, rule, s.rule_text(rules[rule])))
        c.execute('UPDATE alerts SET created_at=? WHERE id=?', (ago(minutes=2), 'a1'))
        c.execute('UPDATE alerts SET created_at=? WHERE id=?', (ago(minutes=1), 'b1'))
    return a, b


def counts(s, query):
    return {r['rule_id']: r['count'] for r in alert_rule_stats.get_by_rule(s, query)['rules']}


class RuleStatsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def test_no_data_gives_empty_rules(self):
        self.assertEqual(alert_rule_stats.get_by_rule(self.s, ''), {'days': 30, 'rules': []})

    def test_counts_latest_and_sort_order(self):
        a, b = seed(self.s)
        result = alert_rule_stats.get_by_rule(self.s, '')
        self.assertEqual(result['days'], 30)
        self.assertEqual([r['rule_id'] for r in result['rules']], [b, a])  # both 2: rule B's newest alert is newer
        self.assertEqual([r['count'] for r in result['rules']], [2, 2])  # the 60-day-old and the rule-less alert are not counted
        self.assertEqual(set(result['rules'][0]), {'rule_id', 'rule_text', 'count', 'latest_at'})
        self.assertEqual(result['rules'][0]['rule_text'], 'drawdown -33 · all companies')
        self.assertEqual(result['rules'][0]['latest_at'], self.s.rows("SELECT created_at FROM alerts WHERE id='b1'")[0]['created_at'])
        self.assertEqual(counts(self.s, 'days=90'), {a: 2, b: 3})
        self.assertEqual(alert_rule_stats.get_by_rule(self.s, 'days=90')['rules'][0]['rule_id'], b)  # higher count first
        self.assertEqual(counts(self.s, 'days=2'), {a: 1, b: 2})  # the 5-day-old alert falls out

    def test_rule_text_comes_from_the_newest_alert(self):
        a, _ = seed(self.s)
        with self.s.db() as c:
            c.execute("UPDATE alert_sources SET rule_text='renamed' WHERE alert_id='a1'")  # a1 is rule A's newest alert
        self.assertEqual([r['rule_text'] for r in alert_rule_stats.get_by_rule(self.s, '')['rules'] if r['rule_id'] == a], ['renamed'])

    def test_days_validation(self):
        for bad in ('days=0', 'days=366', 'days=x', 'days=1.5', 'days=1&days=2', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                alert_rule_stats.get_by_rule(self.s, bad)
        self.assertEqual(alert_rule_stats.get_by_rule(self.s, 'days=365')['days'], 365)

    def test_route_is_registered_with_etag(self):
        self.assertIs(insights.GET_ROUTES['/api/alerts/by-rule'], alert_rule_stats.get_by_rule)
        self.assertIn('/api/alerts/by-rule', insights.ETAG_PATHS)


class RouteCase(unittest.TestCase):
    def test_http_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, network=False)
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.app = app
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                def call(method, path, payload=None, token=None):
                    headers = {'Host': 'localhost'}
                    if token:
                        headers['Authorization'] = 'Bearer ' + token
                    if payload is not None:
                        headers['Content-Type'] = 'application/json'
                    conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
                    conn.request(method, path, json.dumps(payload).encode() if payload is not None else None, headers)
                    r = conn.getresponse()
                    return r.status, r.read()
                token = json.loads(call('POST', '/api/local-session', {})[1])['token']
                self.assertEqual(call('GET', '/api/alerts/by-rule')[0], 401)
                status, body = call('GET', '/api/alerts/by-rule?days=7', token=token)
                self.assertEqual((status, json.loads(body)), (200, {'days': 7, 'rules': []}))
                self.assertEqual(call('GET', '/api/alerts/by-rule?days=0', token=token)[0], 400)
            finally:
                server.shutdown()
                app.close()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
