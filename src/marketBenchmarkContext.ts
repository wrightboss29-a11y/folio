import type { MarketBenchmarkQuote } from './types';
import type { Instrument } from './types';
import { isFreshMarketSnapshot, quoteSessionKey } from './marketBreadth';

export type BenchmarkRelativeMove = {symbol:string;name:string;benchmark_pct:number;difference_pp:number;timestamp:string};

/** Compare same-session observations from the same selected feed; timestamps can still differ. */
export function marketBenchmarkComparisons(subject:NonNullable<Instrument['market_quote']>,references:MarketBenchmarkQuote[],timezone:string,now=Date.now()):BenchmarkRelativeMove[]{
  if(subject.close<=0||!subject.previous_close||subject.previous_close<=0||!isFreshMarketSnapshot(subject.timestamp,timezone,now,subject.feed))return [];
  const day=quoteSessionKey(subject.timestamp,timezone),subjectMove=100*(subject.close/subject.previous_close-1);
  return references.flatMap(reference=>{
    if(reference.close==null||reference.previous_close==null||reference.previous_close<=0||!reference.timestamp||reference.feed!==subject.feed)return [];
    if(quoteSessionKey(reference.timestamp,timezone)!==day||!isFreshMarketSnapshot(reference.timestamp,timezone,now,reference.feed))return [];
    const benchmark=100*(reference.close/reference.previous_close-1);
    return [{symbol:reference.symbol,name:reference.name,benchmark_pct:benchmark,difference_pp:subjectMove-benchmark,timestamp:reference.timestamp}];
  });
}
