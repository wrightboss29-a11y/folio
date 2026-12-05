# How alerts work in Folio

This page describes what the code does today. It does not describe plans.
Alerts report an observation (a price crossed a line, a filing appeared, an event is near).
They never say what to buy or sell.

## 1. Where alerts come from

All alerts are rows in the `alerts` table (`backend/store.py`). A row holds:
`id`, `event_id`, `symbol`, `kind`, `title`, `body`, `url`, `created_at`, `read_at`, `snoozed_until`.

| Source | When it runs | Alert id |
|---|---|---|
| Live price crossing | Each time a live quote is saved (`put_live_snapshot`) | `live:SYMBOL:RULEID:DAY` |
| Live intraday high and live daily move | Same live save | `intraday-high:SYMBOL:DAY`, `technical:SYMBOL:daily_move:DAY` |
| Daily-close technical alerts | After daily bars refresh, for tracked tickers (`technical_alerts`) | `technical:SYMBOL:KIND:BARDATE` |
| Filings, news, company releases | When a new event is saved and it has no `occurs_at` (`ingest_event`) | `event:EVENTID` |
| Reminders for dated events (earnings, company events, Fed meeting days) | `reminders`, called by the provider loop | `reminder:EVENTID:HOURS` (or `:date`) |

An event alert is saved only when a matching enabled rule exists (a headline-topic rule or the broad `filing`/`company`/`earnings` rule for that company) and the event is new. Price alerts say price data alone does not establish a cause.

## 2. Rules

Rules live in the `rules` table: `id`, `kind`, `target_type`, `target`, `enabled`, `threshold`.

- **Kinds** (`RULE_KINDS`): `filing`, `company`, `earnings`, `macro`, `rsi_below`, `rsi_above`, `daily_move`, `intraday_high`, `high52`, `low52`, `price_above`, `price_below`, `volume`, `drawdown`, `sma20_cross`, `sma50_cross`, `sma252_cross`, `macd_bullish_cross`, `macd_bearish_cross`, `bb_upper_cross`, `bb_lower_cross`, plus the headline-topic kinds in `backend/company_alerts.py`.
- **Scope** (`target_type`): `all` (target is empty), `symbol` (a known ticker) or `group` (a group name that exists on some company). A `macro` rule must be scope `all`.
- **Threshold**: only `rsi_below`, `rsi_above` (0 to 100), `daily_move`, `price_above`, `price_below`, `volume` (above 0) and `drawdown` (-100 to 0) take one, and they require it. Every other kind stores no threshold. A rule with no threshold matches whenever the event happens.
- **Direction of the test** (`rule_value`): `rsi_below`, `price_below` and `drawdown` match when the value is at or under the threshold; the others when it is at or over it. `daily_move` compares the size of the move (absolute value).
- **Enabled flag**: only enabled rules match. A rule saved unchanged (for example only switched off) is never re-checked for duplicates, so old rules can always be disabled.
- **Duplicates**: a second rule with the same kind, scope, target and threshold is refused. A rule cannot change kind.
- **Seeded defaults**: a new install gets `filing`, `company`, `earnings` and `macro` rules (scope `all`). `wright:bb_upper_cross`, `wright:bb_lower_cross` and `nuclear-sector-milestones` are added once to existing databases too. A default the user deletes does not come back.
- **Eligible tickers** (`matching_rules`): the company must be confirmed (`verified`) and its status must not be `sold`, `archived` or `unverified`. Ticker `MACRO` (the macro reminder) only uses enabled `all`-scope rules.

## 3. Filters before an alert is saved

`create_alert` applies these in this order. Live, daily-close and reminder alerts all go through it.

1. **Mute** (`alert_mutes`): if the ticker is muted, nothing is saved. Rules are still evaluated; the alert is simply dropped, not queued. Alerts already saved are kept.
2. **Cooldown** (`alert_cooldowns`): if the kind has a cooldown of N hours and an alert of the same ticker and kind (read or not) was created inside that window, nothing is saved. It only applies when the alert has a ticker. Set per kind through `POST /api/alert-cooldowns`: 0 removes it, the maximum is 720 hours.
3. **Duplicate id** (`INSERT OR IGNORE`): an alert with an id that already exists is not added again.

