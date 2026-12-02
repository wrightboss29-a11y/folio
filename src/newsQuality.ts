/** Keep the first paragraph unless it is an exact repeated headline. */
export function displayNewsExcerpt(title: string, text: string): string {
  const lines=text.trim().split(/\r?\n/);
  if(lines.length>1 && lines[0].trim()===title.trim()) lines.shift();
  return lines.join('\n').trim();
}

/** Match the backend auto-review gate for title-only publisher feeds. */
export function hasSubstantiveNewsExcerpt(title: string, summary: string): boolean {
  const normalize = (value: string) => value.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const titleWords = new Set(normalize(title).split(/\s+/).filter(Boolean));
  const detailWords = normalize(summary).split(/\s+/).filter(word => word && !titleWords.has(word));
  const detail = detailWords.join(' ');
  return detailWords.length >= 8 && detail.length >= 45;
}

/** Keep historical publisher AI output from reading like verified analysis if
 * the stored source was only a headline or similarly thin excerpt. */
export function isLimitedPublisherAnalysis(evidence: { title: string; text: string; source: string }[]): boolean {
  if (evidence.length !== 1) return false;
  const item = evidence[0];
  if (!/publisher news/i.test(item.source || '')) return false;
  const excerpt = item.text.split('\n').slice(1).join('\n');
  return !hasSubstantiveNewsExcerpt(item.title, excerpt);
}

/** Historical earnings-event briefs with SEC facts from only one period per
 * metric cannot support trend language, even when several metrics are cited. */
export function isLimitedEarningsPeriodAnalysis(evidence: { id: string; source: string }[]): boolean {
  const secFacts = evidence.filter(item => /SEC CompanyFacts/i.test(item.source || '') && item.id.startsWith('sec-fact:'));
  if (!secFacts.length) return false;
  const periodsByMetric = new Map<string, Set<string>>();
  for (const item of secFacts) {
    const [, , metric, period] = item.id.split(':');
    if (!metric || !period) continue;
    const periods = periodsByMetric.get(metric) ?? new Set<string>();
    periods.add(period);
    periodsByMetric.set(metric, periods);
  }
  return ![...periodsByMetric.values()].some(periods => periods.size >= 2);
}

/** Detect earnings briefs whose supposed inference only repeats the linked figure. */
export function hasEarningsFactRestatement(result: {
  facts: { quote: string; source_id: string }[];
  reasoning: { text: string; source_ids: string[] }[];
}): boolean {
  return result.reasoning.some(item => {
    if (!/\bmost recent comparable reported period\b/i.test(item.text)) return false;
    return result.facts.some(fact => {
      if (!item.source_ids.includes(fact.source_id)) return false;
      const value = fact.quote.match(/\b-?\d[\d,.]*(?:\.\d+)?\b/)?.[0];
      return !!value && item.text.includes(value);
    });
  });
}

/** Hide generated explanations for a leadership departure when the saved
 * source announces the departure but gives no reason. Preserve the source
 * facts and unrelated, non-causal analysis. */
