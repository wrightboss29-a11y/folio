import test from 'node:test';
import assert from 'node:assert/strict';
import { moveCalendarDay } from '../src/calendarNavigation.ts';

test('arrows move by day and week across month and year boundaries', () => {
  assert.equal(moveCalendarDay('2026-12-31', 'ArrowRight'), '2027-01-01');
  assert.equal(moveCalendarDay('2026-03-01', 'ArrowLeft'), '2026-02-28');
  assert.equal(moveCalendarDay('2026-12-02', 'ArrowDown'), '2026-12-09');
  assert.equal(moveCalendarDay('2026-01-03', 'ArrowUp'), '2025-12-27');
});

test('Home and End jump to Monday and Sunday of the same week', () => {
  assert.equal(moveCalendarDay('2026-12-02', 'Home'), '2026-11-30'); // Wednesday -> Monday
  assert.equal(moveCalendarDay('2026-12-02', 'End'), '2026-12-06');
  assert.equal(moveCalendarDay('2026-11-30', 'Home'), '2026-11-30');
  assert.equal(moveCalendarDay('2026-12-06', 'End'), '2026-12-06');
});

test('PageUp and PageDown change month and clamp the day', () => {
  assert.equal(moveCalendarDay('2026-01-31', 'PageDown'), '2026-02-28');
  assert.equal(moveCalendarDay('2028-03-31', 'PageUp'), '2028-02-29');
  assert.equal(moveCalendarDay('2026-12-15', 'PageDown'), '2027-01-15');
});

test('other keys and malformed dates are ignored', () => {
  assert.equal(moveCalendarDay('2026-12-02', 'a'), null);
  assert.equal(moveCalendarDay('nope', 'ArrowLeft'), null);
});
