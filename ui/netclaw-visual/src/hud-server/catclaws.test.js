import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import express from 'express';
import { displayedCard, projectCard, projectCatclaws, safeEdgeUrl, slugify, STALE_AFTER_MS } from './catclaws-model.js';
import { mountCatclaws } from './catclaws.js';

const NOW = 1_800_000_000_000;
const inv = (over = {}, name = 'Lab Claw') => ({ inventory: { catclaw: {
  status: 'yellow', reason: 'The psirt check needs attention (advisory).', name, updated_at: NOW / 1000 - 30,
  checks: [{ id: 'hb:psirt', status: 'warn', headline: 'The psirt check needs attention', evidence: 'advisory', ran_ago_s: 30 }],
  gauges: { cpu_pct: 4, mem_pct: 40.5, temp_c: 41 }, edge_url: 'https://claw.example.com:8443/edge', device: { hostname: 'c9300', release: '26.2' }, ...over } } });
const peer = (over = {}, id = 'as65010-10.10.20.182', channel = 'up') => ({ identity: id, channel_state: channel, inventory: inv(over) });

test('six passing protocols never imply a healthy Nexus security assessment', () => {
  const p = peer({ status: 'green', updated_at: NOW / 1000, checks: ['underlay','isis','bgp','evpn','tunnels','segments']
    .map(id => ({ id, status: 'ok' })) });
  p.inventory.inventory.nexusclaw = { current: true, open: 0, uncertain: 0, status: 'green',
    at: NOW / 1000, expires: NOW / 1000 + 150 };
  const card = projectCard(p, NOW);
  assert.equal(card.assessed, false);
  assert.equal(card.status, 'yellow');
  assert.match(card.reason, /Limited/);
  const when = new Date(NOW).toISOString();
  assert.equal(displayedCard(card, when, true, NOW + 149000).stale, false);
  assert.equal(displayedCard(card, when, true, NOW + 151000).stale, true);
  assert.equal(displayedCard(card, when, false, NOW + 5000).stale_reason, 'Gateway unavailable');
  assert.equal(displayedCard(card, when, true, NOW + 12000).checks[0].ran_ago_s, 12);
  assert.equal(card.checks[0].ran_ago_s, 0);
  assert.equal(projectCard(peer({ updated_at: NOW / 1000 + 9 }), NOW).stale, true);
});

test('the Nexus badge requires all checks and can only become more severe than the advertisement', () => {
  const ids = ('underlay isis bgp evpn tunnels segments cpu memory temperature modules interfaces errors time copp ssh aaa cdp lldp gateway evpn-routes mac arp ' +
    'feed-cli feed-dme feed-netconf feed-restconf feed-gnmi feed-syslog feed-traps feed-ipfix feed-netflow feed-log ' +
    'member-psirt result-psirt member-cve result-cve member-netbox result-netbox member-pyats result-pyats').split(' ');
  const checks = ids.map(id => ({ id, status: 'ok' }));
  const p = peer({ status: 'green', updated_at: NOW / 1000 - 30, checks });
  const nx = p.inventory.inventory.nexusclaw = { current: true, open: 0, uncertain: 0,
    status: 'green', at: NOW / 1000 - 30, expires: NOW / 1000 + 120,
    assessment: { total: 40, critical: 0, review: 0, unknown: 0 } };
  assert.equal(projectCard(p, NOW).status, 'green');
  const psirt = checks.find(c => c.id === 'result-psirt');
  Object.assign(psirt, { status: 'warn', observed_at: NOW / 1000 - 5 });
  assert.equal(projectCard(p, NOW).status, 'yellow');
  nx.assessment.review = 1;
  const card = projectCard(p, NOW);
  assert.equal(card.status, 'yellow');
  assert.equal(card.assessed, true);
  assert.equal(card.checks.find(c => c.id === 'result-psirt').ran_ago_s, 5);
  psirt.status = 'critical';
  assert.equal(projectCard(p, NOW).status, 'red');
  psirt.status = 'ok';
  nx.assessment.review = 0;
  psirt.id = 'member-psirt';
  assert.equal(projectCard(p, NOW).status, 'yellow');
});

