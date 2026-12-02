import { useState } from 'react';
import { ExternalLink, LoaderCircle, RefreshCw } from 'lucide-react';
import { request } from './api';
import './story-history-dossier.css';

type Story = {
  id: string;
  origin: 'company' | 'market';
  symbol: string;
  title: string;
  text: string;
  url: string;
  source: string;
  published_at: string;
  revision?: number;
  content_updated_at?: string | null;
  observed_sources?: string[];
};

type VersionBody = {
  title?: string;
  summary?: string;
  text?: string;
  url?: string;
  source?: string;
  published_at?: string;
};

type Version = {
  revision: number;
  observed_at: string | null;
  change_kind: string;
  body: VersionBody;
  diff?: { label?: string }[] | null;
};

type IssuerObservation = { revision: number; observed_at: string; text: string };
type IssuerCheck = {
  status: string;
  last_attempt: string | null;
  last_success: string | null;
  next_attempt_at: string | null;
  completed_at: string | null;
};
type History = {
  total_count: number;
  head: number;
  tracking_available?: boolean;
  versions: Version[];
  issuer_page_observations?: IssuerObservation[];
  issuer_page_check?: IssuerCheck | null;
};

function date(value?: string | null) {
  if (!value) return 'Date unavailable';
  const parsed = new Date(value);
  return Number.isFinite(parsed.getTime())
    ? parsed.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
    : 'Date unavailable';
}

function safeHttpsUrl(value?: string) {
  try {
    const url = new URL(value || '');
    return url.protocol === 'https:' && !url.username && !url.password ? url.toString() : undefined;
  } catch {
    return undefined;
  }
}

function changeLabel(kind: string) {
  if (kind === 'content') return 'Saved headline or excerpt changed';
  if (kind === 'metadata') return 'Source metadata changed';
  return 'Initial saved version';
}

export default function StoryHistoryDossier({ story }: { story: Story }) {
  const [history, setHistory] = useState<History | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const path = story.id.startsWith('rss:')
    ? '/api/research/topics/history?'
    : story.origin === 'company' && story.symbol ? '/api/research/news/history?' : null;
  const feedLabels = [...new Set((story.observed_sources?.length ? story.observed_sources : story.source.split(' · ')).map(value => value.trim()).filter(Boolean))];

  async function load(more = false) {
    if (loading || !path) return;
    setLoading(true);
    setError('');
    try {
      const offset = more ? history?.versions.length || 0 : 0;
      const params = new URLSearchParams({ id: story.id, offset: String(offset), limit: '10' });
      if (more && history) params.set('head', String(history.head));
      const result = await request<History>(path + params);
      setHistory(more && history
        ? {
            ...result,
            versions: [...history.versions, ...result.versions],
            issuer_page_observations: result.issuer_page_observations || history.issuer_page_observations,
          }
        : result);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'Could not load saved source history.';
      if (!more && message === 'Not found') {
        setHistory({
          head: 1,
          total_count: 1,
          tracking_available: false,
          versions: [{
            revision: 1,
            observed_at: null,
            change_kind: 'baseline',
            body: {
              title: story.title,
              summary: story.text,
              url: story.url,
              source: story.source,
              published_at: story.published_at,
            },
          }],
        });
      } else {
        setError(message);
      }
    } finally {
      setLoading(false);
    }
  }

  return <details className="story-history-dossier" onToggle={event => {
    if (event.currentTarget.open && !history && !loading && path) void load();
  }}>
    <summary>Story details &amp; saved source history</summary>
    <div className="story-history-body">
      <section className="story-history-overview">
        <strong>Saved headline excerpt</strong>
        <p>{story.text.trim() || story.title}</p>
        <small>Folio stores feed-provided excerpts here, not the complete article.</small>
      </section>
      <dl>
        <div><dt>Publisher date</dt><dd>{date(story.published_at)}</dd></div>
        {story.content_updated_at && <div><dt>Latest excerpt update</dt><dd>{date(story.content_updated_at)}</dd></div>}
        {feedLabels.length > 0 && <div><dt>Feed labels</dt><dd>{feedLabels.join(' · ')}{feedLabels.length > 1 ? ' · repeated labels are not independent confirmation' : ''}</dd></div>}
      </dl>
      {!path && <p className="story-history-note">Saved revision history is unavailable for this imported item.</p>}
      {path && <>
        <div className="story-history-heading">
          <strong>Feed and publisher record revisions</strong>
          <small>Folio observation time is separate from publisher date. A changed excerpt alone does not establish a new event.</small>
        </div>
        {error && <p className="story-history-error" role="alert">{error} <button type="button" className="text-button" onClick={() => void load()}>Retry <RefreshCw size={12}/></button></p>}
        {loading && !history && <p className="story-history-note" role="status"><LoaderCircle size={13} className="spin"/> Loading saved history…</p>}
        {history?.tracking_available === false && <p className="story-history-note" role="status">The running monitor did not return saved revision history. This is the current item shown as an undated baseline; earlier versions are not confirmed. <button type="button" className="text-button" disabled={loading} onClick={() => { setHistory(null); void load(); }}>Retry history</button></p>}
        {history?.versions.map(version => {
          const href = safeHttpsUrl(version.body.url);
          const excerpt = version.body.summary || version.body.text || version.body.title || 'No excerpt was saved.';
          return <article className="story-history-version" key={version.revision}>
            <div className="story-history-version-meta">
              <strong>Revision {version.revision} · {changeLabel(version.change_kind)}</strong>
              <small>{version.observed_at ? `Observed by Folio ${date(version.observed_at)}` : 'Baseline saved state; observation time unavailable'} · Publisher date {date(version.body.published_at)}</small>
            </div>
            <h4>{href ? <a href={href} target="_blank" rel="noreferrer">{version.body.title || story.title} <ExternalLink size={12}/></a> : version.body.title || story.title}</h4>
            <p>{excerpt}</p>
            {version.diff?.length ? <small>Compared with the next older saved version: {version.diff.map(item => item.label).filter(Boolean).join(' · ')}</small> : null}
            {href && <a className="story-history-source-link" href={href} target="_blank" rel="noreferrer">{version.body.source || story.source || 'Original publisher'} <ExternalLink size={11}/></a>}
          </article>;
        })}
        {loading && history && <p className="story-history-note" role="status"><LoaderCircle size={13} className="spin"/> Loading earlier revisions…</p>}
        {history && history.versions.length < history.total_count && <button type="button" className="text-button" disabled={loading} onClick={() => void load(true)}>Load earlier revisions ({history.versions.length} of {history.total_count})</button>}
        {history && !history.versions.length && <p className="story-history-note">No saved feed revisions are available for this item.</p>}

        {!!history?.issuer_page_observations?.length && <section className="issuer-page-observations">
          <div className="story-history-heading"><strong>Official issuer-page observations</strong><small>Text captured from the mapped issuer page; this is not a full article and is separate from feed revisions.</small></div>
          {history.issuer_page_observations.map(item => <article className="story-history-version" key={item.revision}>
            <div className="story-history-version-meta"><strong>Issuer-page observation {item.revision}</strong><small>Observed by Folio {date(item.observed_at)}</small></div>
            <p className="issuer-page-observation-text">{item.text}</p>
          </article>)}
        </section>}
        {history?.issuer_page_check && <p className="story-history-note">Issuer-page check: {history.issuer_page_check.status} · Last attempt {date(history.issuer_page_check.last_attempt)} · Last success {date(history.issuer_page_check.last_success)} · Next eligible {date(history.issuer_page_check.next_attempt_at)}.</p>}
      </>}
    </div>
  </details>;
}
