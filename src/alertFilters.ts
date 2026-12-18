import type { Alert } from './types';

export const ALERT_FILTERS = [
  { value: 'key', label: 'Key developments' }, { value: 'all', label: 'All alerts' }, { value: 'unread', label: 'Unread, including snoozed' },
  { value: 'company_focus', label: 'Tagged company developments' },
  { value: 'company', label: 'All company releases' }, { value: 'company_results', label: 'Earnings and guidance' },
  { value: 'company_deals', label: 'Acquisitions and contracts' }, { value: 'company_leadership', label: 'Leadership and board changes' },
  { value: 'company_capital', label: 'Dividends and capital actions' }, { value: 'company_risks', label: 'Regulatory, clinical, financial and operations risks' },
  { value: 'company_ai_infrastructure', label: 'AI products and infrastructure' }, { value: 'earnings', label: 'Earnings reminders' },
  { value: 'sector_nuclear', label: 'Nuclear sector milestones' },
  { value: 'filing', label: 'SEC filings' }, { value: 'macro', label: 'Economic and Fed dates' },
  { value: 'technical', label: 'Price and technical alerts' }, { value: 'system', label: 'System notices' },
] as const;

export type AlertFilter = typeof ALERT_FILTERS[number]['value'];
const technicalKinds = new Set(['rsi_below','rsi_above','daily_move','intraday_high','intraday_volume_pace','high52','low52','price_above','price_below','volume','drawdown','sma20_cross','sma50_cross','sma252_cross','macd_bullish_cross','macd_bearish_cross','bb_upper_cross','bb_lower_cross']);
const keyTechnicalKinds = new Set(['high52','low52','sma252_cross']);

function isKeyDevelopment(alert: Alert): boolean {
  if (alert.kind.startsWith('company_') || alert.kind === 'sector_nuclear' || alert.kind === 'earnings' || alert.kind === 'macro' || keyTechnicalKinds.has(alert.kind)) return true;
  if (alert.kind === 'filing') return /\bfiled\s+(?:8-K|10-[KQ]|6-K|20-F|SC\s+13[DG])(?:\/A)?\b/i.test(alert.title);
  if (alert.kind === 'daily_move') {
    const move = alert.title.match(/([+-]?\d+(?:\.\d+)?)%/);
    return !!move && Math.abs(Number(move[1])) >= 5;
  }
  return false;
}

export function filterAlerts(alerts: Alert[], filter: AlertFilter, query = ''): Alert[] {
  const needle = query.trim().toLocaleLowerCase();
  const focus = ALERT_FILTERS.find(option => option.value === filter)?.label;
  return alerts.filter(alert => {
    const company = alert.kind === 'company' || alert.kind.startsWith('company_');
    const topicLine = alert.kind.startsWith('company_') && alert.body?.startsWith('Headline topics: ')
      ? alert.body.split('. Review the original release for context.')[0] : '';
    const matches = filter === 'key' && isKeyDevelopment(alert) || filter === 'all' || filter === 'unread' && !alert.read_at
      || filter === 'company' && company || filter === 'company_focus' && (alert.kind.startsWith('company_') || !!alert.headline_topics?.length)
      || filter === 'technical' && technicalKinds.has(alert.kind)
      || filter === alert.kind || filter.startsWith('company_') && (alert.headline_topics?.includes(filter) || !!focus && topicLine.includes(focus));
    return matches && (!needle || [alert.symbol, alert.title, alert.body, alert.kind].join(' ').toLocaleLowerCase().includes(needle));
  });
}

export function markableVisibleAlertIds(visibleAlerts: Alert[], now = Date.now()): string[] {
  return visibleAlerts.filter(alert => !alert.read_at && (!alert.snoozed_until || Date.parse(alert.snoozed_until) <= now)).map(alert => alert.id);
}
