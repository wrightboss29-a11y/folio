import PortfolioContributions from './PortfolioContributions';
import AlertRulePreview from './AlertRulePreview';
import DiagnosticsPanel from './DiagnosticsPanel';
import { QuotePreviewTarget } from './CompanyQuotePreview';
import './settings.css';
import './folio-reader-desk.css';
import './pinned-companies.css';
import TechnicalGroupGuide from './TechnicalGroupGuide';
import { formatEventDate } from './calendar';
import { isUpcomingCalendarEvent } from './calendarFilters';
import { Component, lazy, Suspense, useEffect, useMemo, useRef, useState, type FormEvent, type MouseEvent, type ReactNode } from 'react';
import { WebviewWindow } from '@tauri-apps/api/webviewWindow';
import { ArrowDownRight, ArrowUpRight, ArrowUpRight as OpenIcon, ArrowRight, Activity, BarChart3, Bell, CalendarDays, Check, CheckCheck, ChevronRight, Clock, Database, Download, ExternalLink, Eye, LayoutDashboard, ListFilter, LoaderCircle, Plus, Search, Settings as SettingsIcon, ShieldCheck, SlidersHorizontal, Sparkles, TrendingUp, Wallet, X, Radio, RefreshCw, LogOut, Menu, BookOpen, FileText, Trash2, Calculator, Newspaper, Star } from 'lucide-react';
import CompanyNewsPreview from './CompanyNewsPreview';
import SavedArticleReader from './SavedArticleReader';
import InteractiveProChart from './LazyInteractiveProChart';
import MarketHeatmap from './LazyMarketHeatmap';
import IEXHistoryChart from './IEXHistoryChart';
import QuickSearch from './QuickSearch';
import WatchlistTools from './WatchlistTools';
import { selectWatchlist, type WatchlistFilter, type WatchlistSort, type CustomScreen } from './watchlistUtils';
import { base, login, logout, native, request, setServer, streamLiveQuotes, subscribePush } from './api';

import StartupResearch from './StartupResearch';
import ReflexioBridge from './ReflexioBridge';





