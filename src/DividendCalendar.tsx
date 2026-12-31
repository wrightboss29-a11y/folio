import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { dividendView, type DivRow } from './dividendCalendarLogic';
import './dividend-calendar.css';

const List = ({ title, rows, empty }: { title: string; rows: DivRow[]; empty: string }) => <div className="dvc-block">
  <h3>{title}</h3>
  {rows.length === 0 ? <p className="dvc-empty">{empty}</p> : <ul>{rows.map(r => <li key={r.key}><strong>{r.symbol}</strong><span>{r.dates}</span><span>{r.amount}</span><span className="dvc-sub">{r.note}</span></li>)}</ul>}
</div>;

export default function DividendCalendar() {
  const { data, loading } = useFolioJson<unknown>('/api/dividend-calendar');
  const view = dividendView(data);
  if (loading || !view) return null;
  return <section className="panel dvc-panel" aria-labelledby="dvc-title">
    <h2 id="dvc-title">Dividends and splits</h2>
    {view.reason ? <p className="dvc-empty">{view.reason}</p> : <>
      <MethodNote><p>{view.note} The cash-record check only looks for a dividend you already entered near the pay date; it never adds one. The split check compares saved closes either side of the split date and says when they look unadjusted.</p></MethodNote>
      {view.missing && <p className="dvc-empty">Not loaded yet, so nothing is known about: {view.missing}.</p>}
      <List title="Coming up" rows={view.upcoming} empty="No declared dividends in the next four months for what you hold."/>
      <List title="Recent" rows={view.recent} empty="No dividends saved for the last three months."/>
      {view.splits.length > 0 && <div className="dvc-block"><h3>Splits in the last four months</h3><ul>{view.splits.map(s => <li key={s.key} className={s.flagged ? 'dvc-flag' : ''}><strong>{s.symbol}</strong><span>{s.label}</span><span className="dvc-sub">{s.text}</span></li>)}</ul></div>}
    </>}
  </section>;
}
