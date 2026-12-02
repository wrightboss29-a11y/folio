import test from 'node:test';
import assert from 'node:assert/strict';
import { aiReadiness } from '../src/aiReadiness.ts';

test('AI badge is ready only when the configured model is available', () => {
  const worker = { status: 'ready', message: 'Local models available.', models: ['llama3.2:3b'] };
  assert.equal(aiReadiness(true, 'llama3.2:3b', worker).label, 'Local AI ready');
  assert.equal(aiReadiness(true, 'other-model', worker).label, 'Configured model unavailable');
  assert.equal(aiReadiness(true, '', worker).label, 'Choose an AI model');
});

test('AI badge distinguishes disabled, offline, and unchecked states', () => {
  const make = (status) => ({ status, message: `Worker ${status}`, models: [] });
  assert.equal(aiReadiness(false, 'llama3.2:3b', make('offline')).label, 'Local AI off');
  assert.equal(aiReadiness(true, 'llama3.2:3b', make('offline')).label, 'AI worker offline');
  assert.equal(aiReadiness(true, 'llama3.2:3b', make('setup')).label, 'AI setup not checked');
});
