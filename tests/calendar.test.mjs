import test from 'node:test';
import assert from 'node:assert/strict';
import { buildCalendarIcs, calendarCategory, calendarDateKey, calendarEventDateKey, formatEventDate, formatEventTime, monthGridDays } from '../src/calendar.ts';

const event = (kind, source = 'Company feed') => ({ id:'e', symbol:'NVDA', kind, title:'Event', summary:'', url:'https://example.com', published_at:'2026-10-01T12:00:00Z', occurs_at:'2026-10-21T20:00:00Z', source });

test('calendar groups the main event types into independently filterable categories', () => {
  assert.equal(calendarCategory(event('earnings')), 'earnings');
  assert.equal(calendarCategory(event('company')), 'company');
  assert.equal(calendarCategory(event('macro')), 'economic');
  assert.equal(calendarCategory(event('macro', 'Federal Reserve FOMC Calendar')), 'fed');
  assert.equal(calendarCategory(event('other')), 'other');
});

test('date-only Fed meetings never display their storage timestamp as an exact meeting time', () => {
  const meeting = event('macro', 'Federal Reserve FOMC Calendar');
  const storedDate = new Date('2026-10-28T04:00:00Z');
  assert.equal(formatEventTime(meeting, storedDate), 'Date only');
  assert.doesNotMatch(formatEventDate(meeting, storedDate), /\b(?:AM|PM)\b|:\d{2}/);
  assert.match(formatEventDate(event('earnings'), storedDate), /\b(?:AM|PM)\b/);
});

test('month grid starts Monday and covers the complete month in whole weeks', () => {
  const days = monthGridDays(new Date(2026, 9, 18));
  assert.equal(days.length % 7, 0);
  assert.equal(days[0].getDay(), 1);
  assert.equal(days.at(-1).getDay(), 0);
  assert.equal(days.filter(day => day.getMonth() === 9).length, 31);
});

test('February leap years and local date keys stay calendar based', () => {
  const days = monthGridDays(new Date(2024, 1, 15));
  assert.equal(days.filter(day => day.getMonth() === 1).length, 29);
  assert.equal(calendarDateKey(new Date(2026, 9, 21)), '2026-10-21');
});

test('calendar export keeps date-only events all-day and includes source links', () => {
  const moment = new Date('2026-10-20T18:00:00Z');
  const dateOnly = { ...event('company', 'Bloom Energy Event Calendar (date only)'), title:'BE · Investor day', occurs_at:'2026-10-22T16:00:00Z', summary:'Official date; no time supplied.' };
  const allDayToday = { ...event('macro', 'Federal Reserve FOMC Calendar'), id:'fed-today', title:'Fed meeting date', occurs_at:'2026-10-20T16:00:00Z' };
  const timed = { ...event('earnings'), occurs_at:'2026-10-23T20:30:00Z', title:'NVDA Q3 earnings' };
  const past = { ...event('company'), occurs_at:'2026-10-19T12:00:00Z' };
  const ics = buildCalendarIcs([dateOnly, allDayToday, timed, past], moment);
  const unfolded = ics.replace(/\r\n /g, '');
  assert.match(ics, /X-WR-CALNAME:Folio Market Calendar/);
  assert.equal((ics.match(/TRANSP:TRANSPARENT/g) || []).length, 3);
  assert.match(ics, /DTSTART;VALUE=DATE:20261022\r\nDTEND;VALUE=DATE:20261023/);
  assert.match(ics, /DTSTART;VALUE=DATE:20261020\r\nDTEND;VALUE=DATE:20261021/);
  assert.match(ics, /DTSTART:20261023T203000Z/);
  assert.ok(unfolded.includes('DESCRIPTION:Official date\\; no time supplied.\\nSource: Bloom Energy Event Calendar (date only)\\nhttps://example.com'));
  assert.doesNotMatch(ics, /20261019/);
});

test('calendar export escapes event text and folds long UTF-8 lines safely', () => {
  const moment = new Date('2026-10-20T12:00:00Z');
  const item = { ...event('company'), title:`Launch, update; and\n${'é'.repeat(90)}`, summary:'Source says "new product".' };
  const ics = buildCalendarIcs([item], moment);
  assert.match(ics, /SUMMARY:Launch\\, update\\; and\\n/);
  assert.ok(ics.includes('\r\n '));
  for (const line of ics.split('\r\n')) {
    assert.ok(new TextEncoder().encode(line).length <= 75, `oversized ICS line (${new TextEncoder().encode(line).length} bytes)`);
  }
});

test('calendar export prevents lone carriage returns from adding calendar properties', () => {
  const moment = new Date('2026-10-20T12:00:00Z');
  const item = { ...event('company'), title:'Quarterly results\rBEGIN:VEVENT' };
  const ics = buildCalendarIcs([item], moment);
  assert.ok(ics.includes('SUMMARY:Quarterly results\\nBEGIN:VEVENT'));
  assert.equal(ics.split('\r\n').filter(line => line === 'BEGIN:VEVENT').length, 1);
});

test('timed events use the configured timezone for date and time',()=>{
 const item={...event('earnings'),occurs_at:'2026-10-29T01:30:00Z'};
 const when=new Date(item.occurs_at);
 assert.equal(calendarEventDateKey(item,'America/New_York'),'2026-10-28');
 assert.match(formatEventDate(item,when,'America/New_York'),/Oct 28, 2026, 9:30 PM/);
 assert.match(formatEventTime(item,when,'America/New_York'),/9:30 PM/);
});

