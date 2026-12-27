import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import express from 'express';
import { projectCard, projectCatclaws, safeEdgeUrl, slugify, STALE_AFTER_MS } from './catclaws-model.js';
import { mountCatclaws } from './catclaws.js';

const NOW = 1_800_000_000_000;
const inv = (over = {}, name = 'Lab Claw') => ({ inventory: { catclaw: {
  status: 'yellow', reason: 'The psirt check needs attention (advisory).', name, updated_at: NOW / 1000 - 30,
  checks: [{ id: 'hb:psirt', status: 'warn', headline: 'The psirt check needs attention', evidence: 'advisory', ran_ago_s: 30 }],
  gauges: { cpu_pct: 4, mem_pct: 40.5, temp_c: 41 }, edge_url: 'https://claw.example.com:8443/edge', device: { hostname: 'c9300', release: '26.2' }, ...over } } });
const peer = (over = {}, id = 'as65010-10.10.20.182', channel = 'up') => ({ identity: id, channel_state: channel, inventory: inv(over) });

test('safeEdgeUrl accepts only https host[:port]/edge', () => {
  assert.equal(safeEdgeUrl('https://claw.example.com:8443/edge'), 'https://claw.example.com:8443/edge');
  for (const bad of ['http://claw.example.com/edge', 'javascript:alert(1)', '//evil.test/edge', 'https://u:p@claw.example.com/edge', 'https://claw.example.com/edge?x=1',
    'https://claw.example.com/edge#x', 'https://claw.example.com/other', 'https://claw.example.com/edge/../x', 'https://[::1]/edge', '', null, 7, 'https://a b/edge'])
    assert.equal(safeEdgeUrl(bad), null, String(bad));
});

test('slugify is URL-safe and bounded', () => {
  assert.equal(slugify('  Lab Claw #1! '), 'lab-claw-1');
  assert.equal(slugify('../../x'), 'x');
  assert.ok(slugify('a'.repeat(200)).length <= 60);
});

test('card: colour, reason, checks, gauges and freshness', () => {
  const c = projectCard(peer(), NOW);
  assert.equal(c.status, 'yellow'); assert.equal(c.stale, false); assert.equal(c.age_s, 30);
  assert.equal(c.checks[0].evidence, 'advisory'); assert.deepEqual(c.gauges, { cpu_pct: 4, mem_pct: 40.5, temp_c: 41 });
  assert.equal(c.edge_url, 'https://claw.example.com:8443/edge');
});

test('card: stale when over 5 minutes old or the channel is down, with the reason', () => {
  const old = projectCard(peer({ updated_at: NOW / 1000 - STALE_AFTER_MS / 1000 - 1 }), NOW);
  assert.equal(old.stale, true); assert.match(old.stale_reason, /5 minutes/);
  const down = projectCard(peer({}, 'x', 'down'), NOW);
  assert.equal(down.stale, true); assert.match(down.stale_reason, /channel down/);
});

test('peers without a catclaw card, or with an unknown colour, get no card', () => {
  assert.equal(projectCard({ identity: 'p', inventory: { inventory: {} } }, NOW), null);
  assert.equal(projectCard(peer({ status: 'purple' }), NOW), null);
  assert.equal(projectCard(null, NOW), null);
});

test('peer-supplied text is bounded and control characters removed; a bad link is dropped', () => {
  const c = projectCard(peer({ reason: 'x\u0000y'.repeat(500), name: '<img src=x onerror=alert(1)>', edge_url: 'javascript:alert(1)',
    checks: [{ id: 'a', status: 'bogus' }, { id: 'b', status: 'ok', headline: 'h', evidence: 'e' }] }), NOW);
  assert.ok(c.reason.length <= 320); assert.ok(!/\u0000/.test(c.reason));
  assert.equal(c.edge_url, null); assert.equal(c.checks.length, 1);
});

