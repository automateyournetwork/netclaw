// Spec 209 FR-004 (audit A-08): the local single-user HUD authenticates callers.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import http from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { ensureLocalAccess, readLocalAccess, mintOpenCode, createLocalAuth, envKeysAllowed, localAccessFile } from './local-auth.js';
import { Bindings } from '../hud-server/bindings.js';

const ui = fileURLToPath(new URL('../..', import.meta.url));
const ID = '7d0c2a8e-1b7f-4a7e-9f0e-3c4d5e6f7a8b';

function freePort() {
  return new Promise(resolve => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => resolve(port)); }); });
}
function fixtureHome(t) {
  const root = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'local-auth-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'home');
  fs.mkdirSync(path.join(home, 'netclaw-hud'), { recursive: true, mode: 0o700 });
  fs.writeFileSync(path.join(home, 'netclaw-hud/installation.json'), JSON.stringify({ schemaVersion: 1, installationId: ID }), { mode: 0o600 });
  fs.writeFileSync(path.join(home, 'openclaw.json'), '{}', { mode: 0o600 });
  fs.writeFileSync(path.join(home, '.env'), '', { mode: 0o600 });
  return { root, home };
}
async function startServer(t, { root, home }, extra = {}) {
  const port = await freePort();
  const child = spawn(process.execPath, ['server.js'], { cwd: ui, stdio: ['ignore', 'pipe', 'pipe'], env: {
    PATH: process.env.PATH, HOME: root, NETCLAW_RUNTIME: 'openclaw', OPENCLAW_STATE_DIR: home,
    OPENCLAW_CONFIG_PATH: path.join(home, 'openclaw.json'), HUD_PORT: String(port), HUD_UI_PORT: String(port === 65535 ? 65534 : port + 1),
    NETCLAW_TESTBED_FILE: path.join(root, 'testbed.yaml'), ...extra } });
  let output = ''; child.stdout.on('data', d => { output += d; }); child.stderr.on('data', d => { output += d; });
  t.after(async () => { if (child.exitCode === null) { child.kill('SIGTERM'); await once(child, 'exit'); } });
  fs.writeFileSync(path.join(root, 'testbed.yaml'), 'devices: {}\n');
  const url = `http://127.0.0.1:${port}`;
  for (let n = 0; n < 200; n++) {
    if (child.exitCode !== null) return { child, output, url, port, exited: true };
    try { if ((await fetch(url + '/api/runtime')).ok) break; } catch { /* starting */ }
    await new Promise(r => setTimeout(r, 50));
  }
  return { child, url, port, output: () => output };
}
function upgrade(port, headers = {}) {
  return new Promise((resolve, reject) => {
    const req = http.get({ host: '127.0.0.1', port, path: '/ws', headers: { Connection: 'Upgrade', Upgrade: 'websocket', 'Sec-WebSocket-Version': '13', 'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ==', ...headers } });
    req.on('upgrade', (res, socket) => { socket.destroy(); resolve(res.statusCode); });
    req.on('response', res => { res.resume(); resolve(res.statusCode); });
    req.on('error', reject);
  });
}

test('key file is created private once and unsafe files are refused', t => {
  const { home } = fixtureHome(t);
  const key = ensureLocalAccess(home, ID);
  assert.match(key, /^[a-f0-9]{64}$/);
  assert.equal(fs.statSync(localAccessFile(home)).mode & 0o777, 0o600);
  assert.equal(ensureLocalAccess(home, ID), key);
  assert.throws(() => readLocalAccess(home, 'b0b0b0b0-0000-4000-8000-000000000000'), /local_access_unsafe/);
  fs.chmodSync(localAccessFile(home), 0o644);
  assert.throws(() => ensureLocalAccess(home, ID), /local_access_unsafe/);
});

