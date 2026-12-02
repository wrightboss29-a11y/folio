import { lazy, Suspense, type ComponentProps } from 'react';
import type MarketHeatmapComponent from './MarketHeatmap';

const MarketHeatmap = lazy(() => import('./MarketHeatmap'));
type Props = ComponentProps<typeof MarketHeatmapComponent>;

export default function LazyMarketHeatmap(props: Props) {
  return <Suspense fallback={<p role="status">Loading market heatmap…</p>}><MarketHeatmap {...props}/></Suspense>;
}
