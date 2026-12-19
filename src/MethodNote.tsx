import type { ReactNode } from 'react';
import './method-note.css';

// Method and caveat text for analysis panels, closed by default so the data comes first.
export default function MethodNote({ children }: { children: ReactNode }) {
  return <details className="mnote"><summary>How this is worked out</summary>{children}</details>;
}
