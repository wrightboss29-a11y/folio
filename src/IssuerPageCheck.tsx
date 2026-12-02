type IssuerPageCheckState = {
  status: string;
  last_attempt: string | null;
  last_success: string | null;
  next_attempt_at: string | null;
};

function date(value?: string | null) {
  if (!value) return 'Date unavailable';
  const parsed = new Date(value);
  return Number.isFinite(parsed.getTime())
    ? parsed.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
    : 'Date unavailable';
}

export function IssuerPageCheck({ check }: { check: IssuerPageCheckState }) {
  const status = check.status === 'ok'
    ? 'succeeded'
    : check.status === 'superseded'
      ? 'discarded after the saved source changed'
      : check.status;

  return <p className="news-history-update-note" role="status">
    Last issuer-page check: {status} · {date(check.last_attempt)}.
    {check.last_success && check.status !== 'ok' && <> Last successful check: {date(check.last_success)}.</>}
    {check.next_attempt_at && <> Next eligible check: {date(check.next_attempt_at)}.</>}
    {' '}Checks for recent AMD and Intel releases target six-hour intervals and may be delayed by source access rules. A successful check records readable page text; it does not establish a complete release or confirm that no other news occurred.
  </p>;
}
