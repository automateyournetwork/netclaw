import test from 'node:test';
import assert from 'node:assert/strict';
import { KEY, PANELS, CARD_IDS, defaults, loadNavState, saveNavState, setHidden, currentCard, cardFromHash } from './navstate.js';

const mem = (init) => { const m = new Map(init ? [[KEY, init]] : []); return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), _m: m }; };

test('nav state: defaults when nothing, garbage, wrong version or no storage', () => {
  assert.deepEqual(loadNavState(null), defaults());
  assert.deepEqual(loadNavState(mem('{not json')), defaults());
  assert.deepEqual(loadNavState(mem(JSON.stringify({ v: 2, off: true, hidden: ['c-face'] }))), defaults());
  assert.deepEqual(loadNavState({ getItem() { throw new Error('denied'); } }), defaults());
});

test('nav state: round trip keeps off + hidden; unknown or duplicate card ids are dropped', () => {
  const s = mem();
  assert.equal(saveNavState(s, { off: true, hidden: ['c-hw', 'c-mem'] }), true);
  assert.deepEqual(loadNavState(s), { v: 1, off: true, hidden: ['c-hw', 'c-mem'] });
  const dirty = mem(JSON.stringify({ v: 1, off: 'yes', hidden: ['c-hw', 'c-hw', '<img onerror=x>', 'c-nope'] }));
  assert.deepEqual(loadNavState(dirty), { v: 1, off: false, hidden: ['c-hw'] });   // off must be exactly true; ids must be real panels
});

test('nav state: saving without storage or with a throwing storage reports false and never throws', () => {
  assert.equal(saveNavState(null, defaults()), false);
  assert.equal(saveNavState({ setItem() { throw new Error('quota'); } }, defaults()), false);
});

test('setHidden: hides, shows, never mutates, ignores non-panels', () => {
  const a = ['c-hw'];
  const b = setHidden(a, 'c-mem', true);
  assert.deepEqual(a, ['c-hw']); assert.deepEqual(b, ['c-hw', 'c-mem']);
  assert.deepEqual(setHidden(b, 'c-hw', false), ['c-mem']);
  assert.deepEqual(setHidden(b, 'c-mem', true), ['c-hw', 'c-mem']);        // hiding twice does not duplicate
  assert.deepEqual(setHidden(b, 'grid', true), b);                          // not a panel
});

test('every panel the menu lists exists in the page markup and is a jump link', async () => {
  const { readFileSync } = await import('node:fs');
  const html = readFileSync(new URL('../../viz-edge.html', import.meta.url), 'utf8');
  for (const [id] of PANELS) {
    assert.ok(html.includes(`id="${id}"`), `card ${id} missing from the page`);
    assert.ok(html.includes(`href="#${id}" data-card="${id}"`), `jump link for ${id} missing`);
  }
  assert.equal(new Set(CARD_IDS).size, CARD_IDS.length);
});

test('currentCard: the card under the reading line, else the last one above it, else the first', () => {
  const r = [{ id: 'a', top: -300, bottom: -10 }, { id: 'b', top: -5, bottom: 400 }, { id: 'c', top: 410, bottom: 900 }];
  assert.equal(currentCard(r, 100), 'b');
  assert.equal(currentCard([{ id: 'a', top: 300, bottom: 600 }, { id: 'b', top: 610, bottom: 900 }], 100), 'a');   // nothing above the line yet
  assert.equal(currentCard([{ id: 'a', top: -500, bottom: -100 }, { id: 'b', top: -90, bottom: -20 }], 100), 'b'); // scrolled past everything
  assert.equal(currentCard([], 100), null);
});

test('currentCard: at the very bottom the last card in view wins, even though it never reached the reading line', () => {
  const r = [{ id: 'a', top: -900, bottom: -200 }, { id: 'b', top: 100, bottom: 500 }, { id: 'c', top: 520, bottom: 780 }];
  assert.equal(currentCard(r, 225), 'b');                       // normal reading line
  assert.equal(currentCard(r, 225, true, 800), 'c');            // bottom of the page: 'c' is the last one visible
  assert.equal(currentCard(r, 225, true, 0), 'b');              // unknown viewport height: fall back to the line
  assert.equal(currentCard([{ id: 'x', top: -500, bottom: -10 }], 225, true, 800), 'x');   // nothing in view: fall back
});

test('cardFromHash: only real panels; anything else (including markup) is null', () => {
  assert.equal(cardFromHash('#c-face'), 'c-face');
  assert.equal(cardFromHash('c-proto'), 'c-proto');
  assert.equal(cardFromHash('#c-face%20'), null);
  assert.equal(cardFromHash('#%3Cscript%3E'), null);
  assert.equal(cardFromHash('#%E0%A4%A'), null);      // malformed escape does not throw
  assert.equal(cardFromHash(''), null);
});
