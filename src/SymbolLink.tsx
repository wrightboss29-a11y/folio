import type { ReactNode } from 'react';

/** Lets a panel open a company window. Without `link`, or for a symbol the user does not track, the symbol stays plain text. */
export type CompanyLink = { open: (symbol: string) => void; tracked: (symbol: string) => boolean };

export default function SymbolLink({ symbol, link, children }: { symbol: string | null | undefined; link?: CompanyLink; children?: ReactNode }) {
  const label = children ?? symbol;
  if (!symbol || !link?.tracked(symbol)) return <>{label}</>;
  return <button type="button" className="text-button" aria-label={`Open ${symbol}`} onClick={() => link.open(symbol)}>{label}</button>;
}
