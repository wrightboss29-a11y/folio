export type MoveAnalysisJob = { id: string; created_at: string };

/** Return the newest automatically generated price-move analyses only. */
export function recentMoveAnalyses<T extends MoveAnalysisJob>(jobs: T[], limit = 12): T[] {
  return jobs
    .filter(job => job.id.startsWith('auto-move:'))
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
    .slice(0, limit);
}
