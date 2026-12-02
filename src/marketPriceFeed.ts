export type MarketPriceFeed = 'iex' | 'delayed_sip' | 'massive_delayed' | 'sip';

const feedInfo: Record<MarketPriceFeed, {
  shortName: string;
  clockLabel: string;
  barSource: string;
  description: string;
  freshnessMinutes: number;
  snapshotSummary: string;
  statusHeading: string;
  statusDescription: string;
  pulseFooter: string;
}> = {
  iex: {
    shortName: 'IEX',
    clockLabel: 'IEX · one exchange',
    barSource: 'Alpaca IEX · real-time, one exchange',
    description: 'real-time IEX on one U.S. exchange',
    freshnessMinutes: 15,
    snapshotSummary: 'Fresh real-time IEX snapshots (15-minute freshness window)',
    statusHeading: 'Live IEX coverage',
    statusDescription: 'IEX is one U.S. exchange; prices and volume can differ from the consolidated market.',
    pulseFooter: 'Live-session indicators use one-exchange IEX prices and can change before the close.',
  },
  delayed_sip: {
    shortName: 'delayed SIP',
    clockLabel: 'SIP · 16m+ delay',
    barSource: 'Alpaca SIP · delayed 16+ minutes, consolidated',
    description: 'consolidated SIP historical bars delayed by at least 16 minutes',
    freshnessMinutes: 20,
    snapshotSummary: 'Fresh consolidated SIP bars delayed at least 16 minutes (20-minute freshness window)',
    statusHeading: 'Delayed SIP coverage',
    statusDescription: 'SIP covers U.S. exchanges. Historical bars ending at least 15 minutes ago may be available without the paid real-time plan, but the account must have SIP-history access; Paper Only accounts are limited to IEX.',
    pulseFooter: 'Intraday indicators use consolidated U.S. market bars delayed by at least 16 minutes.',
  },
  massive_delayed: {
    shortName: 'Massive delayed',
    clockLabel: 'Massive · 15m delay',
    barSource: 'Massive · 15-minute delayed, consolidated',
    description: 'consolidated U.S. market snapshots delayed by 15 minutes',
    freshnessMinutes: 20,
    snapshotSummary: 'Fresh consolidated Massive snapshots (15-minute delay; 20-minute freshness window)',
    statusHeading: 'Massive delayed coverage',
    statusDescription: 'Snapshots cover tracked U.S. stocks and ETFs and arrive 15 minutes behind the market; the provider timestamp is shown.',
    pulseFooter: 'Intraday indicators use consolidated U.S. market snapshots delayed by 15 minutes.',
  },
  sip: {
    shortName: 'real-time SIP',
    clockLabel: 'SIP · all U.S. exchanges',
    barSource: 'Alpaca SIP · real-time, all U.S. exchanges',
    description: 'real-time consolidated SIP across U.S. exchanges',
    freshnessMinutes: 15,
    snapshotSummary: 'Fresh real-time consolidated SIP snapshots (15-minute freshness window)',
    statusHeading: 'Live consolidated SIP coverage',
    statusDescription: 'SIP consolidates U.S. exchange activity in real time; account subscription access is required.',
    pulseFooter: 'Live-session indicators use consolidated U.S. exchange prices and can change before the close.',
  },
};

export function marketPriceFeed(value?: string | null): MarketPriceFeed {
  return value === 'sip' || value === 'delayed_sip' || value === 'massive_delayed' ? value : 'iex';
}

export function marketPriceFeedInfo(value?: string | null) {
  return feedInfo[marketPriceFeed(value)];
}