async function latestApp(t, change = '') {
  const id = 'as64533-192.0.2.23', posts = [], calls = [];
  const cert = { identity: id, trust_model: 'pinned', verify_state: 'verified', peer_cred_fp: 'a'.repeat(64),
    peer_cred_not_after: new Date(Date.now() + 60000).toISOString() };
  if (change === 'expired') cert.peer_cred_not_after = '2000-01-01T00:00:00Z';
  if (change === 'unpinned') cert.trust_model = 'legacy';
  const daemonFetch = async (url, init) => {
    calls.push(url);
    const ok = data => ({ ok: true, json: async () => data });
    if (url.endsWith('/health')) return ok({ peers: [{ identity: id, channel_state: change === 'down' ? 'down' : 'up', state: 'federated' }] });
    if (url.endsWith('/certs')) return ok({ cert_mode: change === 'disabled' ? 'warn' : 'enforce',
      peers: [posts.length && change === 'pin' ? { ...cert, peer_cred_fp: 'f'.repeat(64) } : cert] });
    if (url.endsWith('/inventory')) return ok({ stale: false, inventory: {
      identity: change === 'mismatch' ? 'foreign' : id, version: posts.length ? 123 : 122,
      mcp_servers: [{ name: 'catalyst-edge' }], nexusclaw: change === 'nexus' ? {} : null,
      catclaw: { updated_at: Math.floor(Date.now() / 1000) - ((posts.length && change !== 'old') || change === 'current' ? 10 : 720) },
    } });
    if (url.endsWith('/refresh')) {
      posts.push([url, init.method, init.body]);
      return ok({ pulled: change !== 'denied', version: change === 'receipt' ? 456 : 123 });
    }
    throw Error('Unexpected path');
  };
  const app = express();
  mountCatclaws(app, { daemonFetch, base: 'http://daemon' });
  const server = http.createServer(app);
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  t.after(() => { server.closeAllConnections(); server.close(); });
  const origin = 'http://127.0.0.1:' + server.address().port;
  const read = (identity = id, cross = false) => new Promise((resolve, reject) => {
    const req = http.request(origin + '/api/catclaws/refresh', { method: 'POST', headers: {
      'Sec-Fetch-Site': cross ? 'cross-site' : 'same-origin', 'X-NetClaw-Report': identity,
    } }, res => { res.resume(); res.on('end', () => resolve(res.statusCode)); });
    req.on('error', reject); req.end();
  });
  return { read, id, calls, posts };
}

test('the latest report action only pulls one existing, verified Catalyst inventory', async t => {
  const { read, id, calls, posts } = await latestApp(t);
  assert.equal(await read(id, true), 400);
  assert.equal(await read('../invalid'), 400);
  assert.deepEqual(calls, []);
  assert.equal(await read(), 200);
  assert.equal(await read(), 429);
  assert.deepEqual(posts, [[`http://daemon/n2n/peers/${id}/refresh`, 'POST', '{}']]);
  const fresh = await latestApp(t, 'current');
  assert.equal(await fresh.read(), 200);
  assert.equal(fresh.posts.length, 0);
});

test('a changed pin, wrong receipt or old report cannot clear stale', async t => {
  for (const mode of ['expired', 'unpinned', 'down', 'disabled', 'mismatch', 'nexus', 'pin', 'old', 'receipt', 'denied']) {
    const { read, posts } = await latestApp(t, mode);
    assert.equal(await read(), 503, mode);
    assert.equal(posts.length, ['pin', 'old', 'receipt', 'denied'].includes(mode) ? 1 : 0, mode);
  }
});

