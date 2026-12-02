import type { EventItem } from './types';

export type InboxFilter = 'key' | 'all' | 'company' | 'filings' | 'insider' | 'publisher';

export const INBOX_FILTERS: { value: InboxFilter; label: string }[] = [
  { value: 'key', label: 'Company releases & key filings' },
  { value: 'all', label: 'All evidence' },
  { value: 'company', label: 'Company releases' },
  { value: 'filings', label: 'Key SEC filings' },
  { value: 'insider', label: 'Insider & ownership filings' },
  { value: 'publisher', label: 'Publisher news' },
];

const KEY_FORMS = /\b(?:8-k|10-k|10-q|6-k|20-f)\b/i;
const INSIDER_FORMS = /\b(?:form\s*)?(?:3|4|5|144|13d|13g)\b/i;

export function inboxCategory(event: EventItem): Exclude<InboxFilter, 'key' | 'all'> | 'other' {
  const kind = event.kind.toLowerCase();
  if (kind === 'filing') {
    if (INSIDER_FORMS.test(event.title)) return 'insider';
    return KEY_FORMS.test(event.title) ? 'filings' : 'other';
  }
  if (kind === 'company' || kind === 'earnings') return 'company';
  if (kind === 'news' || /publisher/i.test(event.source)) return 'publisher';
  return 'other';
}

export function filterInboxEvents(events: EventItem[], filter: InboxFilter, query = ''): EventItem[] {
  const needle = query.trim().toLowerCase();
  return events.filter(event => {
    if (event.occurs_at) return false;
    const category = inboxCategory(event);
    const matchesFilter = filter === 'all'
      || (filter === 'key' && (category === 'company' || category === 'filings'))
      || category === filter;
    return matchesFilter && (!needle || `${event.symbol} ${event.title} ${event.source}`.toLowerCase().includes(needle));
  });
}
