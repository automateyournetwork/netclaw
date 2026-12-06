// Spec 209 T009b / SC-002: route-inventory authorization sweep (HUD).
//
// The local HUD's Express route table is read from the running server.js (a
// test-only preload dumps app._router.stack at listen time), then every route
// is driven with no key, a forged key, a cross-origin request and a rebinding
// Host. Every route must be classified; an unclassified route fails, so a new
// route cannot ship without a decision. The protected (named-session) server
// is swept the same way through createProtectedServer.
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
import { createRequire } from 'node:module';
import { createProtectedServer, readProtectedServerConfig } from '../hud-server/protected-server.js';
import { buildProtectedManifest, sha256 } from '../hud-server/protected-assets.js';
import { ProtectedError } from '../hud-server/protected-client.js';
import { ensureLocalAccess, OPEN_PATH } from './local-auth.js';

const ui = fileURLToPath(new URL('../..', import.meta.url));
const preload = fileURLToPath(new URL('./fixtures/route-dump.preload.cjs', import.meta.url));
const { created, routesOf } = createRequire(import.meta.url)('./fixtures/route-dump.preload.cjs');
const ID = '7d0c2a8e-1b7f-4a7e-9f0e-3c4d5e6f7a8b';

// Local HUD classes. `public` GETs carry no secrets (runtime discovery, the
// open link that itself requires a fresh MAC, and static documentation);
// `local-key` is everything else and needs the private key or its cookie.
const PUBLIC_GET = new Set(['/api/runtime', OPEN_PATH, '/api/hud/documentation', '/api/hud/reference', '/api/hud/openapi.json']);
const classify = ({ method, path: p }) => {
  if (!p.startsWith('/api/')) return null; // unclassified: the local HUD serves no non-API route
  if (method === 'GET' && (PUBLIC_GET.has(p) || p.startsWith('/api/hud/documentation/'))) return 'public';
  return 'local-key';
};

function freePort() {
  return new Promise(resolve => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => resolve(port)); }); });
}

function sample(p) {
  return p.replace(/:([A-Za-z0-9_]+)(\([^)]*\))?\??/g, 'sample').replace(/\*/g, 'sample');
}

function send(port, method, target, headers = {}) {
  return new Promise((resolve, reject) => {
    const body = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) ? '{}' : undefined;
    const req = http.request({ host: '127.0.0.1', port, path: target, method, headers: {
      Host: `127.0.0.1:${port}`, ...(body ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) } : {}), ...headers } }, res => {
      res.resume(); res.on('end', () => resolve(res.statusCode));
    });
    req.setTimeout(10000, () => req.destroy(new Error(`timeout ${method} ${target}`)));
    req.on('error', reject); req.end(body);
  });
}

function upgrade(port, headers = {}) {
  return new Promise((resolve, reject) => {
    const req = http.get({ host: '127.0.0.1', port, path: '/ws', headers: { Host: `127.0.0.1:${port}`, Connection: 'Upgrade', Upgrade: 'websocket', 'Sec-WebSocket-Version': '13', 'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ==', ...headers } });
    req.on('upgrade', (res, socket) => { socket.destroy(); resolve(res.statusCode); });
    req.on('response', res => { res.resume(); resolve(res.statusCode); });
    req.on('error', reject);
  });
}

async function startLocal(t, extra = {}) {
  const root = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'route-inventory-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'home');
  fs.mkdirSync(path.join(home, 'netclaw-hud'), { recursive: true, mode: 0o700 });
  fs.writeFileSync(path.join(home, 'netclaw-hud/installation.json'), JSON.stringify({ schemaVersion: 1, installationId: ID }), { mode: 0o600 });
  fs.writeFileSync(path.join(home, 'openclaw.json'), '{}', { mode: 0o600 });
  fs.writeFileSync(path.join(home, '.env'), '', { mode: 0o600 });
  fs.writeFileSync(path.join(root, 'testbed.yaml'), 'devices: {}\n');
  const key = ensureLocalAccess(home, ID);
  const dump = path.join(root, 'routes.json');
  const port = await freePort();
  const child = spawn(process.execPath, ['--require', preload, 'server.js'], { cwd: ui, stdio: ['ignore', 'pipe', 'pipe'], env: {
    PATH: process.env.PATH, HOME: root, NETCLAW_RUNTIME: 'openclaw', OPENCLAW_STATE_DIR: home,
    OPENCLAW_CONFIG_PATH: path.join(home, 'openclaw.json'), HUD_PORT: String(port), HUD_UI_PORT: String(port === 65535 ? 65534 : port + 1),
    NETCLAW_TESTBED_FILE: path.join(root, 'testbed.yaml'), BGP_API_PORT: '9', NETCLAW_ROUTE_DUMP: dump, ...extra } });
  let output = ''; child.stdout.on('data', d => { output += d; }); child.stderr.on('data', d => { output += d; });
  t.after(async () => { if (child.exitCode === null) { child.kill('SIGTERM'); await once(child, 'exit'); } });
  for (let n = 0; n < 200 && !fs.existsSync(dump); n++) {
    assert.equal(child.exitCode, null, output);
    await new Promise(r => setTimeout(r, 50));
  }
  assert.ok(fs.existsSync(dump), `route dump missing:\n${output}`);
  return { port, key, table: JSON.parse(fs.readFileSync(dump, 'utf8')), output: () => output };
}

