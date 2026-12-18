import type { EventItem } from './types';
import './news-match-reason.css';

const BASIS_LABELS: Record<string, string> = {
  'explicit cashtag': 'an explicit cashtag',
  'exchange-qualified ticker': 'an exchange-qualified ticker',
  'company-name text': 'a company-name mention',
  'contextual company name': 'a company name with contextual cues',
  'uppercase ticker text': 'an uppercase ticker mention',
};

export default function NewsMatchReason({ event }: { event: EventItem }) {
  const attribution = event.attribution;
  if (!attribution) return null;
  const symbol = String(event.symbol || '').trim().toUpperCase();
  const matchedText = String(attribution.matched_text || '').replace(/\s+/g, ' ').trim().slice(0, 120);
  const evidence = matchedText ? ` Folio matched “${matchedText}” in the saved headline or excerpt.` : '';
  let explanation: string;

  if (attribution.basis === 'configured source feed') {
    explanation = `Folio received this item from an enabled company feed configured for ${symbol}. Feed assignment is a navigation hint; it does not independently verify an issuer event or explain a price move.`;
  } else {
    const basis = BASIS_LABELS[attribution.basis] || 'a saved text-match rule';
    explanation = `${basis[0].toUpperCase()}${basis.slice(1)} linked this story to ${symbol}.${evidence} This is a navigation hint, not independent verification of an issuer event or proof of price causation.`;
  }

  return <details className="news-match-reason">
    <summary>Why linked to {symbol}?</summary>
    <p>{explanation}</p>
  </details>;
}
