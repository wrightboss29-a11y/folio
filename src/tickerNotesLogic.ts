// Private per-company notes. Stored only in this browser (localStorage); the service never sees them.
export const NOTES_KEY = 'folio-ticker-notes-v1';
export const MAX_NOTE_LENGTH = 2000;
export type TickerNote = { text: string; updated: string };
export type TickerNotes = Record<string, TickerNote>;
type Store = Pick<Storage, 'getItem' | 'setItem'>;

const validSymbol = (symbol: string) => /^[A-Z0-9.-]{1,15}$/.test(symbol);

export function readNotes(store: Pick<Storage, 'getItem'> | undefined): TickerNotes {
  try {
    const raw: unknown = JSON.parse(store?.getItem(NOTES_KEY) || '{}');
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return {};
    const notes: TickerNotes = {};
    for (const [symbol, value] of Object.entries(raw as Record<string, unknown>)) {
      const note = value as Partial<TickerNote> | null;
      if (validSymbol(symbol) && note && typeof note.text === 'string' && note.text.trim() && typeof note.updated === 'string') {
        notes[symbol] = { text: note.text.slice(0, MAX_NOTE_LENGTH), updated: note.updated };
      }
    }
    return notes;
  } catch { return {}; }
}

/** An empty note removes the entry. Returns false when the browser refuses to store it. */
export function writeNote(store: Store | undefined, symbol: string, text: string, now = new Date()): boolean {
  if (!store || !validSymbol(symbol)) return false;
  try {
    const notes = readNotes(store);
    if (text.trim()) notes[symbol] = { text: text.slice(0, MAX_NOTE_LENGTH), updated: now.toISOString() };
    else delete notes[symbol];
    store.setItem(NOTES_KEY, JSON.stringify(notes));
    return true;
  } catch { return false; }
}