export function screenUnsupportedLeadershipCauses<T extends {
  reasoning: { text: string; source_ids: string[] }[];
  uncertainties?: string[];
  evidence: { title?: string; text?: string }[];
}>(result: T): { reasoning: T['reasoning']; hiddenCount: number } {
  const sourceText = result.evidence.map(item => `${item.title || ''}\n${item.text || ''}`).join('\n');
  const departureAnnounced = /\b(?:resign(?:ed|ation)?|stepp?ing down|departure|depart(?:ed|ing)|retir(?:ed|ement)|leav(?:e|ing)|succession)\b/i.test(sourceText);
  const sourceGivesReason = /\b(?:because|due to|citing|reason(?:s)? (?:for|behind)|as a result of|in response to|personal reasons|health reasons|family reasons|to pursue|to focus on|to spend more time|amid (?:an? )?(?:investigation|conflict|dispute|disagreement)|over (?:an? )?(?:conflict|dispute|disagreement)|forced out)\b/i.test(sourceText);
  const uncertaintySaysReasonUnknown = (result.uncertainties || []).some(text =>
    /\b(?:reasons?|causes?|motives?|why)\b/i.test(text) &&
    /\b(?:not provided|not disclosed|not specified|not stated|unknown|unclear|unspecified)\b/i.test(text));
  const specificCause = /\b(?:power struggles?|internal.{0,32}(?:conflict|dispute|struggle|turmoil)|forced out|disagreement|falling out|tensions?|leadership pressure|internal dynamics)\b/i;
  const sourceHasSpecificCause = specificCause.test(sourceText);
  const hasUnsupportedSpecificCause = result.reasoning.some(item => specificCause.test(item.text)) && !sourceHasSpecificCause;
  if ((!departureAnnounced || sourceGivesReason) && !uncertaintySaysReasonUnknown && !hasUnsupportedSpecificCause) {
    return { reasoning: result.reasoning, hiddenCount: 0 };
  }
  const unsupportedCause = /\b(?:power struggles?|internal.{0,32}(?:conflict|dispute|struggle|turmoil)|because|due to|caused by|result(?:s|ed)? from|stem(?:s|med)? from|forced out|disagreement|falling out|tensions?|motive|reason for (?:the )?(?:departure|resignation))\b/i;
  const reasoning = result.reasoning.filter(item => {
    if (!unsupportedCause.test(item.text)) return true;
    if (specificCause.test(item.text) && !sourceHasSpecificCause) return false;
    if (uncertaintySaysReasonUnknown || (departureAnnounced && !sourceGivesReason)) return false;
    return true;
  });
  return { reasoning, hiddenCount: result.reasoning.length - reasoning.length };
}

/** Remove repeated long sentences from an AI scope note at display time. */
export function uniqueAnalysisScopeNote(note?: string, alreadyDisplayed: string[] = []): string {
  if (!note?.trim()) return '';
  const tokens = (value: string) => value.toLocaleLowerCase('en-US').match(/[a-z0-9]+/gu) || [];
  const repeats = (left: string, right: string) => {
    const a = new Set(tokens(left));
    const b = new Set(tokens(right));
    if (a.size < 8 || b.size < 8) return false;
    const shared = [...a].filter(token => b.has(token)).length;
    return shared / (a.size + b.size - shared) >= 0.9;
  };
  const seen = alreadyDisplayed.flatMap(value => value.trim().replace(/\s+/g, ' ').split(/(?<=[.!?])\s+/u));
  const sentences = note.trim().replace(/\s+/g, ' ').split(/(?<=[.!?])\s+/u);
  const unique: string[] = [];
  for (const sentence of sentences) {
    if (tokens(sentence).length >= 8 && seen.some(previous => repeats(sentence, previous))) continue;
    if (tokens(sentence).length >= 8) seen.push(sentence);
    unique.push(sentence);
  }
  return unique.join(' ').trim();
}

/** Keep a multi-source briefing from appearing as if it analyzed one story. */
export function newsAnalysisForStory<T extends { status?: string; story_evidence_id?: string | null; story_evidence_revision?: number; story_key?: string | null; result?: { evidence?: { id: string }[] } | null }>(jobs: T[], evidenceId: string, storyKey?: string | null, revision?: number): T | undefined {
  const matching=jobs.filter(job => job.story_evidence_id === evidenceId ||
    (!!storyKey && job.story_key === storyKey) ||
    (job.story_evidence_id === undefined && job.result?.evidence?.length === 1 && job.result.evidence[0].id === evidenceId));
  const current=revision===undefined?matching:matching.filter(job => (job.story_evidence_revision ?? 1) === revision);
  // Prefer a usable review when duplicate feed records have different statuses.
  return current.find(job => job.status === 'ready') || current.find(job => job.status === 'running') ||
    current.find(job => job.status === 'queued') || current[0];
}
