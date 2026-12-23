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
  assert.deepEqual(articles[0].alternate_records.map(article => article.id), ['second', 'third']);
});

test('identical record IDs are not duplicated, but different origins remain distinct', () => {
  const article = {id:'one', origin:'company', symbol:'NVDA', url:'https://example.com/article'};
  const group = groupSavedArticles([article, {...article, symbol:'AMD'}, {...article, origin:'market'}])[0];
  assert.equal(group.linkedSymbols, 'AMD, NVDA');
  assert.deepEqual(group.alternate_records.map(item => item.origin), ['market']);
});
