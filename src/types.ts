export type Bar = {
    date: string;
    open?: number;
    high?: number;
    low?: number;
    close: number;
    volume: number;
    source: string;
    updated_at: string;
};
export type Instrument = {
    symbol: string;
    name: string;
    groups: string[];
    status: string;
    verified: boolean;
    cik: string | null;
    tracking?: {snapshot_as_of:string;role:string;current_ownership_confirmed:boolean;kind:string;underlying:string|null;identity_status:string;identity_sources:string[];notes:string[];sec_eligible:boolean};
    quote: Bar | null;
    daily_quote?: Bar | null;
    daily_indicators?: Record<string, number | null>;
    market_quote?: {close:number;previous_close:number|null;open:number|null;high:number|null;low:number|null;volume:number|null;timestamp:string;feed:'iex'|'delayed_sip'|'massive_delayed'|'sip';updated_at:string;fresh?:boolean;age_seconds?:number}|null;
    position: {
        quantity: number;
        avg_cost: number;
    } | null;
    metrics: {
        value: number | null;
        unrealized: number | null;
        unrealized_pct: number | null;
        day_change: number | null;
        weight: number | null;
    } | null;
    indicators: Record<string, number | null>;
};
export type MentionedTicker = {
    symbol: string;
    name: string;
    matched_symbol: string;
    relationship: 'direct' | 'underlying';
    basis: string;
    matched_text: string;
};
export type EventItem = {
    id: string;
    symbol: string;
    kind: string;
    title: string;
    summary: string;
    article_text?: string | null;
    article_text_available?: boolean | 0 | 1;
    publisher_page_saved?: boolean | 0 | 1;
    publisher_page_status?: 'saved' | 'blocked' | 'unavailable' | 'expired' | 'unchecked';
    publisher_page_checked_at?: string | null;
    publisher_page_message?: string;
    article_updated_at?: string | null;
    url: string;
    published_at: string;
    occurs_at: string | null;
    source: string;
    story_key?: string | null;
    read_at?: string | null;
    read_version?: string;
    updated_since_read?: boolean;
    canonical_url?: string;
    same_source_count?: number;
    shared_tickers?: {symbol:string;name:string;matched_symbol:string;relationship:'direct'|'underlying'}[];
    shared_ticker_count?: number;
    priority?: {score:number;reasons:{label:string;points:number}[];topics:string[];provenance:string;note:string};
    attribution?: {symbol:string;matched_symbol:string;relationship:'direct';basis:string;matched_text?:string};
    mentioned_tickers?: MentionedTicker[];
};
export type ReviewSourceLink = {
    title: string;
    source: string;
    published_at: string;
    symbol: string;
    url: string;
    comparison?: boolean;
};
export type Alert = {
    id: string;
    symbol: string;
    kind: string;
    title: string;
    body: string;
    url: string;
    created_at: string;
    read_at: string | null;
    snoozed_until: string | null;
    headline_topics?: string[];
    rule_text?: string | null;
};
export type Rule = {
    id: string;
    kind: string;
    target_type: string;
    target: string;
    enabled: number;
    threshold: number | null;
};
export type Settings = {
    timezone: string;
    quiet_enabled: boolean;
    quiet_start: string;
    quiet_end: string;
    sec_user_agent: string;
    reminder_hours: number[];
    push_enabled: boolean;
    source_interval_minutes: number;
    alpaca_price_feed: 'iex' | 'delayed_sip' | 'massive_delayed' | 'sip';
};
export type Source = {
    id: string;
    label: string;
    status: string;
    message: string;
    last_success: string | null;
    last_attempt: string;
    last_success_age_seconds?: number | null;
    last_attempt_age_seconds?: number | null;
};
export type MarketBenchmarkQuote = {symbol:string;name:string;close:number|null;previous_close:number|null;change_pct:number|null;timestamp:string|null;feed:'iex'|'delayed_sip'|'massive_delayed'|'sip'|null;updated_at:string|null;fresh?:boolean|null;age_seconds?:number|null};
export type SectorBenchmarkQuote = MarketBenchmarkQuote;
export type Snapshot = {
    ai_pause_notice?: string;
    local_ai_runtime?: {managed:boolean;status:string;message:string;checked_at:string|null};
    article_ai_ready?: boolean;
    connections?: {market_key_configured:boolean;alpaca_key_configured:boolean;credential_notice?:string};
    market_price_feeds?: string[];
    market_benchmarks?: MarketBenchmarkQuote[];
    sector_benchmarks?: SectorBenchmarkQuote[];
    workspace_mode: string;
    instruments: Instrument[];
    groups: string[];
    topics: string[];
    portfolio: {
        value: number | null;
        unrealized: number | null;
        unrealized_pct: number | null;
        day_change: number | null;
        priced: number; stale_priced?: number; oldest_price_at?: string | null; newest_price_at?: string | null;
        positions: number;
        complete: boolean;
        day_complete: boolean;
    };
    alerts: Alert[];
    /** Unread, not snoozed, across every saved alert; `alerts` itself holds only the newest 500. */
    unread_alerts?: number;
    events: EventItem[];
    rules: Rule[];
    feeds: {
        id: string;
        symbol: string;
        url: string;
        label: string;
        enabled: number;
    }[];
    settings: Settings;
    sources: Source[];
    server_time: string;
    push: {
        available: boolean;
        public_key: string | null;
    };
};
