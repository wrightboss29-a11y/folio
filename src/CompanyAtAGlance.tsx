import { useMemo } from 'react';
import type { Alert, EventItem, Instrument, Rule } from './types';
import { formatEventDate } from './calendar';
import { companyGlance, plural } from './companyAtAGlanceLogic';
import './company-glance.css';

export default function CompanyAtAGlance({ instrument, events, alerts, rules, timezone, onOpenAlerts, onOpenEvents }: {
  instrument: Instrument; events: EventItem[]; alerts: Alert[]; rules: Rule[]; timezone: string; onOpenAlerts: () => void; onOpenEvents: () => void;
}) {
  const glance = useMemo(() => companyGlance(instrument.symbol, instrument.groups, events, alerts, rules, new Date(), timezone), [instrument.symbol, instrument.groups, events, alerts, rules, timezone]);
  const when = (value: string) => new Date(value).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: timezone });
  return <section className="company-glance" aria-label={`${instrument.symbol} at a glance`}>
    <h3>Company at a glance</h3>
    <div className="company-glance-block">
      <h4>Saved upcoming dates</h4>
      {glance.dates.length ? <ul>{glance.dates.map(({ event, countdown }) => <li key={event.id}><span className="company-glance-dot" aria-hidden="true"/><span><strong>{event.title}</strong><small>{formatEventDate(event, new Date(event.occurs_at!), timezone)}{countdown ? ` · ${countdown}` : ''}</small></span></li>)}</ul>
        : <p>No saved upcoming date for {instrument.symbol}.</p>}
      {glance.moreDates > 0 && <p>and {plural(glance.moreDates, 'more date')} in Events.</p>}
      <p className="company-glance-note">Dates appear only when a source confirms them. A missing date does not mean nothing is scheduled.</p>
    </div>
    <div className="company-glance-block">
      <h4>Recent alerts</h4>
      {glance.alerts.length ? <ul>{glance.alerts.map(alert => <li key={alert.id}><span className={alert.read_at ? 'company-glance-dot read' : 'company-glance-dot'} aria-hidden="true"/><span><strong>{alert.title}</strong><small>{when(alert.created_at)}{alert.read_at ? '' : ' · unread'}</small></span></li>)}</ul>
        : <p>No alerts for {instrument.symbol} in your latest 500 saved alerts.</p>}
      <p className="company-glance-note">{plural(glance.alertCount, 'alert')} for {instrument.symbol}, {glance.unreadAlerts} unread, in your latest 500 saved alerts.</p>
    </div>
    <div className="company-glance-block">
      <h4>Rules that apply</h4>
      <p>{plural(glance.ruleCount, 'rule')}, {glance.enabledRules} enabled.</p>
    </div>
    <div className="company-glance-actions"><button type="button" className="text-button" onClick={onOpenAlerts}>Open Alerts</button><button type="button" className="text-button" onClick={onOpenEvents}>Open Events</button></div>
  </section>;
}