test('open codes work once, expire, and need the right MAC and installation', t => {
  const { home } = fixtureHome(t);
  const key = ensureLocalAccess(home, ID);
  let clock = 1_800_000_000_000;
  const store = new Bindings(path.join(home, 'hud-bindings'), () => clock, { installationId: ID, kind: 'openclaw' });
  const auth = createLocalAuth({ key, installation: { installationId: ID, kind: 'openclaw' }, bindings: () => store, now: () => clock });
  const code = mintOpenCode(key, ID, { now: clock });
  assert.equal(auth.verifyOpen(code), true);
  assert.equal(auth.verifyOpen(code), false, 'single use');
  assert.equal(auth.verifyOpen(mintOpenCode('0'.repeat(64), ID, { now: clock })), false, 'wrong key');
  assert.equal(auth.verifyOpen(mintOpenCode(key, 'b0b0b0b0-0000-4000-8000-000000000000', { now: clock })), false, 'other installation');
  const late = mintOpenCode(key, ID, { now: clock });
  clock += 121_000;
  assert.equal(auth.verifyOpen(late), false, 'expired');
  const [nonce, exp] = mintOpenCode(key, ID, { now: clock }).split('.');
  assert.equal(auth.verifyOpen(`${nonce}.${exp}.${'a'.repeat(64)}`), false, 'forged MAC');
  assert.equal(auth.verifyOpen(`${nonce}.${Number(exp) + 3600}.${'a'.repeat(64)}`), false, 'far-future expiry');
});

test('PUT /api/env accepts catalog and existing keys, never process-control variables', () => {
  const undeclared = envKeysAllowed({ a: { env: ['NETBOX_URL'] }, b: { env: ['NETBOX_TOKEN'] } }, () => ['ANTHROPIC_API_KEY', 'NODE_OPTIONS']);
  assert.deepEqual(undeclared({ NETBOX_URL: 'x', NETBOX_TOKEN: 'y', ANTHROPIC_API_KEY: 'z' }), []);
  assert.deepEqual(undeclared({ NODE_OPTIONS: '--require /tmp/x.js', PATH: '/tmp', BRAND_NEW: '1', DYLD_INSERT_LIBRARIES: 'x' }), ['NODE_OPTIONS', 'PATH', 'BRAND_NEW', 'DYLD_INSERT_LIBRARIES']);
});

