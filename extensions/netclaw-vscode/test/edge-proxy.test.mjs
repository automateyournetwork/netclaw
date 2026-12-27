// Loopback embed proxy (client/edgeproxy.ts) against a local FAKE upstream Edge. No network beyond 127.0.0.1.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import net from 'node:net';
import { load } from './load.mjs';

const { startEdgeProxy, stripFrameAncestors, isLoopbackHost } = await load('src/client/edgeproxy.ts');
const COOKIE = 'A'.repeat(32), COOKIE2 = 'B'.repeat(32);
const seen = [];     // what the upstream received (headers only checked for the properties under test)

function fakeEdge() {
  let session = COOKIE, tickets = 0;
  const srv = http.createServer((req, res) => {
    const body = []; req.on('data', c => body.push(c)); req.on('end', () => {
      const b = Buffer.concat(body); seen.push({ method: req.method, url: req.url, headers: req.headers, body: b.toString() });
      const authed = req.headers.cookie === 'nc_edge=' + session;
      if (req.url.startsWith('/edge-profile/open?ticket=')) {
        tickets++; res.writeHead(200, { 'Set-Cookie': `nc_edge=${session}; HttpOnly; Secure; SameSite=Strict`, 'Content-Type': 'text/html' }); return res.end('ok');
      }
      if (req.url === '/expire') { session = COOKIE2; res.writeHead(200); return res.end('expired'); }
      if (req.url === '/') { res.writeHead(200, { 'Content-Type': 'text/html' }); return res.end('login'); }
      if (!authed) { if (req.url.startsWith('/api/')) { res.writeHead(401); return res.end('no'); } res.writeHead(303, { Location: '/' }); return res.end(); }
      if (req.url === '/edge') {
        res.writeHead(200, { 'Content-Type': 'text/html', 'X-Frame-Options': 'DENY', 'Set-Cookie': 'evil=1; Path=/',
          'Content-Security-Policy': "default-src 'self'; frame-ancestors 'none'; upgrade-insecure-requests; img-src data:", 'Referrer-Policy': 'no-referrer', 'Access-Control-Allow-Origin': '*' });
        return res.end('<script>fetch("/edge/api/state")</script>');
      }
      if (req.url === '/edge/api/echo') { res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end(JSON.stringify({ body: b.toString(), origin: req.headers.origin, referer: req.headers.referer, host: req.headers.host })); }
      if (req.url === '/redir-abs') { res.writeHead(302, { Location: 'http://' + req.headers.host + '/edge?x=1#a' }); return res.end(); }
      if (req.url === '/redir-rel') { res.writeHead(302, { Location: '/chat' }); return res.end(); }
      if (req.url === '/redir-out') { res.writeHead(302, { Location: 'https://evil.example/steal' }); return res.end(); }
      if (req.url === '/sse') {
        res.writeHead(200, { 'Content-Type': 'text/event-stream' }); res.write('data: one\n\n');
        setTimeout(() => { res.write('data: two\n\n'); res.end(); }, 150); return;
      }
      if (req.url === '/big') { res.writeHead(200, { 'Content-Type': 'application/octet-stream' }); const chunk = Buffer.alloc(64 * 1024, 1); let n = 0; const t = setInterval(() => { if (res.destroyed || n++ > 200) { clearInterval(t); res.end(); } else res.write(chunk); }, 1); return; }
      res.writeHead(404); res.end('nf');
    });
  });
  return new Promise(r => srv.listen(0, '127.0.0.1', () => r({ srv, port: srv.address().port, tickets: () => tickets })));
}
async function setup(extra = {}) {
  const up = await fakeEdge();
  let ticketCalls = 0;
  const proxy = await startEdgeProxy({ origin: 'http://127.0.0.1:' + up.port, allowInsecureUpstream: true, ticket: async () => { ticketCalls++; return '/edge-profile/open?ticket=t' + ticketCalls; }, ...extra });
  const done = async () => { await proxy.stop(); await new Promise(r => up.srv.close(r)); };
  return { up, proxy, done, ticketCalls: () => ticketCalls };
}
const get = (port, path, headers = {}, method = 'GET', body) => new Promise((resolve, reject) => {
  const r = http.request({ host: '127.0.0.1', port, path, method, headers: { host: '127.0.0.1:' + port, ...headers } }, res => {
    const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, text: Buffer.concat(c).toString() })); res.on('error', reject);
  });
  r.on('error', reject); if (body) r.write(body); r.end();
});

