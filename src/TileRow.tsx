import { useEffect, useRef, useState, type ReactNode } from 'react';
import './market-screen-compact.css';

/** A horizontally scrolling row of tiles. Fades its right edge while more tiles are out of view, so a cut-off tile reads as "scroll". */
export default function TileRow({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [more, setMore] = useState(false);
  const measure = () => {
    const row = ref.current;
    if (row) setMore(row.scrollWidth - row.clientWidth - row.scrollLeft > 4);
  };
  // Re-measure after every render (tiles change), but subscribe to resize once instead of on every render.
  useEffect(measure);
  useEffect(() => {
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, []);
  return <div ref={ref} className="market-screen-tiles" data-more={more} onScroll={measure}>{children}</div>;
}
