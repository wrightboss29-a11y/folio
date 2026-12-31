import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { annualView, barHeights } from './annualFundamentalsLogic';
import './annual-fundamentals.css';

function MiniBars({ values, label }: { values: (number | null)[]; label: string }) {
  const bars = barHeights(values), w = 8, gap = 3, height = 22, zero = values.some(v => v != null && v < 0) ? height / 2 : height;
  return <svg className="afd-bars" viewBox={`0 0 ${bars.length * (w + gap)} ${height}`} role="img" aria-label={label}>
    {bars.map((b, i) => b.gap ? null : <rect key={i} className={b.negative ? 'afd-neg' : 'afd-pos'} x={i * (w + gap)} width={w}
      height={Math.max(1, b.h * (zero === height ? height : height / 2))} y={b.negative ? zero : zero - Math.max(1, b.h * (zero === height ? height : height / 2))}/>)}
  </svg>;
}

/** Five fiscal years of reported SEC annual figures for one company, with ratios from the same year. */
export default function AnnualFundamentals({ symbol }: { symbol: string }) {
  const { data, loading } = useFolioJson<unknown>(symbol ? '/api/financials-annual?symbol=' + encodeURIComponent(symbol) : null);
  const view = annualView(data);
  if (loading || !view) return null;  // an older service, or no saved facts: no panel rather than an empty one
  return <section className="panel afd-panel" aria-labelledby="afd-title">
    <h3 id="afd-title">Five-year business quality{view.name ? `: ${view.name}` : ''}</h3>
    {view.columns.length === 0 ? <p className="afd-note">No annual SEC facts are saved for {symbol} yet. They arrive with the next SEC check once a filings identity is set.</p> : <>
      <p className="afd-note">Fiscal years ending {view.columns[0]} to {view.columns[view.columns.length - 1]}, from annual reports (10-K). A dash means that figure was not reported under a standard tag; it is never estimated.</p>
      <MethodNote><p>{view.note} Growth and share change compare with the fiscal year about twelve months earlier and show a dash when that year is not saved.</p></MethodNote>
      <div className="afd-scroll ux-scroll" tabIndex={0} role="region" aria-label="Five-year annual figures"><table className="afd-table">
        <thead><tr><th scope="col">Measure</th>{view.columns.map(c => <th key={c} scope="col" className="afd-num">{c.slice(0, 4)}<span className="afd-sub">{c.slice(5)}</span></th>)}<th scope="col">Trend</th></tr></thead>
        <tbody>{view.rows.map(r => <tr key={r.key}><th scope="row">{r.label}</th>{r.cells.map((c, i) => <td key={i} className="afd-num">{c}</td>)}
          <td><MiniBars values={r.values} label={`${r.label} by fiscal year`}/></td></tr>)}</tbody></table></div>
      {view.rows.map(r => r.note && <p key={r.key} className="afd-note">{r.note}</p>)}
      {view.missing.length > 0 && <p className="afd-note">Not reported under a standard tag (fiscal year): {view.missing.join('; ')}.</p>}
    </>}
  </section>;
}