test('helpers: CSP stripping and host check', () => {
  assert.equal(stripFrameAncestors("default-src 'self'; frame-ancestors 'none'; upgrade-insecure-requests; img-src data:"), "default-src 'self'; img-src data:");
  assert.equal(stripFrameAncestors("frame-ancestors 'none'"), '');
  assert.ok(isLoopbackHost('127.0.0.1:5', 5) && isLoopbackHost('localhost:5', 5));
  assert.ok(!isLoopbackHost('evil.test:5', 5) && !isLoopbackHost('127.0.0.1:6', 5) && !isLoopbackHost(undefined, 5));
});

test('binds to 127.0.0.1 only, random port, 256-bit token; only an https origin in production', async () => {
  const { proxy, done } = await setup();
  try {
    assert.match(proxy.token, /^[A-Za-z0-9_-]{43}$/); assert.ok(proxy.port > 1024);
    assert.equal(proxy.url('/edge'), `http://127.0.0.1:${proxy.port}/${proxy.token}/edge`);
    const other = await setup(); assert.notEqual(other.proxy.token, proxy.token); await other.done();
  } finally { await done(); }
  await assert.rejects(startEdgeProxy({ origin: 'http://edge.example', ticket: async () => '' }), /https/);
  await assert.rejects(startEdgeProxy({ origin: 'https://edge.example/path', ticket: async () => '' }), /bare origin/);
});

test('Host header (DNS rebinding) and token checks', async () => {
  const { proxy, done } = await setup();
  try {
    const p = proxy.port;
    assert.equal((await get(p, `/${proxy.token}/edge`, { host: 'evil.example:' + p })).status, 421);
    assert.equal((await get(p, `/${proxy.token}/edge`, { host: `${proxy.token}.attacker.test` })).status, 421);
    assert.equal((await get(p, `/${proxy.token}/edge`, { host: 'localhost:' + p })).status, 200);
    assert.equal((await get(p, '/edge')).status, 404);                                         // no token, no referer
    assert.equal((await get(p, `/${'x'.repeat(43)}/edge`)).status, 404);                       // wrong token
    assert.equal((await get(p, `/${proxy.token.slice(0, 42)}/edge`)).status, 404);
    assert.equal((await get(p, '/edge', { referer: `http://127.0.0.1:${p}/wrong/edge` })).status, 404);
    assert.equal((await get(p, '/edge', { referer: `http://evil.example/${proxy.token}/edge` })).status, 404);
    assert.equal((await get(p, '/edge', { referer: `http://127.0.0.1:${p}/${proxy.token}x/edge` })).status, 404);
    assert.equal((await get(p, '/edge', { referer: `http://127.0.0.1:${p}/${proxy.token}/edge`, 'sec-fetch-site': 'cross-site' })).status, 404);
    assert.equal((await get(p, `/${proxy.token}//evil.example/x`)).status, 404);          // reaches the Edge only as a path, never as an authority
    assert.equal((await get(p, `//evil.example/x`)).status, 400);
    assert.equal((await get(p, `/${proxy.token}/edge-profile/open?ticket=x`)).status, 403);
    assert.equal((await get(p, `/${proxy.token}/api/hud/owner/session`)).status, 403);
    assert.equal((await get(p, `/${proxy.token}/a/../edge-profile/open`)).status, 403);
    assert.equal((await get(p, `/${proxy.token}/edge`, {}, 'TRACE')).status, 405);
    assert.ok(proxy.stats.refused >= 8);
  } finally { await done(); }
});

