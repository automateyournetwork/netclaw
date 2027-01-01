import test from 'node:test';
import assert from 'node:assert/strict';
import { clawKind, clawState, filterClaws, paginate, countClaws, defaultQuery, toggle, PAGE_SIZES } from './claws-view.js';

const mk = (name, over = {}) => ({ name, identity: name, status: 'green', stale: false, channel_state: 'up', device: { hostname: name, release: '' }, reason: 'ok', ...over });

test('kind classification uses card fields only', () => {
  assert.equal(clawKind(mk('x', { nexus: { open: 0 } })), 'nexus');
  assert.equal(clawKind(mk('arista-leaf1')), 'arista');
  assert.equal(clawKind(mk('Itential Gateway')), 'itential');
  assert.equal(clawKind(mk('NetClaw Core')), 'core');
  assert.equal(clawKind(mk('CatClaw Edge')), 'catalyst');
  assert.equal(clawKind(mk('zzz')), 'other');
});

test('state: offline beats stale beats online', () => {
  assert.equal(clawState(mk('a')), 'online');
  assert.equal(clawState(mk('a', { stale: true })), 'stale');
  assert.equal(clawState(mk('a', { stale: true, channel_state: 'down' })), 'offline');
});

test('filters combine and text search is case-insensitive', () => {
  const cards = [mk('CatClaw A'), mk('CatClaw B', { stale: true }), mk('arista-1'), mk('n1', { nexus: { open: 1 } })];
  assert.equal(filterClaws(cards, { ...defaultQuery(), kinds: ['catalyst'] }).length, 2);
  assert.equal(filterClaws(cards, { ...defaultQuery(), kinds: ['catalyst'], states: ['stale'] }).length, 1);
  assert.equal(filterClaws(cards, { ...defaultQuery(), text: 'ARISTA' }).length, 1);
  assert.equal(filterClaws(cards, defaultQuery()).length, 4);
  assert.deepEqual(filterClaws(null), []);
});

test('pagination clamps and slices; handles thousands quickly', () => {
  const many = Array.from({ length: 5000 }, (_, i) => mk(`claw-${i}`));
  const t = Date.now();
  const f = filterClaws(many, { ...defaultQuery(), text: 'claw-4' });
  const p = paginate(f, 3, 48);
  assert.ok(Date.now() - t < 500);
  assert.equal(p.items.length, 48);
  assert.equal(p.total, f.length);
  assert.equal(paginate(many, 9999, 24).page, paginate(many, 9999, 24).pages);
  assert.equal(paginate(many, -5, 24).page, 1);
  assert.equal(paginate([], 1, 24).from, 0);
  assert.equal(paginate(many, 1, 7).size, 24, 'unknown size falls back');
  assert.ok(PAGE_SIZES.includes(24));
});

test('counts cover the whole fleet', () => {
  const c = countClaws([mk('a'), mk('b', { status: 'red' }), mk('c', { stale: true }), mk('d', { channel_state: 'down', stale: true })]);
  assert.equal(c.total, 4); assert.equal(c.red, 1); assert.equal(c.green, 1);
  assert.deepEqual(c.states, { online: 2, stale: 1, offline: 1 });
});

test('toggle adds and removes', () => {
  assert.deepEqual(toggle(['a'], 'b'), ['a', 'b']);
  assert.deepEqual(toggle(['a', 'b'], 'a'), ['b']);
});
