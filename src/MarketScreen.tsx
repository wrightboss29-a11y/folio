import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Bell, Download, Keyboard, Maximize, Monitor, RefreshCw } from 'lucide-react';
import { QuotePreviewTarget } from './CompanyQuotePreview';
import MarketBenchmarkStrip from './MarketBenchmarkStrip';
import { BreadthChip } from './InsightPanels';
import { WatchlistMovers } from './RoundTwoPanels';
import MarketSessionBadge from './MarketSessionBadge';
import TileRow from './TileRow';
import AfterHoursMove from './AfterHoursMove';
import SessionSparkline from './SessionSparkline';
import MarketBreakdown from './MarketBreakdown';
import MostActivePanel from './MostActivePanel';
import { useSessionBars } from './useSessionCharts';
import { dailyBarsCache, intradayBarsCache } from './chartRequests';
import { login, request } from './api';
import type { MarketPriceFeed } from './marketPriceFeed';
import { formatEventDate } from './calendar';
import { isUpcomingCalendarEvent } from './calendarFilters';
import { browserNotificationPermission, deliverDesktopAlerts, desktopNotificationsEnabled, desktopNotificationsSupported, enableDesktopNotifications, enablePreviouslyGrantedNotifications } from './desktopNotifications';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { isFreshQuote, quoteSessionKey } from './marketBreadth';
import { groupSavedArticles } from './marketStoryUtils';
import { marketBenchmarkComparisons } from './marketBenchmarkContext';
import { marketScreenCsv, moversCsv } from './marketScreenExport';
import { copyText } from './clipboard';
import { formatShortDateTime } from './marketTime';
import { DEFAULT_MARKET_MOVER_FILTERS, filterMarketMovers, readMarketMoverFilters, saveMarketMoverFilters } from './marketMoverFilters';
import type { MarketMoverFilters } from './marketMoverFilters';
import MarketHeatmap from './LazyMarketHeatmap';
import SavedArticleReader from './SavedArticleReader';
import type { Bar, EventItem, Instrument, Snapshot } from './types';
import MarketStatusBar from './MarketStatusBar';
import { computeMarketStatus } from './marketStatus';
import { SCREEN_VIEWS, VIEW_FULL, VIEW_KEY, VIEW_LABEL, VIEW_PANELS, WALL_ROTATE_MS, nextWallPage, readView, viewForKey, wallPages, wallRequested } from './marketScreenPrefs';
import type { ScreenView } from './marketScreenPrefs';
import { startVisibleInterval } from './visibleInterval';
import { DATA_MODE_KEY, DATA_MODE_LABEL, browserSaveData, nextDataMode, readDataMode, reducedDataActive, refreshEvery } from './reducedData';
import type { DataMode } from './reducedData';
import { MUTED_KEY, applyMute, readMuted, toggleMuted } from './publisherMute';
import { PINNED_KEY, MAX_PINNED, readPinned, resolvePinned, togglePinned } from './marketPinned';
import { DENSITY_KEY, DENSITY_LABEL, otherDensity, readDensity } from './marketDensity';
import type { Density } from './marketDensity';
import './market-screen.css';
import './market-screen-ui.css';
import './market-density.css';
import './market-pinned.css';
import './notes-polish.css';

const InteractiveProChart = lazy(() => import('./InteractiveProChart'));
const MarketTimeOfDayVolume = lazy(() => import('./MarketTimeOfDayVolume'));
const MarketCapTreemap = lazy(() => import('./MarketCapTreemap'));

type MarketStory = { id: string; title: string; text: string; url: string; source: string; symbol: string; published_at: string; source_date_precision?: 'day' | 'instant' | null; article_text?: string };
type ResearchSnapshot = { market_evidence?: MarketStory[] };
type TickRsiSnapshot = {symbol:string;value:number|null;sample_count:number;timestamp:string|null;age_seconds:number|null;feed:string|null;status:'fresh'|'warming'|'stale'|'unavailable';note:string};
type HourlyMove = { symbol: string; feed: MarketPriceFeed; moves: Record<string, { percent: number; baseline_at: string; observed_at: string }> };

type HourlySnapshot = {items:HourlyMove[]; feed:string; checked_at:string; fresh_quote_count?:number};
type PanelSize = {width:'half'|'full'; height:'auto'|'compact'|'tall'};
const PANEL_ORDER = ['winners','losers','active','breakdown','heatmap','hourly','volume','cap','news','alerts','events'] as const;
type PanelId = typeof PANEL_ORDER[number];
const PANEL_LABEL: Record<PanelId,string> = { winners:'Daily winners', losers:'Daily losers', active:'Most active', breakdown:'Market breakdown', heatmap:'Watchlist heatmap', hourly:'Hourly moves', volume:'Time-of-day volume', cap:'Market-cap treemap', news:'Latest news', alerts:'Alerts', events:'Coming up' };
const LAYOUT_KEY = 'folio-market-screen-layout-v1';
const SIZE_KEY = 'folio-market-screen-sizes-v1';
const VISIBILITY_KEY = 'folio-market-screen-visibility-v1';
const PRESET_KEY = 'folio-market-screen-preset-v1';
type LayoutPresetId = 'default'|'news-first'|'price-first'|'compact'|'custom';
type NamedLayoutPreset = Exclude<LayoutPresetId, 'custom'>;
const LAYOUT_PRESETS: Record<NamedLayoutPreset,{label:string;layout:PanelId[];sizes:Partial<Record<PanelId,PanelSize>>}> = {
  default: { label:'Default', layout:[...PANEL_ORDER], sizes:{volume:{width:'full',height:'auto'},cap:{width:'full',height:'auto'}} },
  'news-first': { label:'News first', layout:['news','hourly','volume','cap','winners','losers','active','breakdown','alerts','events','heatmap'], sizes:{news:{width:'full',height:'tall'},volume:{width:'full',height:'auto'},cap:{width:'full',height:'auto'},heatmap:{width:'full',height:'auto'}} },
  'price-first': { label:'Price first', layout:['hourly','volume','cap','winners','losers','active','breakdown','heatmap','news','alerts','events'], sizes:{hourly:{width:'full',height:'auto'},volume:{width:'full',height:'auto'},cap:{width:'full',height:'auto'},heatmap:{width:'full',height:'auto'}} },
  compact: { label:'Compact', layout:['winners','losers','active','breakdown','hourly','volume','cap','news','alerts','events','heatmap'], sizes:Object.fromEntries(PANEL_ORDER.map(id=>[id,{width:id==='heatmap'||id==='events'||id==='volume'||id==='cap'?'full':'half',height:'compact'}])) as Partial<Record<PanelId,PanelSize>> },
};
function savedPanelSizes(): Partial<Record<PanelId,PanelSize>> {
  try {
    const raw = JSON.parse(localStorage.getItem(SIZE_KEY)||'{}');
    return Object.fromEntries(PANEL_ORDER.flatMap(id=>{
      const size=raw?.[id];
      return size&&['half','full'].includes(size.width)&&['auto','compact','tall'].includes(size.height)?[[id,size]]:[];
    }));
  } catch { return {}; }
}
function savedLayout(): PanelId[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(LAYOUT_KEY) || 'null');
    if (Array.isArray(saved)) {
      const recognized = saved.filter((id): id is PanelId => PANEL_ORDER.includes(id as PanelId));
      return [...new Set(recognized), ...PANEL_ORDER.filter(id => !recognized.includes(id))];
    }
  } catch { /* Use the default layout when storage is unavailable. */ }
  return [...PANEL_ORDER];
}
function savedPanelVisibility(): Record<PanelId,boolean> {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(VISIBILITY_KEY) || 'null');
    if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
      const visibility=Object.fromEntries(PANEL_ORDER.map(id=>[id,(saved as Record<string,unknown>)[id] !== false])) as Record<PanelId,boolean>;
      return Object.values(visibility).some(Boolean)?visibility:Object.fromEntries(PANEL_ORDER.map(id=>[id,true])) as Record<PanelId,boolean>;
    }
  } catch { /* Show all panels when saved visibility is unavailable. */ }
  return Object.fromEntries(PANEL_ORDER.map(id=>[id,true])) as Record<PanelId,boolean>;
}
function savedLayoutPreset(): LayoutPresetId {
  try {
    const saved=localStorage.getItem(PRESET_KEY);
    return saved==='default'||saved==='news-first'||saved==='price-first'||saved==='compact'?saved:'custom';
  } catch { return 'custom'; }
}