test('page is served with the cookie attached server-side; frame headers stripped; Set-Cookie dropped; browser cookie never forwarded', async () => {
  const { proxy, up, done } = await setup();
  try {
    seen.length = 0;
    const r = await get(proxy.port, `/${proxy.token}/edge`, { cookie: 'browser=secret', authorization: 'Bearer nope', 'x-evil': '1' });
    assert.equal(r.status, 200); assert.match(r.text, /fetch\("\/edge\/api\/state"\)/);
    assert.equal(r.headers['x-frame-options'], undefined); assert.equal(r.headers['set-cookie'], undefined); assert.equal(r.headers['access-control-allow-origin'], undefined);
    assert.equal(r.headers['content-security-policy'], "default-src 'self'; img-src data:");
    assert.equal(r.headers['referrer-policy'], 'same-origin');
    const page = seen.find(s => s.url === '/edge');
    assert.equal(page.headers.cookie, 'nc_edge=' + COOKIE); assert.equal(page.headers.authorization, undefined); assert.equal(page.headers['x-evil'], undefined);
    assert.equal(page.headers.host, '127.0.0.1:' + up.port);
    assert.equal(up.tickets(), 1);
    await get(proxy.port, `/${proxy.token}/edge`); assert.equal(up.tickets(), 1);              // cookie reused
  } finally { await done(); }
});

test('root-absolute URLs from a served page are bounced to the token prefix via the same-origin Referer', async () => {
  const { proxy, done } = await setup();
  try {
    const p = proxy.port;
    const r = await get(p, '/edge/api/echo', { referer: `http://127.0.0.1:${p}/${proxy.token}/edge` }, 'POST', '{"a":1}');
    assert.equal(r.status, 307); assert.equal(r.headers.location, `/${proxy.token}/edge/api/echo`);
    const q = await get(p, r.headers.location, { 'content-type': 'application/json', referer: `http://127.0.0.1:${p}/${proxy.token}/edge` }, 'POST', '{"a":1}');
    assert.equal(q.status, 200);
  } finally { await done(); }
});

test('POST: body forwarded, Origin/Host/Referer presented as the Edge\'s own, size limit', async () => {
  const { proxy, up, done } = await setup({ maxRequestBytes: 1000 });
  try {
    const p = proxy.port, base = 'http://127.0.0.1:' + up.port;
    const r = await get(p, `/${proxy.token}/edge/api/echo`, { 'content-type': 'application/json', origin: `http://127.0.0.1:${p}`, referer: `http://127.0.0.1:${p}/${proxy.token}/edge?x=1`, 'content-length': 7 }, 'POST', '{"a":1}');
    const j = JSON.parse(r.text);
    assert.equal(r.status, 200); assert.equal(j.body, '{"a":1}'); assert.equal(j.origin, base); assert.equal(j.referer, base + '/edge?x=1'); assert.equal(j.host, '127.0.0.1:' + up.port);
    const big = await get(p, `/${proxy.token}/edge/api/echo`, { 'content-type': 'text/plain' }, 'POST', 'x'.repeat(5000));
    assert.equal(big.status, 413);
  } finally { await done(); }
});

test('redirects: same-origin rewritten into the proxy, other hosts refused', async () => {
  const { proxy, done } = await setup();
  try {
    const p = proxy.port;
    assert.equal((await get(p, `/${proxy.token}/redir-abs`)).headers.location, `/${proxy.token}/edge?x=1#a`);
    assert.equal((await get(p, `/${proxy.token}/redir-rel`)).headers.location, `/${proxy.token}/chat`);
    const out = await get(p, `/${proxy.token}/redir-out`);
    assert.equal(out.status, 502); assert.equal(out.headers.location, undefined); assert.doesNotMatch(out.text, /evil/);
  } finally { await done(); }
});

