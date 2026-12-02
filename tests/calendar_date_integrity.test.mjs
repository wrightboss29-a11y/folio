import test from 'node:test';
import assert from 'node:assert/strict';
import {calendarEventDateKey,buildCalendarIcs,formatEventDate} from '../src/calendar.ts';
import {isUpcomingCalendarEvent} from '../src/calendarFilters.ts';
const fed={id:'fed',symbol:'MACRO',kind:'macro',title:'Meeting',summary:'',url:'https://example.com',published_at:'2026-10-01T00:00:00Z',occurs_at:'2026-10-28T04:00:00Z',source:'Federal Reserve FOMC Calendar'};
const issuer={...fed,id:'msft',symbol:'MSFT',kind:'earnings',occurs_at:'2026-10-28T16:00:00Z',source:'Microsoft (date only)'};
test('source dates survive a device in another time zone and export as all-day',()=>{
 assert.equal(calendarEventDateKey(fed,'America/Los_Angeles'),'2026-10-28');
 assert.equal(calendarEventDateKey(issuer,'America/New_York'),'2026-10-28');
 assert.match(formatEventDate(issuer,new Date(issuer.occurs_at),'America/New_York'),/Oct 28, 2026 · date only/);
 assert.equal(isUpcomingCalendarEvent(issuer,new Date('2026-10-29T02:00:00Z'),'America/New_York'),true);
 const ics=buildCalendarIcs([fed,issuer],new Date('2026-10-28T12:00:00Z'),'America/New_York');
 assert.equal((ics.match(/DTSTART;VALUE=DATE:20261028/g)||[]).length,2);
});
