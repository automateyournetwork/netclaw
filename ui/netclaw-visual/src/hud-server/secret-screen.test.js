import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import { screenFreeText } from './secret-screen.js';

const fixture = JSON.parse(fs.readFileSync(new URL('../../../../tests/fixtures/secret-screen-209.json', import.meta.url)));

test('the shared secret-screen fixture: every reject and accept case, with the known secrets', () => {
  assert.equal(fixture.schemaVersion, 1);
  const known = fixture.known;
  for (const { case: name, text } of fixture.reject) assert.notEqual(screenFreeText(text, { known }), null, name);
  for (const { case: name, text } of fixture.accept) assert.equal(screenFreeText(text, { known }), null, name);
  assert.equal(screenFreeText(fixture.reject.find(c => c.case === 'known_substring').text), null);   // only as known
  assert.equal(screenFreeText(42), 'not_text');
  assert.equal(screenFreeText('ordinary text', { known: ['', null] }), null);
});
