// Rows of cells -> tab-separated text that pastes into a spreadsheet. Newlines/tabs inside a cell become spaces.
export const tableToTsv = (rows: readonly (readonly string[])[]): string =>
  rows.map(row => row.map(cell => cell.replace(/\s+/g, ' ').trim()).join('\t')).join('\n');

// Reads what the user sees (innerText keeps the space between a symbol and its name).
export function tableRows(table: HTMLTableElement): string[][] {
  return [...table.rows].map(row => [...row.cells].map(cell => cell.innerText ?? cell.textContent ?? ''));
}

function legacyCopy(text: string): boolean {
  if (typeof document === 'undefined') return false;
  const box = document.createElement('textarea');
  box.value = text; box.setAttribute('readonly', ''); box.style.position = 'fixed'; box.style.opacity = '0';
  document.body.append(box); box.select();
  try { return document.execCommand('copy'); } catch { return false; } finally { box.remove(); }
}

export async function copyText(text: string, clip: Pick<Clipboard, 'writeText'> | undefined = globalThis.navigator?.clipboard): Promise<boolean> {
  try {
    if (!clip) throw new Error('Clipboard API unavailable');
    await clip.writeText(text);
    return true;
  } catch { return legacyCopy(text); }
}
