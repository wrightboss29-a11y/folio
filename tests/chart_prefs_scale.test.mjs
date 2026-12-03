import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanChartPrefs, readChartPrefs, saveChartPrefs, DEFAULT_CHART_PREFS, CHART_PREFS_KEY } from '../src/chartPrefs.ts';
import { priceDomain, priceFraction, priceAtFraction } from '../src/chartScale.ts';
import { barCopyText } from '../src/chartCopy.ts';

test('chart prefs: each field is validated on its own', () => {
  assert.deepEqual(cleanChartPrefs(null), DEFAULT_CHART_PREFS);
  assert.deepEqual(cleanChartPrefs({ range: 21, chartType: 'line', sma20: false, log: true, volume: 'yes' }),
    { range: 21, chartType: 'line', sma20: false, sma50: true, sma200: false, volume: true, log: true });
  assert.equal(cleanChartPrefs({ range: 7 }).range, 63);
  assert.equal(cleanChartPrefs({ range: '1D' }).range, '1D');
  assert.equal(cleanChartPrefs({ chartType: 'bars' }).chartType, 'candles');
});

test('chart prefs: read and save through a storage stand-in, and survive a broken one', () => {
  const data = {};
  const storage = { getItem: key => data[key] ?? null, setItem: (key, value) => { data[key] = value; } };
  assert.equal(saveChartPrefs({ ...DEFAULT_CHART_PREFS, range: 252, sma200: true }, storage), true);
  assert.deepEqual(readChartPrefs(storage), { ...DEFAULT_CHART_PREFS, range: 252, sma200: true });
  data[CHART_PREFS_KEY] = '{not json';
  assert.deepEqual(readChartPrefs(storage), DEFAULT_CHART_PREFS);
  assert.equal(saveChartPrefs(DEFAULT_CHART_PREFS, { setItem() { throw new Error('full'); } }), false);
  assert.equal(saveChartPrefs(DEFAULT_CHART_PREFS, null), false);
});

test('linear domain matches the original padding rule', () => {
  const domain = priceDomain(100, 120, false);
  assert.deepEqual(domain, { min: 99, max: 121, log: false });
  assert.equal(priceFraction(99, domain), 0); assert.equal(priceFraction(121, domain), 1);
  assert.equal(priceAtFraction(0.5, domain), 110);
  assert.deepEqual(priceDomain(Infinity, -Infinity, false), { min: 0, max: 1, log: false });
});

test('log domain is used only for positive prices, and doubling moves equal distances', () => {
  const domain = priceDomain(50, 200, true);
  assert.equal(domain.log, true);
  const a = priceFraction(100, domain) - priceFraction(50, domain), b = priceFraction(200, domain) - priceFraction(100, domain);
  assert.ok(Math.abs(a - b) < 1e-9);
  assert.ok(Math.abs(priceAtFraction(priceFraction(123, domain), domain) - 123) < 1e-9);
  assert.equal(priceDomain(0, 10, true).log, false);
  assert.equal(priceDomain(-1, 10, true).log, false);
});

test('copy text only includes what the saved bar has', () => {
  assert.equal(barCopyText('AAA', 'Dec 2, 2026', { open: 10, high: 11, low: 9.5, close: 10.5, volume: 1200 }),
    'AAA Dec 2, 2026: close 10.50 (open 10.00, high 11.00, low 9.50), volume 1200 (saved price)');
  assert.equal(barCopyText('AAA', 'Dec 2, 3:45 PM', { close: 10.5, volume: 0 }), 'AAA Dec 2, 3:45 PM: close 10.50 (saved price)');
});