import { sourceFreshness, sourceStatusMessage } from './sourceStatus';
import MarketDataStatus from './MarketDataStatus';
import { IntradayPriceContext, PriceTape, QuoteValue } from './PriceDesk';
import { filterInboxEvents, INBOX_FILTERS, type InboxFilter } from './eventInbox';
import { ALERT_FILTERS, filterAlerts, markableVisibleAlertIds, type AlertFilter } from './alertFilters';
import { alertSoundEnabled, setAlertSoundEnabled, playAlertSound, deliverDesktopAlerts, desktopNotificationsEnabled, desktopNotificationsSupported, disableDesktopNotifications, enableDesktopNotifications, enablePreviouslyGrantedNotifications, sendDesktopTest } from './desktopNotifications';
import { invoke, isTauri } from '@tauri-apps/api/core';
import { disable as disableAutoStart, enable as enableAutoStart, isEnabled as isAutoStartEnabled } from '@tauri-apps/plugin-autostart';
import type { Alert, Bar, EventItem, Instrument, Rule, Settings, Snapshot } from './types';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { mergeLiveQuoteUpdates } from './liveQuoteUpdates';
const ResearchDesk = lazy(() => import('./ResearchDesk'));
const Financials = lazy(() => import('./Financials'));
const OptionsLab = lazy(() => import('./OptionsLab'));
const MarketPulse = lazy(() => import('./MarketPulse'));
const PortfolioExposure = lazy(() => import('./PortfolioExposure'));
const PortfolioHistoricalRisk = lazy(() => import('./PortfolioHistoricalRisk'));
const PortfolioCsvImport = lazy(() => import('./PortfolioCsvImport'));
const PortfolioLivePnl = lazy(() => import('./PortfolioLivePnl'));
const PortfolioActivitySummary = lazy(() => import('./PortfolioActivitySummary'));
const PortfolioCash = lazy(() => import('./PortfolioCash'));
const PortfolioCashImport = lazy(() => import('./PortfolioCashImport'));
const PortfolioTrade = lazy(() => import('./PortfolioTrade'));
const PortfolioSplit = lazy(() => import('./PortfolioSplit'));
const PortfolioRiskLimits = lazy(() => import('./PortfolioRiskLimits'));
const PortfolioStatementCompare = lazy(() => import('./PortfolioStatementCompare'));
const HoldingCorrelation = lazy(() => import('./HoldingCorrelation'));
const PriceHistoryAudit = lazy(() => import('./PriceHistoryAudit'));
const EventsCalendar = lazy(() => import('./EventsCalendar'));
const UpdatesDesk = lazy(() => import('./UpdatesDesk'));
class ViewLoadBoundary extends Component<{children: ReactNode}, {failed: boolean}> {
 state = {failed:false};
 static getDerivedStateFromError() { return {failed:true}; }
 render() { return this.state.failed ? <section className="panel research-pad" role="alert"><h3>This view could not load</h3><p>Reload Folio to try again.</p><button className="button secondary" onClick={()=>window.location.reload()}>Reload Folio</button></section> : this.props.children; }
}
function DeferredView({children}:{children:ReactNode}) { return <ViewLoadBoundary><Suspense fallback={<section className="panel research-pad" role="status">Loading this view…</section>}>{children}</Suspense></ViewLoadBoundary>; }
function BackendCompatibilityNotice() {
 const [outdated,setOutdated]=useState(false);
 useEffect(()=>{let active=true;request<{ok?:boolean;api_revision?:number}>('/api/health').then(health=>{if(active)setOutdated(health.ok===true&&(health.api_revision||0)<2);}).catch(()=>{});return()=>{active=false;};},[]);
 return outdated?<section className="panel research-pad" role="status"><strong>Folio’s background monitor needs an update</strong><p>Your dashboard is connected to an older monitor. Recent ticker search, trade RSI, and other new features need the current monitor. Safely reopen the existing monitor to load the update.</p></section>:null;
}
type View = 'Overview' | 'Watchlists' | 'Portfolio' | 'Events' | 'Alerts' | 'Updates' | 'Technicals' | 'Options Lab' | 'Financials' | 'Settings' | 'News' | 'Reports' | 'Analysis';
const NAV = [{ name: 'Overview', icon: LayoutDashboard }, { name: 'Watchlists', icon: Eye }, { name: 'Portfolio', icon: Wallet }, { name: 'Events', icon: CalendarDays }, { name: 'Alerts', icon: Bell }, { name: 'Updates', icon: Newspaper }, { name: 'Analysis', icon: Sparkles }, { name: 'Technicals', icon: Activity }, { name: 'Options Lab', icon: Calculator }, { name: 'Financials', icon: BarChart3 }, { name: 'News', icon: BookOpen }, { name: 'Reports', icon: FileText }] as const;
const NAV_HINTS: Record<View, string> = {
    Overview: 'See the market desk, portfolio summary, latest sources and upcoming dates.',
    Watchlists: 'Browse and filter the companies and groups you track.',
    Portfolio: 'Review entered holdings, exposure, historical risk, returns and correlations.',
    Events: 'See confirmed earnings, company conferences and economic releases.',
    Alerts: 'Read notifications and manage rules, read status and snoozes.',
    Updates: 'Scan saved news, filings, price moves and source health.',
    Technicals: 'Explore group trends, heatmaps, indicators and price-history coverage.',
    'Options Lab': 'Compare payoff and risk across options and stock strategies.',
    Financials: 'Explore SEC-reported revenue, earnings, cash flow and balance sheets.',
    Settings: 'Manage sources, market data, local AI and notifications.',
    News: 'Browse company and market news, read articles and inspect sources.',
    Reports: 'Review scheduled briefings, saved reports, documents and notes.',
    Analysis: 'Explore price moves, market themes and source-linked AI reviews.',
};
const moreViews: View[] = ['Updates','Technicals','Options Lab','Financials','Reports'];
const SEARCH_SECTIONS: readonly View[] = [...NAV.map(item => item.name), 'Settings'];
const kinds: Record<string, string> = { filing: 'SEC filing', company: 'All company releases', company_results: 'Earnings and guidance', company_deals: 'Acquisitions and contracts', company_leadership: 'Leadership and board changes', company_capital: 'Dividends and capital actions', company_risks: 'Regulatory, clinical, financial and operations risks', company_ai_infrastructure: 'AI products and infrastructure', sector_nuclear: 'Nuclear sector milestone', earnings: 'Earnings reminder', macro: 'U.S. economic & Fed calendar', rsi_below: 'RSI below', rsi_above: 'RSI above', daily_move: 'Daily move, either direction (%)', intraday_high: 'Price above the observed session high', intraday_volume_pace: 'Intraday 15-minute volume pace above', high52: 'New 252-session high', low52: 'New 252-session low', price_above: 'Price above', price_below: 'Price below', volume: 'Volume ratio above', drawdown: 'Drawdown below', sma20_cross: '20-day average cross', sma50_cross: '50-day average cross', sma252_cross: '52-week average cross', macd_bullish_cross: 'MACD bullish crossover', macd_bearish_cross: 'MACD bearish crossover', bb_upper_cross: 'Daily close above upper Bollinger band', bb_lower_cross: 'Daily close below lower Bollinger band' };
function money(v: number | null | undefined, compact = false) { return v == null ? '—' : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2, ...(compact ? { notation: 'compact' as const } : {}) }).format(v); }
function num(v: number | null | undefined, d = 2) { return v == null ? '—' : new Intl.NumberFormat('en-US', { maximumFractionDigits: d }).format(v); }
function pct(v: number | null | undefined) { return v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`; }
function when(s: string | null | undefined) { return s ? new Date(s).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : 'Not checked yet'; }
function shortDate(s: string) { return new Date(s + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' }); }
function liveQuoteTime(s: string, feed:'iex'|'delayed_sip'|'massive_delayed'|'sip'='iex') { const date = new Date(s), age = Date.now() - date.getTime(), limit=marketPriceFeedInfo(feed).freshnessMinutes; const time = date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }); const label=marketPriceFeedInfo(feed).clockLabel; return `${label} ${age > limit * 60 * 1000 ? date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' · ' : ''}${time}${age > limit * 60 * 1000 ? ' · stale' : ''}`; }
function safeLink(url: string) { try {
    return new URL(url).protocol === 'https:' ? url : undefined;
}
catch {
    return undefined;
} }
function cn(...s: (string | false | undefined)[]) { return s.filter(Boolean).join(' '); }
function macdStatus(i: Instrument): ReactNode { const line=i.indicators.macd, signal=i.indicators.macd_signal, histogram=i.indicators.macd_histogram; if(line==null||signal==null||histogram==null)return <><strong>Building history</strong><small>Need 34+ sessions</small></>; return <><strong className={histogram>=0?'positive':'negative'}>{money(line)}</strong><small>{histogram>=0?'Above':'Below'} signal ? hist {money(histogram)}</small></>; }
function trendAlignment(i: Instrument): ReactNode { const close=i.quote?.close, a=i.indicators.sma20, b=i.indicators.sma50, c=i.indicators.sma252; if(close==null||a==null||b==null) return <><strong>Building history</strong><small>Need 50+ sessions</small></>; const items=[['20d',a],['50d',b],...(c==null?[]:[['252d',c] as [string,number]])] as [string,number][]; const count=items.filter(([,average])=>close>average).length; return <><strong>{count}/{items.length} averages above</strong><small>{items.map(([label,average])=>`${label} ${close>average?'↑':'↓'}`).join(' · ')}{c==null?' · 252d building':''}</small></>; }
function Label({ children }: {
    children: ReactNode;
}) { return <label className="field-label">{children}</label>; }
function Tag({ children, tone = 'neutral' }: {
    children: ReactNode;
    tone?: string;
}) { return <span className={'tag ' + tone}>{children}</span>; }
function Empty({ icon: Icon = Database, title, body, action }: {
    icon?: typeof Database;
    title: string;
    body: string;
    action?: ReactNode;
}) { return <div className="empty"><span className="empty-icon"><Icon size={23}/></span><h3>{title}</h3><p>{body}</p>{action}</div>; }
function Modal({ title, subtitle, children, onClose, initialFocus, className }: {
    title: string;
    subtitle?: string;
    children: ReactNode;
    onClose: () => void;
    initialFocus?: string;
    className?: string;
}) {
    const ref = useRef<HTMLDivElement>(null);
    const closeRef = useRef(onClose);
    closeRef.current = onClose;
    useEffect(() => { const prev = document.activeElement as HTMLElement | null; ref.current?.querySelector<HTMLElement>(initialFocus || 'input,button,select')?.focus(); const key = (e: KeyboardEvent) => { if (e.key === 'Escape')
        closeRef.current(); if (e.key === 'Tab') {
        const items = Array.from(ref.current?.querySelectorAll<HTMLElement>('button,input,select,textarea,a[href]') || []).filter(x => !x.hasAttribute('disabled'));
        if (!items.length)
            return;
        const first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
        }
        else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
        }
    } }; document.addEventListener('keydown', key); return () => { document.removeEventListener('keydown', key); prev?.focus(); }; }, []);
    return <div className="modal-backdrop" onClick={e => { if (e.target === e.currentTarget)
        onClose(); }}><div ref={ref} className={`modal ${className || ''}`} role="dialog" aria-modal="true" aria-labelledby="dialog-title"><div className="modal-head"><div><h2 id="dialog-title">{title}</h2>{subtitle && <p>{subtitle}</p>}</div><button aria-label="Close dialog" className="icon-button" onClick={onClose}><X size={20}/></button></div>{children}</div></div>;
}
function openMarketScreen(event: MouseEvent<HTMLAnchorElement>) {
    if (!native) return;
    event.preventDefault();
    const fallback = () => location.assign('/?view=screen');
    void WebviewWindow.getByLabel('market-screen').then(async existing => {
        if (existing) {
            await existing.setFocus();
            return;
        }
        const window = new WebviewWindow('market-screen', {
            url: '/?view=screen', title: 'Folio Market Screen', width: 1440, height: 900,
        });
        await window.once('tauri://error', fallback);
    }).catch(fallback);
}

function DeferredIEXHistoryChart(props: {symbol:string;configured:boolean;eligible?:boolean;onOpenSettings:()=>void;onOpenAISettings:()=>void}) {
    const [open,setOpen]=useState(false);
    return <details className="detail-disclosure" onToggle={event=>setOpen(event.currentTarget.open)}>
        <summary><span>Sampled trade history</span><small>Optional IEX checks · loads when opened</small></summary>
        {open&&<IEXHistoryChart {...props}/>}
    </details>;
}
export default function App() {
    useEffect(() => { enablePreviouslyGrantedNotifications(); }, []);
    const [portfolioRevision,setPortfolioRevision]=useState(0);
    const [detailStory, setDetailStory] = useState<EventItem | null>(null);
    const [data, setData] = useState<Snapshot | null>(null), [view, setView] = useState<View>(() => { const requested = new URLSearchParams(location.search).get('view')?.toLowerCase(); const routes:Record<string,View>={overview:'Overview',watchlists:'Watchlists',portfolio:'Portfolio',events:'Events',alerts:'Alerts',updates:'Updates',technicals:'Technicals','options-lab':'Options Lab',financials:'Financials',settings:'Settings',news:'News',reports:'Reports',analysis:'Analysis'}; if (requested) return routes[requested] || 'Overview'; try { const saved=localStorage.getItem('folio-last-view'); if(saved && Object.values(routes).includes(saved as View)) return saved as View; } catch { /* Keep a useful default when browser storage is unavailable. */ } return 'Overview'; }), [search, setSearch] = useState(''), [group, setGroup] = useState('All groups'), [selected, setSelected] = useState('NVDA'), [newsSymbol, setNewsSymbol] = useState(() => new URLSearchParams(location.search).get('symbol')?.toUpperCase().slice(0,20) || ''), [dailyChart, setDailyChart] = useState<{symbol:string; bars:Bar[]} | null>(null), [intradayChart, setIntradayChart] = useState<{key:string; bars:Bar[]} | null>(null), [modal, setModal] = useState<string | null>(null), [edit, setEdit] = useState<Instrument | null>(null), [error, setError] = useState(''), [toast, setToast] = useState(''), [ready, setReady] = useState(false), [mobile, setMobile] = useState(false), [busy, setBusy] = useState(false), [inboxFilter, setInboxFilter] = useState<InboxFilter>(() => { try { const saved = localStorage.getItem('folio-event-inbox-filter'); return INBOX_FILTERS.some(option => option.value === saved) ? saved as InboxFilter : 'key'; } catch { return 'key'; } });
    const [pinnedSymbols, setPinnedSymbols] = useState<string[]>(() => {
        try {
            const saved: unknown = JSON.parse(localStorage.getItem('folio-pinned-symbols-v1') || '[]');
            return Array.isArray(saved) ? [...new Set(saved.filter((value): value is string => typeof value === 'string' && /^[A-Z0-9.-]{1,15}$/.test(value)))].slice(0, 12) : [];
        } catch { return []; }
    });
    const togglePinnedSymbol = (symbol: string) => {
        const removing = pinnedSymbols.includes(symbol);
        if (!removing && pinnedSymbols.length >= 12) { setToast('Pinned companies are limited to 12 on this device.'); return; }
        const next = removing ? pinnedSymbols.filter(item => item !== symbol) : [symbol, ...pinnedSymbols];
        setPinnedSymbols(next);
        try { localStorage.setItem('folio-pinned-symbols-v1', JSON.stringify(next)); }
        catch { setToast('Pin changed for this session; device storage is unavailable.'); }
    };
    const [reportTarget, setReportTarget] = useState<string | null>(null);
    const [reportInitialSection, setReportInitialSection] = useState<'AI & connections' | 'Documents & diary' | null>(null);
    const [settingsInitialTab, setSettingsInitialTab] = useState('General & alerts');
    const [watchlistFilter, setWatchlistFilter] = useState<WatchlistFilter>('all');
    const [watchlistSort, setWatchlistSort] = useState<WatchlistSort>('default');
    const [watchlistScreen, setWatchlistScreen] = useState<CustomScreen | null>(null);
    const [liveUpdatesConnected, setLiveUpdatesConnected] = useState(false);
    const refresh = async () => { try {
        const s = await request<Snapshot>('/api/state');
        setData(s);
        setReady(true);
        setError('');
    }
    catch (e) {
        setError((e as Error).message);
        setReady(true);
    } };
    const liveStreamActive = Boolean(data?.sources?.some(source => source.id === 'alpaca-stream'
        && source.status === 'ok' && source.last_success
        && Date.now() - Date.parse(source.last_success) < 60000));
    useEffect(() => {
        let active = true;
        void (async () => {
            try {
                const snapshot = await request<Snapshot>('/api/state');
                if (active) { setData(snapshot); setReady(true); setError(''); }
                return;
            } catch {
                try { await login(); } catch { /* Refresh below reports the visible connection state. */ }
            }
            if (active) await refresh();
        })();
        return () => { active = false; };
    }, []);
    useEffect(() => {
        let active = true;
        const interval = liveStreamActive ? (liveUpdatesConnected ? 10000 : 3000) : 15000;
        const timer = window.setInterval(() => {
            if (active && (document.visibilityState === 'visible' || isTauri())) void refresh();
        }, interval);
        const onVisible = () => { if (document.visibilityState === 'visible') void refresh(); };
        document.addEventListener('visibilitychange', onVisible);
        return () => { active = false; window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible); };
    }, [liveStreamActive, liveUpdatesConnected]);
    useEffect(() => {
        if (!liveStreamActive) { setLiveUpdatesConnected(false); return; }
        let active = true;
        let retryTimer: number | undefined;
        let controller: AbortController | null = null;
        const connect = async () => {
            controller = new AbortController();
            const currentController = controller;
            try {
                await streamLiveQuotes(
                    quotes => { if (active) setData(current => current ? mergeLiveQuoteUpdates(current, quotes) : current); },
                    currentController.signal,
                    () => { if (active) setLiveUpdatesConnected(true); },
                );
            } catch {
                if (!active || currentController.signal.aborted) return;
                setLiveUpdatesConnected(false);
                retryTimer = window.setTimeout(() => void connect(), 5000);
            }
        };
        void connect();
        return () => {
            active = false;
            if (retryTimer !== undefined) window.clearTimeout(retryTimer);
            controller?.abort();
        };
    }, [liveStreamActive]);
    const shownInstrument = data?.instruments.find(item => item.symbol === selected);
    const showChart = Boolean(data && (view === 'Overview' || modal === 'detail'));
    const intradayKey = selected + ':' + (data?.settings.alpaca_price_feed || 'iex');
    const history = dailyChart?.symbol === selected ? dailyChart.bars : [];
    const intradayHistory = intradayChart?.key === intradayKey ? intradayChart.bars : [];
    useEffect(() => {
        if (!showChart) return;
        let active = true;
        request<{bars:Bar[]}>(`/api/history/${encodeURIComponent(selected)}`).then(result => {
            if (active) setDailyChart({symbol:selected, bars:result.bars});
        }).catch(() => {});
        return () => { active = false; };
    }, [selected, showChart, shownInstrument?.daily_quote?.updated_at]);
    useEffect(() => {
        if (!showChart) return;
        let active = true;
        request<{bars:Bar[]}>(`/api/intraday/${encodeURIComponent(selected)}?limit=700`).then(result => {
            if (active) setIntradayChart({key:intradayKey, bars:result.bars});
        }).catch(() => {});
        return () => { active = false; };
    }, [intradayKey, selected, showChart, shownInstrument?.market_quote?.updated_at]);
    useEffect(() => { try { localStorage.setItem('folio-last-view', view); } catch { /* Remembering a page is optional. */ } }, [view]);
    useEffect(() => { if (toast) {
        const t = setTimeout(() => setToast(''), 4500);
        return () => clearTimeout(t);
    } }, [toast]);
    const save = async (path: string, value: unknown, message = 'Saved') => { setBusy(true); try {
        await request(path, value);
        await refresh();
        setToast(message);
        return true;
    }
    catch (e) {
        setToast((e as Error).message);
        return false;
    }
    finally {
        setBusy(false);
    } };
    const navigate = (v: View, ticker?: string) => { if(v==='Reports') setReportTarget(null); if(v==='News') setNewsSymbol(ticker || ''); setView(v); setMobile(false); setSearch(''); setGroup('All groups'); };
    const openSettings = (tab: string) => { setSettingsInitialTab(tab); navigate('Settings'); };
    useEffect(() => { if (view === 'Reports' && reportInitialSection) setReportInitialSection(null); }, [view, reportInitialSection]);
    const instruments = useMemo(() => data?.instruments.filter(i => (view !== 'Portfolio' || i.position) && (group === 'All groups' || i.groups.includes(group)) && (`${i.symbol} ${i.name} ${i.groups.join(' ')}`).toLowerCase().includes(search.toLowerCase())) || [], [data, view, group, search]);
    const watchlistItems = useMemo(() => selectWatchlist(instruments, watchlistFilter, watchlistSort, watchlistScreen), [instruments, watchlistFilter, watchlistSort, watchlistScreen]);
    const analysisInstruments = useMemo(() => instruments.filter(i => i.verified && i.status === 'watching'), [instruments]);
    const unread = data?.alerts.filter(a => !a.read_at && (!a.snoozed_until || new Date(a.snoozed_until) <= new Date())) || [];
    const [dismissedBreaking, setDismissedBreaking] = useState<string[]>([]);
    const now = Date.now();
    const breaking = unread.find(alert => {
        if (dismissedBreaking.includes(alert.id) || !alert.id.startsWith('event:')) return false;
        const material = [alert.kind, ...(alert.headline_topics || [])].some(kind =>
            ['company_results', 'company_deals', 'company_leadership', 'company_risks'].includes(kind));
        const event = material && data?.events.find(item => item.id === alert.id.slice(6));
        if (!event || event.kind !== 'company' || event.occurs_at) return false;
        const fresh = (stamp: string) => {
            const age = now - Date.parse(stamp);
            return age >= 0 && age <= 6 * 60 * 60 * 1000;
        };
        return fresh(event.published_at) && fresh(alert.created_at);
    });
    useEffect(() => { if (data) deliverDesktopAlerts(data.alerts, data.settings); }, [data?.alerts, data?.settings]);
    const instrument = shownInstrument;
    const upcoming = data?.events.filter(e => isUpcomingCalendarEvent(e, new Date(), data.settings.timezone)).sort((a, b) => a.occurs_at!.localeCompare(b.occurs_at!)) || [];
    const eventLatest = data?.events.filter(e => !e.occurs_at).sort((a, b) => b.published_at.localeCompare(a.published_at)).slice(0, 4) || [];
    const activeRules = data?.rules.filter(r => r.enabled).length || 0;
    const connectedFeeds = data?.feeds.filter(f => f.enabled).length || 0;
    const liveFeeds = data?.sources.filter(s => s.id.startsWith('feed:') && ['fresh', 'retrying'].includes(sourceFreshness(s))).length || 0;
    const staleFeeds = data?.sources.filter(s => s.id.startsWith('feed:') && sourceFreshness(s) === 'stale').length || 0;
    const selectedPriceFeed = data?.settings?.alpaca_price_feed || 'iex';
    const livePriceConfigured = selectedPriceFeed === 'massive_delayed' ? !!data?.connections?.market_key_configured : !!data?.connections?.alpaca_key_configured;
    const dailyDataConfigured = !!(data?.connections?.market_key_configured || data?.connections?.alpaca_key_configured);
    const priceStreamSource = data?.sources.find(source => source.id === 'alpaca-stream');
    const secSource = data?.sources.find(s => s.id === 'sec');
    const secFreshness = secSource ? sourceFreshness(secSource) : 'pending';
    const lastSourceCheck = data?.sources.map(s => s.last_success).filter((s): s is string => !!s).sort().at(-1) || null;
    const refreshSources = async () => { setBusy(true); try { const response = await request<{result:boolean}>('/api/refresh', {}); setToast(response.result ? 'Source check requested' : 'A source check is running; another check is queued'); window.setTimeout(() => void refresh(), 3500); } catch (e) { setToast((e as Error).message); } finally { setBusy(false); } };
    const openInstrument = (i: Instrument | null) => { setEdit(i); setModal('instrument'); };
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k' && data && !modal) {
                event.preventDefault(); setModal('quick-search');
                return;
            }
            const target = event.target as HTMLElement | null;
            if (!data || modal || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.repeat ||
                target?.isContentEditable || target?.closest('input, textarea, select, button, a, [role="dialog"]')) return;
            const shortcuts: Record<string, View> = {o:'Overview', w:'Watchlists', p:'Portfolio', e:'Events', a:'Alerts', n:'News', r:'Reports', i:'Analysis'};
            const destination = shortcuts[event.key.toLowerCase()];
            if (destination) { event.preventDefault(); navigate(destination); }
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [data, modal]);
    if (!ready)
        return <div className="loading-screen"><div className="brand-mark">f<span>•</span></div><LoaderCircle className="spin"/><p>Opening your market workspace…</p></div>;
    if (!data)
        return <Login onReady={refresh} initialError={error}/>;
    const portfolio = data.portfolio;
 return <div className="app-shell"><aside className={cn('sidebar', mobile && 'visible')}><a href="#" className="brand" onClick={e => { e.preventDefault(); navigate('Overview'); }}><span className="brand-mark">f<span>•</span></span>folio<span className="brand-period">.</span></a><div className="workspace-label">PERSONAL WORKSPACE</div><nav aria-label="Main navigation">{NAV.filter(({name}) => ['Overview','Watchlists','Portfolio','News','Analysis','Events','Alerts'].includes(name)).map(({ name, icon: Icon }) => <button key={name} className={view === name ? 'active' : ''} aria-current={view === name ? 'page' : undefined} title={NAV_HINTS[name]} onClick={() => navigate(name)}><Icon size={19}/><span>{name}</span>{name === 'Alerts' && unread.length > 0 && <b>{unread.length}</b>}</button>)}<a className="market-screen-nav" href="/?view=screen" onClick={openMarketScreen} target="_blank" rel="noopener noreferrer" title="Open prices, news, alerts, and events together"><Activity size={19}/><span>Market screen ↗</span></a><details className="sidebar-disclosure" open={moreViews.includes(view) || undefined}><summary>More tools{moreViews.includes(view) ? ` · ${view}` : ''}</summary><div className="sidebar-extra">{NAV.filter(({name}) => moreViews.includes(name)).map(({name, icon: Icon}) => <button key={name} className={view === name ? 'active' : ''} aria-current={view === name ? 'page' : undefined} title={NAV_HINTS[name]} onClick={() => navigate(name)}><Icon size={19}/><span>{name}</span></button>)}</div></details></nav><div className="sidebar-divider"/><details className="sidebar-disclosure sidebar-groups"><summary>Your groups <span>{data.groups.length}</span></summary><div className="group-nav">{['Tier 1 · Compute', 'Tier 2 · Enterprise', 'Tier 3 · Optical', 'Tier 4 · Power', 'Nuclear focus', 'Expanded AI'].map((g, n) => <button key={g} onClick={() => { navigate('Watchlists'); setGroup(g); }}><span className={'group-dot dot-' + n}/>{g.replace(' · ', ' / ')}<ChevronRight size={13}/></button>)}<button className="all-groups" onClick={() => navigate('Watchlists')}>View all groups <ArrowRight size={13}/></button></div></details><details className="sidebar-disclosure sidebar-pinned" open={pinnedSymbols.length>0 || undefined}><summary>Pinned companies <span>{pinnedSymbols.length}/12</span></summary><div className="sidebar-pinned-list">{pinnedSymbols.length ? pinnedSymbols.map(symbol=>{const item=data.instruments.find(instrument=>instrument.symbol===symbol);return item?<div className="sidebar-pinned-row" key={symbol}><button type="button" onClick={()=>{setSelected(item.symbol);setModal('detail');}}><strong>{item.symbol}</strong><small>{item.name}</small></button><button type="button" aria-label={`Unpin ${symbol}`} onClick={()=>togglePinnedSymbol(symbol)}><X size={13}/></button></div>:null;}) : <p>Open a company and choose Pin company to keep it here.</p>}</div></details><div className="sidebar-bottom"><div className="private-card"><ShieldCheck size={18}/><div><strong>Just your market.</strong><details><summary>Keyboard shortcuts</summary><small>O Overview · W Watchlists · P Portfolio · E Events · A Alerts · N News · R Reports · I Analysis · Ctrl/⌘ K Search</small></details><p>Private. Personal. In your control.</p></div></div><button onClick={() => openSettings('General & alerts')} title={NAV_HINTS.Settings} className={cn('settings-nav', view === 'Settings' && 'active')}><SettingsIcon size={18}/> Settings</button><div className="profile"><span>W</span><div><strong>Wright's workspace</strong><small>Personal stock monitor</small></div><button aria-label="Sign out" className="icon-button" onClick={() => { void logout().then(() => setData(null)); }}><LogOut size={15}/></button></div></div></aside>{mobile && <div className="sidebar-scrim" onClick={() => setMobile(false)}/>}
 <div className="main-shell"><header className="topbar"><div className="breadcrumbs"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMobile(true)}><Menu size={20}/></button><span>Workspace</span><ChevronRight size={13}/><strong>{view}</strong></div><div className="top-actions"><a className="button secondary" href="/?view=screen" onClick={openMarketScreen} target="_blank" rel="noopener noreferrer" title="Open an always-on screen with prices, news, alerts and upcoming events">Market screen ↗</a><button className="quick-search-button" onClick={() => setModal('quick-search')} aria-label="Search companies and sections"><Search size={15}/> Search <kbd>Ctrl K</kbd></button><span className="private-pill"><ShieldCheck size={13}/> Private workspace</span><button className="icon-button notification-button" aria-label="Open alerts" onClick={() => navigate('Alerts')}><Bell size={19}/>{unread.length > 0 && <i />}</button><span className="avatar">W</span></div></header>
 {['Overview','Watchlists','Portfolio','News','Analysis','Technicals'].includes(view) && <PriceTape instruments={data.instruments} serverTime={data.server_time} marketSession={data.market_session} moversOnly={view !== 'Overview' && view !== 'Watchlists'}
   onCompany={symbol => { setSelected(symbol); setModal('detail'); }} onConnect={() => openSettings('Market data')}/>}

 <main><BackendCompatibilityNotice/><div className="page-heading"><div><div className="eyebrow">YOUR MARKET, IN FOCUS</div><h1>{view === 'Overview' ? 'A clearer view of your market.' : view === 'Watchlists' ? 'Your universe. Your perspective.' : view === 'Portfolio' ? 'Know where you stand.' : view === 'Events' ? 'Stay ahead of what matters.' : view === 'Alerts' ? 'The signal, without the noise.' : view === 'Updates' ? 'Recent changes, in one place.' : view === 'Analysis' ? 'Understand what is moving your market.' : view === 'Technicals' ? 'See the shape of the market.' : view === 'Options Lab' ? 'Understand the payoff before choosing a contract.' : view === 'Financials' ? 'Follow the business, period by period.' : view === 'News' ? 'News' : view === 'Reports' ? 'Your research, in rhythm.' : 'Make Folio yours.'}</h1><p>{view === 'Overview' ? 'Your companies, their next moves, and the things worth knowing.' : view === 'Watchlists' ? 'One home for every company you follow. Ownership stays separate.' : view === 'Portfolio' ? 'Your positions and performance, based on the quantities and costs you enter.' : view === 'Events' ? 'Company announcements, original filings, and dates you have confirmed.' : view === 'Alerts' ? 'Choose what deserves your attention. Everything else can wait.' : view === 'Updates' ? 'Saved company news, filings, alerts, dated price moves, and source health together.' : view === 'Analysis' ? 'News, price moves, technical signals and event context in one place.' : view === 'Technicals' ? 'Session indicators use the selected Alpaca feed when connected; completed consolidated daily bars are the fallback.' : view === 'Options Lab' ? 'Compare long options, defined-risk spreads, 2× daily exposure, cash shares, and margin under the same price moves.' : view === 'Financials' ? 'SEC-reported revenue, earnings, cash flow, and balance-sheet facts, linked to their filings.' : view === 'News' ? 'Browse saved coverage and open the original sources.' : view === 'Reports' ? 'Facts, reasoning, and a record you can return to.' : 'Connections, notifications, and a workspace that works around you.'}</p></div><div className="heading-actions">{['Overview', 'Portfolio'].includes(view) ? <button className="button primary" onClick={() => { setEdit(instrument || null); setModal(view === 'Portfolio' ? 'holding' : 'instrument'); }}><Plus size={16}/>{view === 'Portfolio' ? 'Add holding' : 'Add a company'}</button> : view === 'Technicals' ? <button className="button primary" onClick={() => setModal('rule')}><Plus size={16}/>Create alert rule</button> : null}</div></div>
 {data.workspace_mode === 'test' && <div className="test-banner">TEST WORKSPACE · All prices, holdings, and events here are simulated fixtures.</div>}
 {error && <div className="error-banner" role="alert"><Radio size={16}/>Connection lost. Showing the last saved view. {error}<button onClick={() => void refresh()}>Retry</button></div>}
  {data.local_ai_runtime?.managed && data.local_ai_runtime.status==='ready' && data.local_ai_runtime.message.toLowerCase().includes('weight file is unavailable') && <div className="ai-pause-banner" role="status"><Sparkles size={18}/><div><strong>Local AI is responding; its model drive is unavailable</strong><p>{data.local_ai_runtime.message}</p></div><button className="text-button" onClick={()=>navigate('Reports')}>AI settings <ArrowRight size={13}/></button></div>}
 {view === 'Overview' && data.ai_pause_notice && <div className="ai-pause-banner" role="status"><Sparkles size={18}/><div><strong>AI news and earnings analysis is paused</strong><p>{data.ai_pause_notice}</p></div>{data.local_ai_runtime?.managed && <button className="text-button" disabled={busy} onClick={() => void save('/api/research/runtime/retry', {}, 'AI runtime check queued')}>Check AI again</button>}<button className="text-button" onClick={() => navigate('Reports')}>AI settings <ArrowRight size={13}/></button></div>}
 {['Overview','Watchlists'].includes(view) && data.instruments.some(i=>i.tracking) && <section className="tracking-overview"><div><ShieldCheck size={20}/><div><strong>{data.instruments.filter(i=>i.verified&&i.status==='watching').length} verified instruments · {activeRules} active alert rules</strong><p>SEC filings and {connectedFeeds} configured issuer feeds. Prices are optional; no holdings, quantities, or costs have been guessed.</p></div></div><div className="source-quick-status"><span title={secSource?.message || 'SEC source has not checked yet.'}><i className={secFreshness === 'fresh' ? 'source-dot ok' : secFreshness === 'error' ? 'source-dot error' : secFreshness === 'stale' ? 'source-dot stale' : 'source-dot'}/>{secFreshness === 'fresh' ? 'SEC fresh' : secFreshness === 'stale' ? 'SEC stale' : secFreshness === 'error' ? 'SEC needs attention' : 'SEC setup'}</span><span><i className={liveFeeds === connectedFeeds ? 'source-dot ok' : staleFeeds > 0 ? 'source-dot stale' : 'source-dot error'}/>{liveFeeds} fresh{connectedFeeds > liveFeeds ? ` · ${connectedFeeds - liveFeeds} needs attention` : ''}</span><span title="Alpaca and Massive supply optional, separately labeled market data; no brokerage orders are connected."><i className="source-dot"/>{livePriceConfigured ? (selectedPriceFeed === 'massive_delayed' ? 'Massive key saved' : 'Alpaca keys saved') : (selectedPriceFeed === 'massive_delayed' ? 'Massive needs setup' : 'Alpaca needs setup')} · {dailyDataConfigured ? 'daily provider configured' : 'daily history needs setup'}</span><span title={liveStreamActive ? (liveUpdatesConnected ? 'Alpaca stream and authenticated browser price push are connected; full snapshots refresh every 10 seconds.' : 'Alpaca stream is active; Folio is using snapshot polling while browser price push reconnects.') : priceStreamSource?.message || 'Connect Alpaca to enable streaming updates.'}><i className={liveStreamActive ? 'source-dot ok' : priceStreamSource?.status === 'error' ? 'source-dot error' : 'source-dot stale'}/>{liveStreamActive ? (liveUpdatesConnected ? 'Live prices · pushed' : 'Live stream · polling') : priceStreamSource?.status === 'error' ? 'Snapshot fallback' : 'Live stream waiting'}</span><span><Clock size={13}/>{lastSourceCheck ? `Checked ${when(lastSourceCheck)}` : 'First check pending'}</span></div><div className="tracking-actions"><button className="button subtle" onClick={() => void refreshSources()} disabled={busy}><RefreshCw size={14} className={busy ? 'spin' : ''}/>{busy ? 'Checking…' : 'Refresh sources'}</button>{(!livePriceConfigured || !dailyDataConfigured) && <button className="button subtle" onClick={()=>openSettings('Market data')}><Database size={14}/>Connect prices & news <ArrowRight size={13}/></button>}<button className="text-button" onClick={()=>openSettings('News & sources')}>Manage sources <ArrowRight size={13}/></button></div></section>}
  {breaking && <section className="panel folio-breaking" role="status" aria-label="Breaking company news">
    <div><strong>Breaking company news · {breaking.symbol}</strong><p>{breaking.title}</p></div>
    <button className="text-button" onClick={() => navigate('Alerts')}>Open alerts <ArrowRight size={14}/></button>
    <button className="icon-button" aria-label="Dismiss this breaking news banner" onClick={() => setDismissedBreaking(items => [...items, breaking.id])}><X size={15}/></button>
  </section>}
  {['Overview','Watchlists','Analysis','Portfolio'].includes(view) && <DeferredView><MarketHeatmap instruments={data.instruments}
    onCompany={symbol => { setSelected(symbol); setModal('detail'); }}/></DeferredView>}
  <StartupResearch active={view==='Overview'} onNews={() => navigate('News')} onReports={() => navigate('Reports')}/>
  {view === 'Overview' && <><section className="welcome-banner desk-banner"><div><Tag tone="banner"><span className="tiny-dot"/> YOUR PERSONAL MARKET DESK</Tag><h2>Your market,<br/>in focus.</h2><p>Company filings, issuer news, and AI-assisted research—all in one place.</p><div className="desk-shortcuts"><button onClick={() => navigate('News')}><BookOpen size={15}/> Company news</button><button onClick={() => navigate('Reports')}><FileText size={15}/> Research reports</button><button onClick={() => navigate('Alerts')}><Bell size={15}/> Review alerts{unread.length > 0 ? ` · ${unread.length}` : ''}</button></div></div><div className="banner-art" aria-hidden="true"><div className="art-ring ring-one"/><div className="art-ring ring-two"/><div className="art-ring ring-three"/><div className="art-card card-back"><Activity size={18}/><span>Source-backed monitoring</span></div><div className="art-card card-front"><span className="art-spark"><Sparkles size={19}/></span><div><small>CONNECTED COVERAGE</small><strong>{liveFeeds} company feeds fresh</strong><span>SEC filings · issuer releases · local AI</span></div><Check size={18}/></div></div><div className="banner-meta"><span>{new Date().toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}</span><span><Clock size={12}/> {data.settings.timezone.replace('_', ' ')}</span></div></section>
  <section className="stats-grid" aria-label="Portfolio overview"><Stat icon={Wallet} label="Portfolio value" value={money(portfolio.value)} sub={portfolio.positions ? `${portfolio.priced} of ${portfolio.positions} holdings priced${!portfolio.complete ? ' · partial total' : ''}` : 'Add confirmed holdings when ready'}/><Stat icon={TrendingUp} label="Unrealized return" value={money(portfolio.unrealized)} sub={portfolio.unrealized == null ? 'Shown after shares and costs are entered' : `${pct(portfolio.unrealized_pct)} on priced holdings`} positive={portfolio.unrealized == null ? undefined : portfolio.unrealized >= 0}/><Stat icon={Eye} label="Companies followed" value={String(data.instruments.filter(i => i.status === 'watching').length)} sub={`${data.groups.length} groups · your personal universe`}/><Stat icon={Bell} label="Alerts to review" value={String(unread.length)} sub={`${activeRules} active rules · ${data.settings.quiet_enabled ? 'quiet hours on' : 'quiet hours off'}`}/></section>
 <div className="dashboard-grid"><div className="dashboard-main"><section className="panel"><div className="panel-heading"><div><h2>Your watchlist <span>{data.instruments.length}</span></h2><p>The companies on your radar</p></div><button className="text-button" onClick={() => navigate('Watchlists')}>View all <ArrowRight size={14}/></button></div><div className="table-toolbar"><div className="filter-tabs">{['All groups', 'Tier 1 · Compute', 'Tier 4 · Power', 'Nuclear focus'].map(g => <button key={g} className={group === g ? 'active' : ''} onClick={() => setGroup(g)}>{g === 'All groups' ? 'All companies' : g === 'Tier 1 · Compute' ? 'Compute' : g === 'Tier 4 · Power' ? 'Power' : 'Nuclear'}</button>)}</div><button className="icon-button" aria-label="Search watchlist" onClick={() => navigate('Watchlists')}><Search size={16}/></button></div><StockTable items={instruments.filter(i => i.status === 'watching').sort((a, b) => { const core = ['NVDA', 'AVGO', 'MU', 'INTC', 'SMCI', 'NBIS']; return (a.position ? -100 : core.includes(a.symbol) ? core.indexOf(a.symbol) : 999) - (b.position ? -100 : core.includes(b.symbol) ? core.indexOf(b.symbol) : 999); }).slice(0, 6)} selected={selected} onSelect={setSelected} onEdit={openInstrument}/><div className="table-footer"><span><span className="tiny-dot muted"/> Alpaca intraday prices when connected · consolidated daily fallback</span><button onClick={() => navigate('Watchlists')}>Open full watchlist <ArrowUpRight size={13}/></button></div></section>
 <section className="panel chart-panel"><div className="panel-heading"><div><h2>{instrument?.name || selected} <Tag>{selected}</Tag></h2><p>Price action, with volume and trend context</p></div><select aria-label="Chart company" value={selected} onChange={e => setSelected(e.target.value)}>{data.instruments.filter(i => i.status === 'watching').map(i => <option key={i.symbol}>{i.symbol}</option>)}</select></div><InteractiveProChart bars={history} intradayBars={intradayHistory} events={data.events} symbol={selected} companyName={instrument?.name} pricesConfigured={dailyDataConfigured} timeZone={data.settings.timezone} onConnectPrices={() => openSettings('Market data')}/></section></div>
 <aside className="right-rail"><section className="panel focus-panel"><div className="panel-heading"><h2><CalendarDays size={17}/> Coming up</h2><button className="icon-button" aria-label="Add upcoming event" onClick={() => setModal('event')}><Plus size={17}/></button></div>{upcoming.length ? upcoming.slice(0, 3).map(e => <EventCard key={e.id} e={e} timezone={data.settings.timezone} compact/>) : <Empty icon={CalendarDays} title="A little room to plan" body="Add confirmed earnings and company dates. We’ll remind you before they arrive." action={<button className="text-button" onClick={() => setModal('event')}>Add your first event <Plus size={13}/></button>}/>}<button className="rail-footer" onClick={() => navigate('Events')}>Open your calendar <ArrowRight size={14}/></button></section>
 <section className="panel"><div className="panel-heading"><h2><Radio size={17}/> Company signals</h2><Tag tone="green">Sources first</Tag></div>{eventLatest.length ? eventLatest.map(e => <EventCard key={e.id} e={e} timezone={data.settings.timezone} compact/>) : <Empty icon={Radio} title="A quieter kind of feed" body="Original company releases and filings will appear here when your sources are connected." action={<button className="text-button" onClick={() => openSettings('News & sources')}>Connect sources <ArrowRight size={13}/></button>}/>}</section>
 <div className="quiet-card"><span className="quiet-icon"><Clock size={19}/></span><div><h3>Your attention is protected.</h3><p>{data.settings.quiet_enabled ? `${data.settings.quiet_start}–${data.settings.quiet_end} quiet hours. Alerts wait until you’re ready.` : 'Quiet hours are off. Set a schedule that protects your focus.'}</p><button onClick={() => openSettings('General & alerts')}>Manage quiet hours <ArrowUpRight size={12}/></button></div></div></aside></div></>}
  {view === 'Overview' && <ReflexioBridge compact/>}
 {view === 'Updates' && <DeferredView><UpdatesDesk data={data} busy={busy} onRefresh={() => void refreshSources()} onNews={(symbol) => navigate('News', symbol)} onAlerts={() => navigate('Alerts')} onEvents={() => navigate('Events')} onMarketSettings={() => openSettings('Market data')}/></DeferredView>}
 {view === 'Technicals' && <DeferredView><MarketPulse instruments={data.instruments} timeZone={data.settings.timezone} onConnect={() => openSettings('Market data')} onCompany={symbol => { setSelected(symbol); setModal('detail'); }}/></DeferredView>}
 {view === 'Portfolio' && <DeferredView><PortfolioLivePnl instruments={data.instruments} streamActive={liveStreamActive} onConnect={() => openSettings('Market data')}/><details className="panel"><summary>Import holdings from CSV</summary><PortfolioCsvImport instruments={data.instruments} onComplete={(count,unchanged)=>{setToast(`Imported ${count} positions · ${unchanged} unchanged`);setPortfolioRevision(x=>x+1);void refresh();}}/></details><PortfolioStatementCompare/><PortfolioTrade instruments={data.instruments} onComplete={()=>{setPortfolioRevision(x=>x+1);void refresh();}}/><PortfolioRiskLimits key={`risk-${portfolioRevision}`} instruments={data.instruments}/><PortfolioSplit instruments={data.instruments} onComplete={()=>{setPortfolioRevision(x=>x+1);void refresh();}}/><PortfolioActivitySummary key={portfolioRevision} onReverse={()=>{setPortfolioRevision(x=>x+1);void refresh();}}/><PortfolioCash key={portfolioRevision}/><PortfolioCashImport onComplete={()=>setPortfolioRevision(x=>x+1)}/><PortfolioExposure instruments={data.instruments}/><PortfolioHistoricalRisk revision={portfolioRevision}/><PortfolioContributions instruments={data.instruments}/><HoldingCorrelation instruments={data.instruments}/></DeferredView>}
 {view === 'Technicals' && <TechnicalGroupGuide instruments={data.instruments}
    onCompany={symbol => { setSelected(symbol); setModal('detail'); }}/>}
 {view === 'Technicals' && <DeferredView><PriceHistoryAudit/></DeferredView>}
 {['Watchlists', 'Portfolio', 'Technicals'].includes(view) && <section className="panel"><div className="panel-heading"><div><h2>{view === 'Portfolio' ? 'Your current positions' : view === 'Technicals' ? 'Daily technical readings' : 'Your companies'} <span>{view === 'Watchlists' ? watchlistItems.length : instruments.length}</span></h2><p>{view === 'Portfolio' ? 'No ownership is inferred from your saved list.' : view === 'Technicals' ? 'Trend alignment, RSI, Bollinger bands, ADX/DMI, returns, volatility, ATR, range, and drawdown use completed daily bars. Missing history stays blank.' : 'Verified instruments are monitored. Snapshot ownership is separate from current positions.'}</p></div><button className="button secondary" onClick={() => { setEdit(null); setModal('instrument'); }}><Plus size={15}/>Add company</button></div><div className="list-controls"><div className="search-field"><Search size={17}/><input aria-label="Search companies" placeholder="Search a ticker, company, or theme…" value={search} onChange={e => setSearch(e.target.value)}/></div><div className="select-wrap"><ListFilter size={16}/><select aria-label="Filter by group" value={group} onChange={e => setGroup(e.target.value)}><option>All groups</option>{data.groups.map(g => <option key={g}>{g}</option>)}</select></div></div>{view === 'Watchlists' && <WatchlistTools filter={watchlistFilter} sort={watchlistSort} setFilter={setWatchlistFilter} setSort={setWatchlistSort} screen={watchlistScreen} setScreen={setWatchlistScreen} items={watchlistItems} total={instruments.length}/>}{(view === 'Watchlists' ? watchlistItems : instruments).length ? <StockTable items={view === 'Watchlists' ? watchlistItems : instruments} selected={selected} onSelect={s => { setSelected(s); setModal('detail'); }} onEdit={openInstrument} portfolio={view === 'Portfolio'} technical={view === 'Technicals'}/> : <Empty icon={view === 'Portfolio' ? Wallet : Search} title={view === 'Portfolio' ? 'Your portfolio starts with you' : 'No companies match'} body={view === 'Portfolio' ? 'Confirm a company, then enter the shares you own and your average purchase cost.' : 'Try a different search, group, or screen.'} action={view === 'Portfolio' ? <button className="button primary" onClick={() => setModal('holding')}><Plus size={15}/>Add a holding</button> : undefined}/>}<div className="table-footer"><span>Partial totals exclude unpriced holdings. USD only in this version.</span><span>{data.topics.length} open research themes</span></div></section>}
 {view === 'Events' && <details className="panel technical-group-guide"><summary>Calendar coverage and source status</summary>
    <p>The calendar combines confirmed dates from connected sources with selected organizer and issuer dates. Unannounced earnings and launch dates stay off the calendar.</p>
    {data.sources.filter(source => source.id.startsWith('calendar:')).map(source =>
      <details key={source.id}><summary>{source.label} · {source.status}</summary><p>{source.message}</p>
        <small>Last successful check {when(source.last_success)}</small></details>)}
  </details>}
 {view === 'Events' && <div className="events-layout events-calendar-layout"><DeferredView><EventsCalendar events={data.events} instruments={data.instruments} reminderHours={data.settings.reminder_hours} timezone={data.settings.timezone} onAdd={() => setModal('event')} onDelete={id => { void request('/api/events/' + encodeURIComponent(id), undefined, 'DELETE').then(refresh).catch(e => setToast(e.message)); }}/></DeferredView><section className="panel"><div className="panel-heading"><div><h2>Company event inbox</h2><p>Review source-linked updates, with routine ownership forms one click away.</p></div><Tag>{filterInboxEvents(data.events, inboxFilter, search).length} shown</Tag></div><div className="list-controls"><div className="search-field"><Search size={17}/><input aria-label="Search events" placeholder="Search events or tickers?" value={search} onChange={e => setSearch(e.target.value)}/></div><div className="select-wrap"><ListFilter size={16}/><select aria-label="Filter company event inbox" value={inboxFilter} onChange={e => { const value = e.target.value as InboxFilter; setInboxFilter(value); try { localStorage.setItem('folio-event-inbox-filter', value); } catch { /* private browsing may disable storage */ } }}>{INBOX_FILTERS.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}</select></div></div>{filterInboxEvents(data.events, inboxFilter, search).map(e => <EventCard key={e.id} e={e} timezone={data.settings.timezone}/>)}{filterInboxEvents(data.events, inboxFilter, search).length === 0 && <Empty icon={BookOpen} title={data.events.some(e => !e.occurs_at) ? 'No updates match this view' : 'Company stories start at the source'} body={data.events.some(e => !e.occurs_at) ? 'Try another inbox filter or search term. All evidence remains available above.' : 'Connect SEC EDGAR and company RSS or Atom feeds in Settings. The first sync establishes a baseline without sending old alerts.'} action={!data.events.some(e => !e.occurs_at) ? <button className="button secondary" onClick={() => openSettings('News & sources')}>Set up sources <ArrowRight size={14}/></button> : undefined}/>}</section></div>}{view === 'Alerts' && <div className="events-layout"><AlertInbox alerts={data.alerts} unreadCount={unread.length} onAction={(id,action) => void save('/api/alerts/action', { id, action }, action === 'snooze' ? 'Snoozed for one hour' : 'Alert updated')} onReadMany={ids => void save('/api/alerts/action', { ids, action: 'read' }, 'Shown alerts marked read')}/><Rules data={data} onAdd={() => setModal('rule')} onToggle={r => void save('/api/rules', { ...r, enabled: !r.enabled }, 'Rule updated')} onDelete={r => { void request('/api/rules/' + encodeURIComponent(r.id), undefined, 'DELETE').then(refresh).catch(e => setToast(e.message)); }}/><AlertRulePreview instruments={data.instruments}/></div>}
 {view === 'Options Lab' && <DeferredView><OptionsLab instruments={data.instruments}/></DeferredView>}{view === 'Financials' && <DeferredView><Financials instruments={data.instruments} aiReady={data.article_ai_ready}/></DeferredView>}
 {(view === 'News' || view === 'Reports' || view === 'Analysis') && <DeferredView key={view}><ResearchDesk key={view} view={view} initialSymbol={view === 'News' ? newsSymbol : view === 'Analysis' ? new URLSearchParams(location.search).get('symbol')?.toUpperCase().slice(0,20) : ''} instruments={data.instruments} marketBenchmarks={data.market_benchmarks||[]} events={data.events} alerts={data.alerts} sources={data.sources} issuerFeeds={data.feeds} pricesConfigured={livePriceConfigured} timezone={data.settings.timezone} initialReportId={reportTarget} initialReportSection={reportInitialSection} onOpenAISettings={() => { setReportInitialSection('AI & connections'); navigate('Reports'); }} onOpenDiary={() => { setReportInitialSection('Documents & diary'); navigate('Reports'); }} onOpenAlerts={() => setView('Alerts')} onOpenEvents={() => setView('Events')} onOpenReport={id => { setReportTarget(id); setView('Reports'); }} onConnectPrices={() => openSettings('Market data')}/></DeferredView>}
 {view === 'Analysis' && <details className="analysis-technical-table"><summary><span><strong>Company technical readings</strong><small>{analysisInstruments.length} active names · RSI, moving averages, Bollinger bands, ADX/DMI, returns and volatility</small></span><span>Open table</span></summary><section className="panel"><div className="panel-heading"><div><h2>Daily technical readings <span>{analysisInstruments.length}</span></h2><p>RSI, moving averages, Bollinger bands, ADX/DMI, returns and volatility use available price history. Empty cells mean the necessary data has not arrived.</p></div><button className="button secondary" onClick={() => navigate('Technicals')}>Open technicals <ArrowRight size={14}/></button></div><div className="list-controls"><div className="search-field"><Search size={17}/><input aria-label="Search analysis companies" placeholder="Search ticker or company…" value={search} onChange={e => setSearch(e.target.value)}/></div><div className="select-wrap"><ListFilter size={16}/><select aria-label="Filter analysis by group" value={group} onChange={e => setGroup(e.target.value)}><option>All groups</option>{data.groups.map(g => <option key={g}>{g}</option>)}</select></div></div>{analysisInstruments.length ? <StockTable items={analysisInstruments} selected={selected} onSelect={s => { setSelected(s); setModal('detail'); }} onEdit={openInstrument} technical/> : <Empty icon={Search} title="No active verified companies match" body="Try another ticker or group."/>}</section></details>}

 {view === 'Settings' && <SettingsView key={settingsInitialTab} initialTab={settingsInitialTab} data={data} save={save} busy={busy} toast={setToast} refresh={refresh} onFeed={() => setModal('feed')} onHolding={() => setModal('holding')} onOpenAISettings={() => { setReportInitialSection('AI & connections'); navigate('Reports'); }} onOpenReports={() => { setReportInitialSection(null); navigate('Reports'); }} onOpenAlerts={() => navigate('Alerts')} onOpenWatchlists={() => navigate('Watchlists')} onOpenAnalysis={() => { navigate('Analysis'); window.location.hash='analysis-queue'; }}/>}
 <footer className="page-footer"><span><span className="tiny-dot"/> FOLIO <span className="footer-separator">/</span> Built around your book.</span><span>Daily data. Original sources. Your decisions.</span></footer></main></div>
 {toast && <div className="toast" role="status"><Check size={16}/>{toast}<button aria-label="Dismiss message" onClick={() => setToast('')}><X size={14}/></button></div>}
 {modal === 'instrument' && <Modal title={edit ? 'Edit company' : 'Add a company'} subtitle="Group membership does not mean you own this company." onClose={() => setModal(null)}><InstrumentForm initial={edit} groups={data.groups} busy={busy} onSubmit={async (p) => { if (await save('/api/instruments', p, 'Company saved'))
        setModal(null); }}/></Modal>}
 {modal === 'holding' && <Modal title="Update a holding" subtitle="Enter current shares and average cost. Use zero shares to remove a position." onClose={() => setModal(null)}><HoldingForm instruments={data.instruments} selected={edit?.symbol || selected} busy={busy} onSubmit={async (p) => { if (await save('/api/positions', p, 'Holding saved'))
        setModal(null); }}/></Modal>}
 {modal === 'event' && <Modal title="Add a confirmed event" subtitle={`Times use your device timezone: ${Intl.DateTimeFormat().resolvedOptions().timeZone}.`} onClose={() => setModal(null)}><EventForm instruments={data.instruments} busy={busy} onSubmit={async (p) => { if (await save('/api/events', p, 'Event added to your calendar'))
        setModal(null); }}/></Modal>}
 {(modal === 'rule' || modal === 'price-rule') && <Modal title={modal === 'price-rule' ? `Set price alert for ${selected}` : 'Create an alert rule'} subtitle="Choose the signal, the companies, and the threshold." onClose={() => setModal(modal === 'price-rule' ? 'detail' : null)}><RuleForm data={data} busy={busy} initialPriceSymbol={modal === 'price-rule' ? selected : undefined} onSubmit={async (p) => { if (await save('/api/rules', p, 'Alert rule created'))
        setModal(modal === 'price-rule' ? 'detail' : null); }}/></Modal>}
 {modal === 'feed' && <Modal title="Connect a company feed" subtitle="Connect an official investor-relations feed or newsroom page. First sync stays quiet." onClose={() => setModal(null)}><FeedForm instruments={data.instruments} busy={busy} onSubmit={async (p) => { if (await save('/api/feeds', p, 'Company feed connected'))
        setModal(null); }}/></Modal>}
 {modal === 'quick-search' && <Modal title="Search Folio" subtitle="Find a tracked company or open a section." initialFocus="[data-quick-search]" onClose={() => setModal(null)}><QuickSearch instruments={data.instruments} sections={SEARCH_SECTIONS} onCompany={symbol => { setSelected(symbol); setModal('detail'); }} onSection={section => { if (SEARCH_SECTIONS.includes(section as View)) navigate(section as View); setModal(null); }}/></Modal>}
 {modal === 'detail' && instrument && <Modal className="company-detail-modal" title={`${instrument.symbol} · ${instrument.name}`} subtitle={instrument.verified ? 'Confirmed instrument' : 'Identity needs your confirmation'} onClose={() => setModal(null)}>{instrument.verified && instrument.status === 'watching' && <IntradayPriceContext instrument={instrument} bars={intradayHistory} serverTime={data.server_time} marketSession={data.market_session} onAlert={() => setModal('price-rule')}/>}<InteractiveProChart bars={history} intradayBars={intradayHistory} events={data.events} symbol={selected} companyName={instrument?.name} pricesConfigured={dailyDataConfigured} timeZone={data.settings.timezone} onConnectPrices={() => openSettings('Market data')}/><DeferredIEXHistoryChart symbol={instrument.symbol} configured={!!data.connections?.alpaca_key_configured && (data.settings.alpaca_price_feed||'iex')==='iex'} eligible={instrument.verified && instrument.status==='watching'} onOpenSettings={()=>openSettings('Market data')} onOpenAISettings={()=>{setModal(null);setReportInitialSection('AI & connections');navigate('Reports');}}/>{instrument.tracking && <div className="tracking-note"><strong>{instrument.tracking.kind.replaceAll('_',' ')} · {instrument.tracking.role.replaceAll('_',' ')}</strong><p>List snapshot: {instrument.tracking.snapshot_as_of}. Identity verification does not confirm a current position.</p>{instrument.tracking.notes.map((n,k)=><p key={k}>{n}</p>)}{instrument.tracking.identity_sources.map(source=><a key={source} href={source} target="_blank" rel="noreferrer">Identity source ↗ </a>)}</div>}<details className="detail-disclosure technical-disclosure"><summary><span>Technical readings</span><small>RSI, trend, averages, returns and risk</small></summary><div className="detail-readings">{[['RSI (14)', num(instrument.indicators.rsi14)], ['MACD (12,26,9)', instrument.indicators.macd == null || instrument.indicators.macd_signal == null ? 'Building history' : `${money(instrument.indicators.macd)} ? ${instrument.indicators.macd_histogram! >= 0 ? 'above' : 'below'} signal`], ['SMA (20)', money(instrument.indicators.sma20)], ['SMA (50)', money(instrument.indicators.sma50)], ['52-week average', money(instrument.indicators.sma252)], ['Vs. 52-week average', instrument.indicators.vs_sma252_pct == null ? 'Insufficient history' : `${instrument.indicators.vs_sma252_pct >= 0 ? 'Above' : 'Below'} by ${pct(Math.abs(instrument.indicators.vs_sma252_pct))}`], ['52-week range position', pct(instrument.indicators.range52_pct)], ['21-session return', pct(instrument.indicators.return21_pct)], ['63-session return', pct(instrument.indicators.return63_pct)], ['20-session annualized volatility', pct(instrument.indicators.volatility20_pct)], ['14-session ATR / price', pct(instrument.indicators.atr14_pct)], ['20-session drawdown', pct(instrument.indicators.drawdown20)]].map(([k, v]) => <div key={k}><span>{k}</span><strong>{v}</strong></div>)}</div></details><CompanyNewsPreview symbol={instrument.symbol} instrument={instrument} events={data.events} onRead={event => { setModal(null); setDetailStory(event); }} onOpenArchive={() => { setModal(null); navigate('News', instrument.symbol); }}/><div className="form-actions"><button className="button secondary" aria-pressed={pinnedSymbols.includes(instrument.symbol)} onClick={() => togglePinnedSymbol(instrument.symbol)}><Star size={15}/>{pinnedSymbols.includes(instrument.symbol) ? 'Unpin company' : 'Pin company'}</button><button className="button secondary" onClick={() => openInstrument(instrument)}>Edit company</button><button className="button primary" onClick={() => { setEdit(instrument); setModal('holding'); }}><Plus size={15}/>Update holding</button></div></Modal>}
 {detailStory && data && <Modal title={detailStory.title} subtitle={detailStory.source || 'Company news'} onClose={() => { setDetailStory(null); setModal('detail'); }}>
  <div className="profile-article-reader">
   <SavedArticleReader key={detailStory.id} id={detailStory.id} origin="company" source={detailStory.source} excerpt={detailStory.summary||''} title={detailStory.title} url={detailStory.url} openByDefault jobs={[]} aiReady={data.article_ai_ready ?? data.local_ai_runtime?.status==='ready'} onRefresh={refresh}/>
  </div>
 </Modal>}
 </div>;
}
function Stat({ icon: Icon, label, value, sub, positive }: {
    icon: typeof Wallet;
    label: string;
    value: string;
    sub: string;
    positive?: boolean;
}) { return <div className="stat-card"><div><span>{label}</span><Icon size={17}/></div><strong className={positive === undefined ? '' : positive ? 'positive' : 'negative'}>{value}</strong><p>{positive !== undefined && (positive ? <ArrowUpRight size={13}/> : <ArrowDownRight size={13}/>)}{sub}</p></div>; }
function StockTable({ items, selected, onSelect, onEdit, portfolio = false, technical = false }: {
    items: Instrument[];
    selected: string;
    onSelect: (s: string) => void;
    onEdit: (i: Instrument) => void;
    portfolio?: boolean;
    technical?: boolean;
}) { return <div className="table-scroll"><table><thead><tr><th>Company</th>{portfolio ? <><th>Shares / Cost</th><th>Value</th><th>Unrealized P/L</th><th>Weight</th></> : technical ? <><th>RSI (14)</th><th>MACD (12,26,9)</th><th>Trend alignment</th><th>52-week average</th><th>52-week range</th><th>21d / 63d return</th><th>20d volatility</th><th>ATR (14)</th><th>Bollinger %B</th><th>ADX (14) / DMI</th><th>Drawdown</th></> : <><th>Price</th><th>Day change</th><th>Group</th></>}<th><span className="sr-only">Edit</span></th></tr></thead><tbody>{items.map(i => <tr key={i.symbol} className={cn(selected === i.symbol && 'selected-row', i.status === 'sold' && 'sold-row')}><td><QuotePreviewTarget className="company-button" instrument={i} onOpen={onSelect}><span className={'ticker-logo logo-' + (i.symbol.charCodeAt(0) % 5)}>{i.symbol.slice(0, 2)}</span><span><strong>{i.symbol} {i.position && <span className="holding-dot" title="You entered a holding"/>}</strong><small>{i.name}</small>{i.tracking?.underlying && <small>Daily {i.tracking.kind === 'etn' ? 'ETN' : 'ETF'} · {i.tracking.underlying} exposure</small>}</span></QuotePreviewTarget></td>{portfolio ? <><td><strong>{num(i.position?.quantity, 6)}</strong><small>{money(i.position?.avg_cost)} avg.</small></td><td>{money(i.metrics?.value)}</td><td className={cn(i.metrics?.unrealized != null && (i.metrics.unrealized >= 0 ? 'positive' : 'negative'))}>{money(i.metrics?.unrealized)}<small>{pct(i.metrics?.unrealized_pct)}</small></td><td>{i.metrics?.weight == null ? '—' : num(i.metrics.weight) + '%'}</td></> : technical ? <><td>{num(i.indicators.rsi14)}</td><td>{macdStatus(i)}</td><td>{trendAlignment(i)}</td><td className={cn(i.indicators.vs_sma252_pct != null && (i.indicators.vs_sma252_pct >= 0 ? 'positive' : 'negative'))}><strong>{money(i.indicators.sma252)}</strong><small>{i.indicators.vs_sma252_pct == null ? 'Need 252 sessions' : `${i.indicators.vs_sma252_pct >= 0 ? 'Above' : 'Below'} by ${pct(Math.abs(i.indicators.vs_sma252_pct))}`}</small></td><td>{pct(i.indicators.range52_pct)}</td><td>{pct(i.indicators.return21_pct)}<small>{pct(i.indicators.return63_pct)}</small></td><td>{pct(i.indicators.volatility20_pct)}</td><td>{pct(i.indicators.atr14_pct)}</td><td><strong>{i.indicators.bb_pct_b20==null?'—':num(i.indicators.bb_pct_b20)}</strong><small>{i.indicators.bb_width20_pct==null?'Need 20 sessions':`Width ${pct(i.indicators.bb_width20_pct)}`}</small></td><td><strong>{num(i.indicators.adx14)}</strong><small>{i.indicators.di_plus14==null?'Need 27+ sessions':`+DI ${num(i.indicators.di_plus14)} · -DI ${num(i.indicators.di_minus14)}`}</small></td><td>{pct(i.indicators.drawdown20)}</td></> : <><td><QuoteValue quote={i.market_quote} fallback={i.quote?.close}/><small>{i.market_quote ? liveQuoteTime(i.market_quote.timestamp,i.market_quote.feed) : i.quote ? shortDate(i.quote.date) + (Date.now() - new Date(i.quote.date + 'T23:59:59Z').getTime() > 4 * 86400000 ? ' stale' : '') : i.status === 'sold' ? 'Sold history' : i.verified ? 'Awaiting data' : 'Confirm identity'}</small></td><td><span className={cn('change-value', i.indicators.daily_pct != null && (i.indicators.daily_pct >= 0 ? 'positive' : 'negative'))}>{i.indicators.daily_pct != null && (i.indicators.daily_pct >= 0 ? <ArrowUpRight size={12}/> : <ArrowDownRight size={12}/>)}{pct(i.indicators.daily_pct)}</span></td><td><Tag tone={i.status === 'unverified' ? 'amber' : 'neutral'}>{i.status === 'unverified' ? 'Needs verification' : i.status === 'sold' ? 'Sold' : i.groups[0]?.replace(' · ', ' / ') || 'Ungrouped'}</Tag></td></>}<td><button aria-label={`Edit ${i.symbol}`} className="icon-button" onClick={() => onEdit(i)}><SlidersHorizontal size={15}/></button></td></tr>)}</tbody></table>{!items.length && <Empty title="No companies in this group" body="Choose another group or add a company."/>}</div>; }
function EventCard({ e, compact = false, timezone = 'America/New_York' }: {
    e: EventItem;
    compact?: boolean;
    timezone?: string;
}) { const fedDate=e.source==='Federal Reserve FOMC Calendar'; return <article className={cn('event-card', compact && 'compact')}><div className="event-meta"><Tag tone="green">{fedDate ? 'FED' : e.symbol === 'MACRO' ? 'U.S. DATA' : e.symbol}</Tag><span>{fedDate ? 'Scheduled meeting' : e.kind === 'macro' ? 'Scheduled release' : e.occurs_at ? 'Confirmed date' : e.kind === 'filing' ? 'SEC filing' : e.kind === 'news' ? 'Publisher news' : 'Company release'}</span></div><a href={safeLink(e.url)} target="_blank" rel="noreferrer"><h3>{e.title}<OpenIcon size={13}/></h3></a>{!compact && e.summary && <><p>{e.summary.slice(0,320)}{e.summary.length>320?'…':''}</p>{e.summary.length>320&&<details className="event-full-summary"><summary>Read full saved excerpt</summary><p>{e.summary}</p></details>}</>}<div className="event-source"><span>{e.source}</span><span>{e.occurs_at ? formatEventDate(e, new Date(e.occurs_at), timezone) : when(e.published_at)}</span></div></article>; }
function AlertCard({ a, action }: {
    a: Alert;
    action: (s: string) => void;
}) { const [expanded, setExpanded] = useState(false); const body=a.body||''; const long=body.length>360; const snoozed = a.snoozed_until && new Date(a.snoozed_until) > new Date(); return <article className={cn('alert-card', !a.read_at && 'unread', !!snoozed && 'snoozed')}><span className="alert-dot"/><div><div className="event-meta"><Tag tone="green">{a.symbol}</Tag><span>{kinds[a.kind] || a.kind} · {when(a.created_at)}</span>{snoozed && <Tag>Snoozed until {when(a.snoozed_until)}</Tag>}</div><h3>{a.title}</h3><p className={long&&!expanded?'alert-body-preview':undefined}>{body}</p>{long && <button className="alert-expand" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded?'Show less':'Show more'}</button>}<div className="alert-actions"><button onClick={() => action(a.read_at ? 'unread' : 'read')}><Check size={14}/>{a.read_at ? 'Mark unread' : 'Mark read'}</button>{!a.read_at && <button onClick={() => action('snooze')}><Clock size={14}/>Snooze 1 hour</button>}{safeLink(a.url) && <a href={a.url} target="_blank" rel="noreferrer">Original source <ExternalLink size={12}/></a>}</div></div></article>; }
function AlertInbox({ alerts, unreadCount, onAction, onReadMany }: { alerts: Alert[]; unreadCount: number; onAction: (id: string, action: string) => void; onReadMany: (ids: string[]) => void }) {
    const [query, setQuery] = useState('');
    const [filter, setFilter] = useState<AlertFilter>(() => { try { const saved = localStorage.getItem('folio-alert-inbox-filter'); return ALERT_FILTERS.some(option => option.value === saved) ? saved as AlertFilter : 'key'; } catch { return 'key'; } });
    const visible = filterAlerts(alerts, filter, query);
    const activeUnread = markableVisibleAlertIds(visible);
    return <section className="panel"><div className="panel-heading"><div><h2>Your alert inbox <span>{unreadCount} unread</span></h2><p>{visible.length} of {alerts.length} saved alerts shown · read state and snoozes sync across your devices.</p></div><button className="text-button" disabled={!activeUnread.length} title="Marks shown unread alerts that are not currently snoozed" onClick={() => onReadMany(activeUnread)}><CheckCheck size={15}/>Mark shown read</button></div><div className="list-controls"><div className="search-field"><Search size={17}/><input aria-label="Search alerts" placeholder="Search tickers or alerts…" value={query} onChange={event => setQuery(event.target.value)}/></div><div className="select-wrap"><ListFilter size={16}/><select aria-label="Filter alert inbox" value={filter} onChange={event => { const value=event.target.value as AlertFilter; setFilter(value); try { localStorage.setItem('folio-alert-inbox-filter',value); } catch { /* Storage can be unavailable. */ } }}>{ALERT_FILTERS.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}</select></div></div>{filter==='key'&&<p className="form-note">Key view includes tagged company topics, earnings and macro dates, major SEC filings, large 5%+ moves, and selected long-term technical breaks. Routine releases remain under All alerts.</p>}{filter.startsWith('company_') && <p className="form-note">Topic filters match issuer headlines, including older saved releases. Matches are hints and can miss relevant news.</p>}{visible.length ? visible.map(alert => <AlertCard key={alert.id} a={alert} action={action => onAction(alert.id,action)}/>) : <Empty icon={Bell} title={alerts.length ? 'No alerts match this view' : 'Nothing asking for your attention'} body={alerts.length ? 'Choose another filter or search to review your other alerts.' : 'New matching company events and confirmed reminders will appear here. Your first source sync stays quiet.'}/>}</section>;
}
function alertRuleOrder(rule: Rule) { return rule.kind === 'filing' ? 0 : rule.kind === 'company' ? 1 : rule.kind.startsWith('company_') ? 2 : 3; }
function Rules({ data, onAdd, onToggle, onDelete }: {
    data: Snapshot;
    onAdd: () => void;
    onToggle: (r: Rule) => void;
    onDelete: (r: Rule) => void;
}) { return <section className="panel"><div className="panel-heading"><div><h2>Alert rules</h2><p>Only confirmed, active instruments notify. Focused company rules match headline topics and can miss relevant releases. The all-releases rule also alerts on every connected issuer release while enabled.</p></div><button className="button secondary" onClick={onAdd}><Plus size={14}/>Add rule</button></div>{data.rules.slice().sort((a,b) => alertRuleOrder(a) - alertRuleOrder(b)).map(r => <div className="rule-row" key={r.id}><button className={cn('switch', !!r.enabled && 'on')} role="switch" aria-checked={!!r.enabled} aria-label={`Enable ${kinds[r.kind]} rule`} onClick={() => onToggle(r)}><span /></button><div><strong>{kinds[r.kind]}{r.threshold !== null ? ` · ${r.threshold}` : ''}</strong><small>{r.target_type === 'all' ? 'All confirmed companies' : r.target}</small></div><button className="icon-button" aria-label={`Delete ${kinds[r.kind]} rule`} onClick={() => onDelete(r)}><Trash2 size={14}/></button></div>)}</section>; }
function Login({ onReady, initialError }: {
    onReady: () => Promise<void>;
    initialError: string;
}) { const [server, setEndpoint] = useState(base || location.origin), [key, setKey] = useState(''), [error, setError] = useState(initialError), [busy, setBusy] = useState(false); return <div className="login-screen"><div className="login-art"><div className="brand"><span className="brand-mark">f<span>•</span></span>folio.</div><h1>Your market.<br />A little clearer.</h1><p>A personal home for your companies,<br />your portfolio, and the things worth knowing.</p><ShieldCheck size={32}/><span>PRIVATE BY DESIGN</span></div><form className="login-form" onSubmit={async (e) => { e.preventDefault(); setBusy(true); try {
    setServer(server);
    await login(key || undefined);
    await onReady();
}
catch (e) {
    setError((e as Error).message);
}
finally {
    setBusy(false);
} }}><Tag tone="green">YOUR PERSONAL WORKSPACE</Tag><h2>Connect to Folio</h2><p>Your desktop and phone share one private monitoring service.</p><Label>Monitor address<input type="url" required value={server} onChange={e => setEndpoint(e.target.value)} placeholder="https://your-mini-pc.your-tailnet.ts.net"/></Label><Label>Access key<input type="password" value={key} onChange={e => setKey(e.target.value)} placeholder="From the service’s access-key.txt file" autoComplete="current-password"/></Label>{error && <div className="form-error" role="alert">{error}</div>}<button className="button primary" disabled={busy}>{busy ? <LoaderCircle size={16} className="spin"/> : null}Open workspace <ArrowRight size={16}/></button><small>On the service computer, localhost connects automatically. Remote devices need the access key and private network connection.</small></form></div>; }
type Submit = (p: Record<string, unknown>) => Promise<void>;
function InstrumentForm({ initial, groups, busy, onSubmit }: {
    initial: Instrument | null;
    groups: string[];
    busy: boolean;
    onSubmit: Submit;
}) { const [symbol, setSymbol] = useState(initial?.symbol || ''), [name, setName] = useState(initial?.name || ''), [list, setList] = useState(initial?.groups.join('\n') || ''), [verified, setVerified] = useState(initial?.verified || false), [status, setStatus] = useState(initial?.status || 'watching'), [cik, setCik] = useState(initial?.cik || ''); return <form onSubmit={e => { e.preventDefault(); void onSubmit({ symbol, name, groups: list.split('\n').map(g => g.trim()).filter(Boolean), verified, status, cik: cik || null }); }}><div className="form-grid"><Label>Ticker<input required maxLength={32} disabled={!!initial} value={symbol} onChange={e => setSymbol(e.target.value.toUpperCase())} placeholder="NVDA"/></Label><Label>Status<select value={status} onChange={e => setStatus(e.target.value)}><option value="watching">Watching</option><option value="unverified">Needs verification</option><option value="sold">Sold history</option><option value="archived">Archived</option></select></Label></div><Label>Company or instrument name<input required value={name} onChange={e => setName(e.target.value)} placeholder="NVIDIA" maxLength={180}/></Label><Label>Groups · one per line<textarea rows={3} value={list} onChange={e => setList(e.target.value)} placeholder="Tier 1 · Compute"/></Label><div className="group-suggestions">{groups.filter(g => !list.split('\n').includes(g)).slice(0, 5).map(g => <button type="button" key={g} onClick={() => setList(list ? list + '\n' + g : g)}><Plus size={11}/>{g}</button>)}</div><Label>SEC CIK · optional<input value={cik} onChange={e => setCik(e.target.value)} pattern="[0-9]{1,10}" placeholder="Mapped automatically from SEC when available"/></Label><label className="checkbox-label"><input type="checkbox" checked={verified} onChange={e => setVerified(e.target.checked)}/><span>I confirmed that this ticker and listing match this instrument. Enable monitoring.</span></label><p className="form-note">Ticker verification is separate from ownership. Ambiguous or private instruments should stay unverified until resolved.</p><div className="form-actions"><button className="button primary" disabled={busy}>{busy ? 'Saving…' : 'Save company'}<Check size={15}/></button></div></form>; }
function HoldingForm({ instruments, selected, busy, onSubmit }: {
    instruments: Instrument[];
    selected: string;
    busy: boolean;
    onSubmit: Submit;
}) { const choices = instruments.filter(i => i.verified && i.status === 'watching'); const [symbol, setSymbol] = useState(choices.some(i => i.symbol === selected) ? selected : choices[0]?.symbol || ''); const item = choices.find(i => i.symbol === symbol); const [q, setQ] = useState(String(item?.position?.quantity || '')), [cost, setCost] = useState(String(item?.position?.avg_cost || '')); if (!choices.length)
    return <Empty icon={ShieldCheck} title="Confirm a company first" body="Open a company’s edit button in Watchlists, confirm its ticker and listing, then add your holding."/>; return <form onSubmit={e => { e.preventDefault(); void onSubmit({ symbol, quantity: Number(q), avg_cost: Number(cost) }); }}><Label>Company<select value={symbol} onChange={e => { setSymbol(e.target.value); const i = choices.find(x => x.symbol === e.target.value); setQ(String(i?.position?.quantity || '')); setCost(String(i?.position?.avg_cost || '')); }}>{choices.map(i => <option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></Label><div className="form-grid"><Label>Current shares<input type="number" step="any" min="0" required value={q} onChange={e => setQ(e.target.value)} placeholder="10"/></Label><Label>Average cost per share · USD<input type="number" step="any" min="0" required value={cost} onChange={e => setCost(e.target.value)} placeholder="125.00"/></Label></div><p className="form-note">This updates your current position. It does not reconstruct past sales, deposits, dividends, or total historical returns. Update share counts and average costs after splits or trades.</p><div className="form-actions"><button className="button primary" disabled={busy}>Save holding <Check size={15}/></button></div></form>; }
function CompanySelect({ instruments, value, onChange }: {
    instruments: Instrument[];
    value: string;
    onChange: (s: string) => void;
}) { return <Label>Confirmed company<select required value={value} onChange={e => onChange(e.target.value)}><option value="">Choose a company</option>{instruments.filter(i => i.verified && i.status === 'watching').map(i => <option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></Label>; }
function EventForm({ instruments, busy, onSubmit }: {
    instruments: Instrument[];
    busy: boolean;
    onSubmit: Submit;
}) { const [symbol, setSymbol] = useState(''); return <form onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); void onSubmit({ symbol, kind: f.get('kind'), title: f.get('title'), occurs_at: new Date(String(f.get('date'))).toISOString(), url: f.get('url'), summary: f.get('summary') }); }}><CompanySelect instruments={instruments} value={symbol} onChange={setSymbol}/><Label>Event type<select name="kind"><option value="earnings">Earnings</option><option value="company">Company event</option></select></Label><Label>Title<input required name="title" maxLength={400} placeholder="Quarterly earnings release"/></Label><Label>Confirmed date and local time<input name="date" type="datetime-local" required/></Label><Label>Original source URL<input name="url" type="url" required placeholder="https://investor.company.com/…"/></Label><Label>Your note<textarea name="summary" rows={2} placeholder="What do you want to pay attention to?"/></Label><p className="form-note">Dates are manually confirmed. Check the company’s announcement if its schedule changes.</p><div className="form-actions"><button className="button primary" disabled={busy}>Add event <CalendarDays size={15}/></button></div></form>; }
function FeedForm({ instruments, busy, onSubmit }: {
    instruments: Instrument[];
    busy: boolean;
    onSubmit: Submit;
}) {
    type Candidate = { url: string; label: string; format: string };
    const [symbol, setSymbol] = useState('');
    const [pageUrl, setPageUrl] = useState('');
    const [label, setLabel] = useState('');
    const [url, setUrl] = useState('');
    const [candidates, setCandidates] = useState<Candidate[]>([]);
    const [newsroomCandidate, setNewsroomCandidate] = useState('');
    const discoveryIdentity = useRef(0);
    const [newsroomStories, setNewsroomStories] = useState<{url:string;title:string;published_at:string;source_date_precision?:'day'|'instant'|null}[]>([]);
    const [sitemapChildren, setSitemapChildren] = useState<string[]>([]);
    const [selected, setSelected] = useState('');
    const [discovering, setDiscovering] = useState(false);
    const [message, setMessage] = useState('');
    const [mode, setMode] = useState<'feed'|'newsroom'|'sitemap'|'jsonfeed'|'wordpress'>('feed');
    const discover = async () => {
        const requestId = ++discoveryIdentity.current;
        setDiscovering(true);
        setMessage('Checking the page for feeds it explicitly advertises…');
        setCandidates([]);
        setNewsroomStories([]);
        setNewsroomCandidate('');
        setSelected('');
        try {
            const result = await request<{ feeds: Candidate[]; stories?: {url:string;title:string;published_at:string;source_date_precision?:'day'|'instant'|null}[] }>('/api/feeds/discover', { symbol, page_url: pageUrl.trim() });
            if (requestId !== discoveryIdentity.current) return;
            setCandidates(result.feeds || []);
            setNewsroomStories(result.stories || []);
            if (result.stories?.length) setNewsroomCandidate(pageUrl.trim());
            setMessage(result.feeds?.length ? `Found ${result.feeds.length} advertised feed${result.feeds.length === 1 ? '' : 's'}. Select one to review it before connecting.` : result.stories?.length ? 'No feed was advertised, but dated newsroom stories were found. You can select this page below.' : 'No supported feed or dated newsroom stories were found. You can enter a source URL below.');
        } catch (error) {
            if (requestId !== discoveryIdentity.current) return;
            setMessage(error instanceof Error ? error.message : 'Feed discovery is unavailable. You can enter a feed URL below.');
        } finally {
            setDiscovering(false);
        }
    };
    const previewSitemap = async () => {
        const requestId = ++discoveryIdentity.current;
        setDiscovering(true);
        setMessage('Checking the News sitemap…');
        setNewsroomStories([]);
        setSitemapChildren([]);
        try {
            const result = await request<{items:{url:string;title:string;published_at:string;source_date_precision?:'day'|'instant'|null}[];children:string[];is_index:boolean}>('/api/feeds/discover-sitemap', {symbol,url:url.trim()});
            if (requestId !== discoveryIdentity.current) return;
            setNewsroomStories(result.items || []);
            setSitemapChildren(result.children || []);
            setMessage(result.is_index ? `Sitemap index found. Folio can monitor ${result.children.length} same-site sitemaps over successive checks.` : `Found ${result.items.length} dated same-site stories in this preview.`);
        } catch (error) {
            if (requestId !== discoveryIdentity.current) return;
            setMessage(error instanceof Error ? error.message : 'Sitemap preview is unavailable.');
        } finally {
            setDiscovering(false);
        }
    };
    const previewJsonFeed = async () => {
        const requestId = ++discoveryIdentity.current;
        setDiscovering(true);
        setMessage('Checking the JSON Feed…');
        setNewsroomStories([]);
        try {
            const result=await request<{stories:{url:string;title:string;published_at:string;source_date_precision?:'day'|'instant'|null}[];quality:{unavailable_body?:number;missing_id?:number;capped?:boolean;next_url?:string;invalid_next_url?:boolean}}>('/api/feeds/discover-json',{symbol,url:url.trim()});
            if (requestId !== discoveryIdentity.current) return;
            setNewsroomStories(result.stories || []);
            const unavailable=(result.quality.unavailable_body||0)+(result.quality.missing_id||0);
            setMessage(`Preview shows ${result.stories.length} dated stories.${unavailable?` ${unavailable} entries lack usable article text or identity.`:''}${result.quality.capped?' The feed has more entries than Folio examined.':''}${result.quality.next_url?' More feed pages will be checked over later cycles.':''}${result.quality.invalid_next_url?' The next-page link is unsupported.':''}`);
        } catch(error) {
            if (requestId !== discoveryIdentity.current) return;
            setMessage(error instanceof Error?error.message:'JSON Feed preview is unavailable.');
        } finally {
            setDiscovering(false);
        }
    };
    const previewWordPress = async () => {
        const requestId = ++discoveryIdentity.current;
        setDiscovering(true);
        setMessage('Checking the WordPress article API…');
        setNewsroomStories([]);
        try {
            const result=await request<{stories:{url:string;title:string;published_at:string;source_date_precision?:'day'|'instant'|null}[];quality:{unavailable_body?:number;capped?:boolean};total_pages:number}>('/api/feeds/discover-wordpress',{symbol,url:url.trim()});
            if (requestId !== discoveryIdentity.current) return;
            setNewsroomStories(result.stories || []);
            setMessage(`Preview shows ${result.stories.length} dated stories.${result.quality.unavailable_body?` ${result.quality.unavailable_body} entries lack usable article text.`:''}${result.total_pages>1?` Publisher reports ${result.total_pages} pages; Folio checks up to three per rotation.`:''}${result.quality.capped?' This page exceeds Folio’s entry limit.':''}`);
        } catch(error) {
            if (requestId !== discoveryIdentity.current) return;
            setMessage(error instanceof Error?error.message:'WordPress preview is unavailable.');
        } finally {
            setDiscovering(false);
        }
    };
    return <form onSubmit={e => { e.preventDefault(); void onSubmit({ symbol, label, url, mode }); }}>
        <CompanySelect instruments={instruments} value={symbol} onChange={value => { discoveryIdentity.current++; setSymbol(value); setCandidates([]); setNewsroomStories([]); setNewsroomCandidate(''); setSelected(''); setMessage(''); }}/>
        <Label>Official company page URL<input type="url" value={pageUrl} onChange={e => {discoveryIdentity.current++;setPageUrl(e.target.value);setCandidates([]);setNewsroomStories([]);setNewsroomCandidate('');setSelected('');setMessage('');}} maxLength={2048} placeholder="https://investor.company.com/news/"/></Label>
        <div className="form-actions"><button type="button" className="button secondary" disabled={!symbol || !pageUrl.trim() || discovering} onClick={() => void discover()}>{discovering ? <LoaderCircle className="spin" size={15}/> : <Search size={15}/>} Find advertised feeds</button></div>
        {message && <p className="form-note" role="status" aria-live="polite">{message}</p>}
        {!!newsroomStories.length && <details><summary>{newsroomStories.length} dated stories found</summary><p>Review these links before connecting the source.</p>{newsroomStories.map(story=><p key={story.url}><a href={story.url} target="_blank" rel="noreferrer">{story.title}</a> · {story.source_date_precision==='day'?new Date(story.published_at).toLocaleDateString('en-US',{timeZone:'UTC'}):new Date(story.published_at).toLocaleDateString()}</p>)}</details>}
        {!!newsroomCandidate && <button type="button" className="button secondary" onClick={()=>{discoveryIdentity.current++;setMode('newsroom');setUrl(newsroomCandidate);setLabel(current=>current||`${symbol} newsroom`);setSelected('');setSitemapChildren([]);setMessage('Newsroom selected. Review the label and address, then connect it.');}}>Use this newsroom page</button>}
        {!!candidates.length && <Label>Advertised feed<select value={selected} onChange={e => { discoveryIdentity.current++; const candidate = candidates.find(item => item.url === e.target.value); setSelected(e.target.value); if (candidate) { setMode(candidate.format==='JSON Feed'?'jsonfeed':'feed');setUrl(candidate.url);setLabel(candidate.label);setSitemapChildren([]); } }}><option value="">Choose a feed…</option>{candidates.map(candidate => <option key={candidate.url} value={candidate.url}>{candidate.format} · {candidate.label} · {new URL(candidate.url).hostname}</option>)}</select></Label>}
        <Label>Source type<select value={mode} onChange={event=>{discoveryIdentity.current++;const next=event.target.value as 'feed'|'newsroom'|'sitemap'|'jsonfeed'|'wordpress';setMode(next);if(next==='newsroom'&&pageUrl.trim())setUrl(pageUrl.trim());else if(next==='sitemap'||next==='jsonfeed'||next==='wordpress')setUrl('');}}><option value="feed">RSS or Atom feed</option><option value="newsroom">Company newsroom page</option><option value="sitemap">Company News sitemap</option><option value="jsonfeed">Publisher JSON Feed</option><option value="wordpress">Publisher WordPress API</option></select></Label>
        <Label>Source label<input value={label} onChange={e => setLabel(e.target.value)} required maxLength={160} placeholder="NVIDIA Investor Relations"/></Label>
        <Label>Public HTTPS {mode==='newsroom'?'newsroom page':mode==='sitemap'?'News sitemap URL':mode==='jsonfeed'?'JSON Feed URL':mode==='wordpress'?'WordPress article API URL':'RSS or Atom URL'}<input type="url" value={url} onChange={e => {discoveryIdentity.current++;setUrl(e.target.value);setSitemapChildren([]);if(mode==='sitemap'||mode==='jsonfeed'||mode==='wordpress'){setNewsroomStories([]);setMessage('');}}} required maxLength={2048} placeholder="https://investor.company.com/news/"/></Label>
        {mode==='sitemap'&&<button type="button" className="button secondary" disabled={!symbol||!url.trim()||discovering} onClick={()=>void previewSitemap()}>{discovering?'Checking…':'Preview sitemap'}</button>}
        {mode==='jsonfeed'&&<button type="button" className="button secondary" disabled={!symbol||!url.trim()||discovering} onClick={()=>void previewJsonFeed()}>{discovering?'Checking…':'Preview JSON Feed'}</button>}
        {mode==='wordpress'&&<button type="button" className="button secondary" disabled={!symbol||!url.trim()||discovering} onClick={()=>void previewWordPress()}>{discovering?'Checking…':'Preview WordPress source'}</button>}
        {mode==='sitemap'&&!!sitemapChildren.length&&<details><summary>News sitemap links</summary>{sitemapChildren.map(child=><p key={child}><a href={child} target="_blank" rel="noreferrer">{child}</a></p>)}</details>}
        <p className="form-note">Newsroom and News sitemap monitoring checks publicly accessible dated links from the same site and follows its robots.txt. Sitemap indexes are checked over several cycles, up to three same-site sitemaps. Most sources save news without alerts. Selected official company newsrooms can alert on recent material headlines after their initial check, according to your enabled rules.</p>
        <div className="form-actions"><button className="button primary" disabled={busy || !symbol}>Connect feed <Radio size={15}/></button></div>
    </form>;
}
function RuleForm({ data, busy, onSubmit, initialPriceSymbol }: {
    initialPriceSymbol?: string;
    data: Snapshot;
    busy: boolean;
    onSubmit: Submit;
}) { const [kind, setKind] = useState(initialPriceSymbol ? 'price_above' : 'filing'), [targetType, setTargetType] = useState(initialPriceSymbol ? 'symbol' : 'all'); const threshold = ['rsi_below', 'rsi_above', 'daily_move', 'price_above', 'price_below', 'volume', 'drawdown', 'intraday_volume_pace'].includes(kind); const priceLevel=['price_above','price_below'].includes(kind); return <form onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); void onSubmit({ kind, target_type: kind==='macro'?'all':targetType, target: kind==='macro'?'':f.get('target') || '', threshold: threshold ? Number(f.get('threshold')) : null, enabled: true }); }}><Label>What to watch<select value={kind} onChange={e => setKind(e.target.value)}>{Object.entries(kinds).map(([v, label]) => <option key={v} value={v}>{label}</option>)}</select></Label>{kind!=='macro' && <Label>Apply to<select value={targetType} onChange={e => setTargetType(e.target.value)}><option value="all">All confirmed companies</option><option value="symbol">One company</option><option value="group">One group</option></select></Label>}{kind!=='macro' && targetType !== 'all' && <Label>{targetType === 'symbol' ? 'Company' : 'Group'}<select name="target" defaultValue={targetType === 'symbol' ? initialPriceSymbol : undefined} key={targetType}>{(targetType === 'symbol' ? data.instruments.map(i => i.symbol) : data.groups).map(s => <option key={s}>{s}</option>)}</select></Label>}{threshold && <Label>Threshold{kind === 'drawdown' ? ' · negative percentage' : kind === 'volume' ? ' · times prior 20-day average' : kind === 'intraday_volume_pace' ? ' · times same-clock-time average' : ''}<input name="threshold" type="number" step="any" min={kind === 'intraday_volume_pace' ? 1 : undefined} max={kind === 'intraday_volume_pace' ? 100 : undefined} required placeholder={kind === 'rsi_below' ? '30' : kind === 'volume' || kind === 'intraday_volume_pace' ? '2' : kind === 'drawdown' ? '-15' : '150'}/></Label>}<p className="form-note">{kind==='intraday_volume_pace'?'Checks a completed regular-session 15-minute bucket against the same ticker and feed over up to five prior saved sessions. It needs at least three prior buckets and a fresh minute bar; it creates at most one alert per company, rule, and session.':kind.startsWith('company_')?'Focused company rules match words in issuer headlines and can miss relevant announcements. The all-company-releases rule also alerts on every connected issuer release while enabled.':kind==='macro'?'Uses connected BEA and Fed calendars. BLS release dates are currently unavailable because its official feed returns HTTP 403. Fed entries notify on the meeting date because the official calendar does not specify an announcement time.':kind==='bb_upper_cross'||kind==='bb_lower_cross'?'Uses the completed daily close crossing its 20-session band, calculated from the 20-session average and two population standard deviations. This describes volatility context, not a forecast.':kind==='intraday_high'?'Uses two recent observations from the same price feed and market date. The alert can fire once per company per market date.':priceLevel?'Price levels use the selected market data feed when connected. Daily closes can also trigger a crossing. Other technical signals use end-of-day readings. Company events require connected sources. Quiet hours apply to push notifications.':'Technical signals use end-of-day readings and fire when a threshold is crossed. Company events require connected sources. Quiet hours apply to push notifications.'}</p><div className="form-actions"><button className="button primary" disabled={busy}>Create rule <Bell size={15}/></button></div></form>; }
function SettingsView({ initialTab, data, save, busy, toast, refresh, onFeed, onHolding, onOpenAISettings, onOpenReports, onOpenAlerts, onOpenWatchlists, onOpenAnalysis }: {
    initialTab: string;
    data: Snapshot;
    save: (p: string, v: unknown, m?: string) => Promise<boolean>;
    busy: boolean;
    toast: (s: string) => void;
    refresh: () => Promise<void>;
    onFeed: () => void;
    onHolding: () => void;
    onOpenAISettings: () => void;
    onOpenReports: () => void;
    onOpenAlerts: () => void;
    onOpenWatchlists: () => void;
    onOpenAnalysis: () => void;
}) {
    const [s, setS] = useState<Settings>(data.settings), [sec, setSec] = useState(data.settings.sec_user_agent);
    const [settingsTab, setSettingsTab] = useState(initialTab);
    const [desktopEnabled, setDesktopEnabled] = useState(desktopNotificationsEnabled());
    const [soundEnabled, setSoundEnabled] = useState(alertSoundEnabled());
    useEffect(() => {
      const syncDevicePreferences = () => {
        setSoundEnabled(alertSoundEnabled());
        setDesktopEnabled(desktopNotificationsEnabled());
      };
      window.addEventListener('storage', syncDevicePreferences);
      return () => window.removeEventListener('storage', syncDevicePreferences);
    }, []);

    const [pushBusy, setPushBusy] = useState(false), [pushStatus, setPushStatus] = useState('');
    const retryFeed = async (feed: Snapshot['feeds'][number]) => {
        if (!await save('/api/feeds', { symbol: feed.symbol, url: feed.url, label: feed.label, mode:feed.mode }, 'Feed retry requested')) return;
        try {
            await request('/api/refresh', {});
            window.setTimeout(() => void refresh(), 3500);
        } catch (e) { toast((e as Error).message); }
    };
    const submit = (e: FormEvent) => { e.preventDefault(); void save('/api/settings', { ...s, sec_user_agent: sec, push_enabled: data.settings.push_enabled }, 'Settings saved'); };
    return <div className="settings-center"><nav className="settings-tabs" role="tablist" aria-label="Settings sections">{['General & alerts','Market data','News & sources','Devices','Reports & AI','Data & privacy'].map(tab=><button type="button" role="tab" aria-selected={settingsTab===tab} className={'settings-tab '+(settingsTab===tab?'active':'')} key={tab} onClick={()=>setSettingsTab(tab)}><span><strong>{tab}</strong></span></button>)}</nav><div className="settings-tab-content"><div hidden={settingsTab!=='General & alerts'}><section className="panel settings-panel"><div className="panel-heading"><div><h2><SlidersHorizontal size={18}/>Your preferences</h2><p>Keep alerts useful, and your focus protected.</p></div></div><form onSubmit={submit}><Label>Timezone<input required value={s.timezone} onChange={e => setS({ ...s, timezone: e.target.value })}/></Label><label className="checkbox-label"><input type="checkbox" checked={s.quiet_enabled} onChange={e => setS({ ...s, quiet_enabled: e.target.checked })}/><span>Keep desktop and push notifications quiet during these hours</span></label><div className="form-grid"><Label>Quiet hours start<input type="time" required value={s.quiet_start} onChange={e => setS({ ...s, quiet_start: e.target.value })}/></Label><Label>Quiet hours end<input type="time" required value={s.quiet_end} onChange={e => setS({ ...s, quiet_end: e.target.value })}/></Label></div><p className="form-note">Unread alerts remain in your inbox and can notify after quiet hours. Read alerts will not notify later. Device Focus settings still apply.</p><Label>Remind me before confirmed events<select value={JSON.stringify(s.reminder_hours)} onChange={e => setS({ ...s, reminder_hours: JSON.parse(e.target.value) })}><option value="[24,1]">1 day and 1 hour before</option><option value="[168,24,1]">7 days, 1 day, and 1 hour before</option><option value="[1]">1 hour before</option><option value="[]">No reminders</option></select></Label><Label>SEC contact identity<input value={sec} onChange={e => setSec(e.target.value)} placeholder="Your name your-email@example.com"/></Label><p className="form-note">SEC requests require a descriptive User-Agent with a real contact email. This stays on your private service.</p><div className="form-actions"><button className="button primary" disabled={busy}>Save preferences <Check size={15}/></button></div></form></section><section className="panel settings-panel"><div className="settings-shortcuts"><button className="button secondary" onClick={onOpenAlerts}>Manage alert rules</button></div></section></div><div hidden={settingsTab!=='Market data'}>{data.connections?.credential_notice&&<p role="status" className="form-note">{data.connections.credential_notice}</p>}<MarketDataStatus configured={data.settings.alpaca_price_feed==='massive_delayed'?!!data.connections?.market_key_configured:!!data.connections?.alpaca_key_configured} massiveDelayedSupported={data.market_price_feeds?.includes('massive_delayed')===true} feed={data.settings.alpaca_price_feed||'iex'} instruments={data.instruments} sources={data.sources}/><PriceFeedSettings alpacaConfigured={!!data.connections?.alpaca_key_configured} massiveConfigured={!!data.connections?.market_key_configured} availableFeeds={data.market_price_feeds||['iex','delayed_sip']} feed={data.settings.alpaca_price_feed||'iex'} settings={data.settings} save={save} busy={busy}/><details className="optional-market-connection" open={Boolean(data.connections?.market_key_configured || data.settings.alpaca_price_feed === 'massive_delayed')}><summary>Optional Massive connection</summary><p>Massive can provide end-of-day history and publisher headlines. Delayed snapshots need a compatible plan. Alpaca remains the default for free live IEX.</p><MarketConnection configured={!!data.connections?.market_key_configured} snapshotSupported={data.market_price_feeds?.includes('massive_delayed')===true} save={save} busy={busy}/></details></div><div hidden={settingsTab!=='News & sources'}><section className="panel settings-panel"><div className="panel-heading"><div><h2><Radio size={18}/>Company feeds</h2><p>Company feeds and newsroom pages are checked in the background. Paused sources can be retried here.</p></div><button className="button secondary" onClick={onFeed}><Plus size={14}/>Add feed</button></div>{data.feeds.map(f => { const feedSource=data.sources.find(source=>source.id==='feed:'+f.id); const paused=!f.enabled; const retryQueued=!!f.enabled&&feedSource?.status==='paused'; return <div className="feed-row" key={f.id}><div><strong>{f.label}{paused&&<Tag tone="amber">Paused</Tag>}{retryQueued&&<Tag tone="amber">Retry queued</Tag>}</strong><small>{f.symbol} · {f.mode==='newsroom'?'Newsroom page':f.mode==='sitemap'?'News sitemap':f.mode==='jsonfeed'?'JSON Feed':f.mode==='wordpress'?'WordPress API':'RSS or Atom'} · {f.url}</small>{paused&&<small className="feed-paused-message">{feedSource?.message||'This feed is paused.'}</small>}{retryQueued&&<small className="feed-paused-message">Folio will check the re-enabled feed during the requested source refresh.</small>}</div><div className="feed-actions">{paused&&<button className="text-button" disabled={busy} title="Re-enable this source and request an immediate check." onClick={()=>void retryFeed(f)}><RefreshCw size={13}/>Try again</button>}<button className="icon-button" aria-label={`Remove ${f.label}`} onClick={() => { void request('/api/feeds/' + encodeURIComponent(f.id), undefined, 'DELETE').then(refresh).catch(e => toast(e.message)); }}><Trash2 size={15}/></button></div></div>; })}{!data.feeds.length && <div className="settings-body"><p>No company feeds connected. Start with the companies you care about most.</p></div>}</section><section className="panel"><div className="panel-heading"><div><h2><Database size={18}/>Source health</h2><p>Know what is connected and what is missing.</p></div><button className="icon-button" aria-label="Check event sources" onClick={() => void save('/api/refresh', {}, 'Source checks queued')}><RefreshCw size={16}/></button></div><div className="source-list">{data.sources.length ? data.sources.filter(x => x.status !== 'resolved' && ((!x.id.startsWith('sec:') && !x.id.startsWith('price:')) || x.status === 'error')).map(x => { const freshness = sourceFreshness(x); const label = freshness === 'retrying' ? 'Retrying' : freshness === 'stale' ? 'Stale' : x.status === 'setup' ? 'Needs setup' : x.status === 'ok' ? 'Connected' : x.status; return <div key={x.id} className="source-status"><span className={cn('source-dot', x.status === 'partial' ? 'stale' : freshness === 'fresh' ? 'ok' : freshness === 'retrying' ? 'stale' : freshness)}/><div><strong>{x.label}<Tag tone={x.status === 'partial' || freshness === 'retrying' ? 'amber' : freshness === 'fresh' ? 'green' : freshness === 'error' ? 'red' : 'amber'}>{label}</Tag></strong><p>{sourceStatusMessage(x)}</p><small>Last success: {when(x.last_success)}{freshness === 'stale' ? ' · outside Folio’s freshness window' : ''}</small></div></div>}) : <p className="settings-body">Source status appears after the first monitoring cycle.</p>}</div><div className="source-help"><strong>Price and news setup</strong><p>Choose an intraday source in Settings → Market data. Alpaca Basic provides free live IEX and free historical consolidated SIP once data is at least 15 minutes old; Folio requests bars at least 16 minutes behind now. Recent live consolidated SIP requires a paid plan. Massive Stocks Starter currently provides 15-minute delayed consolidated snapshots for $29/month using the existing Massive key; the free plan is end-of-day only. SEC and company feeds work independently.</p><a href="https://massive.com/pricing" target="_blank" rel="noreferrer">Massive free account details <ExternalLink size={12}/></a></div></section><section className="panel settings-panel"><div className="settings-shortcuts"><button className="button secondary" onClick={onOpenAISettings}>Manage research and topic feeds</button></div></section></div><div hidden={settingsTab!=='Devices'}><section className="panel settings-panel"><div className="panel-heading"><div><h2><Bell size={18}/>This computer</h2><p>Show new eligible alerts in the system notification center.</p></div><Tag tone={desktopEnabled ? 'green' : 'neutral'}>{desktopEnabled ? 'Enabled here' : desktopNotificationsSupported() ? 'Optional' : 'Unavailable here'}</Tag></div><div className="settings-body"><p>Notifications follow your quiet hours and snoozes. Folio must stay open on this computer to check for new alerts. Your alert history remains available in the shared inbox.</p>{!desktopNotificationsSupported()&&<p className="form-note">This browser does not expose system notifications. Open Folio in a browser that supports them to enable delivery here.</p>}<label className="checkbox-label"><input type="checkbox" checked={soundEnabled} onChange={e => { const enabled=e.target.checked; setAlertSoundEnabled(enabled); setSoundEnabled(enabled); if(enabled) void playAlertSound().catch(() => toast('Sound is unavailable in this window')); }}/><span>Play a sound for delivered alerts</span></label><p className="form-note">Sound follows quiet hours and requires system notifications. If your browser blocks sound after reopening Folio, select Preview alert sound.</p><button type="button" className="text-button" onClick={() => void playAlertSound().catch(() => toast('Sound is unavailable in this window'))}>Preview alert sound</button><div className="button-row"><button className="button secondary" disabled={!desktopNotificationsSupported()} onClick={async () => { try { await enableDesktopNotifications(); setDesktopEnabled(true); toast('System notifications enabled on this computer'); } catch (e) { toast((e as Error).message); } }}><Bell size={15}/>{desktopEnabled ? 'Check permission' : 'Enable on this computer'}</button><button className="button secondary" disabled={!desktopEnabled || !desktopNotificationsSupported()} onClick={async () => { try { await sendDesktopTest(); toast('Test notification sent'); } catch (e) { toast((e as Error).message); } }}>Send test</button><button className="text-button" disabled={!desktopEnabled} onClick={() => { disableDesktopNotifications(); setDesktopEnabled(false); toast('System notifications paused on this computer'); }}>Pause here</button></div></div></section>
 {isTauri() && <BackgroundSettings toast={toast}/>}
 <section className="panel settings-panel"><div className="panel-heading"><div><h2><Bell size={18}/>Web Push</h2><p>Optional delivery to supported browsers and installed phone web apps.</p></div><Tag tone={data.push.available ? 'green' : 'amber'}>{data.push.available ? 'Push available' : 'Service setup needed'}</Tag></div><div className="settings-body"><p>Web Push requires the optional notification service. iPhone requires Safari, Add to Home Screen, and permission.</p><div className="button-row"><button className="button secondary" disabled={!data.push.available || pushBusy} onClick={async () => { setPushBusy(true);setPushStatus('Waiting for this browser’s notification and background-service setup…');try {
        await subscribePush(data.push.public_key!);
        const saved=await save('/api/settings', { ...data.settings, push_enabled: true }, 'This device is subscribed');
        setPushStatus(saved?'This device is subscribed.':'The device subscription was created, but Folio could not save the setting.');
    }
    catch (e) {
        const message=(e as Error).message;setPushStatus(message);toast(message);
    } finally { setPushBusy(false); } }}><Bell size={15}/>{pushBusy?'Setting up…':'Enable on this device'}</button><button className="button secondary" onClick={() => void save('/api/push/test', {}, 'Test added. Delivery respects quiet hours.')} disabled={!data.push.available || !data.settings.push_enabled}>Send test</button><button className="text-button" disabled={!data.settings.push_enabled} onClick={() => void save('/api/settings', { ...data.settings, push_enabled: false }, 'Notifications paused')}>Pause delivery</button></div>{pushStatus&&<p role="status" className="form-note">{pushStatus}</p>}{!data.push.available && <p className="form-note">Install the optional server requirements to enable encrypted Web Push. In-app alerts work without them.</p>}</div></section></div><div hidden={settingsTab!=='Reports & AI'}><section className="panel settings-panel"><div className="panel-heading"><div><h2>Reports & local AI</h2><p>Manage local analysis, schedules, and saved reports.</p></div></div><div className="settings-shortcuts"><button className="button primary" onClick={onOpenAISettings}>Open AI & connections</button><button className="button secondary" onClick={onOpenReports}>Open report schedules</button></div></section></div><div hidden={settingsTab!=='Data & privacy'}><DiagnosticsPanel onOpenAnalysis={onOpenAnalysis} active={settingsTab==='Data & privacy'}/><section className="panel settings-panel"><div className="panel-heading"><h2><ShieldCheck size={18}/>Your data stays yours</h2></div><div className="settings-body"><p>Holdings are entered manually. No broker credentials or order execution are connected.</p><div className="button-row"><button className="button secondary" onClick={onHolding}><Wallet size={15}/>Update holdings</button><button className="button secondary" onClick={async () => { try {
        const d = await request('/api/export');
        const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: 'application/json' }));
        const a = document.createElement('a');
        a.href = url;
        a.download = 'folio-records.json';
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
    catch (e) {
        toast((e as Error).message);
    } }}><Download size={15}/>Export records</button></div><p className="form-note">Export is a readable copy of your records. Use the service’s database backup command for a complete restorable backup.</p><div className="mini-divider"/><strong>Open research themes</strong><div className="topic-tags">{data.topics.map(t => <Tag key={t}>{t}</Tag>)}</div></div></section><section className="panel settings-panel"><div className="settings-shortcuts"><button className="button secondary" onClick={onOpenWatchlists}>Manage companies and groups</button></div></section></div></div></div>;
}

function BackgroundSettings({toast}:{toast:(s:string)=>void}) {
    const [enabled,setEnabled] = useState(false), [loading,setLoading] = useState(true), [busy,setBusy] = useState(false);
    useEffect(() => { let active=true; isAutoStartEnabled().then(async value => { if (!active) return; setEnabled(value); try { await invoke('set_background_mode',{enabled:value}); } catch {} }).catch(e => toast((e as Error).message)).finally(() => { if (active) setLoading(false); }); return () => { active=false; }; }, [toast]);
    const toggle = async (next:boolean) => { setBusy(true); try { if(next) await enableAutoStart(); else await disableAutoStart(); await invoke('set_background_mode',{enabled:next}); setEnabled(next); toast(next?'Folio will start at sign-in and stay in the tray when hidden':'Sign-in launch and tray background mode turned off'); } catch(e) { toast((e as Error).message); } finally { setBusy(false); } };
    return <section className="panel settings-panel"><div className="panel-heading"><div><h2><Radio size={18}/>Background monitoring</h2><p>Keep Folio available from your Mac or PC menu bar.</p></div><Tag tone={enabled?'green':'neutral'}>{loading?'Checking…':enabled?'Starts at sign-in':'Optional'}</Tag></div><div className="settings-body"><label className="checkbox-label"><input type="checkbox" checked={enabled} disabled={loading||busy} onChange={e=>void toggle(e.target.checked)}/><span>Start Folio when I sign in, and keep it in the tray when I close the window</span></label><p>Folio checks the alert service in the background and can show desktop notifications. The Folio service computer must stay awake and connected. Use the tray menu’s Quit Folio command to stop it completely.</p></div></section>;
}

const PRICE_FEED_LABELS:Record<string,string>={iex:'Alpaca IEX · live · one exchange · free · Paper Only works',delayed_sip:'Alpaca SIP · broad coverage · 16+ minute delay · free if eligible',massive_delayed:'Massive · consolidated · 15-minute delay · Starter plan ($29/mo)',sip:'Alpaca SIP · live · all U.S. exchanges · $99/mo plan'};
function PriceFeedSettings({alpacaConfigured,massiveConfigured,availableFeeds,feed,settings,save,busy}:{alpacaConfigured:boolean;massiveConfigured:boolean;availableFeeds:string[];feed:'iex'|'delayed_sip'|'massive_delayed'|'sip';settings:Snapshot['settings'];save:(p:string,v:unknown,m?:string)=>Promise<boolean>;busy:boolean}){
    const [key,setKey]=useState(''),[secret,setSecret]=useState(''),[priceFeed,setPriceFeed]=useState(feed);
    useEffect(()=>setPriceFeed(feed),[feed]);
    const supportedFeeds=availableFeeds.filter(name=>Object.prototype.hasOwnProperty.call(PRICE_FEED_LABELS,name));
    const displayedFeeds=supportedFeeds.includes(feed)?supportedFeeds:[...supportedFeeds,feed];
    const selectedConfigured=priceFeed==='massive_delayed'?massiveConfigured:alpacaConfigured;
    return <section id="market-price-setup" className="panel settings-panel">
      <div className="panel-heading"><div><h2><Activity size={18}/>Intraday price feed</h2><p>Prices are read-only. Choose a feed and connect it here.</p></div><Tag tone={selectedConfigured?'neutral':'amber'}>{selectedConfigured?'Key saved · check source health':'Setup needed'}</Tag></div>
      <p className="form-note price-setup-summary">{selectedConfigured?'A key is saved. Check source health before relying on its prices.':'No price key is saved. Free Alpaca IEX is the simplest place to start; Folio never places orders.'}</p>
      <details className="price-setup-disclosure"><summary>{selectedConfigured?'Manage price data':'Connect price data'}</summary><div className="price-setup-details">
        <form className="settings-body" onSubmit={async e=>{e.preventDefault();await save('/api/settings',{...settings,alpaca_price_feed:priceFeed},'Price feed saved; checking source');}}>
          <Label>Price source<select value={priceFeed} onChange={e=>setPriceFeed(e.target.value as 'iex'|'delayed_sip'|'massive_delayed'|'sip')}>{displayedFeeds.map(source=><option key={source} value={source} disabled={!supportedFeeds.includes(source)}>{PRICE_FEED_LABELS[source]||source}{supportedFeeds.includes(source)?'':' · unavailable in this monitor version'}</option>)}</select></Label>
          <p className="form-note"><strong>Free choices:</strong> Paper Only accounts support live IEX from one exchange, checked about every 15 seconds. Broad delayed SIP covers U.S. exchanges and refreshes about once a minute, but requires an account with SIP history access; Paper Only accounts are IEX-only. When eligible, historical SIP requests ending at least 15 minutes old do not require paid real-time SIP. Folio only reads prices and never places orders.</p>
          {priceFeed==='iex'?<p className="form-note">Alpaca Basic provides real-time IEX data from one exchange. Folio checks all confirmed symbols together in one snapshot about every 15 seconds. Alpaca Basic's live stream is limited to 30 symbols, so this batched check covers your larger watchlist. This is the supported free path for Paper Only accounts.</p>:priceFeed==='delayed_sip'?<p className="form-note">For accounts with SIP history access, Folio requests consolidated one-minute bars ending at least 16 minutes behind now and refreshes about once a minute. Alpaca's Paper Only accounts are limited to IEX, so this option may be denied for those credentials. This is broad delayed data, not live SIP.</p>:priceFeed==='massive_delayed'?<p className="form-note">Massive Stocks Starter currently includes consolidated snapshots delayed by 15 minutes for $29/month. Folio reuses the Massive key below and checks the tracked names together about once a minute. The free Massive plan is end-of-day only and cannot supply these snapshots.</p>:<p className="form-note">Alpaca's current Algo Trader Plus plan provides real-time consolidated SIP coverage across U.S. exchanges for $99/month. Folio checks tracked names in a batch about every 15 seconds. No brokerage orders are sent.</p>}
          <div className="button-row"><button className="button secondary" disabled={busy||priceFeed===feed}>Save price feed</button><span className="form-note">Current: {marketPriceFeedInfo(feed).clockLabel}</span></div>
        </form>
        {priceFeed==='massive_delayed'?<div className="settings-body price-setup-note"><p className="form-note">Massive is selected. Enter or update its key in the separate Massive settings section.</p><a className="button secondary" href="#massive-price-setup">Open Massive settings <ArrowRight size={13}/></a></div>:<>
          <div className="settings-body"><strong>Alpaca account and API keys</strong><ol className="price-setup-steps"><li>For free live IEX, a Paper Only account is enough; Alpaca says Paper Only accounts are limited to IEX market data.</li><li>For broad delayed SIP, use an Alpaca account that has SIP historical-data access. Queries ending at least 15 minutes old do not require the paid real-time SIP plan, but Paper Only accounts cannot use SIP.</li><li>Generate the API key ID and secret for that account and enter them below. Folio uses them only for market data and never sends orders.</li></ol><p className="form-note">Enter sensitive keys here, not in chat. Folio stores them privately on this monitor. Saving keys does not mean the source connected successfully.</p><a className="button secondary" href="https://app.alpaca.markets/account/login" target="_blank" rel="noreferrer">Open Alpaca account <ExternalLink size={13}/></a> <a className="text-button" href="https://docs.alpaca.markets/us/docs/paper-trading" target="_blank" rel="noreferrer">Account data limits <ExternalLink size={12}/></a></div>
          <form onSubmit={async e=>{e.preventDefault();if(await save('/api/connections/alpaca',{key_id:key,secret_key:secret},'Keys saved; checking price source')){setKey('');setSecret('');}}}><Label>Alpaca key ID<input type="password" autoComplete="off" required minLength={8} value={key} onChange={e=>setKey(e.target.value)} placeholder={alpacaConfigured?'Enter replacement key ID':'Paste your key ID'}/></Label><Label>Alpaca secret key<input type="password" autoComplete="new-password" required minLength={8} value={secret} onChange={e=>setSecret(e.target.value)} placeholder="Paste your secret key"/></Label><p className="form-note">IEX and live SIP snapshots refresh about every 15 seconds; delayed SIP history refreshes about every minute. Price alerts include the selected provider and timestamp.</p><div className="button-row"><button className="button primary" disabled={busy}>Save Alpaca connection</button><a className="button secondary" href="https://alpaca.markets/learn/register-on-alpaca" target="_blank" rel="noreferrer">Alpaca setup guide <ExternalLink size={13}/></a></div></form>
        </>}
      </div></details>
    </section>;
}
function MarketConnection({configured,snapshotSupported,save,busy}:{configured:boolean;snapshotSupported:boolean;save:(p:string,v:unknown,m?:string)=>Promise<boolean>;busy:boolean}){const [key,setKey]=useState('');return <section id="massive-price-setup" className="panel settings-panel"><div className="panel-heading"><div><h2><Database size={18}/>Massive data</h2><p>{snapshotSupported?'One key supports the optional end-of-day history and headlines, and paid delayed snapshots when you select Massive above.':'One key supports optional end-of-day history and publisher headlines. This monitor has not activated Massive delayed snapshots yet.'}</p></div><Tag tone={configured?'green':'neutral'}>{configured?'Key configured':'Optional'}</Tag></div><form onSubmit={async e=>{e.preventDefault();if(await save('/api/connections/market',{key},'Market-data connection saved'))setKey('');}}><Label>Massive API key<input type="password" autoComplete="off" required minLength={12} value={key} onChange={e=>setKey(e.target.value)} placeholder={configured?'Enter a replacement key':'Paste your Massive key here'}/></Label><p className="form-note">Saved privately on this monitor, outside exports and the source project. Never paste the key into chat. Saving a key does not subscribe to a paid plan.</p><div className="button-row"><button className="button primary" disabled={busy}>Save Massive connection</button><a className="button secondary" href="https://massive.com/pricing" target="_blank" rel="noreferrer">Check current plan details <ExternalLink size={13}/></a></div><p className="form-note">Massive Basic includes end-of-day price history and publisher news. {snapshotSupported?"Folio's Massive price option uses Stocks Starter snapshots delayed by 15 minutes, currently $29/month.":'The delayed-snapshot price option is not active in this monitor yet.'}</p></form></section>;}
