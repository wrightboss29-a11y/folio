export type DiscoveryLeadCategory = 'official' | 'article' | 'analysis' | 'reference' | 'index' | 'unclear';

export type DiscoveryLeadQualityInput = {
  title?: string | null;
  snippet?: string | null;
  site?: string | null;
  original_urls?: string[] | null;
};

export type DiscoveryLeadQuality = {
  category: DiscoveryLeadCategory;
  label: string;
  reason: string;
  rank: number;
};

const labels: Record<DiscoveryLeadCategory, string> = {
  official: 'Likely company update',
  article: 'Likely news article',
  analysis: 'Likely analysis or opinion',
  reference: 'Likely quote or profile page',
  index: 'Likely news or search index',
  unclear: 'Unclear result type',
};

const ranks: Record<DiscoveryLeadCategory, number> = {
  official: 0,
  article: 1,
  analysis: 2,
  unclear: 3,
  index: 4,
  reference: 5,
};

function normalizedUrl(value: string | null | undefined): URL | null {
  try {
    const url = new URL(value || '');
    return url.protocol === 'https:' || url.protocol === 'http:' ? url : null;
  } catch {
    return null;
  }
}

export function classifyDiscoveryLead(lead: DiscoveryLeadQualityInput): DiscoveryLeadQuality {
  const url = normalizedUrl(lead.original_urls?.[0]);
  const host = url?.hostname.toLowerCase().replace(/^www\./, '') || '';
  const path = url?.pathname.toLowerCase().replace(/\/+$/, '') || '';
  const title = (lead.title || '').toLowerCase();
  const text = `${title} ${lead.snippet || ''}`.toLowerCase();

  let category: DiscoveryLeadCategory = 'unclear';
  let reason = 'The available title, snippet, and URL do not clearly identify this page type.';

  const strongOpinion = /\b(price target|stocks? to buy|should you buy|buy or sell|sell or buy|price prediction|is .{1,50} a buy|rating upgrade|rating downgrade|rated buy|rated sell)\b/i.test(title)
    || /\b(opinion|commentary|analyst forecast)\b/i.test(title);
  const marketPublisher = /^(finance\.yahoo\.com|yahoo\.com|nasdaq\.com|cnbc\.com|seekingalpha\.com|stocktwits\.com|marketwatch\.com|fidelity\.com|robinhood\.com|morningstar\.com|marketbeat\.com)$/.test(host);
  const officialHost = /^(investor|investors|ir|newsroom)\./i.test(url?.hostname || '')
    || /\/(news-events\/press-releases\/detail|investor-relations|ir\/news|company\/newsroom)(\/|$)/i.test(path);
  const officialPath = !marketPublisher && (officialHost
    || /\/(newsroom|press[-_]?releases?|investor[-_]?relations)\//i.test(`${path}/`)
    || /\/(newsroom|press[-_]?releases?|investor[-_]?relations)\b/i.test(path));
  const indexSlug = /^(default(?:\.aspx)?|media-hub|press-releases?|newsroom|events|taxonomy|term|feed|latest|index(?:\.html)?)$/i;
  const finalSegment = path.split('/').filter(Boolean).at(-1) || '';
  const newsSectionIndex = /\/(news|newsroom|press-releases?|investor-relations)(\/[^/]+)?$/i.test(path)
    && (path.split('/').filter(Boolean).length <= 2 || indexSlug.test(finalSegment));
  const indexPath = !path || newsSectionIndex
    || /\/(news-headlines|news-releases|headlines|press-releases|press-release|overview|profile|default\.aspx)$/i.test(path)
    || /\/market-activity\/(stocks|etf)\/[^/]+\/?$/i.test(path)
    || /\/(taxonomy|category|tag|topics?)\//i.test(path)
    || /^\/(news|newsroom|investors?|markets?|stocks?|tickers?|search|results|category|tag)$/.test(path);
  const articlePath = /\/(article|articles|story|stories|release|releases)\/[^/]+/i.test(path)
    || (/\/news\/[^/]+/i.test(path) && !newsSectionIndex)
    || /\/(20\d{2})\/(0?[1-9]|1[0-2])\//.test(path);
  const referencePath = /\/(quote|quotes|quote-summary|stock-profile|company-profile|symbol|symbols|ticker)\//i.test(`${path}/`)
    || /\/(etf|funds?)\/[^/]+\/?$/i.test(path)
    || /\b(stock quote|share price|market cap|stock profile|fund profile|etf overview|latest stock price|stock price, quote|\betfs?\b)\b/i.test(title)
    || (marketPublisher && /\b(quote|stock price|company profile|etf|fund|common stock)\b/i.test(title));
  const articleOpinion = articlePath && /\b(opinion|commentary|analysis|forecast|price target|rating)\b/i.test(title);

  if (strongOpinion) {
    category = 'analysis';
    reason = 'The headline uses commentary, forecast, rating, or buy/sell language; treat it as an opinion lead.';
  } else if (officialPath) {
    category = 'official';
    reason = 'The URL path resembles a company newsroom, investor-relations, or press-release section.';
  } else if (referencePath) {
    category = 'reference';
    reason = 'The URL or headline resembles a quote, fund, or company-profile page rather than a dated story.';
  } else if (indexPath) {
    category = 'index';
    reason = 'The URL resembles a section landing page, search page, or site homepage.';
  } else if (articleOpinion || /\b(opinion|commentary|analyst forecast|price target|rating upgrade|rating downgrade)\b/i.test(title)) {
    category = 'analysis';
    reason = 'The headline has an article path and includes commentary, forecast, or rating language.';
  } else if (articlePath) {
    category = 'article';
    reason = 'The URL path resembles a specific news story or dated release.';
  } else if (/\b(opinion|commentary|analyst forecast|price target|rating upgrade|rating downgrade)\b/i.test(text)) {
    category = 'analysis';
    reason = 'The title or snippet includes explicit commentary, forecast, rating, or price-target language.';
  }

  return { category, label: labels[category], reason, rank: ranks[category] };
}

export function discoveryLeadCategoryLabel(category: DiscoveryLeadCategory): string {
  return labels[category];
}

export const DISCOVERY_LEAD_CATEGORIES: DiscoveryLeadCategory[] = [
  'official', 'article', 'analysis', 'unclear', 'index', 'reference',
];
