import type { Bar } from './types';

export type SessionVwapPoint = {
  value: number;
  upper1: number;
  lower1: number;
  upper2: number;
  lower2: number;
};

export type SessionVwap = {
  sessionDate: string | null;
  asOf: string | null;
  barCount: number;
  points: (SessionVwapPoint | null)[];
};

const MARKET_TIME_ZONE = 'America/New_York';
const dateFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: MARKET_TIME_ZONE, year: 'numeric', month: '2-digit', day: '2-digit',
});
const timeFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: MARKET_TIME_ZONE, hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});

function parts(formatter: Intl.DateTimeFormat, value: Date) {
  return Object.fromEntries(formatter.formatToParts(value).map(item => [item.type, item.value]));
}

function regularSessionStamp(value: string) {
  const timestamp = Date.parse(value);
  if (!Number.isFinite(timestamp)) return null;
  const date = new Date(timestamp);
  const day = parts(dateFormatter, date);
  const time = parts(timeFormatter, date);
  const minute = Number(time.hour) * 60 + Number(time.minute);
  if (!day.year || !day.month || !day.day || !Number.isFinite(minute)) return null;
  return { day: `${day.year}-${day.month}-${day.day}`, minute };
}

/**
 * Calculate a regular-session bar VWAP approximation. Each point uses HLC3
 * weighted by the saved one-minute bar volume; it is not trade-by-trade VWAP.
 * The returned point array is aligned with the input bars.
 */
export function sessionBarVwap(bars: Bar[]): SessionVwap {
  const points: (SessionVwapPoint | null)[] = Array.from({ length: bars.length }, () => null);
  const stamps = bars.map(bar => regularSessionStamp(bar.date));
  const latestRegularSession = stamps.reduce<string | null>((latest, stamp) =>
    stamp && stamp.minute >= 570 && stamp.minute < 960 && (!latest || stamp.day > latest) ? stamp.day : latest, null);
  if (!latestRegularSession) return { sessionDate: null, asOf: null, barCount: 0, points };

  let totalVolume = 0;
  let mean = 0;
  let weightedSquaredDeviation = 0;
  let barCount = 0;
  let asOf: string | null = null;
  for (let index = 0; index < bars.length; index++) {
    const bar = bars[index];
    const stamp = stamps[index];
    if (!stamp || stamp.day !== latestRegularSession || stamp.minute < 570 || stamp.minute >= 960) continue;
    const { high, low, close, volume } = bar;
    if (![high, low, close, volume].every(Number.isFinite)
      || high! <= 0 || low! <= 0 || close <= 0 || high! < low!
      || close < low! || close > high! || volume <= 0) continue;
    const typicalPrice = (high! + low! + close) / 3;
    const nextVolume = totalVolume + volume;
    const delta = typicalPrice - mean;
    const nextMean = mean + delta * volume / nextVolume;
    weightedSquaredDeviation += volume * delta * (typicalPrice - nextMean);
    totalVolume = nextVolume;
    mean = nextMean;
    barCount++;
    asOf = bar.date;
    const deviation = Math.sqrt(Math.max(0, weightedSquaredDeviation / totalVolume));
    if (![mean, deviation].every(Number.isFinite)) continue;
    points[index] = {
      value: mean,
      upper1: mean + deviation, lower1: mean - deviation,
      upper2: mean + 2 * deviation, lower2: mean - 2 * deviation,
    };
  }
  return { sessionDate: latestRegularSession, asOf, barCount, points };
}
