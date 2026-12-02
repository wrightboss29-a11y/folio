// setInterval that does not poll while the tab/window is hidden and catches up once when it
// becomes visible again (only if a tick was skipped). Returns the cleanup function.
type Doc = Pick<Document, 'visibilityState' | 'addEventListener' | 'removeEventListener'>;

export function startVisibleInterval(task: () => void, ms: number, doc: Doc = document): () => void {
  let missed = false;
  const timer = setInterval(() => {
    if (doc.visibilityState === 'hidden') { missed = true; return; }
    task();
  }, ms);
  const onVisible = () => {
    if (doc.visibilityState !== 'hidden' && missed) { missed = false; task(); }
  };
  doc.addEventListener('visibilitychange', onVisible);
  return () => { clearInterval(timer); doc.removeEventListener('visibilitychange', onVisible); };
}