test('an expired page session is renewed once with a fresh ticket (401 and login redirect)', async () => {
  const { proxy, up, done, ticketCalls } = await setup();
  try {
    const p = proxy.port;
    assert.equal((await get(p, `/${proxy.token}/edge`)).status, 200);
    await get(p, `/${proxy.token}/expire`);                                                     // upstream now wants a different cookie... which the next ticket returns
    const r = await get(p, `/${proxy.token}/edge/api/echo`, {}, 'POST', 'x');
    assert.equal(r.status, 200); assert.equal(ticketCalls(), 2);
    const page = await get(p, `/${proxy.token}/edge`); assert.equal(page.status, 200); assert.equal(ticketCalls(), 2);
  } finally { await done(); }
});

test('a ticket that cannot be redeemed gives a clean 401 and no leak', async () => {
  const up = await fakeEdge();
  const proxy = await startEdgeProxy({ origin: 'http://127.0.0.1:' + up.port, allowInsecureUpstream: true, ticket: async () => { throw Error('secret detail'); } });
  try {
    const r = await get(proxy.port, `/${proxy.token}/edge`); assert.equal(r.status, 401); assert.doesNotMatch(r.text, /secret detail/);
  } finally { await proxy.stop(); await new Promise(r => up.srv.close(r)); }
});

test('server-sent events stream through unbuffered', async () => {
  const { proxy, done } = await setup();
  try {
    const t0 = Date.now(), times = [];
    await new Promise((resolve, reject) => {
      http.get({ host: '127.0.0.1', port: proxy.port, path: `/${proxy.token}/sse`, headers: { host: '127.0.0.1:' + proxy.port, accept: 'text/event-stream' } }, res => {
        assert.equal(res.headers['content-type'], 'text/event-stream'); assert.equal(res.headers['cache-control'], 'no-store');
        res.on('data', d => times.push([Date.now() - t0, d.toString()])); res.on('end', resolve);
      }).on('error', reject);
    });
    assert.equal(times.map(t => t[1]).join(''), 'data: one\n\ndata: two\n\n');
    assert.ok(times.length >= 2 && times[0][0] < 140, 'first event arrived before the stream ended: ' + JSON.stringify(times));
  } finally { await done(); }
});

test('response size limit cuts a runaway body; WebSocket upgrade refused', async () => {
  const { proxy, done } = await setup({ maxResponseBytes: 256 * 1024 });
  try {
    let got = 0, ended = 'end';
    await new Promise(resolve => {
      http.get({ host: '127.0.0.1', port: proxy.port, path: `/${proxy.token}/big`, headers: { host: '127.0.0.1:' + proxy.port } }, res => {
        res.on('data', d => { got += d.length; }); res.on('aborted', () => { ended = 'aborted'; }); res.on('error', () => { ended = 'error'; }); res.on('close', resolve);
      }).on('error', () => { ended = 'error'; resolve(); });
    });
    assert.ok(got <= 256 * 1024 + 64 * 1024 && ended !== 'end', `cut after ${got} (${ended})`);
    const reply = await new Promise(resolve => {
      const s = net.connect(proxy.port, '127.0.0.1', () => s.write(`GET /${proxy.token}/ws HTTP/1.1\r\nHost: 127.0.0.1:${proxy.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: x\r\nSec-WebSocket-Version: 13\r\n\r\n`));
      let d = ''; s.on('data', c => { d += c; }); s.on('close', () => resolve(d));
    });
    assert.match(reply, /^HTTP\/1\.1 501/);
  } finally { await done(); }
});

test('stop() closes the listener; the port no longer answers', async () => {
  const { proxy, up } = await setup();
  const p = proxy.port; await proxy.stop();
  await assert.rejects(get(p, `/${proxy.token}/edge`));
  await new Promise(r => up.srv.close(r));
});