test('real local HUD refuses unauthenticated callers and admits the open link once', { timeout: 30000 }, async t => {
  const fixture = fixtureHome(t);
  const server = await startServer(t, fixture);
  assert.ok(!server.exited, server.output);
  const key = readLocalAccess(fixture.home, ID);
  // No Origin, no key: every protected route and the WebSocket upgrade are refused.
  for (const [method, route, body] of [['PUT', '/api/env', { updates: { NETBOX_URL: 'http://x' } }], ['GET', '/api/mcp/configuration'], ['GET', '/api/testbed/raw'], ['POST', '/api/hud/session'], ['GET', '/api/graph']]) {
    const response = await fetch(server.url + route, { method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined });
    assert.equal(response.status, 401, `${method} ${route}`);
    assert.equal((await response.json()).code, 'local_auth_required');
  }
  assert.equal(await upgrade(server.port), 401);
  // Exempt: runtime identity and documentation.
  assert.equal((await fetch(server.url + '/api/runtime')).status, 200);
  assert.equal((await fetch(server.url + '/api/hud/documentation')).status, 200);
  // Non-browser key header.
  assert.equal((await fetch(server.url + '/api/testbed/raw', { headers: { 'X-NetClaw-Local-Key': key } })).status, 200);
  assert.equal((await fetch(server.url + '/api/testbed/raw', { headers: { 'X-NetClaw-Local-Key': 'f'.repeat(64) } })).status, 401);
  // Undeclared env keys are refused even when authenticated (HUD-02).
  const env = await fetch(server.url + '/api/env', { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-NetClaw-Local-Key': key }, body: JSON.stringify({ updates: { NODE_OPTIONS: '--require /tmp/x.js' } }) });
  assert.equal(env.status, 400); assert.equal((await env.json()).code, 'env_key_not_declared');
  // Browser bootstrap.
  const code = mintOpenCode(key, ID);
  assert.equal((await fetch(`${server.url}/api/hud/local/open?c=${code}`, { redirect: 'manual', headers: { 'Sec-Fetch-Site': 'cross-site' } })).status, 403, 'cross-site navigation stopped by the origin boundary');
  const opened = await fetch(`${server.url}/api/hud/local/open?c=${code}`, { redirect: 'manual', headers: { 'Sec-Fetch-Site': 'none' } });
  assert.equal(opened.status, 303);
  assert.equal(opened.headers.get('location'), '/');
  assert.equal(opened.headers.get('referrer-policy'), 'no-referrer');
  assert.equal(opened.headers.get('cache-control'), 'no-store');
  const setCookie = opened.headers.get('set-cookie');
  assert.match(setCookie, /HttpOnly/); assert.match(setCookie, /SameSite=Strict/); assert.match(setCookie, /Path=\//);
  const cookie = setCookie.split(';')[0];
  assert.equal((await fetch(`${server.url}/api/hud/local/open?c=${code}`, { redirect: 'manual', headers: { 'Sec-Fetch-Site': 'none' } })).status, 401, 'replayed link refused');
  assert.equal((await fetch(`${server.url}/api/hud/local/open?c=${mintOpenCode(key, ID)}`, { redirect: 'manual' })).status, 401, 'missing Sec-Fetch-Site refused');
  assert.equal((await fetch(server.url + '/api/testbed/raw', { headers: { Cookie: cookie } })).status, 200);
  assert.equal((await fetch(server.url + '/api/hud/session', { method: 'POST', headers: { Cookie: cookie } })).status, 200);
  assert.equal(await upgrade(server.port, { Cookie: cookie }), 101);
  // Revocation removes access everywhere.
  assert.equal((await fetch(server.url + '/api/hud/session/revoke', { method: 'POST', headers: { Cookie: cookie } })).status, 200);
  assert.equal((await fetch(server.url + '/api/testbed/raw', { headers: { Cookie: cookie } })).status, 401);
  assert.equal(await upgrade(server.port, { Cookie: cookie }), 401);
});

test('fresh authentication rotates a legacy cookie while keeping conversations', { timeout: 30000 }, async t => {
  const fixture = fixtureHome(t);
  const store = new Bindings(path.join(fixture.home, 'hud-bindings'), Date.now, { installationId: ID, kind: 'openclaw' });
  const legacy = store.create(); const before = store.read(legacy);
  before.tasks.kept = { id: 'kept', thread: 'x', gatewayKey: 'agent:main:hud:kept', assessments: {} }; store.save(legacy, before);
  const server = await startServer(t, fixture);
  const name = store.cookieName;
  assert.equal((await fetch(server.url + '/api/testbed/raw', { headers: { Cookie: `${name}=${legacy}` } })).status, 401, 'pre-2.0 cookie alone no longer authenticates');
  const key = readLocalAccess(fixture.home, ID);
  const opened = await fetch(`${server.url}/api/hud/local/open?c=${mintOpenCode(key, ID)}`, { redirect: 'manual', headers: { 'Sec-Fetch-Site': 'none', Cookie: `${name}=${legacy}` } });
  assert.equal(opened.status, 303);
  const fresh = opened.headers.get('set-cookie').split(';')[0].split('=')[1];
  assert.notEqual(fresh, legacy);
  assert.throws(() => store.read(legacy), /Unauthenticated/);
  const after = store.read(fresh);
  assert.equal(after.localAuth, 2); assert.ok(after.tasks.kept, 'conversations kept');
});

test('a 0644 key file stops startup', { timeout: 30000 }, async t => {
  const fixture = fixtureHome(t);
  fs.writeFileSync(localAccessFile(fixture.home), JSON.stringify({ schemaVersion: 1, installationId: ID, key: 'a'.repeat(64) }), { mode: 0o644 });
  fs.chmodSync(localAccessFile(fixture.home), 0o644);
  const server = await startServer(t, fixture);
  assert.equal(server.exited, true);
  assert.notEqual(server.child.exitCode, 0);
});

test('spec 210 FR-015: NETCLAW_HUD_LEGACY_LOCAL stops startup with legacy_local_removed', { timeout: 30000 }, async t => {
  for (const value of ['1', '0', '']) {
    const fixture = fixtureHome(t);
    const server = await startServer(t, fixture, { NETCLAW_HUD_LEGACY_LOCAL: value });
    assert.equal(server.exited, true, 'the HUD must not start with the removed switch set');
    assert.equal(server.child.exitCode, 1);
  }
});

test('owner sessions survive ordinary restart, but never a key or mode change', { timeout: 30000 }, async t => {
  const fixture = fixtureHome(t);
  const server = await startServer(t, fixture);
  const key = readLocalAccess(fixture.home, ID);
  const response = await fetch(server.url + '/api/hud/session', { method: 'POST', headers: { 'X-NetClaw-Local-Key': key } });
  const cookie = response.headers.get('set-cookie').split(';')[0];
  const [name, value] = cookie.split('=');
  const req = { headers: { cookie } };
  const installation = { installationId: ID, kind: 'openclaw' };
  const store = new Bindings(path.join(fixture.home, 'hud-bindings'), Date.now, installation);
  const auth = (key, mode = 'local') => createLocalAuth({ key, mode, bindings: () => store, installation });
  assert.ok(auth(key).authenticatedRequest(req));
  assert.ok(auth(key).wsAllowed(req));
  assert.equal(auth(key, 'itential').authenticatedRequest(req), false);
  assert.equal(auth(key).authenticatedRequest({ headers: { cookie: `${cookie}; ${name}=${value}` } }), false);
  assert.equal(auth(key).authenticatedRequest({ headers: { cookie: `nc_hud=${value}; ${name}=invalid` } }), false);
  const saved = store.read(value);
  assert.equal(JSON.stringify(saved).includes(key), false);
  store.save(value, { ...saved, expires: saved.expires + 86400000 });
  assert.equal(auth(key).authenticatedRequest(req), false, 'changing the expiry invalidates a binding');
  store.save(value, saved);
  fs.unlinkSync(localAccessFile(fixture.home));
  const replacement = ensureLocalAccess(fixture.home, ID);
  assert.equal(auth(replacement).authenticatedRequest(req), false);
  assert.equal(auth(replacement).wsAllowed(req), false);
  const next = await startServer(t, fixture);
  assert.equal((await fetch(next.url + '/api/testbed/raw', { headers: { cookie } })).status, 401);
  assert.equal(await upgrade(next.port, { Cookie: cookie }), 401);
  assert.equal((await fetch(next.url + '/api/testbed/raw', { headers: { 'X-NetClaw-Local-Key': replacement } })).status, 200);
});

test('one-time links are consumed across instances and only expired receipts are removed', t => {
  const { home } = fixtureHome(t);
  const key = ensureLocalAccess(home, ID);
  let clock = Date.now();
  const installation = { installationId: ID, kind: 'openclaw' };
  const store = new Bindings(path.join(home, 'hud-bindings'), () => clock, installation);
  const auth = () => createLocalAuth({ key, installation, bindings: () => store, now: () => clock });
  const code = mintOpenCode(key, ID, { now: clock });
  assert.ok(auth().verifyOpen(code));
  assert.equal(auth().verifyOpen(code), false);
  const dir = path.join(store.directory, 'redeemed');
  const [first] = fs.readdirSync(dir);
  assert.equal(fs.statSync(path.join(dir, first)).mode & 0o777, 0o600);
  fs.writeFileSync(path.join(dir, 'unrelated'), '');
  clock += 121000;
  assert.ok(auth().verifyOpen(mintOpenCode(key, ID, { now: clock })));
  assert.equal(fs.existsSync(path.join(dir, first)), false);
  assert.ok(fs.existsSync(path.join(dir, 'unrelated')));
  fs.chmodSync(dir, 0o755);
  assert.equal(auth().verifyOpen(mintOpenCode(key, ID, { now: clock })), false);
});

test('key reads revalidate the parent directory and exact owner-only file mode', t => {
  const { home } = fixtureHome(t);
  ensureLocalAccess(home, ID);
  const file = localAccessFile(home);
  fs.chmodSync(path.dirname(file), 0o755);
  assert.throws(() => readLocalAccess(home, ID), /local_access_unsafe/);
  fs.chmodSync(path.dirname(file), 0o700);
  fs.chmodSync(file, 0o700);
  assert.throws(() => ensureLocalAccess(home, ID), /local_access_unsafe/);
});

test('local API routes and authentication use the same case-sensitive spelling', { timeout: 30000 }, async t => {
  const server = await startServer(t, fixtureHome(t));
  assert.equal((await fetch(server.url + '/API/testbed/raw')).status, 404);
  assert.equal((await fetch(server.url + '/api/testbed/raw')).status, 401);
});

test('concurrent HUD processes redeem the same sign-in link exactly once', { timeout: 30000 }, async t => {
  const fixture = fixtureHome(t);
  const first = await startServer(t, fixture);
  const second = await startServer(t, fixture);
  const code = mintOpenCode(readLocalAccess(fixture.home, ID), ID);
  const results = await Promise.all([first, second].map(server =>
    fetch(server.url + '/api/hud/local/open?c=' + code, {
      redirect: 'manual', headers: { 'Sec-Fetch-Site': 'none' },
    })));
  assert.deepEqual(results.map(r => r.status).sort(), [303, 401]);
  assert.equal(results.filter(r => r.headers.has('set-cookie')).length, 1);
});
