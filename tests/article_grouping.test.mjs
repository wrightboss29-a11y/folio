import assert from 'node:assert/strict';
import { test } from 'node:test';
import { groupSavedArticles } from '../src/marketStoryUtils.ts';

test('one saved article retains all ticker links and its original reader id', () => {
  const url = 'https://semiengineering.com/strategic-challenges-and-options-for-nvidia/';
  const articles = groupSavedArticles([
    { id: 'first', symbol: 'ORCL', url },
    { id: 'second', symbol: 'CRWV, MSFT', url: url + '?utm_source=news' },
    { id: 'third', symbol: 'INTC', url: url.replace('://', '://www.') },
    { id: 'unlinked-1', symbol: 'MSFT', url: '' },
    { id: 'unlinked-2', symbol: 'ORCL', url: '' },
  ]);
  assert.deepEqual(articles.map(article => article.id), ['first', 'unlinked-1', 'unlinked-2']);
  assert.equal(articles[0].linkedSymbols, 'CRWV, INTC, MSFT, ORCL');
  assert.equal(articles[0].symbol, 'ORCL');
});
