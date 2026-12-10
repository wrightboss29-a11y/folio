import { useEffect, useRef, useState, type MouseEvent } from 'react';
import { filterHeadings, headingLabel, sameHeadings, shouldShow, summaryLabel, uniqueId, type HeadingInfo } from './pageContentsLogic';
import './page-contents.css';

const NARROW = '(max-width: 480px)';

function scan(root: HTMLElement): HeadingInfo[] {
  const taken = new Set(Array.from(document.querySelectorAll('[id]'), el => el.id));
  const found = Array.from(root.querySelectorAll<HTMLHeadingElement>('h2'))
    .filter(h => !h.closest('.pgc, dialog, [role="dialog"], [hidden]') && h.closest('.panel, section'))
    .map(h => {
      const text = headingLabel(Array.from(h.childNodes, n => n.nodeType === Node.TEXT_NODE || (n instanceof Element && n.tagName !== 'SPAN') ? n.textContent : '').join(''));
      if (text && !h.id) h.id = uniqueId(text, taken);
      return { id: h.id, text };
    });
  return filterHeadings(found);
}

/** "On this page" jump list for the panel headings of the current view (inside #main-content). */
export default function PageContents() {
  const [items, setItems] = useState<HeadingInfo[]>([]);
  const [narrow, setNarrow] = useState(() => typeof window !== 'undefined' && window.matchMedia(NARROW).matches);
  const itemsRef = useRef(items);

  useEffect(() => {
    const root = document.getElementById('main-content') ?? document.body;
    let timer = 0;
    const update = () => {
      const next = scan(root);
      if (!sameHeadings(next, itemsRef.current)) { itemsRef.current = next; setItems(next); }
    };
    // Panels load lazily: rescan (debounced) whenever the content tree changes.
    const observer = new MutationObserver(() => { window.clearTimeout(timer); timer = window.setTimeout(update, 250); });
    observer.observe(root, { childList: true, subtree: true });  // panels mount and unmount; live price text changes need no rescan
    update();
    const media = window.matchMedia(NARROW);
    const onMedia = () => setNarrow(media.matches);
    media.addEventListener('change', onMedia);
    return () => { observer.disconnect(); window.clearTimeout(timer); media.removeEventListener('change', onMedia); };
  }, []);

  if (!shouldShow(items)) return null;

  const jump = (event: MouseEvent<HTMLAnchorElement>, id: string) => {
    const target = document.getElementById(id);
    if (!target) return;
    event.preventDefault();
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    if (!target.hasAttribute('tabindex')) target.tabIndex = -1;
    target.focus({ preventScroll: true });
  };

  const list = (
    <ul className="pgc-list">
      {items.map(item => (
        <li key={item.id}><a className="pgc-link" href={`#${item.id}`} onClick={event => jump(event, item.id)}>{item.text}</a></li>
      ))}
    </ul>
  );

  return (
    <nav className="pgc" aria-label="On this page">
      {narrow
        ? <details className="pgc-details"><summary className="pgc-summary">{summaryLabel(items.length)}</summary>{list}</details>
        : <><span className="pgc-title">On this page</span>{list}</>}
    </nav>
  );
}
