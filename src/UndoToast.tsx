import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import './undo-toast.css';

export type UndoNotice = { text: string; undo: () => Promise<void> };

/** "Deleted. Undo" for ten seconds. If the undo fails, the message says so and stays visible. */
export default function UndoToast({ notice, onClose }: { notice: UndoNotice | null; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    if (!notice) return;
    setError('');
    const timer = window.setTimeout(() => close.current(), 10_000);
    return () => window.clearTimeout(timer);
  }, [notice]);
  // The live region stays mounted (empty) so screen readers announce the text when it appears.
  if (!notice) return <div className="live-region" role="status" aria-live="polite"/>;
  const undo = async () => {
    setBusy(true); setError('');
    try { await notice.undo(); close.current(); }
    catch (e) { setError((e as Error).message || 'Could not undo.'); }
    finally { setBusy(false); }
  };
  return <div className="live-region" role="status" aria-live="polite"><div className="toast undo-toast" role={error ? 'alert' : undefined}>
    <span>{error || notice.text}</span>
    {!error && <button type="button" className="text-button" disabled={busy} onClick={() => void undo()}>{busy ? 'Restoring…' : 'Undo'}</button>}
    <button type="button" aria-label="Dismiss message" onClick={onClose}><X size={14}/></button>
  </div></div>;
}
