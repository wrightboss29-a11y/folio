import { useMemo } from 'react';
import type { EventItem, Instrument } from './types';
import { eventDateGaps } from './eventDateGapsLogic';
import './event-date-gaps.css';

export default function EventDateGaps({ instruments, events, timezone, onCompany }: { instruments: Instrument[]; events: EventItem[]; timezone: string; onCompany: (symbol: string) => void }) {
  const { watched, missing } = useMemo(() => eventDateGaps(instruments, events, new Date(), timezone), [instruments, events, timezone]);
  if (!watched) return null;
  return <section className="panel event-date-gaps" aria-label="Companies with no saved upcoming date">
    <h2>Companies with no saved upcoming date</h2>
    {missing.length ? <>
      <p>{missing.length} of {watched} watched companies have no saved upcoming date.</p>
      <div className="event-date-gaps-chips">{missing.map(item => <button key={item.symbol} type="button" className="event-date-gaps-chip" title={item.name} onClick={() => onCompany(item.symbol)}>{item.symbol}</button>)}</div>
    </> : <p>Every watched company ({watched}) has a saved upcoming date.</p>}
    <small>A missing date means no connected source has confirmed one yet. It does not mean nothing is scheduled.</small>
  </section>;
}
