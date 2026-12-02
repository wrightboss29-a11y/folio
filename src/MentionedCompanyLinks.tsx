import { Link2 } from 'lucide-react';
import type { MentionedTicker } from './types';
import './mentioned-company-links.css';

export default function MentionedCompanyLinks({
  mentions,
  onSelect,
}: {
  mentions?: MentionedTicker[];
  onSelect: (symbol: string) => void;
}) {
  if (!mentions?.length) return null;
  return <details className="pulse-mentioned-company-links">
    <summary><Link2 size={13}/> Tracked names matched in headline/excerpt · {mentions.length}</summary>
    <p>These text matches help you find related coverage. A mention alone does not establish a company relationship, shared event, independent confirmation, or stock-price effect.</p>
    <div className="pulse-mentioned-company-list">{mentions.map(item => <button type="button" key={item.symbol} onClick={() => onSelect(item.symbol)}>
      <strong>{item.symbol}</strong>
      <span>{item.relationship === 'underlying' ? `Underlying ${item.matched_symbol} · ` : ''}{item.name} · matched “{item.matched_text}”</span>
    </button>)}</div>
  </details>;
}
