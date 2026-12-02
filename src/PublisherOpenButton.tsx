import { useEffect, useState } from 'react';
import { BookOpen, ExternalLink, LoaderCircle } from 'lucide-react';
import { isTauri } from '@tauri-apps/api/core';
import { openPublisherArticleWindow } from './publisherArticleWindow';
import { safePublisherUrl } from './publisherArticle';

export default function PublisherOpenButton({ url, title, source }: { url: string; title: string; source?: string }) {
  const [desktop, setDesktop] = useState(false);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState('');
  const href = safePublisherUrl(url);

  useEffect(() => setDesktop(isTauri()), []);

  if (!desktop || !href) return null;

  async function open() {
    if (opening) return;
    setOpening(true);
    setError('');
    try {
      await openPublisherArticleWindow(href!, title, source);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Folio could not open this publisher page.');
    } finally {
      setOpening(false);
    }
  }

  return <span className="publisher-open-control">
    <button type="button" className="text-button" onClick={() => void open()} disabled={opening}>
      {opening ? <LoaderCircle size={12} className="spin"/> : <BookOpen size={12}/>} {opening ? 'Opening publisher…' : 'Open publisher page in Folio'}
    </button>
    {error && <small role="alert" className="publisher-open-error">{error} <a href={href} target="_blank" rel="noreferrer">Open in browser <ExternalLink size={10}/></a></small>}
  </span>;
}
