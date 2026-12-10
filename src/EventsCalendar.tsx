import { useEffect, useMemo, useRef, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { startVisibleInterval } from './visibleInterval';
import { CalendarDays, ChevronLeft, ChevronRight, Download, List, Plus, Printer, Search, Trash2 } from 'lucide-react';
import type { EventItem, Instrument } from './types';
import { request } from './api';
import { buildCalendarIcs, calendarCategories, calendarCategory, calendarDateKey, calendarEventDateKey, dateKeyInTimeZone, isCalendarEventInWindow, formatEventTime, monthGridDays, type CalendarCategory } from './calendar';
import { hasEarningsFactRestatement, isLimitedEarningsPeriodAnalysis } from './newsQuality';
import { defaultCalendarPreferences, filterCalendarEvents, isUpcomingCalendarEvent, readCalendarPreferences, type CalendarPreferences } from './calendarFilters';
import { moveCalendarDay } from './calendarNavigation';
import './calendarViews.css';
import './calendar-print.css';
import './ux.css';
import './events-news-polish.css';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const FILTER_KEY = 'folio-calendar-visible-categories';
const PREFERENCES_KEY = 'folio-calendar-preferences';

function savedCalendarPreferences() {
  try { return readCalendarPreferences(JSON.parse(localStorage.getItem(PREFERENCES_KEY) || 'null')); }
  catch { return { ...defaultCalendarPreferences }; }
}

function readVisibleCategories(): CalendarCategory[] {
  try {
    const saved = JSON.parse(localStorage.getItem(FILTER_KEY) || 'null');
    if (Array.isArray(saved)) {
      const valid = calendarCategories.map(category => category.id).filter(id => saved.includes(id));
      if (valid.length || !saved.length) return valid; // an empty list is the user's choice; only unknown ids fall back to all
    }
  } catch { /* Keep the useful default if browser storage is unavailable. */ }
  return calendarCategories.map(category => category.id);
}

function reminderLeadLabel(hours: number[]) {
  const parts = [...new Set(hours)].sort((a, b) => b - a).map(value => {
    const days = value / 24;
    if (Number.isInteger(days)) return `${days} ${days === 1 ? 'day' : 'days'}`;
    return `${value} ${value === 1 ? 'hour' : 'hours'}`;
  });
  if (!parts.length) return 'off';
  if (parts.length === 1) return `${parts[0]} before`;
  return `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)} before`;
}

function safeHref(url: string) {
  try { return new URL(url).protocol === 'https:' ? url : undefined; }
  catch { return undefined; }
}

type EventAnalysis = {id:string;label:string;status:string;error:string|null;result:{facts:{quote:string;source_id:string}[];reasoning:{text:string;source_ids:string[]}[];uncertainties:string[];evidence:{id:string;title:string;url:string;source:string}[];scope_note?:string}|null};
type ResearchJobs = {jobs:EventAnalysis[]};

function analysisId(event: EventItem) {
  return `${event.kind === 'earnings' ? 'earnings-event' : 'company-event'}:${event.id}`;
}

function EventsCalendar({ events, instruments, reminderHours, timezone, onAdd, onDelete }: {
  events: EventItem[];
  instruments: Instrument[];
  reminderHours: number[];
  timezone: string;
  onAdd: () => void;
  onDelete: (id: string) => void;
}) {
  const today = new Date();
  const todayKey = dateKeyInTimeZone(today, timezone);
  const [month, setMonth] = useState(() => new Date(`${todayKey.slice(0, 7)}-01T12:00:00`));
  const [selectedDay, setSelectedDay] = useState(todayKey);
  const [visibleCategories, setVisibleCategories] = useState(readVisibleCategories);
  const [preferences, setPreferences] = useState(savedCalendarPreferences);
  const [eventAnalyses, setEventAnalyses] = useState<Record<string, EventAnalysis>>({});
  const [selectedEvent, setSelectedEvent] = useState<string | null>(null);
  const dayDetail = useRef<HTMLDivElement>(null);
  const dayButtons = useRef(new Map<string, HTMLButtonElement>());
  const focusDay = useRef<string | null>(null);
  const eventElements = useRef(new Map<string, HTMLElement>());
  const legacyResearchApi = useRef(false);
  const lastLegacyPoll = useRef(0);

  useEffect(() => {
    let mounted = true;
    const refreshAnalyses = async () => {
      if (legacyResearchApi.current && Date.now() - lastLegacyPoll.current < 60000) return;
      try {
        const state = await request<ResearchJobs>(legacyResearchApi.current ? '/api/research' : '/api/research/event-jobs');
        if (mounted) setEventAnalyses(Object.fromEntries(state.jobs.filter(job => job.id.startsWith('earnings-event:') || job.id.startsWith('company-event:')).map(job => [job.id, job])));
        if (legacyResearchApi.current) lastLegacyPoll.current = Date.now();
      } catch {
        if (legacyResearchApi.current || !mounted) return;
        try {
          const state = await request<ResearchJobs>('/api/research');
          if (!mounted) return;
          legacyResearchApi.current = true;lastLegacyPoll.current = Date.now();
          setEventAnalyses(Object.fromEntries(state.jobs.filter(job => job.id.startsWith('earnings-event:') || job.id.startsWith('company-event:')).map(job => [job.id, job])));
        } catch { /* Calendar dates remain usable when the research service is unavailable. */ }
      }
    };
    void refreshAnalyses();
    const stop = startVisibleInterval(() => void refreshAnalyses(), 15000);
    return () => { mounted = false; stop(); };
  }, []);

  useEffect(() => {
    try { localStorage.setItem(FILTER_KEY, JSON.stringify(visibleCategories)); }
    catch { /* Calendar still works for this session when storage is unavailable. */ }
  }, [visibleCategories]);

  useEffect(() => {
    try { localStorage.setItem(PREFERENCES_KEY, JSON.stringify(preferences)); }
    catch { /* Keep filters usable when browser storage is unavailable. */ }
  }, [preferences]);

  // Arrow-key moves re-render first; then focus follows the newly selected day.
  useEffect(() => { if (focusDay.current) { dayButtons.current.get(focusDay.current)?.focus(); focusDay.current = null; } });

  const days = useMemo(() => monthGridDays(month), [month]);
  const tabStop = days.some(date => calendarDateKey(date) === selectedDay) ? selectedDay : calendarDateKey(month);
  const visibleEvents = useMemo(() => filterCalendarEvents(events, instruments, preferences, visibleCategories, timezone), [events, instruments, preferences, visibleCategories, timezone]);
  const categoryCounts = useMemo(() => {
    const counts = new Map<CalendarCategory, number>();
    const allTypes = calendarCategories.map(category => category.id);
    const monthKey = calendarDateKey(month).slice(0, 7);
    for (const event of filterCalendarEvents(events, instruments, preferences, allTypes, timezone)) {
      if (calendarEventDateKey(event, timezone).slice(0, 7) !== monthKey) continue;
      const category = calendarCategory(event);
      counts.set(category, (counts.get(category) || 0) + 1);
    }
    return counts;
  }, [events, instruments, preferences, timezone, month]);
  const companyChoices = useMemo(() => instruments.filter(item => item.verified && item.status === 'watching').sort((a, b) => a.symbol.localeCompare(b.symbol)), [instruments]);
  const groups = useMemo(() => [...new Set(companyChoices.flatMap(item => item.groups))].sort(), [companyChoices]);
  const byDay = useMemo(() => {
    const grouped = new Map<string, EventItem[]>();
    for (const event of visibleEvents) {
      const key = calendarEventDateKey(event, timezone);
      grouped.set(key, [...(grouped.get(key) || []), event]);
    }
    return grouped;
  }, [visibleEvents, timezone]);
  const selectedEvents = byDay.get(selectedDay) || [];
  const monthEvents = visibleEvents.filter(event => {
    return calendarEventDateKey(event, timezone).slice(0, 7) === calendarDateKey(month).slice(0, 7);
  });
  const monthCount = monthEvents.length;
  const agendaEvents = preferences.agendaIncludePast ? monthEvents : monthEvents.filter(event => isUpcomingCalendarEvent(event, today, timezone));
  const agendaByDay = new Map<string, EventItem[]>();
  for (const event of agendaEvents) { const key = calendarEventDateKey(event, timezone); agendaByDay.set(key, [...(agendaByDay.get(key) || []), event]); }
  const nextEvent = visibleEvents.find(event => isUpcomingCalendarEvent(event, today, timezone));
  const monthLabel = month.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  const selectedDate = new Date(`${selectedDay}T12:00:00`);
  const exportMoment = new Date();
  const exportEnd = new Date(exportMoment);
  exportEnd.setFullYear(exportEnd.getFullYear() + 1);
  const exportCount = visibleEvents.filter(event => isCalendarEventInWindow(event, exportMoment, exportEnd, timezone)).length;

  function exportCalendar() {
    const content = buildCalendarIcs(visibleEvents, exportMoment, timezone);
    const url = URL.createObjectURL(new Blob([content], { type: 'text/calendar;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `folio-calendar-${calendarDateKey(new Date())}.ics`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function moveMonth(delta: number) {
    const next = new Date(month.getFullYear(), month.getMonth() + delta, 1);
    setMonth(next);
    const firstEvent = visibleEvents.find(event => calendarEventDateKey(event, timezone).slice(0, 7) === calendarDateKey(next).slice(0, 7));
    setSelectedDay(firstEvent ? calendarEventDateKey(firstEvent, timezone) : calendarDateKey(next));
  }

  function showToday() {
    setMonth(new Date(`${todayKey.slice(0, 7)}-01T12:00:00`));
    setSelectedDay(todayKey);
  }

  function toggleCategory(id: CalendarCategory) {
    setVisibleCategories(current => current.includes(id) ? current.filter(value => value !== id) : [...current, id]);
  }

  function updatePreferences(changes: Partial<CalendarPreferences>) {
    setPreferences(current => ({ ...current, ...changes }));
  }

  function selectEvent(event: EventItem) {
    const key = calendarEventDateKey(event, timezone);
    setMonth(new Date(`${key.slice(0, 7)}-01T12:00:00`));
    setSelectedDay(key);
    setSelectedEvent(event.id);
    window.setTimeout(() => (eventElements.current.get(event.id) || dayDetail.current)?.scrollIntoView({ block: 'start', behavior: 'auto' }), 0);
  }

  return <section className="panel month-calendar" aria-label="Economic and company calendar">
    <div className="calendar-heading">
      <div className="calendar-title"><span className="calendar-icon"><CalendarDays size={18}/></span><div><h2>Market calendar</h2><p>Times shown in <span className="calendar-zone">{timezone.replace(/_/g, ' ')}</span> · reminders {reminderLeadLabel(reminderHours)} · date‑only events keep the source date and get calendar‑day notices</p></div></div>
      <button className="button secondary calendar-add" onClick={onAdd}><Plus size={15}/>Add event</button>
    </div>
    <div className="calendar-toolbar">
      <div className="calendar-month-controls"><button className="icon-button" aria-label="Previous month" onClick={() => moveMonth(-1)}><ChevronLeft size={18}/></button><h3 aria-live="polite">{monthLabel}</h3><button className="icon-button" aria-label="Next month" onClick={() => moveMonth(1)}><ChevronRight size={18}/></button><button className="calendar-today" onClick={showToday}>Today</button></div>
      <div className="calendar-toolbar-actions"><span className="calendar-count" role="status">{monthCount} {monthCount === 1 ? 'event' : 'events'} this month</span><button className="button secondary calendar-export" onClick={exportCalendar} disabled={!exportCount} title="Export upcoming events matching your calendar filters for the next 12 months"><Download size={14}/>Export .ics{exportCount ? ` · ${exportCount}` : ''}</button></div>
    </div>
    <details className="calendar-filter-panel"><summary>Filter events{preferences.query || preferences.scope !== 'all' || preferences.majorOnly || !preferences.includeMarket || visibleCategories.length !== calendarCategories.length ? ' · filters active' : ''}</summary>
    <div className="calendar-scope-controls">
      <div className="search-field"><Search size={15}/><input aria-label="Search calendar" placeholder="Search company, event, or source…" maxLength={200} value={preferences.query} onChange={event => updatePreferences({ query: event.target.value })}/></div>
      <select aria-label="Calendar company scope" value={preferences.scope} onChange={event => updatePreferences({ scope: event.target.value as CalendarPreferences['scope'] })}>
        <option value="all">All saved companies</option><option value="owned">Entered current holdings</option><option value="core">Core & tactical snapshot</option><option value="group">One tracking group</option><option value="company">One company or fund</option>
      </select>
      {preferences.scope === 'group' && <select aria-label="Calendar tracking group" value={preferences.group} onChange={event => updatePreferences({ group: event.target.value })}><option value="">Choose a group</option>{preferences.group && !groups.includes(preferences.group) && <option value={preferences.group}>{preferences.group} · unavailable</option>}{groups.map(group => <option key={group}>{group}</option>)}</select>}
      {preferences.scope === 'company' && <select aria-label="Calendar company" value={preferences.company} onChange={event => updatePreferences({ company: event.target.value })}><option value="">Choose a company or fund</option>{preferences.company && !companyChoices.some(item => item.symbol === preferences.company) && <option value={preferences.company}>{preferences.company} · unavailable</option>}{companyChoices.map(item => <option value={item.symbol} key={item.symbol}>{item.symbol} · {item.name}</option>)}</select>}
      <label className="calendar-market-toggle"><input type="checkbox" checked={preferences.includeMarket} onChange={event => updatePreferences({ includeMarket: event.target.checked })}/>Include economic & Fed dates</label>
      <label className="calendar-market-toggle" title="Keeps earnings, selected major economic and Fed releases, and company dates whose titles identify a larger milestone."><input type="checkbox" checked={preferences.majorOnly} onChange={event => updatePreferences({ majorOnly: event.target.checked })}/>Major dates only</label>
    </div>
    <div className="calendar-filters" aria-label="Calendar categories">
      {calendarCategories.map(category => <label key={category.id} className={`calendar-filter filter-${category.id}`}><input type="checkbox" checked={visibleCategories.includes(category.id)} onChange={() => toggleCategory(category.id)}/><span className="calendar-filter-dot"/><span>{category.label} · {categoryCounts.get(category.id) || 0}</span></label>)}
      <div className="calendar-filter-actions" aria-label="Calendar filter shortcuts">
        <button type="button" onClick={() => setVisibleCategories(calendarCategories.map(category => category.id))}>Show all types</button>
        <button type="button" onClick={() => setVisibleCategories([])}>Hide all types</button>
        <button type="button" onClick={() => { setPreferences({ ...defaultCalendarPreferences, view: preferences.view }); setVisibleCategories(calendarCategories.map(category => category.id)); }}>Reset filters</button>
      </div>
    </div>
    </details>
    <div className="calendar-view-toolbar"><div className="calendar-view-switch" role="group" aria-label="Calendar view"><button type="button" aria-pressed={preferences.view === 'month'} onClick={() => updatePreferences({ view: 'month' })}><CalendarDays size={14}/>Month</button><button type="button" aria-pressed={preferences.view === 'agenda'} onClick={() => updatePreferences({ view: 'agenda' })}><List size={14}/>Agenda</button></div>{preferences.view === 'agenda' && <label className="calendar-market-toggle"><input type="checkbox" checked={preferences.agendaIncludePast} onChange={event => updatePreferences({ agendaIncludePast: event.target.checked })}/>Show past events</label>}<button type="button" className="text-button" disabled={!nextEvent} onClick={() => nextEvent && selectEvent(nextEvent)}>Next matching event <ChevronRight size={14}/></button>{preferences.view === 'agenda' && <button type="button" className="text-button" onClick={() => window.print()}><Printer size={14}/>Print agenda</button>}</div>
    <p className="calendar-filter-note">Type counts show saved dates in this month that match the other filters, including types you have hidden. Filters and view are saved on this device and apply to calendar export. Major dates is a transparent title-based shortcut; it does not establish regulatory materiality. Past dates record source schedules, not confirmation that events occurred. Group and company views include leveraged funds’ underlying issuers. Manage notification rules in Alerts.</p>
    {preferences.view === 'month' ? <div className="calendar-grid" role="grid" aria-label={monthLabel}>
      <div role="row" className="calendar-week">{WEEKDAYS.map(day => <div className="calendar-weekday" role="columnheader" key={day}>{day}</div>)}</div>
      {Array.from({ length: days.length / 7 }, (_, week) => <div role="row" className="calendar-week" key={week}>{days.slice(week * 7, week * 7 + 7).map(date => {
        const key = calendarDateKey(date);
        const inMonth = date.getMonth() === month.getMonth();
        const dayEvents = byDay.get(key) || [];
        return <div role="gridcell" aria-selected={selectedDay === key} key={key} onClick={event => { if ((event.target as HTMLElement).closest('button')) return; setSelectedDay(key); if (!inMonth) setMonth(new Date(date.getFullYear(), date.getMonth(), 1)); }} className={`calendar-day ${inMonth ? '' : 'outside-month'} ${selectedDay === key ? 'selected' : ''} ${key === todayKey ? 'today' : ''}`}>
          <button className="calendar-day-number" ref={element => { if (element) dayButtons.current.set(key, element); else dayButtons.current.delete(key); }} tabIndex={key === tabStop ? 0 : -1} aria-current={key === todayKey ? 'date' : undefined} aria-label={`Show events for ${date.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}`} onKeyDown={event => { const next = moveCalendarDay(key, event.key); if (!next) return; event.preventDefault(); focusDay.current = next; setSelectedDay(next); setMonth(new Date(`${next.slice(0, 7)}-01T12:00:00`)); }} onClick={() => { setSelectedDay(key); if (!inMonth) setMonth(new Date(date.getFullYear(), date.getMonth(), 1)); }}>{date.getDate()}</button>
          <div className="calendar-day-events">{dayEvents.slice(0, 2).map(event => {
            const category = calendarCategory(event);
            const label = event.symbol === 'MACRO' ? 'U.S. data' : event.source === 'Federal Reserve FOMC Calendar' ? 'Fed' : event.symbol;
            return <button type="button" key={event.id} className={`calendar-event-chip chip-${category}`} title={`Show details: ${label}: ${event.title}`} onClick={() => selectEvent(event)}>{label} · {event.title}</button>;
          })}{dayEvents.length > 2 && <button className="calendar-more" aria-label={`Show all ${dayEvents.length} events for ${date.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}`} onClick={() => setSelectedDay(key)}>+{dayEvents.length - 2} more</button>}</div>
        </div>;
      })}</div>)}
    </div> : <div className="calendar-agenda" aria-label={`Agenda for ${monthLabel}`}>
      {agendaByDay.size ? [...agendaByDay].map(([key, items]) => <section className="calendar-agenda-day" key={key}><h4>{new Date(`${key}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })}</h4><div>{items.map(event => <button type="button" className={`calendar-agenda-event chip-${calendarCategory(event)}`} key={event.id} onClick={() => selectEvent(event)} aria-label={`Show event details: ${event.title}`}><span>{formatEventTime(event, new Date(event.occurs_at!), timezone)}</span><span><strong>{event.symbol === 'MACRO' ? 'U.S. data' : event.symbol}</strong>{event.title}<small>{event.source}{eventAnalyses[analysisId(event)] ? ` · AI brief ${eventAnalyses[analysisId(event)].status}` : ''}</small></span><ChevronRight size={14}/></button>)}</div></section>) : <p className="calendar-empty-day">{monthCount && !preferences.agendaIncludePast ? 'The matching dates in this month have passed. Enable “Show past events” to review them.' : `No saved dates match these filters in ${monthLabel}. Try resetting the filters or moving to another month.`}</p>}
    </div>}
    <div className="calendar-day-detail" ref={dayDetail}>
      <div className="calendar-day-detail-heading"><div><span className="eyebrow">SELECTED DAY</span><h3>{selectedDate.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}</h3></div><span className="calendar-count">{selectedEvents.length} {selectedEvents.length === 1 ? 'event' : 'events'}</span></div>
      {selectedEvents.length ? <div className="calendar-day-event-list">{selectedEvents.map(event => {
        const category = calendarCategory(event);
        const sourceLink = safeHref(event.url);
        const isUserEvent = event.source === 'Manually confirmed';
        const analysis = eventAnalyses[analysisId(event)];
        return <article key={event.id} ref={element => { if (element) eventElements.current.set(event.id, element); else eventElements.current.delete(event.id); }} className={`calendar-detail-event detail-${category}${selectedEvent === event.id ? ' calendar-selected-event' : ''}`}>
          <div className="calendar-detail-time">{formatEventTime(event, new Date(event.occurs_at!), timezone)}</div>
          <div className="calendar-detail-copy"><span className="calendar-detail-category">{calendarCategories.find(item => item.id === category)?.label} · {event.symbol === 'MACRO' ? 'U.S. data' : event.symbol}</span><h4>{sourceLink ? <a href={sourceLink} target="_blank" rel="noreferrer">{event.title}</a> : event.title}</h4>{event.summary && <p>{event.summary}</p>}<small>{event.source}</small></div>
          {isUserEvent && <button className="icon-button" aria-label={`Delete ${event.title}`} onClick={() => onDelete(event.id)}><Trash2 size={14}/></button>}
          {analysis && <section className="calendar-event-analysis" aria-label={`AI event briefing for ${event.title}`}>
            <details>
              <summary>AI event brief · {analysis.status === 'ready' ? 'ready' : analysis.status}</summary>
              {analysis.error && <p role="status">{analysis.error}</p>}
              {analysis.result && <>
                {(isLimitedEarningsPeriodAnalysis(analysis.result.evidence) || hasEarningsFactRestatement(analysis.result)) && <p className="calendar-analysis-scope">{isLimitedEarningsPeriodAnalysis(analysis.result.evidence) ? 'Limited evidence: the supplied SEC facts do not include two periods for the same metric, so they cannot establish a trend.' : 'Limited interpretation: the model repeats a reported figure without explaining a comparison. Treat this as a fact summary, not an explanation.'} The saved output is preserved below for reference.</p>}
                {analysis.result.scope_note && !isLimitedEarningsPeriodAnalysis(analysis.result.evidence) && !hasEarningsFactRestatement(analysis.result) && <p className="calendar-analysis-scope">{analysis.result.scope_note}</p>}
                <details open={!(isLimitedEarningsPeriodAnalysis(analysis.result.evidence) || hasEarningsFactRestatement(analysis.result))} className={isLimitedEarningsPeriodAnalysis(analysis.result.evidence) || hasEarningsFactRestatement(analysis.result) ? 'calendar-limited-output' : undefined}>
                <summary>{isLimitedEarningsPeriodAnalysis(analysis.result.evidence) || hasEarningsFactRestatement(analysis.result) ? 'Show limited saved model output' : 'Source facts and interpretation'}</summary>
                {analysis.result.facts.length > 0 && <div><strong>Source facts</strong>{analysis.result.facts.map((fact, index) => {
                  const evidence = analysis.result!.evidence.find(item => item.id === fact.source_id);
                  const href = evidence ? safeHref(evidence.url) : undefined;
                  return <p key={`${fact.source_id}-${index}`}><q>{fact.quote}</q> {href && <a href={href} target="_blank" rel="noreferrer">{evidence?.source || evidence?.title} ↗</a>}</p>;
                })}</div>}
                {analysis.result.reasoning.length > 0 && <div><strong>Possible implications · AI inference</strong>{analysis.result.reasoning.map((item,index) => <p key={index}>{item.text}{item.source_ids.map(id => { const evidence=analysis.result!.evidence.find(source=>source.id===id); const href=evidence?safeHref(evidence.url):undefined; return href?<a className="calendar-analysis-citation" key={id} href={href} target="_blank" rel="noreferrer">{evidence?.source||evidence?.title} ↗</a>:null; })}</p>)}</div>}
                {analysis.result.uncertainties.length > 0 && <div><strong>Still uncertain</strong><ul>{analysis.result.uncertainties.map((item,index)=><li key={index}>{item}</li>)}</ul></div>}
                </details>
              </>}
              {(analysis.status === 'queued' || analysis.status === 'running') && <p>Local analysis is {analysis.status}. Folio refreshes this brief automatically.</p>}
            </details>
          </section>}
        </article>;
      })}</div> : <p className="calendar-empty-day">No visible events on this date. Use the category filters to choose what appears here.</p>}
    </div>
  </section>;
}

export default withPanelBoundary(EventsCalendar, 'Market calendar');
