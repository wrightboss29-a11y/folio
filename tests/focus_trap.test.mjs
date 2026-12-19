import test from 'node:test';
import assert from 'node:assert/strict';
import { reachable, wrapTarget } from '../src/focusTrap.ts';

const el = (name, { tabIndex = 0, disabled = false, hidden = false } = {}) => ({
  name, tabIndex, hasAttribute: a => a === 'disabled' && disabled, closest: s => (s === '[hidden]' && hidden ? {} : null),
});

test('reachable drops disabled, roving tabIndex=-1 and hidden-panel elements', () => {
  const list = [el('tab-quick'), el('tab-all', { tabIndex: -1 }), el('input'), el('off', { disabled: true }), el('hidden-btn', { hidden: true }), el('last')];
  assert.deepEqual(reachable(list).map(x => x.name), ['tab-quick', 'input', 'last']);
});

test('wrapTarget wraps only from the first or last reachable element', () => {
  const [a, b, c] = ['a', 'b', 'c'].map(n => el(n));
  assert.equal(wrapTarget([a, b, c], c, false), a);
  assert.equal(wrapTarget([a, b, c], a, true), c);
  assert.equal(wrapTarget([a, b, c], b, false), null);
  assert.equal(wrapTarget([a, b, c], b, true), null);
  assert.equal(wrapTarget([], a, false), null);
});
