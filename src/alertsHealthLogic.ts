// Pure helpers for the alert digest, alert cooldowns and source health panels. Nothing here estimates a value:
// anything the service did not send is shown as "unknown" or "—".

// The one list of alert kind labels (rule form, alert list, digest). Mirrors RULE_KINDS in backend/store.py. Kinds the service knows but this list
// does not are still shown, under their raw name.
export const ALERT_KIND_LABELS: Record<string, string> = {
  filing: 'SEC filing', company: 'All company releases', company_results: 'Earnings and guidance', company_deals: 'Acquisitions and contracts',
  company_leadership: 'Leadership and board changes', company_capital: 'Dividends and capital actions',
  company_risks: 'Regulatory, clinical, financial and operations risks', company_ai_infrastructure: 'AI products and infrastructure',
  sector_nuclear: 'Nuclear sector milestone', earnings: 'Earnings reminder', macro: 'U.S. economic & Fed calendar',
  rsi_below: 'RSI below', rsi_above: 'RSI above', daily_move: 'Daily move, either direction (%)', intraday_high: 'Price above the observed session high', intraday_volume_pace: 'Intraday 15-minute volume pace above',
  high52: 'New 252-session high', low52: 'New 252-session low', price_above: 'Price above', price_below: 'Price below',
  volume: 'Volume ratio above', drawdown: 'Drawdown below', sma20_cross: '20-day average cross', sma50_cross: '50-day average cross',
  sma252_cross: '52-week average cross', macd_bullish_cross: 'MACD bullish crossover', macd_bearish_cross: 'MACD bearish crossover',
  bb_upper_cross: 'Daily close above upper Bollinger band', bb_lower_cross: 'Daily close below lower Bollinger band',
};
export const kindLabel = (kind: string) => ALERT_KIND_LABELS[kind] ?? kind;
/** A rule threshold in the unit its kind uses: $ for prices, % for moves and drawdowns, × for volume ratios; a real minus sign. */
export function thresholdText(kind: string, value: number): string {
  const n = `${value < 0 ? '−' : ''}${+Math.abs(value).toFixed(6)}`; // float residue such as 1.1000000000000001 reads 1.1
  return kind === 'price_above' || kind === 'price_below' ? `${value < 0 ? '−' : ''}$${Number.isInteger(+Math.abs(value).toFixed(2)) ? +Math.abs(value).toFixed(2) : Math.abs(value).toFixed(2)}` : kind === 'daily_move' || kind === 'drawdown' ? `${n}%` : kind === 'volume' || kind === 'intraday_volume_pace' ? `${n}×` : n;
}

/** Range choices for /api/alerts/digest?days= (the service accepts 1 to 90). */
export const DIGEST_RANGES = [7, 30, 90] as const;

export type DigestData = { days?: { date: string; total: number; unread: number; kinds: Record<string, number> }[]; total?: number; timezone?: string; truncated?: boolean };
export type DigestDay = { date: string; total: number; unread: number; kinds: { kind: string; label: string; count: number }[] };

/** Newest day first; kinds by count, then name. null when the answer is not a digest. */
export function digestView(data: DigestData | null): DigestDay[] | null {
  if (!data || !Array.isArray(data.days)) return null;
  return data.days.filter(d => d && typeof d.date === 'string').map(d => ({
    date: d.date, total: Number(d.total) || 0, unread: Number(d.unread) || 0,
    kinds: Object.entries(d.kinds ?? {}).map(([kind, count]) => ({ kind, label: kindLabel(kind), count: Number(count) || 0 }))
      .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label)),
  })).sort((a, b) => b.date.localeCompare(a.date));
}

export type CooldownData = { cooldowns?: { kind: string; hours: number; updated_at?: string }[] };
export type CooldownRow = { kind: string; label: string; hours: number };

/** One row per alert kind; kinds without a saved cooldown show 0 hours (no cooldown). */
export function cooldownRows(data: CooldownData | null): CooldownRow[] | null {
  if (!data || !Array.isArray(data.cooldowns)) return null;
  const saved = new Map(data.cooldowns.map(c => [c.kind, Number(c.hours) || 0]));
  const kinds = [...Object.keys(ALERT_KIND_LABELS), ...[...saved.keys()].filter(k => !(k in ALERT_KIND_LABELS))];
  return kinds.map(kind => ({ kind, label: kindLabel(kind), hours: saved.get(kind) ?? 0 }));
}

/** "3 hours ago" style age; "unknown" when the service gave no time. */
export function ageText(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return 'unknown';
  for (const [size, unit] of [[86400, 'day'], [3600, 'hour'], [60, 'minute']] as const)
    if (seconds >= size) { const n = Math.floor(seconds / size); return `${n} ${unit}${n === 1 ? '' : 's'} ago`; }
  return 'moments ago';
}

const secondsBetween = (from: string | null | undefined, to: string | null | undefined) => {
  if (!from || !to) return null;
  const a = Date.parse(from.length === 10 ? from + 'T00:00:00Z' : from), b = Date.parse(to);
  return Number.isFinite(a) && Number.isFinite(b) ? Math.max(0, (b - a) / 1000) : null;
};

export type FreshnessData = {
  watched?: number; server_time?: string; newest_intraday_bar?: string | null;
  daily?: { newest_bar?: string | null; without_bars?: string[]; older_than_5_days?: { symbol: string }[] };
  live?: { quotes?: number; fresh?: number; newest_quote?: string | null; newest_quote_age_seconds?: number | null };
};
export type FreshnessRow = { label: string; age: string; detail: string };

/** How old each kind of saved data is. Missing timestamps read "unknown", never a guess. */
export function freshnessRows(data: FreshnessData | null): FreshnessRow[] | null {
  if (!data || typeof data !== 'object' || !data.server_time) return null;
  const daily = data.daily ?? {}, live = data.live ?? {};
  const missing = daily.without_bars?.length ?? 0, old = daily.older_than_5_days?.length ?? 0;
  return [
    { label: 'Live prices', age: ageText(live.newest_quote_age_seconds), detail: live.quotes ? `${live.fresh ?? 0} of ${live.quotes} watched prices are current` : 'No saved live prices' },
    { label: 'Intraday bars', age: ageText(secondsBetween(data.newest_intraday_bar, data.server_time)), detail: data.newest_intraday_bar ? `Newest ${data.newest_intraday_bar}` : 'No intraday data' },
    { label: 'Daily bars', age: daily.newest_bar ? `newest ${daily.newest_bar}` : 'unknown',
      detail: `${missing} without daily bars, ${old} more than 5 days old, of ${data.watched ?? 0} watched` },
  ];
}

export type HealthData = { sources?: { id: string; label: string | null; state: string; reason: string; last_success: string | null }[]; truncated?: boolean };