The event path (filings, news, company releases) does not use `create_alert`. It checks the mute and the duplicate id (`event:EVENTID`), but it does **not** apply cooldowns, and it writes no `alert_sources` row.

## 4. Which rule raised an alert (`alert_sources`)

`alert_sources(alert_id, rule_id, rule_text)` is written only when exactly one rule is known:

- live price crossings: yes, the crossing rule is passed in;
- daily-close `rsi_*`, `price_*`, `volume`, `drawdown` alerts: only when exactly one rule crossed; two or more crossing rules means no row;
- every other path (events, reminders, intraday high, daily move, 52-week, averages, MACD, Bollinger): no row.

`rule_text` is a text copy made at the time, such as `price above 150 · all companies`. It does not change if the rule is edited or deleted later. The Alerts list shows it as "Rule: ...". The row is written only when the alert was really added, so a muted, cooled-down or duplicate alert leaves no source.

## 5. Read, snooze, unread

`POST /api/alerts/action` (up to 500 ids) calls `mark_alert`:

- `read` sets `read_at` and clears any snooze.
- `unread` clears `read_at`.
- `snooze` sets `snoozed_until` (0.01 to 720 hours, default 1) and removes the push delivery records so push can send it again.
- `unsnooze` clears `snoozed_until`.

The unread count in the dashboard snapshot ignores alerts that are still snoozed. The snapshot carries the newest 500 alerts; `alerts_page` (`GET /api/alerts` with a cursor) reads older history.

## 6. Push, quiet hours, baseline

Push is off by default and needs the optional `pywebpush` package, a VAPID contact and a registered device (`backend/push.py`). Every 15 seconds the service sends unread alerts that are not snoozed and not yet sent to that device (up to 100 per device per pass, body cut to 160 characters). During quiet hours (default 22:00 to 07:00 in the workspace time zone, can be turned off) it sends nothing and the alerts wait; alert creation is not affected. A newly registered device starts at a quiet baseline: every alert that already exists is marked as delivered, so only new alerts reach it. A test alert is only queued; it is never confirmed delivered.

## 7. Export and import

- The full export (`GET /api/export/full`, `backend/extras.py`) carries **rules** and **muted companies** (`alert_mutes`), plus watchlist, holdings, feeds and settings.
- Import (`backend/migrate.py`) adds missing rules and only ever adds mutes: it never un-mutes a company, and skips mutes for tickers not on this monitor. Rules import by kind, scope and target; a rule already present is skipped. The one exception: a built-in default rule you have not changed (id equal to its kind or `wright:<kind>`, scope all, on, no threshold) is updated to the file's on/off state and threshold, because your saved choice replaces an untouched default.
- Not carried: alerts themselves, cooldowns and `alert_sources`. The import reads no alert rows.
- `GET /api/export` ("folio-records.json") does include the newest 500 alerts, but it is a record download only; import does not read it.
- Importing from an old Folio database file reads rules but not muted companies.

## 8. By-rule counts (added alongside this doc)

`GET /api/alerts/by-rule?days=30` is a read-only endpoint added alongside this doc. It returns:

```json
{"days": 30, "rules": [{"rule_id": "...", "rule_text": "...", "count": 3, "latest_at": "..."}]}
```

It can only count alerts that have an `alert_sources` row (section 4), so alerts raised by events, reminders or several rules at once are not in it.

## 9. Known limits

- The same crossing can raise two alerts: a live one (`live:...` id) and a daily-close one (`technical:...` id) have different ids and both are saved. The exception is `daily_move`: live and daily-close both use `technical:SYMBOL:daily_move:DAY`, so on the same date only the first is kept.
- A live crossing needs a fresh quote from the same feed, in the same New York session, with a previous quote 0 to 15 minutes earlier and a changed price. A longer gap between quotes gives no live crossing alert; the daily-close check may still catch it.
- The live alert id contains the rule and the day. A price that crosses up, down and up again on the same day makes one live alert.
- A muted company misses alerts; they are not queued and do not appear when it is unmuted.
- Cooldowns do not apply to filing/news/company-release alerts, and they also apply to reminders of the same kind and ticker.
- Daily-close alerts only run for a ticker whose last daily bar is at most 4 days old.
- `alert_sources` is empty for most kinds, so "which rule" is often not shown.
- Cooldowns and `alert_sources` are not part of export or import; a restored monitor starts without them.
