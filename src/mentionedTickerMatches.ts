import type { Instrument, MentionedTicker } from './types';

const extraNames: Record<string, string[]> = {
  AI: ['C3.ai'], AMZN: ['Amazon'], GOOGL: ['Alphabet', 'Google'], RKLB: ['Rocket Lab'],
  SHOP: ['Shopify'], TEM: ['Tempus AI'], TSM: ['TSMC'], AMD: ['Advanced Micro Devices'],
  MRVL: ['Marvell'], HIMS: ['Hims & Hers'],
};
const contextualAliases: Record<string, { name: string; context: RegExp }> = {
  META: { name: 'Meta', context: /\b(?:shares?|stock|earnings|zuckerberg|llama|facebook|instagram|platforms|reality labs)\b/i },
  ARM: { name: 'Arm', context: /\b(?:shares?|stock|earnings|holdings|softbank|chip designer|chip design|licensing)\b/i },
  AMD: { name: 'AMD', context: /\b(?:shares?|stock|earnings|chips?|semiconductors?|ryzen|epyc|radeon|gpu|processors?)\b/i },
};
const ambiguousNames: Record<string, RegExp> = {
  micron: /\b(?:shares?|stock|earnings|memory|hbm|dram|nand|semiconductors?|chips?)\b/i,
  rumble: /\b(?:shares?|stock|earnings|video platform|streaming platform|cloud business)\b/i,
};
const ambiguousTickers = new Set(['META', 'LITE', 'TRUE', 'OPEN', 'EVER', 'FUND', 'CASH']);
const normalize = (value: string) => value.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

function phraseInText(phrase: string, text: string) {
  const normalized = normalize(phrase);
  if (!normalized) return false;
  const escaped = normalized.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s+');
  return new RegExp(`(?<![a-z0-9])${escaped}(?![a-z0-9])`).test(text);
}

function matchEntity(symbol: string, names: Set<string>, raw: string, normalized: string) {
  const escaped = symbol.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  if (new RegExp(`(?<![A-Za-z0-9$])\\$${escaped}(?![A-Za-z0-9]|[.\\-][A-Za-z0-9])`).test(raw)) {
    return { basis: 'explicit cashtag', matched_text: `$${symbol}` };
  }
  const exchangePattern = new RegExp(`(?:NASDAQ|NYSE|NYSEARCA|AMEX)\\s*[:\\-]\\s*${escaped}(?![A-Za-z0-9]|[.\\-][A-Za-z0-9])`, 'i');
  if (exchangePattern.test(raw)) return { basis: 'exchange-qualified ticker', matched_text: symbol };
  const ordered = [...names].filter(Boolean).sort((a, b) => b.length - a.length || a.localeCompare(b));
  for (const name of ordered) {
    const normalizedName = normalize(name);
    if (normalizedName.length < 4 || !phraseInText(name, normalized)) continue;
    if (normalizedName === symbol.toLowerCase() && (symbol.length <= 3 || ambiguousTickers.has(symbol))) continue;
    const context = ambiguousNames[normalizedName];
    if (context && !context.test(normalized)) continue;
    return { basis: 'company-name text', matched_text: name };
  }
  const alias = contextualAliases[symbol];
  if (alias) {
    const spelling = new RegExp(`(?<![A-Za-z0-9])(?:${alias.name}|${alias.name.toUpperCase()})(?![A-Za-z0-9]|[- ]analysis\\b)`);
    if (spelling.test(raw) && alias.context.test(normalized)) return { basis: 'contextual company name', matched_text: alias.name };
  }
  if (symbol.length >= 4 && !ambiguousTickers.has(symbol)
      && new RegExp(`(?<![A-Za-z0-9])${escaped}(?![A-Za-z0-9]|[.\\-][A-Za-z0-9])`).test(raw)) {
    return { basis: 'uppercase ticker text', matched_text: symbol };
  }
  return null;
}

/** Exact headline/excerpt matches for navigation. Text matches do not imply company exposure. */
export function explicitTrackedMentions(title: string, summary: string, currentSymbol: string, instruments: Instrument[]): MentionedTicker[] {
  const raw = `${title || ''}\n${summary || ''}`;
  const normalized = normalize(raw);
  const active = instruments.filter(item => item.verified && item.status === 'watching');
  const entities = new Map<string, Set<string>>();
  for (const item of active) {
    const symbol = item.symbol.toUpperCase();
    if (!entities.has(symbol)) entities.set(symbol, new Set());
    entities.get(symbol)!.add(item.name);
    const underlying = item.tracking?.underlying?.toUpperCase();
    if (underlying && !entities.has(underlying)) entities.set(underlying, new Set());
  }
  const matched = new Map<string, { basis: string; matched_text: string }>();
  for (const [symbol, names] of entities) {
    for (const name of extraNames[symbol] || []) names.add(name);
    const result = matchEntity(symbol, names, raw, normalized);
    if (result) matched.set(symbol, result);
  }
  const current = currentSymbol.trim().toUpperCase();
  return active.flatMap(item => {
    const symbol = item.symbol.toUpperCase();
    if (!symbol || symbol === current) return [];
    const underlying = item.tracking?.underlying?.toUpperCase();
    const entity = matched.has(symbol) ? symbol : underlying && matched.has(underlying) ? underlying : null;
    if (!entity) return [];
    return [{
      symbol,
      name: item.name,
      matched_symbol: entity,
      relationship: entity === symbol ? 'direct' as const : 'underlying' as const,
      ...matched.get(entity)!,
    }];
  }).sort((a, b) => a.symbol.localeCompare(b.symbol));
}
