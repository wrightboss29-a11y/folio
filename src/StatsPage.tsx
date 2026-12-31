import { lazy, Suspense, useMemo } from 'react';
import { kindLabel } from './alertsHealthLogic';
import { alertStats, STATS_DAYS, type Bar } from './statsLogic';
import type { Snapshot } from './types';
import './stats-page.css';

const RealReturn = lazy(() => import('./RealReturn'));
const PortfolioMonthly = lazy(() => import('./PortfolioMonthly'));
const PortfolioUpDown = lazy(() => import('./PortfolioUpDown'));

function Rows({ title, rows }: { title: string; rows: Bar[] }) {
  const max = Math.max(1, ...rows.map(r => r.count));
  return <section className="panel sts-panel"><h2>{title}</h2>
    {rows.length === 0 ? <p className="sts-note">None in the last {STATS_DAYS} days.</p> : <ul className="sts-rows">{rows.map(r => <li key={r.label}><span>{r.label}</span><span className="sts-track" aria-hidden="true"><i style={{ width: `${r.count / max * 100}%` }}/></span><b>{r.count}</b></li>)}</ul>}
  </section>;
}

export default function StatsPage({ data }: { data: Snapshot }) {
  const s = useMemo(() => alertStats(data.alerts, new Date(), data.settings.timezone), [data.alerts, data.settings.timezone]);
  const max = Math.max(1, ...s.days.map(d => d.count));
  const tiles: [string, number][] = [
    ['Companies tracked', data.instruments.length], ['Holdings', data.instruments.filter(i => i.position).length],
    ['Alert rules on', data.rules.filter(r => r.enabled).length], [`Alerts, ${STATS_DAYS} days`, s.total], ['Of those, unread', s.unread],
  ];
  return <div className="sts">
    <dl className="sts-tiles">{tiles.map(([label, n]) => <div key={label} className="panel"><dt>{label}</dt><dd>{n}</dd></div>)}</dl>
    <section className="panel sts-panel"><h2>Alerts per day</h2>
      <div className="sts-days" role="img" aria-label={`${s.total} alerts over the last ${STATS_DAYS} days, at most ${max} in one day`}>{s.days.map(d => <i key={d.label} title={`${d.label}: ${d.count}`} style={{ height: d.count ? `${Math.max(4, d.count / max * 100)}%` : 0 }}/>)}</div>
      <p className="sts-note sts-ends"><span>{s.days[0].label}</span><span>Busiest day: {s.total ? max : 0}</span><span>{s.days[s.days.length - 1].label}</span></p>
      {s.partial && <p className="sts-note">Only the latest 500 alerts are loaded, so these counts may be low.</p>}
    </section>
    <div className="sts-grid"><Rows title="Alerts by type" rows={s.kinds.map(k => ({ ...k, label: kindLabel(k.label) }))}/><Rows title="Most active companies" rows={s.symbols}/></div>
    <Suspense fallback={null}><RealReturn/><PortfolioMonthly/><PortfolioUpDown/></Suspense>
  </div>;
}
