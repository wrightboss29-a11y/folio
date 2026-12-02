import type { Instrument } from './types';

const descriptions: Record<string, string> = {
  'Tier 1 · Compute': 'Chips, memory, servers and compute capacity. Follow accelerator demand, inventory, pricing and infrastructure spending.',
  'Tier 2 · Enterprise': 'Large platforms and enterprise software. Watch customer growth, margins, recurring revenue and AI investment.',
  'Tier 3 · Optical': 'Optical components and transceivers. Compare data-center demand, customer concentration and adoption of faster connections.',
  'Tier 4 · Power': 'Power generation and storage. Watch signed orders, project execution, financing and regulatory milestones.',
  'Tier 5 · Asymmetric': 'Media and venture-style exposure. Liquidity, financing and access to public price history vary widely.',
  'Leveraged · Tactical': 'Daily leveraged funds. Compare the fund and its underlying separately. Daily resets can cause returns to diverge over several sessions.',
  'Leveraged · Interest': 'Leveraged funds under review. Research the underlying, fees, liquidity and daily reset before comparing performance.',
  'Researched · Ownership unconfirmed': 'Researched names with unconfirmed ownership. Compare companies against peers in their own industries.',
  'Research stage': 'Early watchlist ideas across several industries. Group readings show available prices across those names.',
  'Nuclear focus': 'Utilities, reactors, fuel and components. Watch licensing, contracts, fuel availability and construction timelines.',
  'Expanded AI': 'Chip design, manufacturing, networking, software, power and emerging compute. Check the individual company and its role in the supply chain.',
  'Hedge counterweight': 'Short Treasury exposure, utilities and water. Watch yields, rate sensitivity and stability relative to the growth groups.',
  'Sold · October 14': 'Positions recorded as sold in the October 14 snapshot. Historical tracking is retained.',
  'Needs verification': 'Unresolved identifiers. Confirm the instrument before using prices or indicators.',
};

export default function TechnicalGroupGuide({ instruments, onCompany }: {
  instruments: Instrument[];
  onCompany: (symbol: string) => void;
}) {
  const groups = [...new Set(instruments.flatMap(item => item.groups))].sort();
  return <details className="panel technical-group-guide">
    <summary>Tracked groups and how to read them</summary>
    <p>Use the 50-day and 252-session averages to see how broadly a trend is shared. RSI compares the pace of recent gains and losses. Compare return with volatility, and check the number of companies with data before drawing conclusions.</p>
    {groups.map(group => {
      const members = instruments.filter(item => item.groups.includes(group));
      const active = members.filter(item => item.verified && item.status === 'watching');
      const history = active.filter(item => item.daily_indicators?.sma50 != null).length;
      return <details key={group}>
        <summary>{group} · {members.length} saved · {history}/{active.length} with a 50-day average</summary>
        <p>{descriptions[group] || 'This is a custom watchlist group. Its trend shows the combined coverage of the companies listed below.'}</p>
        <div className="button-row">{members.map(item =>
          <button type="button" key={item.symbol} className="button secondary" title={item.name} onClick={() => onCompany(item.symbol)}>{item.symbol}</button>)}</div>
      </details>;
    })}
  </details>;
}
