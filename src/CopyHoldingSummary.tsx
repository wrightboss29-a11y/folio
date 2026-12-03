import { useState } from 'react';
import { Copy } from 'lucide-react';
import type { Instrument } from './types';
import { copyText } from './clipboard';
import { holdingMarkdown } from './holdingMarkdownLogic';

/** Copies a Markdown summary of one entered holding. Renders nothing for a company without a holding. */
export default function CopyHoldingSummary({ instrument }: { instrument: Instrument }) {
  const [status, setStatus] = useState('');
  const text = holdingMarkdown(instrument, new Date().toISOString().slice(0, 10));
  if (!text) return null;
  return <>
    <button type="button" className="button secondary" onClick={() => void copyText(text).then(ok => setStatus(ok ? 'Holding summary copied as Markdown.' : 'The browser blocked copying.'))}><Copy size={15}/>Copy summary</button>
    <span className="copy-summary-status" role="status">{status}</span>
  </>;
}
