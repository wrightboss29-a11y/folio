export type CompanyCoverageFilter = 'all' | 'no-story' | 'no-recent-check' | 'connector-check' | 'source-attention';

export type CompanyCoverageLike = {
  count: number;
  sourceState: string;
  hasRecentCheck: boolean;
  hasPausedFeed: boolean;
};

export function filterCompanyCoverage<T extends CompanyCoverageLike>(
  rows: T[],
  filter: CompanyCoverageFilter,
): T[] {
  if (filter === 'all') return rows;
  if (filter === 'no-story') return rows.filter(row => row.count === 0);
  if (filter === 'no-recent-check') return rows.filter(row => !row.hasRecentCheck);
  if (filter === 'connector-check') {
    return rows.filter(row => ['Check pending', 'Pending', 'Needs setup', 'No issuer source mapped'].includes(row.sourceState));
  }
  return rows.filter(row => row.hasPausedFeed || ['Unavailable', 'Paused'].includes(row.sourceState));
}
