// Compare-to-benchmark line: another symbol's saved daily closes, rescaled so both lines start together. Relative movement only.
type Point = { date: string; close: number };

const day = (value: string) => value.slice(0, 10);

/**
 * One value per shown bar: the other symbol's close on that day times a constant, chosen so both lines meet at the first day they both have a bar.
 * A day with no bar for the other symbol is null, so the line has a gap there; nothing is carried forward or interpolated.
 */
export function normalizedOverlay(shown: Point[], other: Point[]): (number | null)[] {
  const closes = new Map<string, number>();
  for (const bar of other) if (Number.isFinite(bar.close) && bar.close > 0) closes.set(day(bar.date), bar.close);
  const matched = shown.map(bar => closes.get(day(bar.date)) ?? null);
  const base = matched.findIndex((value, index) => value != null && shown[index].close > 0);
  if (base < 0) return shown.map(() => null);
  const scale = shown[base].close / matched[base]!;
  return matched.map((value, index) => value == null || index < base ? null : value * scale);
}
