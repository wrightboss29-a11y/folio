import { lazy, Suspense, type ComponentProps } from 'react';
import type InteractiveProChartComponent from './InteractiveProChart';

const InteractiveProChart = lazy(() => import('./InteractiveProChart'));
type Props = ComponentProps<typeof InteractiveProChartComponent>;

export default function LazyInteractiveProChart(props: Props) {
  return <Suspense fallback={<div role="status" aria-live="polite" style={{ minHeight: 240, display: 'grid', placeItems: 'center' }}>Loading price chart…</div>}>
    <InteractiveProChart {...props}/>
  </Suspense>;
}
