import { useEffect, useRef, useState, type RefObject } from 'react';
import { ArrowDown, ArrowUp, ChevronsUpDown, Check, Copy } from 'lucide-react';
import { ariaSortFor, nextSort, type SortDirection, type SortState } from './tableSort';
import { copyText, tableRows, tableToTsv } from './clipboard';
import './ux.css';

// Column header that sorts on click/Enter/Space and announces its state through aria-sort.
export function SortableTh<K extends string>({ label, sortKey, sort, onSort, first = 'desc' }: {
  label: string; sortKey: K; sort: SortState<K>; onSort: (next: SortState<K>) => void; first?: SortDirection;
}) {
  const state = ariaSortFor(sort, sortKey);
  const Icon = state === 'ascending' ? ArrowUp : state === 'descending' ? ArrowDown : ChevronsUpDown;
  return <th scope="col" aria-sort={state}><button type="button" className="ux-sort" onClick={() => onSort(nextSort(sort, sortKey, first))}>{label}<Icon size={12} aria-hidden="true"/></button></th>;
}

// Copies the first <table> inside `scope` as tab-separated text. Feedback is also announced politely.
export function CopyTableButton({ scope, label = 'Copy table' }: { scope: RefObject<HTMLElement | null>; label?: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  async function copy() {
    const table = scope.current?.querySelector('table');
    const rows = table ? tableRows(table) : [];
    const ok = rows.length > 0 && await copyText(tableToTsv(rows));
    setState(ok ? 'copied' : 'failed');
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState('idle'), 3000);
  }
  return <span className="ux-copy-wrap">
    <button type="button" className="ux-copy" title="Copies the table as tab-separated text that pastes into a spreadsheet" onClick={() => void copy()}>{state === 'copied' ? <Check size={13} aria-hidden="true"/> : <Copy size={13} aria-hidden="true"/>}{label}</button>
    <span className="ux-copy-status" role="status">{state === 'copied' ? 'Copied. Paste into a spreadsheet.' : state === 'failed' ? 'Copy failed. Select the table and copy it manually.' : ''}</span>
  </span>;
}
