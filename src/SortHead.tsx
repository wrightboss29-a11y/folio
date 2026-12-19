import { ArrowDown, ArrowUp } from 'lucide-react';
import type { HoldingSort, HoldingSortKey } from './portfolioTable';

/** A table header cell that sorts by its column when clicked. */
export default function SortHead({ label, column, sort, onSort }: { label: string; column: HoldingSortKey; sort: HoldingSort | null; onSort: (column: HoldingSortKey) => void }) {
  const active = sort?.key === column ? sort.dir : null;
  return <th scope="col" aria-sort={active === 'asc' ? 'ascending' : active === 'desc' ? 'descending' : 'none'}>
    <button type="button" className="sort-head" onClick={() => onSort(column)}>{label}{active === 'asc' ? <ArrowUp size={12}/> : active === 'desc' ? <ArrowDown size={12}/> : null}</button>
  </th>;
}
