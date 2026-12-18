import type { MarketSessionStatus as MarketSession } from './types';
import './market-session.css';

const easternTime = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', hour: 'numeric', minute: '2-digit',
});
const easternDateTime = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
});

function formatAt(value: string | null | undefined, withDate = false) {
  const stamp = Date.parse(value || '');
  if (!Number.isFinite(stamp)) return null;
  return (withDate ? easternDateTime : easternTime).format(stamp);
}

export default function MarketSessionBadge({ marketSession }: { marketSession?: MarketSession | null }) {
  if (!marketSession || marketSession.state === 'unavailable') {
    return <span className="market-session-badge" data-state="unavailable" title="The XNYS exchange calendar could not verify the current session.">
      <span className="market-session-dot" aria-hidden="true"/>Market hours unavailable
    </span>;
  }

  const open = formatAt(marketSession.open_at);
  const close = formatAt(marketSession.close_at);
  const nextOpen = formatAt(marketSession.open_at, true);
  let label: string;
  let description: string;
  switch (marketSession.state) {
    case 'pre_market':
      label = `Pre-market · regular open ${open || '—'} ET`;
      description = `Pre-market clock window. The XNYS regular session opens at ${open || 'an unavailable time'} ET.`;
      break;
    case 'open':
      label = `Regular session · closes ${close || '—'} ET`;
      description = `XNYS regular session is open and is scheduled to close at ${close || 'an unavailable time'} ET.`;
      break;
    case 'after_hours':
      label = `After-hours · regular close ${close || '—'} ET`;
      description = `The XNYS regular session ended at ${close || 'an unavailable time'} ET. Extended-hours quote availability depends on the selected provider.`;
      break;
    default:
      label = `Market closed · next open ${nextOpen || '—'} ET`;
      description = `The XNYS calendar reports the next regular session opens ${nextOpen || 'at an unavailable time'} ET.`;
  }
  return <span className="market-session-badge" data-state={marketSession.state} title={`${description} Exchange clock checked ${formatAt(marketSession.checked_at, true) || 'at an unknown time'} ET. Provider timestamps remain the quote freshness source.`}>
    <span className="market-session-dot" aria-hidden="true"/>{label}
  </span>;
}
