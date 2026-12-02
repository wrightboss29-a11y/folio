import { ArrowRight, ExternalLink } from 'lucide-react';
import type { EventItem, Instrument } from './types';
import { explicitTrackedMentions } from './mentionedTickerMatches';
import PublisherOpenButton from './PublisherOpenButton';
import './company-news-preview.css';

function safeSource(value: string) {
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'https:' && !parsed.username && !parsed.password ? parsed.href : undefined;
  } catch {
    return undefined;
  }
}

function published(value: string) {
  const date = new Date(value);
  return Number.isFinite(date.valueOf())
    ? date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
    : 'Date unavailable';
}

function savedExcerpt(value: string) {
  const text = value.trim();
  if (!text) return null;
  if (text.length <= 320) return <p>{text}</p>;
  return <>
    <p>{text.slice(0, 320).trimEnd()}…</p>
    <details className="company-detail-story-excerpt">
      <summary>Read full saved excerpt</summary>
      <p>{text}</p>
    </details>
  </>;
}

export default function CompanyNewsPreview({ symbol, instrument, events, onRead, onOpenArchive }: {
  symbol: string;
  instrument?: Instrument;
  events: EventItem[];
  onRead: (event: EventItem) => void;
  onOpenArchive: () => void;
}) {
  const savedStories = events
    .filter(event => event.symbol === symbol && ['news', 'company'].includes(event.kind) && !event.occurs_at)
    .sort((left, right) => right.published_at.localeCompare(left.published_at))
  const canCheckHeadline = !!instrument?.verified && instrument.status === 'watching';
  const headlineMatch = (event: EventItem) => canCheckHeadline
    && explicitTrackedMentions(event.title, '', '', [instrument!]).some(match => match.symbol === symbol);
  const excerptMatch = (event: EventItem) => canCheckHeadline
    && explicitTrackedMentions('', event.summary || '', '', [instrument!]).some(match => match.symbol === symbol);
  const stories = canCheckHeadline
    ? savedStories.filter(event => event.kind === 'company' || headlineMatch(event)).slice(0, 5)
    : savedStories.slice(0, 5);
  const contextStories = canCheckHeadline
    ? savedStories.filter(event => event.kind === 'news' && !headlineMatch(event) && excerptMatch(event)).slice(0, 5)
    : [];

  const renderStory = (event: EventItem, matchLabel: string) => {
    const href = safeSource(event.url);
    return <article className="company-detail-story-card" key={event.id}>
      <small>{matchLabel} · {event.source || 'Saved source'} · {published(event.published_at)}</small>
      <button className="company-detail-story-title company-detail-story-open" type="button" aria-label={`Read full story: ${event.title}`} onClick={() => onRead(event)}>{event.title}</button>
      {savedExcerpt(event.summary || '')}
      {href && <><a href={href} target="_blank" rel="noreferrer">Open original source <ExternalLink size={12}/></a><PublisherOpenButton url={href} title={event.title} source={event.source}/></>}
    </article>;
  };

  return <section className="company-detail-news" aria-labelledby="company-detail-news-title">
    <div className="company-detail-news-heading">
      <div>
        <h3 id="company-detail-news-title">Recent company news</h3>
        <p>{instrument ? 'Issuer-feed items and headlines naming this company appear first. Excerpt-only matches are grouped below.' : `Saved source items for ${symbol}.`} Coverage can be delayed or incomplete.</p>
      </div>
      <button className="text-button" type="button" onClick={onOpenArchive}>Open full archive <ArrowRight size={13}/></button>
    </div>
    {stories.length
      ? <div className="company-detail-story-list">{stories.map(event => renderStory(event, event.kind === 'company' ? 'Configured company feed' : 'Company named in headline'))}</div>
      : <p className="company-detail-news-empty">No saved company news in the current snapshot.</p>}
    {contextStories.length > 0 && <details className="company-detail-mention-context">
      <summary>Excerpt-only mentions · {contextStories.length}</summary>
      <p>The saved excerpt mentions {instrument?.name || symbol}, but its headline does not. Review the source before treating it as company-specific coverage.</p>
      <div className="company-detail-story-list">{contextStories.map(event => renderStory(event, 'Excerpt-only match'))}</div>
    </details>}
  </section>;
}
