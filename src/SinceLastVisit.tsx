import { useEffect, useState } from 'react';
import { ArrowRight, X } from 'lucide-react';
import type { Alert, EventItem } from './types';
import { deviceStorage } from './deviceStorage';
import { gapLabel, readLastVisit, summarizeSinceVisit, writeLastVisit } from './sinceLastVisitLogic';
import './since-last-visit.css';

// Read once when the app loads, so the summary stays the same while the user moves between pages.
const previousVisit = readLastVisit(deviceStorage());
let hiddenThisSession = false;

/** Keeps the "last seen" time fresh while the app is open. Call once from the app shell. */
export function useLastVisitClock() {
  useEffect(() => {
    const stamp = () => writeLastVisit(deviceStorage());
    stamp();
    const timer = window.setInterval(stamp, 5 * 60 * 1000);
    window.addEventListener('pagehide', stamp);
    return () => { window.clearInterval(timer); window.removeEventListener('pagehide', stamp); stamp(); };
  }, []);
}

export default function SinceLastVisit({ alerts, events, onAlerts, onNews }: { alerts: Alert[]; events: EventItem[]; onAlerts: () => void; onNews: () => void }) {
  const [hidden, setHidden] = useState(hiddenThisSession);
  const summary = hidden ? null : summarizeSinceVisit(previousVisit, Date.now(), alerts, events);
  if (!summary) return null;
  const parts = [
    summary.newAlerts ? `${summary.newAlerts} new alert${summary.newAlerts === 1 ? '' : 's'}${summary.unreadAlerts ? ` (${summary.unreadAlerts} unread)` : ''}` : '',
    summary.newStories ? `${summary.newStories} new saved ${summary.newStories === 1 ? 'story' : 'stories'}` : '',
  ].filter(Boolean);
  return <section className="since-visit" role="status" aria-label="Since your last visit">
    <div><strong>Since you were last here, {gapLabel(summary.sinceMs)}</strong><p>{parts.join(' · ')}</p></div>
    <div className="since-visit-actions">
      {summary.newAlerts > 0 && <button type="button" className="text-button" onClick={onAlerts}>Alerts <ArrowRight size={13}/></button>}
      {summary.newStories > 0 && <button type="button" className="text-button" onClick={onNews}>News <ArrowRight size={13}/></button>}
      <button type="button" className="icon-button" aria-label="Hide this summary" onClick={() => { hiddenThisSession = true; setHidden(true); }}><X size={15}/></button>
    </div>
  </section>;
}