test('safeEdgeUrl requires a canonical HTTPS dashboard URL', () => {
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
  assert.equal(c.checks[0].ran_ago_s, 60);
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
    if (url.endsWith('/n2n/health')) return { ok: true, json: async () => ({ peers: peers.map(p => ({ identity: p.identity, display_name: p.display_name, channel_state: p.channel_state })) }) };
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

test('safeEdgeUrl also accepts a NexusClaw page path and nothing wider', () => {
  assert.equal(safeEdgeUrl('https://nx.example.com:8443/edge/nexus/dc1-leaf'), 'https://nx.example.com:8443/edge/nexus/dc1-leaf');
  for (const bad of ['https://nx.example.com/edge/nexus/', 'https://nx.example.com/edge/nexus/../x', 'https://nx.example.com/edge/nexus/a/b', 'https://nx.example.com/edge/nexus/<x>', 'https://nx.example.com/edge/other'])
    assert.equal(safeEdgeUrl(bad), null, bad);
});

test('a NexusClaw card shows its counts, keeps its link, and two claws with one generic name stay distinct', () => {
  const nx = (id, name, url) => ({ identity: id, display_name: name, channel_state: 'up', inventory: { inventory: {
    nexusclaw: { at: NOW / 1000 - 5, expires: NOW / 1000 + 145, current: true, open: 5, uncertain: 5, local_revision: 3 },
    catclaw: { status: 'yellow', reason: '5 open · 5 uncertain', name: 'NexusClaw', updated_at: NOW / 1000 - 5, checks: [], gauges: {}, device: {}, edge_url: url } } } });
  const cards = projectCatclaws([nx('as65020-a', 'DC leaf 1', 'https://nx1.example.com/edge/nexus/leaf1'), nx('as65021-b', 'DC leaf 2', null)], NOW);
  assert.deepEqual(cards.map(c => c.name).sort(), ['DC leaf 1', 'DC leaf 2']);
  assert.equal(new Set(cards.map(c => c.slug)).size, 2);
  const c1 = cards.find(c => c.name === 'DC leaf 1');
  assert.deepEqual(c1.nexus, { open: 5, uncertain: 5, current: true });
  assert.equal(c1.edge_url, 'https://nx1.example.com/edge/nexus/leaf1');
  assert.equal(cards.find(c => c.name === 'DC leaf 2').edge_url, null);
  assert.equal(c1.stale, false);
});

test('NexusClaw: malformed counts are rejected and an advertised expiry decides staleness', () => {
  const mk = (nxo, exp, at = NOW / 1000 - 30) => ({ identity: 'n', channel_state: 'up', inventory: { inventory: {
    nexusclaw: { at, expires: exp, ...nxo }, catclaw: { status: 'green', name: 'NexusClaw', updated_at: at } } } });
  for (const bad of [{ open: 0, uncertain: 1 }, { open: -1, uncertain: 0 }, { open: 1.5, uncertain: 0 }, { open: '3', uncertain: 0 }, { open: 999, uncertain: 0 }])
    assert.equal(projectCard(mk({ ...bad, current: true }), NOW).nexus, null);
  assert.equal(projectCard(mk({ open: 0, uncertain: 0, current: true }, NOW / 1000 + 120), NOW).stale, false);
  const good = { open: 0, uncertain: 0, current: true };
  for (const exp of [undefined, null, 'later', NOW / 1000 - 1])
    assert.equal(projectCard(mk(good, exp), NOW).stale, true);
  assert.equal(projectCard(mk(good, NOW / 1000 + 120, NOW / 1000 - 151), NOW).stale, true);
  assert.equal(projectCard(mk(good, NOW / 1000 + 120, NOW / 1000 + 8), NOW).stale, true);
  assert.equal(projectCard(mk({ ...good, at: NOW / 1000 }, NOW / 1000 + 120), NOW).stale, true);
  assert.equal(projectCard(peer({ updated_at: NOW / 1000 - 600, expires_at: NOW / 1000 + 120 }), NOW).stale, true);
});

test('the HTTP adapter carries the Nexus display name, observation age and safe dashboard link', async t => {
  const at = Date.now() / 1000 - 30;
  const url = 'https://example.test:9443/edge/nexus/leaf-a';
  const entry = {
    identity: 'a', display_name: 'Local Nexus A', channel_state: 'up',
    inventory: { stale: false, inventory: {
      nexusclaw: { at, expires: at + 150, current: true, open: 0, uncertain: 0 },
      catclaw: { status: 'green', updated_at: at, name: 'NexusClaw', edge_url: url,
        device: { hostname: 'Leaf-A', release: '10.6(2)' },
        checks: [{ id: 'ospf', headline: 'OSPF adjacencies', status: 'ok', ran_ago_s: 0 }] }
    } }
  };
  const { get } = await withApp(t, [entry]);
  const [card] = JSON.parse((await get('/api/catclaws')).body).cards;
  assert.equal(card.name, entry.display_name);
  assert.equal(card.stale, false);
  assert.equal(card.device.release, '10.6(2)');
  assert.equal(card.checks[0].ran_ago_s, card.age_s);
  assert.ok(card.age_s >= 30);
  entry.inventory.inventory.catclaw.gauges = { cpu_pct: 0, mem_pct: 48.2, temp_c: 850 };
  entry.inventory.inventory.catclaw.checks[0].observed_at = at - 10;
  const detailed = JSON.parse((await get('/api/catclaws')).body).cards[0];
  assert.deepEqual(detailed.gauges, { cpu_pct: 0, mem_pct: 48.2, temp_c: null });
  assert.equal(detailed.checks[0].ran_ago_s, detailed.age_s + 10);
  const forward = await get('/api/cc/local-nexus-a/open?url=https://elsewhere.test');
  assert.deepEqual([forward.status, forward.location], [302, url]);
  entry.inventory.stale = true;
  assert.equal(JSON.parse((await get('/api/catclaws')).body).cards[0].stale, true);
  for (const suffix of ['fabric.js', 'icon.svg', '..', 'name?x=y', 'name#frag', 'name/', 'a%2fb', 'a..b']) {
    assert.equal(safeEdgeUrl('https://example.test/edge/nexus/' + suffix), null);
  }
});