const attacks = (port, key) => ({
  no_key: {},
  forged_key: { 'X-NetClaw-Local-Key': 'f'.repeat(64) },
  forged_cookie: { Cookie: `nc_hud_${ID.replaceAll('-', '')}=${'c'.repeat(48)}; nc_hud=${'c'.repeat(48)}` },
  cross_origin: { 'X-NetClaw-Local-Key': key, Origin: 'https://attacker.example' },
  cross_site_fetch: { 'X-NetClaw-Local-Key': key, 'Sec-Fetch-Site': 'cross-site' },
  rebinding: { 'X-NetClaw-Local-Key': key, Host: `attacker.example:${port}` },
});

test('local HUD: every route is classified and every non-public route refuses unauthenticated, cross-origin and rebinding requests', async t => {
  const { port, key, table } = await startLocal(t);
  assert.ok(table.routes.length >= 60, `route extraction looks vacuous: ${table.routes.length}`);
  for (const expected of ['/api/env', '/api/chat', '/api/hud/session', OPEN_PATH]) {
    assert.ok(table.routes.some(r => r.path === expected), expected);
  }
  const unclassified = table.routes.filter(r => !classify(r));
  assert.deepEqual(unclassified, [], 'classify these HUD routes (the local HUD serves only /api routes)');
  assert.deepEqual(table.mounts.filter(m => !m.startsWith('/api')), [], 'non-API middleware mount on the local HUD');
  const failures = [];
  for (const route of table.routes) {
    const target = sample(route.path);
    if (target.includes('<regexp:')) { failures.push(`${route.method} ${route.path}: regexp route needs an explicit sample`); continue; }
    for (const [name, headers] of Object.entries(attacks(port, key))) {
      if (classify(route) === 'public' && ['no_key', 'forged_key', 'forged_cookie'].includes(name)) continue;
      const status = await send(port, route.method, target, headers);
      if (![401, 403].includes(status)) failures.push(`${name} ${route.method} ${target} -> ${status}`);
    }
  }
  // The only WebSocket path, /ws (local-key class).
  for (const [name, headers] of Object.entries(attacks(port, key))) {
    const status = await upgrade(port, headers);
    if (![401, 403].includes(status)) failures.push(`${name} UPGRADE /ws -> ${status}`);
  }
  assert.deepEqual(failures, []);
  assert.equal(await upgrade(port, { 'X-NetClaw-Local-Key': key }), 101, 'the key opens /ws (positive control)');
});

test('local HUD with NETCLAW_HUD_LEGACY_LOCAL=1 still refuses cross-origin and rebinding on every route', async t => {
  const { port, key, table, output } = await startLocal(t, { NETCLAW_HUD_LEGACY_LOCAL: '1' });
  const failures = [];
  for (const route of table.routes) {
    const target = sample(route.path);
    const all = attacks(port, key);
    for (const name of ['cross_origin', 'cross_site_fetch', 'rebinding']) {
      const status = await send(port, route.method, target, all[name]);
      if (status !== 403) failures.push(`${name} ${route.method} ${target} -> ${status}`);
    }
  }
  for (const name of ['cross_origin', 'cross_site_fetch', 'rebinding']) {
    const status = await upgrade(port, attacks(port, key)[name]);
    if (status !== 403) failures.push(`${name} UPGRADE /ws -> ${status}`);
  }
  assert.deepEqual(failures, []);
  // The legacy exception admits keyless loopback calls, loudly.
  assert.notEqual(await send(port, 'GET', '/api/graph'), 401);
  assert.match(output(), /DEPRECATED: NETCLAW_HUD_LEGACY_LOCAL=1/);
});

// ---- protected (named-session) server ------------------------------------------

const PID = '00000000-0000-4000-8000-000000000209', ORIGIN = 'https://r20a.example.test', COOKIE = 'c'.repeat(43), CSRF = 's'.repeat(43);
// Protected classes: `public` routes answer without a session (runtime
// discovery; the enrollment status reports `available:false` when owner
// issuance is not enabled); every other route is `named-session` (owner cookie
// + CSRF, resolved by owner.session). `owner.features` is the capability probe
// a route may make before authenticating; it carries no caller input.
const PROTECTED_PUBLIC = new Set(['GET /api/runtime', 'GET /api/hud/mobile/enrollment']);
const PRE_AUTH_CALLS = new Set(['owner.session', 'owner.features']);