export default function MarketScreen() {
  const [layout, setLayout] = useState<PanelId[]>(savedLayout);
  const [sizes, setSizes] = useState(savedPanelSizes);
  const [visiblePanels, setVisiblePanels] = useState<Record<PanelId,boolean>>(savedPanelVisibility);
  const [layoutPreset, setLayoutPreset] = useState<LayoutPresetId>(savedLayoutPreset);
  const [view, setView] = useState<ScreenView>(readView);
  const [wall, setWall] = useState(() => wallRequested(location.search));
  const [wallIndex, setWallIndex] = useState(0);
  const [wallPaused, setWallPaused] = useState(false);
  const [wakeLockOn, setWakeLockOn] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [lastOkAt, setLastOkAt] = useState(Date.now);
  const [moverToolsOpen, setMoverToolsOpen] = useState(false);
  const [newsToolsOpen, setNewsToolsOpen] = useState(false);
  const [alertToolsOpen, setAlertToolsOpen] = useState(false);
  const [eventToolsOpen, setEventToolsOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshRevision, setRefreshRevision] = useState(0);
  const [refreshStatus, setRefreshStatus] = useState('');
  const [clockTime, setClockTime] = useState(()=>Date.now());
  useEffect(()=>{
    const tick=()=>{if(!document.hidden)setClockTime(Date.now());};
    const timer=window.setInterval(tick,15000);
    document.addEventListener('visibilitychange',tick);
    return ()=>{window.clearInterval(timer);document.removeEventListener('visibilitychange',tick);};
  },[]);
  const [editingLayout, setEditingLayout] = useState(false);
  const [dragging, setDragging] = useState<PanelId | null>(null);
  const [layoutMessage, setLayoutMessage] = useState('');
  const [newsScope, setNewsScope] = useState<'all'|'company'|'market'>('all');
  const [newsQuery, setNewsQuery] = useState('');
  const [newsSource, setNewsSource] = useState('');
  const [newsSymbol, setNewsSymbol] = useState('');
  const [newsDays, setNewsDays] = useState<0|1|3|7>(0);
  const [newsOrder, setNewsOrder] = useState<'latest'|'oldest'>('latest');
  const [alertQuery,setAlertQuery]=useState('');
  const [alertSymbol,setAlertSymbol]=useState('');
  const [alertKind,setAlertKind]=useState('');
  const [alertStatus,setAlertStatus]=useState<'active'|'unread'|'read'|'all'>('active');
  const [alertLimit,setAlertLimit]=useState<10|25|50>(25);
  const [alertAction,setAlertAction]=useState<string|null>(null);
  const [alertActionMessage,setAlertActionMessage]=useState('');
  const [eventQuery,setEventQuery]=useState('');
  const [eventSymbol,setEventSymbol]=useState('');
  const [eventSource,setEventSource]=useState('');
  const [eventKind,setEventKind]=useState('');
  const [eventDays,setEventDays]=useState<1|7|30|90>(30);
  const [eventLimit,setEventLimit]=useState<10|20|50>(20);
  const [moverFilters, setMoverFilters] = useState<MarketMoverFilters>(readMarketMoverFilters);
  const [moverFilterNotice, setMoverFilterNotice] = useState('');
  function updateMoverFilters(next: MarketMoverFilters) {
    setMoverFilters(next);
    setMoverFilterNotice(saveMarketMoverFilters(next) ? '' : 'Filters apply for this session; device storage is unavailable.');
  }
  function updateLayout(next: PanelId[]) {
    setLayout(next);
    setLayoutPreset('custom');
    try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(next)); localStorage.setItem(PRESET_KEY,'custom'); }
    catch { setLayoutMessage('Layout changed for this session. Browser storage is unavailable.'); }
  }
  function panelSize(id:PanelId):PanelSize {
    return sizes[id] || {width:id==='heatmap'||id==='events'||id==='volume'||id==='cap'?'full':'half',height:'auto'};
  }
  function updateSizes(next:Partial<Record<PanelId,PanelSize>>) {
    setSizes(next);
    setLayoutPreset('custom');
    try { localStorage.setItem(SIZE_KEY,JSON.stringify(next)); localStorage.setItem(PRESET_KEY,'custom'); }
    catch { setLayoutMessage('Panel size changed for this session. Browser storage is unavailable.'); }
  }
  function updateVisibility(id:PanelId, visible:boolean) {
    const next={...visiblePanels,[id]:visible};
    if(!Object.values(next).some(Boolean)) { setLayoutMessage('Keep at least one panel visible.'); return; }
    setVisiblePanels(next);setLayoutPreset('custom');
    let storageAvailable=true;
    try { localStorage.setItem(VISIBILITY_KEY,JSON.stringify(next));localStorage.setItem(PRESET_KEY,'custom'); }
    catch { storageAvailable=false; }
    setLayoutMessage(`${PANEL_LABEL[id]} ${visible?'shown':'hidden'}.${storageAvailable?'':' Browser storage is unavailable, so this change lasts for this session.'}`);
  }
  function applyLayoutPreset(id:NamedLayoutPreset) {
    const preset=LAYOUT_PRESETS[id];
    const visibility=Object.fromEntries(PANEL_ORDER.map(panel=>[panel,true])) as Record<PanelId,boolean>;
    setLayout([...preset.layout]);setSizes({...preset.sizes});setVisiblePanels(visibility);setLayoutPreset(id);
    try {
      localStorage.setItem(LAYOUT_KEY,JSON.stringify(preset.layout));
      localStorage.setItem(SIZE_KEY,JSON.stringify(preset.sizes));
      localStorage.setItem(VISIBILITY_KEY,JSON.stringify(visibility));
      localStorage.setItem(PRESET_KEY,id);
      setLayoutMessage(`${preset.label} layout applied. All panels are visible.`);
    } catch { setLayoutMessage(`${preset.label} layout applied for this session. Browser storage is unavailable.`); }
  }
  async function refreshSources() {
    setRefreshing(true);setRefreshStatus('');
    try {
      const response=await request<{result?:boolean}>('/api/refresh',{});
      setRefreshStatus(response.result===false?'Another source check is queued.':'Source check requested. New stories appear as the check finishes.');
      setRefreshRevision(value=>value+1);
    } catch(reason){setRefreshStatus((reason as Error).message);}
    finally{setRefreshing(false);}
  }
  const moreRef=useRef<HTMLDetailsElement>(null);
  const [moreOpen,setMoreOpen]=useState(false);
  useEffect(()=>{
    // Escape and a tap outside close the More menu; Escape returns focus to its button.
    const onKey=(event:KeyboardEvent)=>{const more=moreRef.current;if(event.key!=='Escape'||!more?.open)return;more.open=false;more.querySelector('summary')?.focus();};
    const onPointer=(event:Event)=>{const more=moreRef.current;if(more?.open&&!more.contains(event.target as Node))more.open=false;};
    document.addEventListener('keydown',onKey);document.addEventListener('pointerdown',onPointer);
    return()=>{document.removeEventListener('keydown',onKey);document.removeEventListener('pointerdown',onPointer);};
  },[]);
  const moverSearchRef=useRef<HTMLInputElement>(null);
  const newsSearchRef=useRef<HTMLInputElement>(null);
  const viewRef=useRef(view);viewRef.current=view;
  const wallRef=useRef(wall);wallRef.current=wall;
  function chooseView(next:ScreenView) {
    setView(next);
    try { localStorage.setItem(VIEW_KEY,next); } catch { /* The view still applies for this session. */ }
    setLayoutMessage(`${VIEW_LABEL[next]} view.`);
  }
  function setWallMode(on:boolean) {
    setWall(on);setWallIndex(0);setWallPaused(false);
    try { const url=new URL(location.href); if(on)url.searchParams.set('wall','1'); else url.searchParams.delete('wall'); history.replaceState(null,'',url); } catch { /* The address bar is optional. */ }
  }
  async function toggleFullscreen() {
    try { if(document.fullscreenElement)await document.exitFullscreen(); else await document.documentElement.requestFullscreen(); }
    catch { setLayoutMessage('Full screen is not available in this window.'); }
  }
  // Open a tool that lives in a panel the current view hides, then focus it.
  function focusTool(panel:'active'|'news') {
    const current=viewRef.current;
    if(current!=='all'&&!VIEW_PANELS[current].includes(panel==='news'?'news':'winners'))chooseView(panel==='news'?'news':'movers');
    if(panel==='news')setNewsToolsOpen(true); else setMoverToolsOpen(true);
    window.setTimeout(()=>(panel==='news'?newsSearchRef:moverSearchRef).current?.focus(),60);
  }
  useEffect(()=>{
    const onFullscreen=()=>setFullscreen(!!document.fullscreenElement);
    document.addEventListener('fullscreenchange',onFullscreen);
    return()=>document.removeEventListener('fullscreenchange',onFullscreen);
  },[]);
  useEffect(()=>{
    // Wall display: keep the screen awake when the browser allows it (optional; never required).
    if(!wall)return;
    type Lock={release:()=>Promise<void>};
    const api=(navigator as Navigator&{wakeLock?:{request:(type:'screen')=>Promise<Lock>}}).wakeLock;
    let lock:Lock|null=null;let cancelled=false;
    const acquire=async()=>{
      if(!api||document.hidden)return;
      try { const next=await api.request('screen'); if(cancelled){void next.release();return;} lock=next;setWakeLockOn(true); }
      catch { setWakeLockOn(false); }
    };
    void acquire();
    const onVisible=()=>{if(!document.hidden)void acquire();};
    document.addEventListener('visibilitychange',onVisible);
    return()=>{cancelled=true;document.removeEventListener('visibilitychange',onVisible);void lock?.release().catch(()=>{});setWakeLockOn(false);};
  },[wall]);
  useEffect(()=>{
    if(!wall||wallPaused)return;
    return startVisibleInterval(()=>setWallIndex(index=>index+1),WALL_ROTATE_MS);
  },[wall,wallPaused]);
  useEffect(()=>{
    const onKeyDown=(event:KeyboardEvent)=>{
      const target=event.target;
      const typing=target instanceof HTMLElement&&(target.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
      if(event.key==='Escape'){if(wallRef.current&&!shortcutsRef.current&&!document.fullscreenElement&&!document.querySelector('[role="dialog"]'))setWallMode(false);setShowShortcuts(false);return;}
      if(document.querySelector('[role="dialog"]')&&event.key!=='?')return;
      if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();focusTool('news');return;}
      if(typing||event.altKey||event.ctrlKey||event.metaKey||(event.shiftKey&&event.key!=='?'))return;
      const key=event.key.toLowerCase();
      if(event.key==='/'&&!wallRef.current){event.preventDefault();focusTool('active');}
      else if(event.key==='?'){event.preventDefault();setShowShortcuts(value=>!value);}
      else if(key==='r'){event.preventDefault();void refreshSources();}
      else if(key==='w'){event.preventDefault();setWallMode(!wallRef.current);}
      else if(key==='f'){event.preventDefault();void toggleFullscreen();}
      else if(viewForKey(key)&&!wallRef.current){event.preventDefault();chooseView(viewForKey(key)!);}
      else if(wallRef.current&&(event.key==='ArrowRight'||key==='n')){event.preventDefault();setWallIndex(index=>index+1);}
      else if(wallRef.current&&event.key==='ArrowLeft'){event.preventDefault();setWallIndex(index=>index-1);}
      else if(wallRef.current&&event.key===' '&&!(target instanceof HTMLElement&&target.closest('button,a,summary'))){event.preventDefault();setWallPaused(value=>!value);}
    };
    window.addEventListener('keydown',onKeyDown);
    return()=>window.removeEventListener('keydown',onKeyDown);
  },[]);
  function movePanel(id: PanelId, direction: number) {
    const current = layout.indexOf(id);
    const visiblePositions=layout.flatMap((panel,index)=>visiblePanels[panel]?[index]:[]);
    const visibleIndex=visiblePositions.indexOf(current);
    const targetVisibleIndex=visibleIndex+direction;
    if (visibleIndex<0||targetVisibleIndex<0||targetVisibleIndex>=visiblePositions.length) return;
    const next = [...layout];
    const target=visiblePositions[targetVisibleIndex];
    [next[current], next[target]] = [next[target], next[current]];
    updateLayout(next);
    setLayoutMessage(`${PANEL_LABEL[id]} moved to position ${target+1} of ${next.length}.`);
  }
  function dropPanel(target: PanelId) {
    if (!dragging || dragging === target) return;
    const next = layout.filter(id => id !== dragging);
    next.splice(next.indexOf(target), 0, dragging);
    updateLayout(next);
    setLayoutMessage(`${PANEL_LABEL[dragging]} moved before ${PANEL_LABEL[target]}.`);
    setDragging(null);
  }
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const liveStreamActive = Boolean(snapshot?.sources?.some(source => source.id === 'alpaca-stream'
    && source.status === 'ok' && source.last_success
    && Date.now() - Date.parse(source.last_success) < 60000));
  const [market, setMarket] = useState<MarketStory[]>([]);
  const [hourly, setHourly] = useState<HourlySnapshot|null>(null);
  const [hourlyError, setHourlyError] = useState('');

  const [showNotifications,setShowNotifications]=useState(false);
  const [showShortcuts,setShowShortcuts]=useState(false);
  const shortcutsRef=useRef(false);shortcutsRef.current=showShortcuts;
  const [chart,setChart]=useState<{symbol:string;bars:Bar[];intraday:Bar[];partial:boolean}|null>(null);
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null);
  const [chartRetry, setChartRetry] = useState(0);
  const [tickRsi,setTickRsi]=useState<TickRsiSnapshot|null>(null);
  const [error, setError] = useState('');
  const [newsError, setNewsError] = useState('');
  const [notificationMessage, setNotificationMessage] = useState('');
  const [notificationsOn, setNotificationsOn] = useState(desktopNotificationsEnabled);
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'dark');
  const [dataMode, setDataMode] = useState<DataMode>(readDataMode);
  const reduced = reducedDataActive(dataMode, browserSaveData());
  const [mutedPublishers, setMutedPublishers] = useState<string[]>(readMuted);
  function toggleMute(name: string) {
    const next = toggleMuted(mutedPublishers, name);
    setMutedPublishers(next);
    try { localStorage.setItem(MUTED_KEY, JSON.stringify(next)); } catch { /* The mute still applies for this session. */ }
  }
  const [copyNote, setCopyNote] = useState<{id:string;text:string}|null>(null);
  const [pinned, setPinned] = useState<string[]>(readPinned);
  function togglePin(symbol: string) {
    const next = togglePinned(pinned, symbol);
    setPinned(next);
    try { localStorage.setItem(PINNED_KEY, JSON.stringify(next)); } catch { /* The pins still apply for this session. */ }
  }
  const [density, setDensity] = useState<Density>(readDensity);
  function toggleDensity() {
    const next = otherDensity(density);
    setDensity(next);
    try { localStorage.setItem(DENSITY_KEY, next); } catch { /* The choice still applies for this session. */ }
  }
  function cycleDataMode() {
    const next = nextDataMode(dataMode);
    setDataMode(next);
    try { localStorage.setItem(DATA_MODE_KEY, next); } catch { /* The choice still applies for this session. */ }
  }
  const [monitorOutdated,setMonitorOutdated]=useState(false);

  useEffect(()=>{let active=true;request<{ok?:boolean;api_revision?:number}>('/api/health')
    .then(health=>{if(active)setMonitorOutdated(health.ok===true&&(health.api_revision||0)<2);})
    .catch(()=>{});return()=>{active=false;};},[]);

  useEffect(() => {
    if (!selectedSymbol) return;
    const dismiss = (event: KeyboardEvent) => { if (event.key === 'Escape') setSelectedSymbol(null); };
    window.addEventListener('keydown', dismiss);
    return () => window.removeEventListener('keydown', dismiss);
  }, [selectedSymbol]);

  const chartFeed=snapshot?.settings.alpaca_price_feed;
  useEffect(()=>{
    if(!selectedSymbol){setTickRsi(null);return;}
    let active=true;
    const symbol=encodeURIComponent(selectedSymbol);
    const load=()=>void request<TickRsiSnapshot>('/api/market-screen/tick-rsi?symbol='+symbol)
      .then(value=>{if(active)setTickRsi(value);})
      .catch(()=>{if(active)setTickRsi({symbol:selectedSymbol,value:null,sample_count:0,timestamp:null,age_seconds:null,feed:null,status:'unavailable',note:'Trade-sampled RSI could not be loaded.'});});
    load();
    const timer=window.setInterval(()=>{if(!document.hidden)load();},15000);
    // Polling pauses while the tab is hidden; refresh as soon as it is shown again instead of after the next tick.
    const onVisible=()=>{if(!document.hidden)load();};
    document.addEventListener('visibilitychange',onVisible);
    return ()=>{active=false;window.clearInterval(timer);document.removeEventListener('visibilitychange',onVisible);};
  },[selectedSymbol]);
  useEffect(()=>{
    if(!selectedSymbol)return;
    let active=true;
    const load=(force=false)=>void Promise.allSettled([
      dailyBarsCache.get(selectedSymbol,force),
      intradayBarsCache.get(selectedSymbol,force),
    ]).then(([daily,intraday])=>{
      if(active)setChart(previous=>({
        symbol:selectedSymbol,
        bars:daily.status==='fulfilled'?daily.value.bars:previous?.symbol===selectedSymbol?previous.bars:[],
        intraday:intraday.status==='fulfilled'?intraday.value.bars:previous?.symbol===selectedSymbol?previous.intraday:[],
        partial:daily.status==='rejected'||intraday.status==='rejected',
      }));
    });
    load(chartRetry>0);
    const timer=window.setInterval(()=>{if(!document.hidden)load(true);},refreshEvery(60000,reduced));
    const onVisible=()=>{if(!document.hidden)load(true);};
    document.addEventListener('visibilitychange',onVisible);
    return ()=>{active=false;window.clearInterval(timer);document.removeEventListener('visibilitychange',onVisible);};
  },[selectedSymbol,chartFeed,chartRetry,reduced]);

  useEffect(() => {
    let active = true;
    let snapshotBusy = false;
    let researchBusy = false;
    let movesBusy = false;
    enablePreviouslyGrantedNotifications();
    setNotificationsOn(desktopNotificationsEnabled());
    const refresh = async () => {
      if (snapshotBusy) return;
      snapshotBusy = true;
      try {
        let next: Snapshot;
        try { next = await request<Snapshot>('/api/state'); }
        catch { await login(); next = await request<Snapshot>('/api/state'); }
        if (active) { setSnapshot(next); setError(''); setLastOkAt(Date.now()); deliverDesktopAlerts(next.alerts, next.settings); }
      } catch {
        if (active) setError('Connection interrupted. Showing the last saved data.');
      } finally { snapshotBusy = false; }
    };
    const refreshNews = async () => {
      if (researchBusy) return;
      researchBusy = true;
      try {
        const next = await request<ResearchSnapshot>('/api/market-screen/news');
        if (active) { setMarket(next.market_evidence || []); setNewsError(''); }
      } catch { if (active) setNewsError('Market news could not refresh.'); }
      finally { researchBusy = false; }
    };
    const refreshMoves = async () => {
      if (movesBusy) return;
      movesBusy = true;
      try {
        const next = await request<HourlySnapshot>('/api/market-screen/moves');
        if (active) { setHourly(next); setHourlyError(''); }
      } catch { if (active) { setHourlyError('Hourly moves could not refresh. Any recent readings remain timestamped below.'); } }
      finally { movesBusy = false; }
    };
    const refreshVisible=()=>void refresh().then(()=>{if(active&&!document.hidden){void refreshNews();void refreshMoves();}});
    refreshVisible();
    const timer = window.setInterval(() => { if(!document.hidden||desktopNotificationsEnabled()) void refresh(); }, liveStreamActive ? 3000 : refreshEvery(10000,reduced));
    const newsTimer = window.setInterval(() => { if(!document.hidden)void refreshNews(); }, refreshEvery(45000,reduced));
    const movesTimer = window.setInterval(() => { if(!document.hidden)void refreshMoves(); }, refreshEvery(45000,reduced));
    const followup = refreshRevision?window.setTimeout(refreshVisible,4000):0;
    const onVisible=()=>{if(!document.hidden)refreshVisible();};
    document.addEventListener('visibilitychange',onVisible);
    return () => {
      active = false; clearInterval(timer); clearInterval(newsTimer); clearInterval(movesTimer); clearTimeout(followup);
      document.removeEventListener('visibilitychange',onVisible);
    };
  }, [refreshRevision, reduced, liveStreamActive]);

  const moverUniverse=useMemo(()=>{
    const prices=(snapshot?.instruments||[]).filter(item=>item.verified&&item.status==='watching'&&(item.quote||item.market_quote));
    const latest=prices.map(item=>quoteSessionKey(item.market_quote?.timestamp||item.quote?.date||'')).sort().at(-1);
    const ranked=prices.filter(item=>quoteSessionKey(item.market_quote?.timestamp||item.quote?.date||'')===latest&&Number.isFinite(item.indicators.daily_pct));
    return {prices,latest,ranked,older:prices.filter(item=>quoteSessionKey(item.market_quote?.timestamp||item.quote?.date||'')!==latest).length};
  },[snapshot?.instruments]);
  const moverGroups=useMemo(()=>[...new Set((snapshot?.instruments||[]).filter(item=>item.verified&&item.status==='watching').flatMap(item=>item.groups))].sort(),[snapshot?.instruments]);
  const selectedFeed=snapshot?.settings.alpaca_price_feed||'iex';
  const effectiveMoverFilters=moverFilters.group&&!moverGroups.includes(moverFilters.group)?{...moverFilters,group:''}:moverFilters;
  const winners=useMemo(()=>filterMarketMovers(moverUniverse.ranked.filter(item=>(item.indicators.daily_pct||0)>0),effectiveMoverFilters,snapshot?.settings.timezone||'America/New_York',Date.now(),selectedFeed),[moverUniverse.ranked,effectiveMoverFilters,snapshot?.settings.timezone,selectedFeed,clockTime]);
  const losers=useMemo(()=>filterMarketMovers(moverUniverse.ranked.filter(item=>(item.indicators.daily_pct||0)<0),effectiveMoverFilters,snapshot?.settings.timezone||'America/New_York',Date.now(),selectedFeed),[moverUniverse.ranked,effectiveMoverFilters,snapshot?.settings.timezone,selectedFeed,clockTime]);
  const chartSymbols=useMemo(()=>{
    if(!snapshot)return '';
    const pinnedTracked=resolvePinned(pinned,snapshot.instruments).shown.map(item=>item.symbol);
    return [...new Set([...winners,...losers].map(item=>item.symbol).concat((snapshot.market_benchmarks||[]).map(item=>item.symbol),pinnedTracked))].sort().join(',');
  },[winners,losers,snapshot,pinned]);
  // Shared cache: one request per ticker however many panels show it, refreshed each minute.
  const sessionBars=useSessionBars(chartSymbols?chartSymbols.split(','):[],{feed:selectedFeed,refreshToken:refreshRevision});

  const marketStatus=useMemo(()=>{
    // One quote per symbol: a tracked company's own saved quote wins over the service's reference reading.
    const quotes=new Map<string,{timestamp:string|null;feed?:MarketPriceFeed|null;fresh?:boolean|null}>();
    for(const item of snapshot?.market_benchmarks||[])quotes.set(item.symbol,item);
    for(const item of snapshot?.sector_benchmarks||[])quotes.set(item.symbol,item);
    for(const item of snapshot?.instruments||[])if(item.market_quote)quotes.set(item.symbol,item.market_quote);
    return computeMarketStatus([...quotes.values()],selectedFeed,snapshot?.settings.timezone||'America/New_York');
  },[snapshot,selectedFeed]);

  const scopedNews = useMemo(() => {
    const company = (snapshot?.events || []).filter(event => !event.occurs_at && ['company','news'].includes(event.kind))
      .map(event => ({...event, origin: 'company' as const, text: event.summary || ''}));
    const topics = market.map(event => ({...event, origin: 'market' as const}));
    const sorted=[...company,...topics].filter(item=>Number.isFinite(Date.parse(item.published_at)))
      .sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
    return {all:groupSavedArticles(sorted),company:groupSavedArticles(sorted.filter(item=>item.origin==='company')),market:groupSavedArticles(sorted.filter(item=>item.origin==='market'))};
  }, [snapshot?.events, market]);
  const news=scopedNews.all;
  if (!snapshot) return <main className="market-screen" aria-busy={!error}>
    <header className="market-screen-header"><div><span>FOLIO</span><h1>Market screen</h1></div></header>
    {error
      ? <section className="ms-empty" role="alert"><h2>Could not connect to your monitor</h2><p>Open Folio to sign in or check the monitor connection, then try again. No prices are shown until it answers.</p><div><button type="button" onClick={()=>setRefreshRevision(value=>value+1)}>Try again</button><a href="/?view=overview">Open Folio</a></div></section>
      : <><p role="status" className="ms-connecting">Connecting to your monitor…</p><div className="ms-skeleton" aria-hidden="true"><i/><i/><i/><i/><i/><i/></div></>}
  </main>;

  const latestSession = moverUniverse.latest;
  const ranked = moverUniverse.ranked;
  const freshMoverCount=ranked.filter(item=>item.market_quote&&item.market_quote.feed===selectedFeed&&isFreshQuote(item.market_quote,snapshot.settings.timezone)).length;
  const alerts = snapshot.alerts.filter(item => !item.read_at && (!item.snoozed_until || Date.parse(item.snoozed_until) <= Date.now()));
  async function markAlertRead(id:string) {
    setAlertAction(id);
    setAlertActionMessage('');
    try {
      await request('/api/alerts/action',{id,action:'read'});
      setSnapshot(current=>current&&({...current,alerts:current.alerts.map(alert=>
        alert.id===id?{...alert,read_at:new Date().toISOString()}:alert)}));
      setRefreshRevision(value=>value+1);
    } catch (reason) {
      setAlertActionMessage((reason as Error).message);
    } finally {
      setAlertAction(null);
    }
  }
  const alertRows=snapshot.alerts.filter(item=>{
    const snoozed=!!item.snoozed_until&&Date.parse(item.snoozed_until)>Date.now();
    if(alertStatus==='all')return true;
    if(alertStatus==='read')return !!item.read_at;
    return !item.read_at&&(alertStatus==='unread'||!snoozed);
  });
  const alertSymbols=[...new Set(alertRows.map(item=>item.symbol).filter(Boolean))].sort();
  const alertKinds=[...new Set(alertRows.map(item=>item.kind).filter(Boolean))].sort();
  const filteredAlerts=alertRows.filter(item=>(!alertSymbol||item.symbol===alertSymbol)&&(!alertKind||item.kind===alertKind)&&(!alertQuery||`${item.symbol} ${item.title} ${item.body}`.toLocaleLowerCase().includes(alertQuery.trim().toLocaleLowerCase())));
  const eventCutoff=Date.now()+eventDays*24*60*60*1000;
  const eventKinds=[...new Set(snapshot.events.filter(event=>isUpcomingCalendarEvent(event,new Date(),snapshot.settings.timezone)).map(event=>event.kind).filter(Boolean))].sort();
  const eventSymbols=[...new Set(snapshot.events.filter(event=>isUpcomingCalendarEvent(event,new Date(),snapshot.settings.timezone)).map(event=>event.symbol).filter(Boolean))].sort();
  const eventSources=[...new Set(snapshot.events.filter(event=>isUpcomingCalendarEvent(event,new Date(),snapshot.settings.timezone)).map(event=>event.source).filter(Boolean))].sort();
  const matchingEvents = snapshot.events.filter(event => isUpcomingCalendarEvent(event, new Date(), snapshot.settings.timezone)
      &&Date.parse(event.occurs_at||'')<=eventCutoff&&(!eventKind||event.kind===eventKind)
      &&(!eventSymbol||event.symbol===eventSymbol)&&(!eventSource||event.source===eventSource)
      &&(!eventQuery||`${event.symbol} ${event.title} ${event.summary}`.toLocaleLowerCase().includes(eventQuery.trim().toLocaleLowerCase())))
    .sort((a,b) => Date.parse(a.occurs_at!) - Date.parse(b.occurs_at!));
  const events=matchingEvents.slice(0,eventLimit);
  const time = (stamp: string, precision?: string | null) => precision==='day' && Number.isFinite(Date.parse(stamp)) ? new Date(stamp).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric'})+' · date only' : formatShortDateTime(stamp, snapshot.settings.timezone);
  const showArticle = (item: typeof news[number]) => <><SavedArticleReader id={item.id} origin={item.origin} source={item.source || ''} excerpt={item.text} title={item.title} url={item.url}
    feedTextAvailable={!!item.article_text} jobs={[]} aiReady={snapshot.article_ai_ready ?? snapshot.local_ai_runtime?.status === 'ready'} onRefresh={() => {}}/>{item.alternate_records.length>0&&<details><summary>Other saved copies · {item.alternate_records.length}</summary><p>These records share the source link; saved text and reviews may differ.</p>{item.alternate_records.map(record=><div key={record.origin+':'+record.id}><strong>{record.source||'Saved source'}</strong>{record.symbol&&<small> · {record.symbol}</small>}<SavedArticleReader id={record.id} origin={record.origin} source={record.source||''} excerpt={record.text} title={record.title} url={record.url} feedTextAvailable={!!record.article_text} jobs={[]} aiReady={snapshot.article_ai_ready ?? snapshot.local_ai_runtime?.status === 'ready'} onRefresh={() => {}}/></div>)}</details>}</>;
  const allNewsPool = newsScope==='all'?news:scopedNews[newsScope];
  const {kept:newsPool,hidden:mutedHidden} = applyMute(allNewsPool,mutedPublishers);
  const mutablePublishers=[...new Set(allNewsPool.map(item=>item.source).filter(name=>name&&!mutedPublishers.some(muted=>muted.toLocaleLowerCase()===name.toLocaleLowerCase())))].sort((a,b)=>a.localeCompare(b));
  const newsSources=[...new Set(newsPool.map(item=>item.source).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
  const newsSymbols=[...new Set(newsPool.flatMap(item=>item.linkedSymbols.split(',').map(symbol=>symbol.trim()).filter(Boolean)))].sort();
  const newsCutoff=newsDays?Date.now()-newsDays*24*60*60*1000:0;
  const filteredNews = newsPool.filter(item => [item.title,item.text,item.source,item.linkedSymbols].join(' ').toLocaleLowerCase().includes(newsQuery.trim().toLocaleLowerCase())
      &&(!newsSource||item.source===newsSource)&&(!newsSymbol||item.linkedSymbols.split(',').map(symbol=>symbol.trim()).includes(newsSymbol))
      &&(!newsCutoff||Date.parse(item.published_at)>=newsCutoff))
    .sort((a,b)=>newsOrder==='latest'?Date.parse(b.published_at)-Date.parse(a.published_at):Date.parse(a.published_at)-Date.parse(b.published_at));
  const selected = snapshot.instruments.find(item => item.symbol === selectedSymbol);
  const relativeMoves=selected?.market_quote?marketBenchmarkComparisons(selected.market_quote,snapshot.market_benchmarks||[],snapshot.settings.timezone):[];
  const percent = (value?:number|null) => { if (value == null || !Number.isFinite(value)) return '—'; const rounded = Math.round(value * 100) / 100 + 0; return `${rounded > 0 ? '+' : ''}${rounded.toFixed(2)}%`; }; // a move that rounds to 0.00 is shown unsigned, like the sector breakdown
  const price = (item:Instrument) => item.market_quote?.close ?? item.quote?.close;
  const priceButton = (item:Instrument) => {
    const quote=item.market_quote;
    const older=quote && (quote.feed!==selectedFeed || !isFreshQuote(quote,snapshot.settings.timezone));
    return <QuotePreviewTarget key={item.symbol} instrument={item} className={item.indicators.daily_pct == null ? '' : item.indicators.daily_pct >= 0 ? 'up' : 'down'}
      title={`${item.name} · ${item.groups.join(', ')} · ${quote ? marketPriceFeedInfo(quote.feed).clockLabel : 'Daily close'}${older ? ' · older snapshot' : ''}`}
      onOpen={setSelectedSymbol}>
      <strong>{item.symbol}</strong><SessionSparkline symbol={item.symbol} bars={!quote||quote.feed===selectedFeed?sessionBars.barsFor(item.symbol):[]} status={sessionBars.statusFor(item.symbol)} session={quoteSessionKey(quote?.timestamp||item.quote?.date||'')}/><span>{price(item)==null?'—':`$${price(item)!.toFixed(2)}`}</span><b>{percent(item.indicators.daily_pct)}</b>
      {(older||!quote)&&<small>{quote ? `${marketPriceFeedInfo(quote.feed).clockLabel} · ${time(quote.timestamp)} · older snapshot` : `Daily close · ${item.quote?.date}`}</small>}
    </QuotePreviewTarget>;
  };
  // Compare lines draw only saved daily bars: the sector funds, and market references that are also on the tracked list.
  const trackedSymbols=new Set(snapshot.instruments.map(item=>item.symbol));
  const compareChoices=[...new Set([...(snapshot.sector_benchmarks||[]).map(item=>item.symbol),...(snapshot.market_benchmarks||[]).map(item=>item.symbol).filter(symbol=>trackedSymbols.has(symbol))])].sort();
  const loadCompareBars=(symbol:string)=>dailyBarsCache.get(symbol).then(result=>result.bars);
  const pinnedItems=resolvePinned(pinned,snapshot.instruments);
  const pinnable=snapshot.instruments.filter(item=>item.verified&&item.status==='watching'&&!pinned.includes(item.symbol.toUpperCase())).sort((a,b)=>a.symbol.localeCompare(b.symbol));
  const hourlyFeed=selectedFeed;
  // Hourly moves and the main snapshot are fetched separately.
  const hourlyAge=hourly?Date.now()-Date.parse(hourly.checked_at):NaN;
  const currentHourly=hourly?.feed===hourlyFeed&&Number.isFinite(hourlyAge)&&hourlyAge>=0&&hourlyAge<120000?hourly:null;
  const hourlyRows=(currentHourly?.items||[]).filter(row=>row.feed===hourlyFeed);
  const counts=(hours:string)=>hourlyRows.filter(row=>row.moves[hours]).length;
  const hourlyList = (hours:string) => hourlyRows.flatMap(row => row.moves[hours] ? [{...row, move:row.moves[hours]}] : [])
    .sort((a,b) => Math.abs(b.move.percent)-Math.abs(a.move.percent)).slice(0,8);
  async function copyMovers(id:'winners'|'losers',list:Instrument[]) {
    const ok=await copyText(moversCsv(list,PANEL_LABEL[id],latestSession,snapshot!.server_time||new Date().toISOString()));
    setCopyNote({id,text:ok?`${list.length} rows copied as CSV.`:'The browser blocked copying. Use Export CSV under More instead.'});
  }
  const exportCsv = () => {
    const url=URL.createObjectURL(new Blob([marketScreenCsv(snapshot,hourlyRows)],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download=`folio-market-${(snapshot.server_time||new Date().toISOString()).slice(0,10)}.csv`;link.click();
    window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  };

  const hasPanel:Record<PanelId,boolean>={breakdown:true,winners:winners.length>0,losers:losers.length>0,active:true,hourly:hourlyRows.length>0,news:filteredNews.length>0,alerts:filteredAlerts.length>0,events:events.length>0,heatmap:snapshot.instruments.length>0,volume:true,cap:snapshot.instruments.length>0};
  const pages=wallPages(hasPanel) as PanelId[][];
  const wallAt=nextWallPage(wallIndex,pages.length,0);
  const activeIds:PanelId[]=wall?pages[wallAt]:view==='all'?layout.filter(id=>visiblePanels[id]):[...VIEW_PANELS[view]] as PanelId[];
  const arranging=editingLayout&&view==='all'&&!wall;
  const activeFilterCount=(Object.keys(DEFAULT_MARKET_MOVER_FILTERS) as (keyof MarketMoverFilters)[]).filter(key=>moverFilters[key]!==DEFAULT_MARKET_MOVER_FILTERS[key]).length;
  const filterNote=(count:number)=>count?` · ${count} on`:'';
  const newsFilterCount=[newsQuery.trim(),newsScope!=='all',newsSource,newsSymbol,newsDays,newsOrder!=='latest',mutedPublishers.length].filter(Boolean).length;
  const alertFilterCount=[alertQuery.trim(),alertSymbol,alertKind,alertStatus!=='active',alertLimit!==25].filter(Boolean).length;
  const eventFilterCount=[eventQuery.trim(),eventSymbol,eventSource,eventKind,eventDays!==30,eventLimit!==20].filter(Boolean).length;
  const wallLabels=pages[wallAt].map(id=>PANEL_LABEL[id]).join(' and ');
  return <main className={`market-screen${wall?' ms-wall':''}`} data-view={wall?'wall':view} data-density={wall?'comfortable':density}>
    {monitorOutdated&&<section className="market-screen-prices" role="status"><strong>Background monitor update needed</strong><p>The connected monitor is older than this screen. Recent trade RSI and other new features need the current monitor to be safely reopened.</p></section>}
    {wall?<header className="market-screen-header ms-wall-header">
      <div><span>FOLIO</span><h1>Market screen</h1></div>
      <div className="ms-wall-controls" role="group" aria-label="Wall display controls">
        <span>{wallLabels} · page {wallAt+1} of {pages.length}{pages.length>1?(wallPaused?' · paused':` · changes every ${WALL_ROTATE_MS/1000} s`):''}{wakeLockOn?' · screen kept awake':''}</span>
        {pages.length>1&&<><button type="button" onClick={()=>setWallIndex(index=>index-1)} aria-label="Previous page">←</button><button type="button" aria-pressed={wallPaused} onClick={()=>setWallPaused(value=>!value)}>{wallPaused?'Resume':'Pause'}</button><button type="button" onClick={()=>setWallIndex(index=>index+1)} aria-label="Next page">→</button></>}
        <button type="button" onClick={()=>setWallMode(false)}>Exit wall display</button>
      </div>
    </header>:<header className="market-screen-header">
      <div><span>FOLIO</span><h1>Market screen</h1><p>Times in {snapshot.settings.timezone.replace('_',' ')}</p><BreadthChip/><MarketSessionBadge marketSession={snapshot.market_session}/></div>
      <div className="ms-views" role="group" aria-label="Screen view">{SCREEN_VIEWS.map(id=><button type="button" key={id} aria-pressed={view===id} onClick={()=>chooseView(id)}>{VIEW_LABEL[id]}</button>)}</div>
      <nav aria-label="Screen actions"><a href="/?view=overview">Open Folio</a>
        <button type="button" onClick={()=>setWallMode(true)} title="Large type, panels rotate, no controls (W)"><Monitor size={16}/>Wall display</button>
        <button type="button" aria-pressed={fullscreen} onClick={()=>void toggleFullscreen()} title="Full screen (F)"><Maximize size={16}/>{fullscreen?'Exit full screen':'Full screen'}</button>
        <button type="button" aria-expanded={showNotifications} aria-label={`Notifications, ${alerts.length} unread`} onClick={()=>setShowNotifications(value=>!value)}><Bell size={16}/> {alerts.length}</button>
        <button type="button" aria-expanded={showShortcuts} onClick={()=>setShowShortcuts(value=>!value)} title="Keyboard shortcuts (?)"><Keyboard size={16}/>Shortcuts</button>
        <details className="ms-more" ref={moreRef} onToggle={event=>setMoreOpen(event.currentTarget.open)}><summary aria-expanded={moreOpen}>More</summary><div>
          <button type="button" onClick={exportCsv} title="Save your tracked prices, daily changes, hourly moves, and benchmarks as a CSV file"><Download size={16}/>Export CSV</button>
          {view==='all'&&<button type="button" aria-pressed={editingLayout} onClick={() => setEditingLayout(!editingLayout)}>{editingLayout ? 'Done arranging' : 'Arrange panels'}</button>}
          {arranging && <button type="button" onClick={() => applyLayoutPreset('default')}>Reset layout</button>}
          <button type="button" onClick={() => { const next = theme === 'dark' ? 'light' : 'dark'; localStorage.setItem('folio-theme', next); document.documentElement.dataset.theme = next; setTheme(next); }}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</button>
          <button type="button" aria-pressed={density==='compact'} onClick={toggleDensity} title="Compact fits more rows on screen. Saved on this device.">Spacing: {DENSITY_LABEL[density]}</button>
          <button type="button" onClick={cycleDataMode} title="Reduced mode checks prices, news and charts a third as often. Automatic follows your browser's Save-Data setting when it has one.">Data use: {DATA_MODE_LABEL[dataMode]}{dataMode==='auto'&&reduced?' (reduced)':''}</button>
          {(!notificationsOn || browserNotificationPermission()==='denied' || browserNotificationPermission()==='default') && <button type="button" onClick={() => void enableDesktopNotifications().then(() => { setNotificationsOn(true); setNotificationMessage('Notifications enabled on this device.'); }).catch(reason => setNotificationMessage(reason instanceof Error ? reason.message : 'Notifications unavailable.'))}>Enable notifications</button>}
          {!desktopNotificationsSupported() && <small>System notifications are unavailable in this window.</small>}
        </div></details>
      </nav>
    </header>}
    <MarketStatusBar status={marketStatus} feed={selectedFeed} timeZone={snapshot.settings.timezone} monitorAt={lastOkAt} connectionLost={!!error} onConnect={()=>window.location.assign('/?view=settings')}/>
    {!wall&&<WatchlistMovers/>}
    {showNotifications&&!wall&&<section className="market-screen-box market-notification-panel" aria-label="New notifications">
      <header><h2>Notifications</h2><a href="/?view=alerts">Open inbox</a></header>
      {alertActionMessage&&<p role="status">{alertActionMessage}</p>}
      {alerts.slice(0,5).map(alert=><article key={alert.id}><small>{time(alert.created_at)} · {alert.symbol}</small><h3>{alert.title}</h3><button type="button" className="text-button" disabled={alertAction!==null} onClick={()=>void markAlertRead(alert.id)}>Mark read</button></article>)}
      {!alerts.length&&<p>No new notifications.</p>}
      <small>{notificationsOn?'System notifications enabled on this device.':'Enable notifications to send alerts to this device’s notification center.'}</small>
    </section>}
    {showShortcuts&&<section className="market-shortcuts" role="dialog" aria-label="Market screen keyboard shortcuts">
      <header><h2>Keyboard shortcuts</h2><button type="button" autoFocus onClick={()=>setShowShortcuts(false)}>Close</button></header>
      <dl><div><dt><kbd>1</kbd>–<kbd>4</kbd></dt><dd>Overview, Movers, News, All panels</dd></div><div><dt><kbd>W</kbd></dt><dd>Wall display on or off</dd></div><div><dt><kbd>F</kbd></dt><dd>Full screen on or off</dd></div><div><dt><kbd>/</kbd></dt><dd>Search daily movers</dd></div><div><dt><kbd>Ctrl</kbd> or <kbd>⌘</kbd> + <kbd>K</kbd></dt><dd>Search latest news</dd></div><div><dt><kbd>R</kbd></dt><dd>Check news sources</dd></div><div><dt><kbd>←</kbd> <kbd>→</kbd> <kbd>Space</kbd></dt><dd>Wall display: page, pause</dd></div><div><dt><kbd>?</kbd></dt><dd>Open or close this guide</dd></div><div><dt><kbd>Esc</kbd></dt><dd>Close this guide or company details; leave wall display</dd></div></dl>
    </section>}
    {!!snapshot.market_benchmarks?.length&&<MarketBenchmarkStrip quietSource quotes={snapshot.market_benchmarks} timezone={snapshot.settings.timezone} selectedFeed={selectedFeed} onConnect={()=>window.location.assign('/?view=settings')}/>}
    {(error || newsError || notificationMessage) && <p role="status">{[error,newsError,notificationMessage].filter(Boolean).join(' ')}</p>}
    {!wall&&view!=='news'&&<details className="market-mover-toolbar" open={moverToolsOpen} onToggle={event=>setMoverToolsOpen(event.currentTarget.open)}>
      <summary><span>Focus daily movers{filterNote(activeFilterCount)}</span><small>{ranked.length} confirmed names with a comparable session change · {freshMoverCount} fresh quotes</small></summary>
      <div className="market-mover-filter-grid">
        <label>Find a company<input ref={moverSearchRef} type="search" value={moverFilters.query} onChange={event=>updateMoverFilters({...moverFilters,query:event.target.value})} placeholder="Ticker or company"/></label>
        <label>Tracked group<select value={moverGroups.includes(moverFilters.group)?moverFilters.group:''} onChange={event=>updateMoverFilters({...moverFilters,group:event.target.value})}><option value="">All groups</option>{moverGroups.map(group=><option key={group} value={group}>{group}</option>)}</select></label>
        <label>Minimum move<select value={moverFilters.minMove} onChange={event=>updateMoverFilters({...moverFilters,minMove:Number(event.target.value) as MarketMoverFilters['minMove']})}><option value="0">Any move</option><option value="1">At least 1%</option><option value="2">At least 2%</option><option value="5">At least 5%</option></select></label>
        <label>Price coverage<select value={moverFilters.quoteMode} onChange={event=>updateMoverFilters({...moverFilters,quoteMode:event.target.value as MarketMoverFilters['quoteMode']})}><option value="all">All saved readings</option><option value="fresh">Fresh selected-feed quotes</option><option value="close">Daily closes only</option></select></label>
        <label>Order<select value={moverFilters.sort} onChange={event=>updateMoverFilters({...moverFilters,sort:event.target.value as MarketMoverFilters['sort']})}><option value="largest">Largest moves first</option><option value="smallest">Smallest moves first</option><option value="ticker">Ticker A–Z</option></select></label>
        <label>Rows per list<select value={moverFilters.limit} onChange={event=>updateMoverFilters({...moverFilters,limit:Number(event.target.value) as MarketMoverFilters['limit']})}><option value="4">4</option><option value="8">8</option><option value="10">10</option></select></label>
      </div>
      <button type="button" className="ms-reset" onClick={()=>updateMoverFilters({...DEFAULT_MARKET_MOVER_FILTERS})}>Reset filters</button>
      {moverFilterNotice&&<p role="status">{moverFilterNotice}</p>}
    </details>}
    {!wall&&view!=='news'&&<details className="ms-pinned market-screen-prices" open={pinned.length>0||undefined}>
      <summary>Pinned tickers · {pinned.length} of {MAX_PINNED}</summary>
      {pinnedItems.shown.length>0&&<TileRow>{pinnedItems.shown.map(priceButton)}</TileRow>}
      <div className="ms-pinned-edit">
        <label>Pin a tracked company<select value="" onChange={event=>{if(event.target.value)togglePin(event.target.value);}} disabled={pinned.length>=MAX_PINNED}><option value="">Choose a ticker…</option>{pinnable.map(item=><option key={item.symbol} value={item.symbol}>{item.symbol} · {item.name}</option>)}</select></label>
        {pinned.map(symbol=><button type="button" key={symbol} className="ms-pin-chip" onClick={()=>togglePin(symbol)} aria-label={`Unpin ${symbol}`}>{symbol} ×</button>)}
      </div>
      {pinnedItems.missing.length>0&&<small>{pinnedItems.missing.join(', ')} {pinnedItems.missing.length===1?'is':'are'} no longer on your tracked list, so nothing is shown for {pinnedItems.missing.length===1?'it':'them'}.</small>}
      <small>Pins are kept on this device only. Prices are the saved readings shown elsewhere on this screen.</small>
    </details>}
    {arranging && <><p className="market-layout-instructions">Drag or move panels, choose a layout, and show only the panels you use. Your layout is saved on this device.</p>
      <section className="market-layout-manager" aria-label="Market screen layout options">
        <label className="market-layout-preset">Layout preset<select aria-label="Market screen layout preset" value={layoutPreset} onChange={event=>{const value=event.target.value as LayoutPresetId;if(value!=='custom')applyLayoutPreset(value);}}>
          <option value="custom" disabled>Custom layout</option>{Object.entries(LAYOUT_PRESETS).map(([id,preset])=><option value={id} key={id}>{preset.label}</option>)}
        </select></label>
        <fieldset className="market-layout-visibility"><legend>Visible panels</legend>{PANEL_ORDER.map(id=><label key={id}>
          <input type="checkbox" checked={visiblePanels[id]} disabled={visiblePanels[id]&&Object.values(visiblePanels).filter(Boolean).length===1} onChange={event=>updateVisibility(id,event.target.checked)}/>{PANEL_LABEL[id]}
        </label>)}<small>Keep at least one panel visible.</small></fieldset>
      </section>
    </>}
    <p className="screen-reader-status" role="status" aria-live="polite">{layoutMessage}</p>
    <div className="market-screen-layout" data-count={activeIds.length}>
      {activeIds.map((id,index) => <div key={id} className={`market-layout-panel market-layout-${id}`} data-width={view==='all'&&!wall?panelSize(id).width:wall?(activeIds.length===1?'full':'half'):VIEW_FULL[view as 'overview'].includes(id)?'full':'half'} data-height={view==='all'&&!wall?panelSize(id).height:'auto'}
        onDragOver={event => { if (arranging && dragging && dragging !== id) event.preventDefault(); }}
        onDrop={event => { event.preventDefault(); dropPanel(id); }}>
        {arranging && <div className="market-layout-controls">
          <span draggable onDragStart={event => { setDragging(id); event.dataTransfer.effectAllowed='move'; event.dataTransfer.setData('text/plain',id); }} onDragEnd={() => setDragging(null)} className="market-drag-handle" title={`Drag ${PANEL_LABEL[id]}`}>⠿ {PANEL_LABEL[id]}</span>
          <button type="button" disabled={index===0} aria-label={`Move ${PANEL_LABEL[id]} earlier`} onClick={() => movePanel(id,-1)}>← Move</button>
          <button type="button" disabled={index===layout.length-1} aria-label={`Move ${PANEL_LABEL[id]} later`} onClick={() => movePanel(id,1)}>Move →</button>
          <label>Width<select aria-label={`${PANEL_LABEL[id]} width`} value={panelSize(id).width} onChange={event=>updateSizes({...sizes,[id]:{...panelSize(id),width:event.target.value as PanelSize['width']}})}><option value="half">Half</option><option value="full">Full</option></select></label>
          <label>Height<select aria-label={`${PANEL_LABEL[id]} height`} value={panelSize(id).height} onChange={event=>updateSizes({...sizes,[id]:{...panelSize(id),height:event.target.value as PanelSize['height']}})}><option value="auto">Automatic</option><option value="compact">Compact</option><option value="tall">Tall</option></select></label>
        </div>}
        {id==='active' ? <MostActivePanel instruments={snapshot.instruments} timeZone={snapshot.settings.timezone} feed={selectedFeed} limit={moverFilters.limit} onOpen={setSelectedSymbol} refreshToken={refreshRevision}/>
        : id==='breakdown' ? <MarketBreakdown quietSource instruments={snapshot.instruments} sectorBenchmarks={snapshot.sector_benchmarks} timeZone={snapshot.settings.timezone} feed={selectedFeed} onCompany={setSelectedSymbol} onAddCompany={()=>window.location.assign('/?view=watchlists')}/>
        : id==='winners' || id==='losers' ? <section className="market-screen-prices"><header><h2>{PANEL_LABEL[id]}</h2><small>{latestSession || 'No session data'} · {id==='winners'?winners.length:losers.length} shown{moverUniverse.older>0&&` · ${moverUniverse.older} tracked ${moverUniverse.older===1?'name has':'names have'} an older price and ${moverUniverse.older===1?'is':'are'} not ranked`}</small>{!wall&&<button type="button" className="text-button" disabled={!(id==='winners'?winners:losers).length} onClick={()=>void copyMovers(id,id==='winners'?winners:losers)} title="Copy this list as CSV text for a spreadsheet">Copy CSV</button>}</header>
          {copyNote?.id===id&&<small role="status">{copyNote.text}</small>}
          <TileRow>{(id==='winners'?winners:losers).map(priceButton)}</TileRow>{!(id==='winners'?winners:losers).length && <p>{ranked.length?'No stocks match the current filters.':'No comparable prices yet.'}</p>}
        </section> : id==='heatmap' ? <section className="market-screen-map"><MarketHeatmap instruments={snapshot.instruments} onCompany={setSelectedSymbol} defaultOpen/></section>
        : id==='volume' ? <Suspense fallback={<section className="market-screen-volume"><p>Loading time-of-day volume…</p></section>}><MarketTimeOfDayVolume/></Suspense>
        : id==='cap' ? <Suspense fallback={<section className="market-screen-capmap"><p>Loading market-cap map…</p></section>}><MarketCapTreemap instruments={snapshot.instruments} onCompany={setSelectedSymbol}/></Suspense>
        : id==='hourly' ? <section className="market-screen-prices"><header><h2>Hourly moves</h2></header><small>{marketPriceFeedInfo(hourlyFeed).clockLabel} · same-day minute bars{currentHourly?` · checked ${time(currentHourly.checked_at)}`:hourly?` · last check ${time(hourly.checked_at)}; stale or mismatched readings hidden`: ' · waiting for first check'}</small>
          {hourlyError && <p>{hourlyError}</p>}
          <div className="market-screen-hourly">{(['1','2'] as const).map(hours => <div key={hours}><h3>{hours} hour{hours==='2'?'s':''}</h3>{currentHourly?.fresh_quote_count!=null&&<small>{counts(hours)} of {currentHourly.fresh_quote_count} fresh prices comparable</small>}
            {hourlyList(hours).length ? hourlyList(hours).map(row => <button type="button" key={row.symbol} onClick={() => setSelectedSymbol(row.symbol)}>
              <strong>{row.symbol}</strong><b className={row.move.percent>=0?'positive':'negative'}>{percent(row.move.percent)}</b>
              <small>{time(row.move.baseline_at)} → {time(row.move.observed_at)} · {row.feed}</small></button>) : <p>{currentHourly?.fresh_quote_count?'No minute bar near the start of this window yet.':'Waiting for a fresh price from the selected feed.'}</p>}
          </div>)}</div>
        </section> : id==='news' ? <section className="market-screen-news market-screen-box"><header><h2>Latest news</h2><div className="screen-news-actions"><button type="button" onClick={()=>void refreshSources()} disabled={refreshing}><RefreshCw size={14}/> {refreshing?'Checking…':'Check sources'}</button><a href="/?view=news">All news</a></div></header>{newsError&&<small>{newsError}</small>}{refreshStatus&&<p role="status">{refreshStatus}</p>}
          <details className="screen-filters" open={newsToolsOpen} onToggle={event=>setNewsToolsOpen(event.currentTarget.open)}><summary>Filters{filterNote(newsFilterCount)}</summary><div className="screen-news-filters"><label>Search news<input ref={newsSearchRef} type="search" value={newsQuery} onChange={event=>setNewsQuery(event.target.value)} placeholder="Company, ticker or topic"/></label>
            <label>Coverage<select value={newsScope} onChange={event=>{setNewsScope(event.target.value as typeof newsScope);setNewsSource('');setNewsSymbol('');}}><option value="all">All coverage</option><option value="company">Company news</option><option value="market">Market news</option></select></label>
            <label>Company mentioned<select value={newsSymbol} onChange={event=>setNewsSymbol(event.target.value)}><option value="">All companies</option>{newsSymbols.map(symbol=><option key={symbol}>{symbol}</option>)}</select></label>
            <label>Publisher<select value={newsSource} onChange={event=>setNewsSource(event.target.value)}><option value="">All publishers</option>{newsSources.map(source=><option key={source}>{source}</option>)}</select></label>
            <label>Published<select value={newsDays} onChange={event=>setNewsDays(Number(event.target.value) as 0|1|3|7)}><option value="0">Any saved date</option><option value="1">Past 24 hours</option><option value="3">Past 3 days</option><option value="7">Past 7 days</option></select></label>
            <label>Order<select value={newsOrder} onChange={event=>setNewsOrder(event.target.value as typeof newsOrder)}><option value="latest">Newest first</option><option value="oldest">Oldest first</option></select></label>
            <button type="button" onClick={()=>{setNewsQuery('');setNewsScope('all');setNewsSource('');setNewsSymbol('');setNewsDays(0);setNewsOrder('latest');}}>Reset news filters</button></div>
            <div className="ms-muted-publishers"><label>Hide a publisher<select value="" onChange={event=>{if(event.target.value)toggleMute(event.target.value);}}><option value="">Choose a publisher…</option>{mutablePublishers.map(name=><option key={name}>{name}</option>)}</select></label>
              {mutedPublishers.map(name=><button type="button" key={name} className="ms-pin-chip" onClick={()=>toggleMute(name)} aria-label={`Show ${name} again`}>{name} ×</button>)}
              <small>Muted publishers are hidden from this list only, on this device only. Their stories stay saved and still appear on the News screen.</small></div></details>
          <small>{Math.min(filteredNews.length,30)} of {filteredNews.length} matching articles · {newsPool.length} saved groups{mutedHidden?` · ${mutedHidden} hidden from publishers you muted`:''} · all linked tickers remain attached to each story</small>
          {filteredNews.slice(0,wall?8:30).map(item => <article key={item.origin+':'+item.id}><small>{item.linkedSymbols || 'Market'} · {item.source} · {time(item.published_at,item.source_date_precision)}</small><h3>{item.title}</h3>{!wall&&showArticle(item)}</article>)}
          {!filteredNews.length && <p>No saved news matches these filters.</p>}
        </section> : id==='alerts' ? <section className="market-screen-alerts market-screen-box"><header><h2>Alerts <span>{filteredAlerts.length} / {alertRows.length}</span></h2><a href="/?view=alerts">Alert inbox</a></header>
          <details className="screen-filters" open={alertToolsOpen} onToggle={event=>setAlertToolsOpen(event.currentTarget.open)}><summary>Filters{filterNote(alertFilterCount)}</summary><div className="screen-news-filters"><label>Search alerts<input type="search" value={alertQuery} onChange={event=>setAlertQuery(event.target.value)} placeholder="Ticker or alert detail"/></label><label>Company<select value={alertSymbol} onChange={event=>setAlertSymbol(event.target.value)}><option value="">All companies</option>{alertSymbols.map(symbol=><option key={symbol}>{symbol}</option>)}</select></label><label>Type<select value={alertKind} onChange={event=>setAlertKind(event.target.value)}><option value="">All alert types</option>{alertKinds.map(kind=><option key={kind}>{kind.replaceAll('_',' ')}</option>)}</select></label><label>Status<select value={alertStatus} onChange={event=>setAlertStatus(event.target.value as typeof alertStatus)}><option value="active">Unread and not snoozed</option><option value="unread">All unread</option><option value="read">Read history</option><option value="all">All saved alerts</option></select></label><label>Show<select value={alertLimit} onChange={event=>setAlertLimit(Number(event.target.value) as typeof alertLimit)}><option value="10">10 alerts</option><option value="25">25 alerts</option><option value="50">50 alerts</option></select></label><button type="button" onClick={()=>{setAlertQuery('');setAlertSymbol('');setAlertKind('');setAlertStatus('active');setAlertLimit(25);}}>Reset alert filters</button></div></details>
          {filteredAlerts.slice(0,wall?8:alertLimit).map(alert => <article key={alert.id}><small>{alert.symbol} · {time(alert.created_at)}{alert.snoozed_until&&Date.parse(alert.snoozed_until)>Date.now()?' · snoozed':''}</small><h3>{alert.title}</h3><p>{alert.body?.slice(0,240)}</p>{(alert.body?.length||0)>240&&<details><summary>Read full alert details</summary><p>{alert.body}</p></details>}</article>)}
          {!filteredAlerts.length && <p>No alerts match these filters.</p>}
        </section> : <section className="market-screen-coming"><header><h2>Coming up <span>({events.length} of {matchingEvents.length})</span></h2><a href="/?view=events">Calendar</a></header>
          <details className="screen-filters" open={eventToolsOpen} onToggle={event=>setEventToolsOpen(event.currentTarget.open)}><summary>Filters{filterNote(eventFilterCount)}</summary><div className="screen-news-filters"><label>Search events<input type="search" value={eventQuery} onChange={event=>setEventQuery(event.target.value)} placeholder="Ticker, company or event"/></label><label>Company<select value={eventSymbol} onChange={event=>setEventSymbol(event.target.value)}><option value="">All companies</option>{eventSymbols.map(symbol=><option key={symbol}>{symbol}</option>)}</select></label><label>Event type<select value={eventKind} onChange={event=>setEventKind(event.target.value)}><option value="">All event types</option>{eventKinds.map(kind=><option key={kind}>{kind.replaceAll('_',' ')}</option>)}</select></label><label>Source<select value={eventSource} onChange={event=>setEventSource(event.target.value)}><option value="">All sources</option>{eventSources.map(source=><option key={source}>{source}</option>)}</select></label><label>Horizon<select value={eventDays} onChange={event=>setEventDays(Number(event.target.value) as 1|7|30|90)}><option value="1">Next 24 hours</option><option value="7">Next 7 days</option><option value="30">Next 30 days</option><option value="90">Next 90 days</option></select></label><label>Show<select value={eventLimit} onChange={event=>setEventLimit(Number(event.target.value) as typeof eventLimit)}><option value="10">10 events</option><option value="20">20 events</option><option value="50">50 events</option></select></label><button type="button" onClick={()=>{setEventQuery('');setEventSymbol('');setEventSource('');setEventKind('');setEventDays(30);setEventLimit(20);}}>Reset event filters</button></div></details>
          <div>
          {events.map((event: EventItem) => <article key={event.id}><small>{event.symbol} · {formatEventDate(event,new Date(event.occurs_at!),snapshot.settings.timezone)}</small><h3>{event.title}</h3><p>{event.source}</p></article>)}
          {!events.length && <p>No upcoming events match these filters.</p>}
        </div></section>}
      </div>)}
    </div>
    {selected && <div className="market-screen-overlay" onClick={event=>{if(event.target===event.currentTarget)setSelectedSymbol(null);}}>
      <section role="dialog" aria-modal="true" aria-label={selected.name} className="market-screen-company">
        <header><div><small>{selected.symbol}</small><h2>{selected.name}</h2></div><button type="button" autoFocus onClick={()=>setSelectedSymbol(null)} aria-label="Close company details">Close</button></header>
        <div className="market-screen-company-price"><strong>{price(selected)==null?'—':`$${price(selected)!.toFixed(2)}`}</strong><b>{percent(selected.indicators.daily_pct)}</b>
          <small>{selected.market_quote ? `${marketPriceFeedInfo(selected.market_quote.feed).clockLabel} · ${time(selected.market_quote.timestamp)}` : `Daily close · ${selected.quote?.date || 'unavailable'}`}</small></div>
        <AfterHoursMove quote={selected.market_quote} bars={chart?.symbol===selected.symbol?chart.intraday:[]} marketSession={snapshot.market_session} serverTime={snapshot.server_time}/>
        <p>{selected.groups.join(' · ')}</p>
        <Suspense fallback={<p>Loading chart…</p>}>{chart?.symbol===selected.symbol?<><InteractiveProChart key={selected.symbol} bars={chart.bars} intradayBars={chart.intraday} events={snapshot.events.filter(event=>event.symbol===selected.symbol)} symbol={selected.symbol} companyName={selected.name} pricesConfigured={Boolean(selected.market_quote||selected.quote)} timeZone={snapshot.settings.timezone} marketQuote={selected.market_quote} compareChoices={compareChoices} loadCompareBars={loadCompareBars} loadState={chart.partial&&!chart.bars.length&&!chart.intraday.length?'error':'ready'} onRetry={()=>setChartRetry(value=>value+1)}/>{chart.partial&&<p role="status">Some chart data could not refresh. <button type="button" className="text-button" onClick={()=>setChartRetry(value=>value+1)}>Try again</button></p>}</>:<p>Loading chart…</p>}</Suspense>
        <h3>Performance and technicals</h3>
        <dl><div><dt>5-session price return</dt><dd>{percent(selected.indicators.return5_pct)}</dd></div><div><dt>1-month price return</dt><dd>{percent(selected.indicators.return21_pct)}</dd></div><div><dt>3-month price return</dt><dd>{percent(selected.indicators.return63_pct)}</dd></div>
          <div><dt>20-day average</dt><dd>{selected.indicators.sma20?.toFixed(2)||'—'}</dd></div><div><dt>252-day average</dt><dd>{selected.indicators.sma252?.toFixed(2)||'—'}</dd></div>
          <div><dt>50-day average</dt><dd>{selected.indicators.sma50?.toFixed(2) || '—'}</dd></div><div><dt>Daily RSI</dt><dd>{selected.indicators.rsi14?.toFixed(1) || '—'}</dd></div>
          <div className="market-tick-rsi"><dt>Trade RSI (14)</dt><dd>{tickRsi?.symbol===selected.symbol&&tickRsi.value!==null?tickRsi.value.toFixed(1):'—'}</dd><small>{tickRsi?.symbol===selected.symbol?`${tickRsi.status==='fresh'?'Recent':tickRsi.status==='warming'?'Warming':tickRsi.status==='stale'?'Stale':'Unavailable'} · ${tickRsi.sample_count} prints${tickRsi.feed?` · ${tickRsi.feed.toUpperCase()}`:''}${tickRsi.timestamp?` · ${time(tickRsi.timestamp)}`:''} · ${tickRsi.note}`:'Waiting for stream data.'}</small></div>
          {(['1','2'] as const).map(hours => <div key={hours}><dt>{hours}-hour move</dt><dd>{percent(hourlyRows.find(item=>item.symbol===selected.symbol)?.moves[hours]?.percent)}</dd></div>)}</dl>
        <h3>Same-session market comparison</h3>
        {relativeMoves.length?<div className="market-relative-moves">{relativeMoves.map(item=><div key={item.symbol}><span>{item.symbol} {item.name}</span><strong className={item.difference_pp>=0?'positive':'negative'}>{item.difference_pp>=0?'+':''}{item.difference_pp.toFixed(2)} pp</strong><small>Company {percent(selected.indicators.daily_pct)} · reference {item.benchmark_pct>=0?'+':''}{item.benchmark_pct.toFixed(2)}% · same feed, fresh prices</small></div>)}</div>:<p className="market-relative-note">Comparison appears when the company and a market reference have fresh quotes from the same feed and session.</p>}
        <CompanyAlertForm key={selected.symbol} symbol={selected.symbol}/>
        <div className="screen-news-actions"><a href={`/?view=news&symbol=${encodeURIComponent(selected.symbol)}`}>Company news</a><a href={`/?view=analysis&tab=earnings&symbol=${encodeURIComponent(selected.symbol)}`}>Earnings & releases</a>{selected.cik&&<a href={`/?view=financials&symbol=${encodeURIComponent(selected.symbol)}`}>Financial trends</a>}<a href="/?view=analysis&tab=geopolitics">Geopolitics</a></div>
        <h3>Recent company news</h3>
        {news.filter(item=>item.linkedSymbols.split(', ').includes(selected.symbol)).slice(0,5).map(item=><article key={item.origin+':'+item.id}>
          <small>{item.source} · {time(item.published_at,item.source_date_precision)}</small><h4>{item.title}</h4>{showArticle(item)}</article>)}
      </section>
    </div>}
  </main>;
}


const technicalSignals = [
  {id:'price_above',label:'Price crosses above',value:'Price ($)'},
  {id:'price_below',label:'Price crosses below',value:'Price ($)'},
  {id:'daily_move',label:'Daily move reaches',value:'Absolute move (%)'},
  {id:'intraday_volume_pace',label:'15-minute volume pace exceeds',value:'Times same-time average (×)'},
  {id:'rsi_above',label:'RSI crosses above',value:'RSI (0–100)'},
  {id:'rsi_below',label:'RSI crosses below',value:'RSI (0–100)'},
  {id:'sma20_cross',label:'Crosses 20-day moving average'},
  {id:'sma50_cross',label:'Crosses 50-day moving average'},
  {id:'sma252_cross',label:'Crosses 252-day moving average'},
  {id:'macd_bullish_cross',label:'MACD bullish crossover'},
  {id:'macd_bearish_cross',label:'MACD bearish crossover'},
];

function CompanyAlertForm({symbol}:{symbol:string}) {
  const [kind,setKind]=useState(technicalSignals[0].id);
  const [status,setStatus]=useState('');
  const [saving,setSaving]=useState(false);
  const signal=technicalSignals.find(item=>item.id===kind)!;
  return <details className="screen-company-alert"><summary>Set a technical alert</summary>
    <form onSubmit={event=>{
      event.preventDefault();
      const value=new FormData(event.currentTarget).get('level');
      setSaving(true);setStatus('');
      void request('/api/rules',{kind,target_type:'symbol',target:symbol,threshold:value==null?null:Number(value),enabled:true})
        .then(()=>setStatus(`Alert created for ${symbol}.`),reason=>setStatus((reason as Error).message))
        .finally(()=>setSaving(false));
    }}>
      <label>Signal<select value={kind} onChange={event=>{setKind(event.target.value);setStatus('');}}>{technicalSignals.map(item=><option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
      {signal.value&&<label>{signal.value}<input key={kind} name="level" type="number" min={kind==='intraday_volume_pace'?1:0} max={kind==='intraday_volume_pace'||kind.startsWith('rsi')?100:undefined} step="any" required/></label>}
      <button type="submit" disabled={saving}>Create alert</button>
    </form>
    <small>{kind==='intraday_volume_pace'?'Compares a completed regular-session 15-minute bucket with the same-time average for this ticker and feed. It needs three prior saved buckets and a fresh minute bar; one alert per session.':'Price levels use observed crossings. RSI, moving averages and MACD use completed daily bars.'}</small>
    {status&&<p role="status">{status}</p>}
  </details>;
}
