import {test} from 'node:test';
import assert from 'node:assert/strict';
import {canonicalNewsUrl,hasDuplicateCanonicalSource,newsCardIdentity} from '../src/newsComparison.js';

test('news cards use a shared source link even when headlines differ',()=>{
 assert.equal(newsCardIdentity('https://publisher.example/article?utm_source=a','first headline'),newsCardIdentity('https://www.publisher.example/article','different headline'));
 assert.notEqual(newsCardIdentity('','first record'),newsCardIdentity('','second record'));
});

test('canonical story links collapse www, fragments and known tracking parameters',()=>{
 const selected=[{url:'https://publisher.example/story?id=42&utm_source=folio#section'}];
 const copy={url:'https://www.publisher.example/story?utm_campaign=digest&id=42&fbclid=tracking'};
 assert.equal(hasDuplicateCanonicalSource(selected,copy),true);
 assert.equal(canonicalNewsUrl(selected[0].url),canonicalNewsUrl(copy.url));
});

test('query parameter order does not create duplicate article cards',()=>{
 const a='https://publisher.example/story?edition=us&id=42&utm_source=folio';
 const b='https://publisher.example/story?id=42&edition=us';
 assert.equal(newsCardIdentity(a,'a'),newsCardIdentity(b,'b'));
 assert.notEqual(canonicalNewsUrl(b),canonicalNewsUrl('https://publisher.example/story?id=43&edition=us'));
});

test('meaningful article IDs, non-www hosts, schemes and unknown query parameters remain distinct',()=>{
 const selected=[{url:'https://publisher.example/story?id=42&utm_source=folio'}];
 for(const url of [
  'https://publisher.example/story?id=43&utm_source=folio',
  'https://other.example/story?id=42&utm_source=folio',
  'http://publisher.example/story?id=42&utm_source=folio',
  'https://publisher.example/story?id=42&edition=full',
 ])assert.equal(hasDuplicateCanonicalSource(selected,{url}),false,url);
});

test('invalid and empty URLs do not fabricate an article identity',()=>{
 assert.equal(canonicalNewsUrl('javascript:alert(1)'),null);
 assert.equal(hasDuplicateCanonicalSource([{url:''}],{url:''}),false);
});
