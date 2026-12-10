export type HeadingInfo = { id: string; text: string };

export const MIN_HEADINGS = 4;

/** Collapse whitespace; empty string when there is no visible text. */
export function headingLabel(text: string | null | undefined): string {
  return (text ?? '').replace(/\s+/g, ' ').trim();
}

/** Id-safe slug, never empty. */
export function slugify(text: string): string {
  const slug = headingLabel(text).toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-').slice(0, 48).replace(/^-+|-+$/g, '');
  return slug || 'section';
}

/** `pgc-<slug>`, suffixed -2, -3… until it is not in `taken`. Adds the result to `taken`. */
export function uniqueId(text: string, taken: Set<string>): string {
  const base = `pgc-${slugify(text)}`;
  let id = base;
  for (let n = 2; taken.has(id); n += 1) id = `${base}-${n}`;
  taken.add(id);
  return id;
}

/** Drop headings with no id or text; keep document order. */
export function filterHeadings(items: HeadingInfo[]): HeadingInfo[] {
  return items.filter(item => item.id && item.text);
}

export function shouldShow(items: HeadingInfo[]): boolean {
  return items.length >= MIN_HEADINGS;
}

export function summaryLabel(count: number): string {
  return `On this page (${count})`;
}

export function sameHeadings(a: HeadingInfo[], b: HeadingInfo[]): boolean {
  return a.length === b.length && a.every((item, i) => item.id === b[i].id && item.text === b[i].text);
}
