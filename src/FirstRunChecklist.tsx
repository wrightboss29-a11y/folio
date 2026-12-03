import { useState } from 'react';
import { Check, Circle, X } from 'lucide-react';
import type { Snapshot } from './types';
import { deviceStorage } from './deviceStorage';
import { CHECKLIST_DISMISSED_KEY, checklistComplete, checklistSteps, readChecklistDismissed, readNotificationTested, type ChecklistStep } from './firstRunChecklistLogic';
import './first-run-checklist.css';

/** Setup progress on Overview. A step is ticked only when Folio can see it is done; the list hides itself when all four are. */
export default function FirstRunChecklist({ data, onKeys, onCompany, onHolding, onNotifications }: {
  data: Pick<Snapshot, 'connections' | 'instruments' | 'portfolio'>;
  onKeys: () => void; onCompany: () => void; onHolding: () => void; onNotifications: () => void;
}) {
  const [dismissed, setDismissed] = useState(() => readChecklistDismissed(deviceStorage()));
  const steps = checklistSteps({
    priceKeySaved: !!(data.connections?.alpaca_key_configured || data.connections?.market_key_configured),
    confirmedCompanies: data.instruments.filter(item => item.verified && item.status === 'watching').length,
    holdings: data.portfolio.positions,
    notificationTested: readNotificationTested(deviceStorage()),
  });
  if (dismissed || checklistComplete(steps)) return null;
  const actions: Record<ChecklistStep['id'], () => void> = { keys: onKeys, company: onCompany, holding: onHolding, notifications: onNotifications };
  const dismiss = () => { setDismissed(true); try { deviceStorage()?.setItem(CHECKLIST_DISMISSED_KEY, '1'); } catch { /* it returns next visit */ } };
  return <section className="panel first-run-checklist" aria-label="Setup checklist">
    <div className="first-run-heading"><div><h2>Finish setting up <span>{steps.filter(step => step.done).length} of {steps.length}</span></h2><p>Each step ticks itself when Folio sees it done.</p></div>
      <button type="button" className="icon-button" aria-label="Hide the setup checklist" onClick={dismiss}><X size={15}/></button></div>
    <ul>{steps.map(step => <li key={step.id} className={step.done ? 'done' : ''}>
      {step.done ? <Check size={16} aria-hidden="true"/> : <Circle size={16} aria-hidden="true"/>}
      <div><strong>{step.label}<span className="sr-only">{step.done ? ' (done)' : ' (not done)'}</span></strong><small>{step.hint}</small></div>
      {!step.done && <button type="button" className="text-button" onClick={actions[step.id]}>Open</button>}
    </li>)}</ul>
  </section>;
}
