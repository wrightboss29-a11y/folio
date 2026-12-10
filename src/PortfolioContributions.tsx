import type {Instrument} from './types';

const money=(value:number)=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:2}).format(value);
/** Adapted from the supplied side build; calculate strictly from saved closes. */
export default function PortfolioContributions({instruments}:{instruments:Instrument[]}){
 const held=instruments.filter(item=>item.position&&item.position.quantity>0);
 if(!held.length)return null;
 const rows=held.flatMap(item=>{const pair=item.close_comparison,quantity=item.position?.quantity;if(!pair||!quantity||!Number.isFinite(pair.from_close)||!Number.isFinite(pair.to_close))return [];const change=(pair.to_close-pair.from_close)*quantity;return Number.isFinite(change)?[{symbol:item.symbol,name:item.name,pair,change}]:[];}).sort((a,b)=>Math.abs(b.change)-Math.abs(a.change));
 const pairs=new Set(rows.map(row=>`${row.pair.from_date}|${row.pair.to_date}`));
 const complete=rows.length===held.length&&pairs.size===1;const total=complete?rows.reduce((sum,row)=>sum+row.change,0):null;
 return <section className="panel settings-panel"><div className="panel-heading"><div><h2>What moved your holdings</h2><p>Saved close-to-close changes using your currently entered share quantities.</p></div>{total!==null&&<strong>{total>=0?'+':''}{money(total)}</strong>}</div><div className="settings-body">{complete?<p>Common saved closes: {rows[0].pair.from_date} to {rows[0].pair.to_date}. This estimates the move of today’s holdings, not your actual historical return.</p>:<p role="status">A combined total requires two matching saved close dates for every entered holding. Individual available comparisons are shown below.</p>}{rows.length?<div className="price-audit-list">{rows.map(row=><article key={row.symbol}><div><strong>{row.symbol} · {row.change>=0?'+':''}{money(row.change)}</strong><small>{row.name} · {row.pair.from_date} to {row.pair.to_date} · {money(row.pair.from_close)} to {money(row.pair.to_close)}</small>{row.pair.from_source!==row.pair.to_source&&<small>Prices use different saved sources; review for adjustment differences.</small>}</div></article>)}</div>:<p>No two saved closes are available for entered holdings.</p>}<p className="form-note">Price changes can reflect splits, provider adjustments, or corrections. Cash, dividends, fees, trades and changes in share count are excluded.</p></div></section>;
}
