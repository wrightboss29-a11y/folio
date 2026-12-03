import { useState } from 'react';
import { MAX_NOTE_LENGTH, readNotes, writeNote } from './tickerNotesLogic';
import './ticker-note.css';

/** A private note for one company. It stays in this browser and is not part of Folio's saved data. */
export default function TickerNote({ symbol }: { symbol: string }) {
  const [text, setText] = useState(() => readNotes(globalThis.localStorage)[symbol]?.text ?? '');
  const [failed, setFailed] = useState(false);
  const change = (value: string) => { setText(value); setFailed(!writeNote(globalThis.localStorage, symbol, value)); };
  return <details className="ticker-note" open={!!text}>
    <summary><span>Private note</span><small>{text.trim() ? 'Saved on this device' : 'None yet'}</small></summary>
    <textarea aria-label={`Private note for ${symbol}`} rows={3} maxLength={MAX_NOTE_LENGTH} value={text} placeholder="Why you follow it, what to check next…" onChange={event => change(event.target.value)}/>
    <small className="ticker-note-hint" role={failed ? 'alert' : undefined}>{failed ? 'This browser would not save the note. It is kept only until you close this window.' : 'Stays on this device only. It is not synced, backed up or exported.'}</small>
  </details>;
}