test('cards sort worst first and get unique slugs', () => {
  const cards = projectCatclaws([peer({ status: 'green' }, 'a'), peer({ status: 'red' }, 'b'), peer({ status: 'yellow' }, 'c'), peer({ status: 'red' }, 'd')], NOW);
  assert.deepEqual(cards.map(c => c.status), ['red', 'red', 'yellow', 'green']);
  assert.deepEqual(cards.map(c => c.slug), ['lab-claw', 'lab-claw-2', 'lab-claw-3', 'lab-claw-4']);
});

async function withApp(t, peers) {
  const calls = [];
  const daemonFetch = async url => {
    calls.push(url);
    if (url.endsWith('/n2n/health')) return { ok: true, json: async () => ({ peers: peers.map(p => ({ identity: p.identity, channel_state: p.channel_state })) }) };
    const id = decodeURIComponent(url.split('/peers/')[1].split('/inventory')[0]);
    const p = peers.find(x => x.identity === id);
    return p.inventory ? { ok: true, json: async () => p.inventory } : { ok: false };
  };
  const app = express(); mountCatclaws(app, { daemonFetch, base: 'http://daemon' });
  const server = http.createServer(app); await new Promise(r => server.listen(0, '127.0.0.1', r));
  t.after(() => { server.closeAllConnections(); server.close(); });
  const get = path => new Promise((resolve, reject) => http.get({ host: '127.0.0.1', port: server.address().port, path }, res => {
    let b = ''; res.on('data', d => b += d); res.on('end', () => resolve({ status: res.statusCode, location: res.headers.location, body: b }));
  }).on('error', reject));
  return { get, calls };
}

test('GET /api/catclaws returns only peers that advertise a catclaw card', async t => {
  const { get } = await withApp(t, [{ identity: 'a', channel_state: 'up', inventory: inv({ updated_at: Date.now() / 1000 }) }, { identity: 'b', channel_state: 'up', inventory: { inventory: {} } }]);
  const r = await get('/api/catclaws'); assert.equal(r.status, 200);
  const j = JSON.parse(r.body); assert.equal(j.available, true); assert.equal(j.cards.length, 1); assert.equal(j.cards[0].slug, 'lab-claw');
});

test('short links: /cc and /cc/<name> redirect to the page; /open goes only to the advertised https edge_url', async t => {
  const { get } = await withApp(t, [{ identity: 'a', channel_state: 'up', inventory: inv({ updated_at: Date.now() / 1000 }) }]);
  assert.deepEqual([(await get('/api/cc')).status, (await get('/api/cc')).location], [302, '/#catclaws']);
  assert.equal((await get('/api/cc/Lab%20Claw')).location, '/#catclaws/lab-claw');
  assert.equal((await get('/api/cc/%2F%2Fevil.test')).location, '/#catclaws/evil-test');
  const open = await get('/api/cc/lab-claw/open'); assert.equal(open.status, 302); assert.equal(open.location, 'https://claw.example.com:8443/edge');
  assert.equal((await get('/api/cc/nope/open')).status, 404);
});

test('/open refuses a peer whose advertised link is not a valid https edge URL (no open redirect)', async t => {
  const { get } = await withApp(t, [{ identity: 'a', channel_state: 'up', inventory: inv({ updated_at: Date.now() / 1000, edge_url: 'https://evil.test/phish' }) }]);
  const r = await get('/api/cc/lab-claw/open'); assert.equal(r.status, 404); assert.equal(r.location, undefined);
});

test('daemon down gives available:false, never a throw', async t => {
  const app = express(); mountCatclaws(app, { daemonFetch: async () => { throw new Error('down'); }, base: 'http://x' });
  const server = http.createServer(app); await new Promise(r => server.listen(0, '127.0.0.1', r)); t.after(() => { server.closeAllConnections(); server.close(); });
  const body = await new Promise(res => http.get({ host: '127.0.0.1', port: server.address().port, path: '/api/catclaws' }, r => { let b = ''; r.on('data', d => b += d); r.on('end', () => res(b)); }));
  assert.equal(JSON.parse(body).available, false);
});
