import { ExternalLink } from 'lucide-react';
import './news-source-summary.css';

export type CitedNewsSummary = { text: string; source_ids: string[] };
type SummaryEvidence = { id: string; title: string; source: string; url: string };

function safeUrl(value: string) {
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'https:' && !parsed.username && !parsed.password ? parsed.href : undefined;
  } catch { return undefined; }
}

/** Keep the source-only paraphrase separate from the model's possible inferences. */
export function NewsSourceSummary({ summary, evidence }: { summary?: CitedNewsSummary; evidence: SummaryEvidence[] }) {
  if (!summary?.text) return null;
  return <section className="news-source-summary" aria-label="Neutral AI story summary">
    <h4>Neutral AI summary</h4>
    <p>{summary.text}</p>
    <span className="citation-row">{summary.source_ids.map(id => {
      const source = evidence.find(item => item.id === id);
      if (!source) return <small key={id}>Source unavailable</small>;
      const href = safeUrl(source.url);
      return href
        ? <a key={id} href={href} target="_blank" rel="noreferrer">Summary source: {source.source || source.title} <ExternalLink size={11}/></a>
        : <small key={id}>Summary source: {source.source || source.title}</small>;
    })}</span>
    <small className="research-muted">Paraphrases only the selected saved story. It is not an independent fact check or AI inference.</small>
  </section>;
}
