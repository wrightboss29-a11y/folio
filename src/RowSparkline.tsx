import SessionSparkline from './SessionSparkline';
import { quoteSessionKey } from './marketBreadth';
import { useSessionBars } from './useSessionCharts';
import type { Instrument } from './types';

/** Compact intraday line for a list row. Only confirmed, active companies can be charted by the service. */
export default function RowSparkline({instrument}:{instrument:Instrument}) {
  const eligible=instrument.verified&&instrument.status==='watching';
  const quote=instrument.market_quote;
  const charts=useSessionBars([instrument.symbol],{feed:quote?.feed,enabled:eligible});
  if(!eligible)return <small className="session-sparkline-empty session-sparkline-compact" title="Intraday lines are saved only for confirmed companies you are watching">No intraday data<span className="session-sparkline-why">: not a watched, confirmed company</span></small>;
  const session=quoteSessionKey(quote?.timestamp||instrument.quote?.date||'')||undefined;
  return <SessionSparkline compact symbol={instrument.symbol} bars={charts.barsFor(instrument.symbol)} session={session} status={charts.statusFor(instrument.symbol)}/>;
}
