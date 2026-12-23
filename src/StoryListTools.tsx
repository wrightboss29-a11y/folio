import type { KeyboardEvent } from 'react';
import { Download, Keyboard, SearchX } from 'lucide-react';
import { Timestamp } from './Timestamp';
import { activeFilters, sourceBreakdown, stepFocus, storiesToCsv, type FilterKey, type ListStory, type ReadFilter } from './storyList';
import { dayCountBars, publisherDayCounts } from './storyListInsights';
import type { StoryFlagsState } from './useStoryFlags';
import './news-list-tools.css';
import './news-source-days.css';

type Story = ListStory;
const shortTime = (value: string | number) => new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

function downloadCsv(items: Story[]) {
  const url = URL.createObjectURL(new Blob([storiesToCsv(items)], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url; link.download = `folio-news-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Read/saved chips, mark-visible-read, CSV export, last-visit note, keyboard hint and publisher counts, shown above the story list. */
export function StoryListTools({ flags, filter, onFilter, visible, matching, savedCount, lastSeen, newCount }: {
  flags: StoryFlagsState; filter: ReadFilter; onFilter: (value: ReadFilter) => void; visible: Story[]; matching: number;
  savedCount: number; lastSeen: number | null; newCount: number;
}) {
  const unreadVisible = visible.filter(story => !flags.flags.get(story.id)?.read);
  const chips: [ReadFilter, string][] = [['all', 'All'], ['unread', 'Unread'], ['saved', `Saved · ${savedCount}`]];
  const sources = sourceBreakdown(visible);
  return <div className="story-tools">
    <div className="story-tools-row">
      <div role="group" aria-label="Read state" className="story-chips">
        {chips.filter(([value]) => value !== 'unread' || flags.available).map(([value, label]) =>
          <button type="button" key={value} aria-pressed={filter === value} className={filter === value ? 'selected' : ''} onClick={() => onFilter(value)}>{label}</button>)}
      </div>
      {flags.available && <button type="button" className="text-button" disabled={!unreadVisible.length}
        onClick={() => void flags.markRead(unreadVisible.map(story => story.id))}>Mark {unreadVisible.length} visible as read</button>}
      <button type="button" className="text-button" disabled={!visible.length} onClick={() => downloadCsv(visible)} title="Download the listed stories as a spreadsheet file">
        <Download size={13} />Export visible as CSV</button>
    </div>
    {flags.status === 'unavailable' && <small className="story-tools-note" role="note">Read and unread marks are not available from this monitor right now. Saving still works on this device.</small>}
    {flags.error && <small className="story-tools-note story-tools-error" role="alert">{flags.error}</small>}
    {lastSeen !== null && newCount > 0 && <small className="story-tools-note" role="status">{newCount} {newCount === 1 ? 'story was' : 'stories were'} published after you last had News open (<Timestamp value={new Date(lastSeen).toISOString()}>{shortTime(lastSeen)}</Timestamp>). That time is kept in this browser only.</small>}
    <small className="story-tools-hint"><Keyboard size={12} />Click the list, then <kbd>j</kbd>/<kbd>k</kbd> move, <kbd>o</kbd> opens{flags.available ? ' and marks read' : ''}, <kbd>s</kbd> saves{flags.available ? <>, <kbd>m</kbd> toggles read</> : ''}.</small>
    {sources.length > 0 && <details className="story-sources"><summary>Publishers in the {visible.length} listed {visible.length === 1 ? 'story' : 'stories'}</summary>
      <p>Counts only the stories listed now ({visible.length} of {matching} matching), after your filters. A story saved from several feeds counts once for each publisher. Newest is the publisher’s own date. “Last 7 days” counts only the stories loaded in this list, oldest day first and today last, so it is not the publisher’s full output.</p>
      <table><thead><tr><th scope="col">Publisher</th><th scope="col">Stories</th><th scope="col">Last 7 days</th><th scope="col">Newest</th></tr></thead><tbody>
        {sources.map(row => { const days = publisherDayCounts(visible, row.source); return <tr key={row.source}><th scope="row">{row.source}</th><td>{row.count}</td><td><span className="story-day-bars" role="img" aria-label={`Stories per day over the last 7 days, oldest first: ${days.join(', ')}`}>{dayCountBars(days)}</span></td><td>{row.newest ? <Timestamp value={row.newest}>{shortTime(row.newest)}</Timestamp> : 'Date unavailable'}</td></tr>; })}
      </tbody></table></details>}
  </div>;
}

export function NewSinceDivider({ count, since }: { count: number; since: number }) {
  return <div className="story-new-divider" role="separator" aria-label="Stories above were published after your last visit"><span>{count} above · published after {shortTime(since)}, your last visit on this browser</span></div>;
}

/** Says which filters hid every story and lets one click remove each, or all of them. */
export function FilteredEmpty({ state, windowLabel, inWindow, longerCount, onClear, onClearAll }: {
  state: Partial<Record<FilterKey, string>>; windowLabel: string; inWindow: number; longerCount: number;
  onClear: (key: FilterKey) => void; onClearAll: () => void;
}) {
  const active = activeFilters(state);
  return <div className="research-empty story-empty"><SearchX size={26} /><h3>No saved stories in this view</h3>
    {inWindow === 0
      ? <p>Folio has no saved stories in the last {windowLabel}{longerCount > 0 ? `; ${longerCount} fall within 30 days.` : '.'} Choose a longer window above{active.length ? ' or clear the filters below' : ''}.</p>
      : <p>{inWindow} saved {inWindow === 1 ? 'story is' : 'stories are'} in the last {windowLabel}, but {active.length ? 'the filters below hide all of them.' : 'none are left to show.'}</p>}
    {active.length > 0 && <div className="story-empty-filters">{active.map(item => <button type="button" key={item.key} className="story-filter-chip" onClick={() => onClear(item.key)} aria-label={`Clear ${item.label}`}>{item.label} ×</button>)}
      <button type="button" className="button secondary" onClick={onClearAll}>Clear all filters</button></div>}
  </div>;
}

/** j/k move, o opens the link, s toggles saved, m toggles read. Fields and modifier keys are left alone. */
export function handleStoryKey<T extends Story>(event: KeyboardEvent, ctx: {
  stories: T[]; focusId: string; setFocusId: (id: string) => void; canMark: boolean;
  openStory: (story: T) => void; toggleSave: (story: T) => void; toggleRead: (story: T) => void;
}) {
  const target = event.target as HTMLElement;
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || target.isContentEditable || target.closest('input, textarea, select')) return;
  const key = event.key.toLowerCase(), current = ctx.stories.find(story => story.id === ctx.focusId);
  let handled = true;
  if (key === 'j' || key === 'k') {
    const id = stepFocus(ctx.stories.map(story => story.id), ctx.focusId, key === 'j' ? 1 : -1);
    ctx.setFocusId(id);
    document.querySelector(`[data-story-row="${CSS.escape(id)}"]`)?.scrollIntoView({ block: 'nearest' });
  } else if (current && key === 'o') ctx.openStory(current);
  else if (current && key === 's') ctx.toggleSave(current);
  else if (current && key === 'm' && ctx.canMark) ctx.toggleRead(current);
  else handled = false;
  // Stop the app's own letter shortcuts (o = Overview, n = News ...) from also firing.
  if (handled) { event.preventDefault(); event.stopPropagation(); }
}
