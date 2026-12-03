// Setup checklist: every step is ticked from something Folio can actually see, never from a click on the list itself.
export const NOTIFICATION_TESTED_KEY = 'folio-notification-tested-v1';
export const CHECKLIST_DISMISSED_KEY = 'folio-setup-checklist-dismissed-v1';

export type ChecklistInput = { priceKeySaved: boolean; confirmedCompanies: number; holdings: number; notificationTested: boolean };
export type ChecklistStep = { id: 'keys' | 'company' | 'holding' | 'notifications'; label: string; hint: string; done: boolean };

export function checklistSteps(input: ChecklistInput): ChecklistStep[] {
  return [
    { id: 'keys', label: 'Save a price-data key', hint: 'Alpaca or Massive keys. Without one, prices stay empty.', done: input.priceKeySaved },
    { id: 'company', label: 'Confirm a company', hint: 'Add a company, or confirm the identity of one you follow.', done: input.confirmedCompanies > 0 },
    { id: 'holding', label: 'Add a holding', hint: 'Optional: enter shares and cost to see portfolio figures.', done: input.holdings > 0 },
    { id: 'notifications', label: 'Test notifications', hint: 'Send a test and check that it reaches this device.', done: input.notificationTested },
  ];
}

export const checklistComplete = (steps: ChecklistStep[]) => steps.every(step => step.done);

type Reader = Pick<Storage, 'getItem'> | undefined;
type Writer = Pick<Storage, 'setItem'> | undefined;

export const readNotificationTested = (store: Reader): boolean => { try { return !!store?.getItem(NOTIFICATION_TESTED_KEY); } catch { return false; } };
/** Called only when a test notification was actually sent or shown. */
export const markNotificationTested = (store: Writer, now = new Date()) => { try { store?.setItem(NOTIFICATION_TESTED_KEY, now.toISOString()); } catch { /* the step then stays open */ } };
export const readChecklistDismissed = (store: Reader): boolean => { try { return store?.getItem(CHECKLIST_DISMISSED_KEY) === '1'; } catch { return false; } };
