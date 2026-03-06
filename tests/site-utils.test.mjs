import test from 'node:test';
import assert from 'node:assert/strict';

import { detectLanguage, sortDatesDesc } from '../docs/assets/site-utils.js';

test('detectLanguage prefers Portuguese when browser languages include pt', () => {
  assert.equal(detectLanguage(['pt-PT', 'en-GB']), 'pt-PT');
});

test('detectLanguage defaults to British English', () => {
  assert.equal(detectLanguage(['fr-FR', 'de-DE']), 'en-GB');
  assert.equal(detectLanguage([]), 'en-GB');
});

test('sortDatesDesc sorts ISO dates newest first', () => {
  assert.deepEqual(sortDatesDesc(['2026-03-06', '2026-03-04', '2026-03-05']), [
    '2026-03-06',
    '2026-03-05',
    '2026-03-04',
  ]);
});
