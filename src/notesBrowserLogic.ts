export interface SavedNote { symbol: string; note: string; tags: string[]; updated_at: string }

/** Tag chips for the notes browser: case-insensitive counts, shown with the first spelling seen; most used first. */
export function tagCounts(notes: SavedNote[]): { tag: string; count: number }[] {
  const seen = new Map<string, { tag: string; count: number }>();
  for (const n of notes) for (const t of new Set(n.tags.map(x => x.toLowerCase()))) {
    const hit = seen.get(t);
    if (hit) hit.count += 1;
    else seen.set(t, { tag: n.tags.find(x => x.toLowerCase() === t) ?? t, count: 1 });
  }
  return [...seen.values()].sort((a, b) => b.count - a.count || a.tag.localeCompare(b.tag));
}

/** Notes carrying the chosen tag (case-insensitive); no tag means all notes. */
export function filterNotes(notes: SavedNote[], tag: string | null): SavedNote[] {
  if (!tag) return notes;
  const wanted = tag.toLowerCase();
  return notes.filter(n => n.tags.some(t => t.toLowerCase() === wanted));
}