async function startProtected(t) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'route-inventory-protected-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const write = (name, value) => { const target = path.join(root, name); fs.mkdirSync(path.dirname(target), { recursive: true, mode: 0o700 }); fs.writeFileSync(target, typeof value === 'string' ? value : JSON.stringify(value), { mode: 0o600 }); return target; };
  write('dist/index.html', '<!doctype html><script type="module" src="/assets/hud.js"></script>');
  write('dist/assets/hud.js', 'document.body.dataset.ready="true";');
  write('dist/.vite/manifest.json', { 'index.html': { file: 'assets/hud.js', isEntry: true } });
  write('home/netclaw-hud/installation.json', { schemaVersion: 1, installationId: PID });
  write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: PID } });
  write('home/netclaw-federation/protected-operator.json', { schemaVersion: 1, installationId: PID, port: 17777, generation: 'fixture', credentialVariable: 'NETCLAW_PROTECTED_OPERATOR_TOKEN' });
  write('home/netclaw-federation/protected-operator.env', 'NETCLAW_PROTECTED_OPERATOR_TOKEN=' + 'f'.repeat(43));
  const manifest = write('assets.json', buildProtectedManifest(path.join(root, 'dist')));
  const configFile = write('hud.json', { schemaVersion: 1, installationId: PID, kind: 'openclaw', home: path.join(root, 'home'), origin: ORIGIN, host: '127.0.0.1', port: 18000, dist: path.join(root, 'dist'), manifest, manifestSha256: sha256(fs.readFileSync(manifest)) });
  const calls = [];
  const client = { async call(method, params) {
    calls.push(method);
    if (method === 'owner.features') return { resourceAuthorization: true };
    if (method === 'owner.session') {
      if (params.cookie !== COOKIE) throw new ProtectedError('session_refused', 401);
      return { installation_id: PID, principal: { issuer: 'local', subject: PID, display_name: 'Operator', roles: ['operator'] }, auth_generation: 1, session_hash: sha256(COOKIE), csrf_token: CSRF, expires_ms: Date.now() + 60000 };
    }
    if (method === 'owner.accounts') return { accounts: [] };
    throw new ProtectedError('unexpected_call', 500);
  } };
  created.length = 0;
  const server = createProtectedServer(readProtectedServerConfig(configFile), { client });
  const routes = routesOf(created);
  server.listen(0, '127.0.0.1'); await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); return new Promise(resolve => server.close(resolve)); });
  return { port: server.address().port, routes, calls };
}

test('protected server: every route is classified and refuses a missing session, a forged session and a foreign origin', async t => {
  const { port, routes, calls } = await startProtected(t);
  assert.ok(routes.length >= 10, `route extraction looks vacuous: ${routes.length}`);
  const unclassified = routes.filter(r => typeof r.path !== 'string' || !r.path.startsWith('/api/') && !r.path.startsWith('/auth/'));
  assert.deepEqual(unclassified, [], 'classify these protected routes');
  const base = { Host: 'r20a.example.test', Origin: ORIGIN, 'X-NetClaw-Installation': PID, 'Content-Type': 'application/json' };
  const variants = {
    no_session: base,
    forged_session: { ...base, Cookie: `__Host-nc_owner_${PID}=${'x'.repeat(43)}`, 'X-NetClaw-CSRF': CSRF },
    foreign_origin: { ...base, Origin: 'https://attacker.example', Cookie: `__Host-nc_owner_${PID}=${COOKIE}`, 'X-NetClaw-CSRF': CSRF },
    rebinding: { ...base, Host: 'attacker.example', Cookie: `__Host-nc_owner_${PID}=${COOKIE}`, 'X-NetClaw-CSRF': CSRF },
  };
  const failures = [];
  for (const route of routes) {
    const name = `${route.method} ${route.path}`;
    const target = sample(route.path);
    for (const [variant, headers] of Object.entries(variants)) {
      if (PROTECTED_PUBLIC.has(name) && ['no_session', 'forged_session'].includes(variant)) continue;
      calls.length = 0;
      const status = await send(port, route.method, target, headers);
      if (status < 400 || status >= 500) failures.push(`${variant} ${name} -> ${status}`);
      const reached = calls.filter(m => !PRE_AUTH_CALLS.has(m));
      if (reached.length) failures.push(`${variant} ${name} reached ${reached.join(',')}`);
    }
  }
  assert.deepEqual(failures, []);
});

test('protected server: an operator (wrong-role) session cannot read the account directory', async t => {
  const { port } = await startProtected(t);
  const headers = { Host: 'r20a.example.test', Origin: ORIGIN, 'X-NetClaw-Installation': PID, Cookie: `__Host-nc_owner_${PID}=${COOKIE}` };
  assert.equal(await send(port, 'GET', '/api/hud/owner/session', headers), 200, 'positive control: the operator session is valid');
  assert.equal(await send(port, 'GET', '/api/hud/owner/accounts', headers), 403);
  // POST /api/hud/owner/accounts forwards to owner.manage; the Border enforces the
  // owner role there (local_accounts.py `administrator_required`).
});
