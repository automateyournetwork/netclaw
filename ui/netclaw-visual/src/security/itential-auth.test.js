// The 2.1 identity spec (early slice): Itential mode — the HUD accepts only a one-time link the Border mints
// after the Platform signed the person in. The link is minted by the Border's Python code, so
// this test mints with that code to prove both sides agree.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import { spawn, execFileSync } from 'node:child_process';
import http from 'node:http';
import { assertHudRunning, stopHud } from './fixtures/hud-child.js';
import { fileURLToPath } from 'node:url';
import { Bindings } from '../hud-server/bindings.js';
import { ensureLocalAccess, mintOpenCode } from './local-auth.js';

const ui = fileURLToPath(new URL('../..', import.meta.url));
const core = fileURLToPath(new URL('../../../../mcp-servers/netclaw-border-mcp', import.meta.url));
const ID = '7d0c2a8e-1b7f-4a7e-9f0e-3c4d5e6f7a8c';
const SIGNIN = 'https://platform.example/operations-manager/#/automations/abc';

const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => r(port)); }); });

async function start(t) {
  const root = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'itential-auth-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'home');
  fs.mkdirSync(path.join(home, 'netclaw-hud'), { recursive: true, mode: 0o700 });
  fs.writeFileSync(path.join(home, 'netclaw-hud/installation.json'), JSON.stringify({ schemaVersion: 1, installationId: ID }), { mode: 0o600 });
  fs.writeFileSync(path.join(home, 'openclaw.json'), '{}', { mode: 0o600 });
  fs.writeFileSync(path.join(home, '.env'), '', { mode: 0o600 });
  fs.writeFileSync(path.join(root, 'testbed.yaml'), 'devices: {}\n');
  const key = ensureLocalAccess(home, ID);
  const port = await freePort();
  const child = spawn(process.execPath, ['server.js'], { cwd: ui, stdio: ['ignore', 'pipe', 'pipe'], env: {
    PATH: process.env.PATH, HOME: root, NETCLAW_RUNTIME: 'openclaw', OPENCLAW_STATE_DIR: home,
    OPENCLAW_CONFIG_PATH: path.join(home, 'openclaw.json'), HUD_PORT: String(port), HUD_UI_PORT: String(port + 1),
    NETCLAW_TESTBED_FILE: path.join(root, 'testbed.yaml'), NETCLAW_HUD_AUTH: 'itential', NETCLAW_HUD_SIGNIN_URL: SIGNIN } });
  child.stdout.resume(); child.stderr.resume();
  t.after(() => stopHud(child));
  const url = `http://127.0.0.1:${port}`;
  for (let n = 0; n < 200; n++) {
    assertHudRunning(child);
    try { if ((await fetch(url + '/api/runtime')).ok) return { url, key, home }; } catch { /* starting */ }
    await new Promise(r => setTimeout(r, 50));
  }
  assert.fail('Itential HUD did not start');
}

function borderLink(key, origin, identity = { u: 'pat@example.com', g: ['admins'], r: 'admin', p: 'platform.example', j: 'a'.repeat(24) }) {
  const py = `import json,sys; sys.path.insert(0, sys.argv[1]); import core; print(core.mint_hud_link(json.loads(sys.argv[2]), {"key": sys.argv[3], "installationId": sys.argv[4]}, sys.argv[5]))`;
  return execFileSync('python3', ['-c', py, core, JSON.stringify(identity), key, ID, origin], { encoding: 'utf8' }).trim();
}
const cookieOf = res => (res.headers.get('set-cookie') || '').split(';')[0];
// fetch() rewrites Sec-Fetch-* headers, so browser navigations are sent with node:http.
function navigate(link, site = 'cross-site', mode = 'navigate') {
  return new Promise((resolve, reject) => {
    const req = http.get(link, { headers: { 'Sec-Fetch-Site': site, 'Sec-Fetch-Mode': mode } }, res => {
      res.resume(); resolve({ status: res.statusCode, cookie: String((res.headers['set-cookie'] || [''])[0]).split(';')[0] });
    });
    req.on('error', reject);
  });
}

test('itential mode: signed out points to the Platform; key and local links are refused', async t => {
  const { url, key } = await start(t);
  const who = await fetch(url + '/api/hud/whoami');
  assert.equal(who.status, 401);
  assert.deepEqual((({ signIn, signInUrl }) => ({ signIn, signInUrl }))(await who.json()), { signIn: 'itential', signInUrl: SIGNIN });
  assert.equal((await fetch(url + '/api/n2n', { headers: { 'x-netclaw-local-key': key } })).status, 401);
  const local = await fetch(`${url}/api/hud/local/open?c=${mintOpenCode(key, ID)}`, { redirect: 'manual', headers: { 'Sec-Fetch-Site': 'none' } });
  assert.equal(local.status, 401);
});

test('itential mode: a Border link signs the person in once, shows who, and signs out', async t => {
  const { url, key } = await start(t);
  const link = borderLink(key, url);
  const open = await navigate(link);
  assert.equal(open.status, 200);
  const cookie = open.cookie;
  assert.match(cookie, /=[a-f0-9]{48}$/);
  const who = await (await fetch(url + '/api/hud/whoami', { headers: { cookie } })).json();
  assert.equal(who.identity.username, 'pat@example.com');
  assert.deepEqual(who.identity.groups, ['admins']);
  assert.equal(who.identity.source, 'itential');
  assert.notEqual((await fetch(url + '/api/n2n', { headers: { cookie } })).status, 401);
  assert.equal((await fetch(link, { redirect: 'manual' })).status, 401, 'one use only');
  const out = await fetch(url + '/api/hud/signout', { method: 'POST', headers: { cookie } });
  assert.equal((await out.json()).signInUrl, SIGNIN);
  assert.equal((await fetch(url + '/api/hud/whoami', { headers: { cookie } })).status, 401);
});

test('itential mode: a tampered or foreign link is refused', async t => {
  const { url, key } = await start(t);
  const link = borderLink(key, url);
  const [base, code] = link.split('?c=');
  const parts = code.split('.');
  const forged = Buffer.from(JSON.stringify({ u: 'mallory', g: ['admins'], r: 'admin' })).toString('base64url');
  assert.equal((await fetch(`${base}?c=${parts[0]}.${parts[1]}.${forged}.${parts[3]}`, { redirect: 'manual' })).status, 401);
  assert.equal((await fetch(borderLink('f'.repeat(64), url), { redirect: 'manual' })).status, 401);
});

test('itential mode: only a top-level navigation to the sign-in path may come from another site', async t => {
  const { url, key } = await start(t);
  const link = borderLink(key, url);
  assert.equal((await navigate(link, 'cross-site', 'cors')).status, 403);
  assert.equal((await navigate(url + '/api/n2n')).status, 403);
  assert.equal((await navigate(link)).status, 200);
});

test('itential mode: Connect VS Code hands the signed-in identity to VS Code once', async t => {
  const { url, key } = await start(t);
  assert.equal((await fetch(url + '/api/hud/itential/vscode', { method: 'POST' })).status, 401);
  const { cookie } = await navigate(borderLink(key, url));
  const minted = await fetch(url + '/api/hud/itential/vscode', { method: 'POST', headers: { cookie } });
  assert.equal(minted.status, 200);
  const { uri } = await minted.json();
  const code = new URL(uri).searchParams.get('code');
  assert.match(uri, /^vscode:\/\/netclaw\.netclaw\/itential\?hud=http%3A%2F%2F127\.0\.0\.1%3A\d+&code=[a-f0-9]{64}$/);
  // A browser (Origin or Fetch Metadata present) cannot redeem it, and that attempt does not burn it.
  const browser = await fetch(url + '/api/hud/itential/exchange', { method: 'POST', headers: { 'x-netclaw-handoff': code, Origin: url } });
  assert.equal(browser.status, 403);
  // VS Code calls from Node fetch, like the extension does.
  const exchanged = await fetch(url + '/api/hud/itential/exchange', { method: 'POST', headers: { 'x-netclaw-handoff': code } });
  assert.equal(exchanged.status, 200);
  const vscodeCookie = cookieOf(exchanged);
  assert.notEqual(vscodeCookie, cookie);
  const who = await (await fetch(url + '/api/hud/whoami', { headers: { cookie: vscodeCookie } })).json();
  assert.equal(who.identity.username, 'pat@example.com');
  assert.equal((await fetch(url + '/api/hud/session', { method: 'POST', headers: { cookie: vscodeCookie } })).status, 200);
  const again = await fetch(url + '/api/hud/itential/exchange', { method: 'POST', headers: { 'x-netclaw-handoff': code } });
  assert.equal(again.status, 401);
  for (const bad of ['', 'zz', 'a'.repeat(64)])
    assert.equal((await fetch(url + '/api/hud/itential/exchange', { method: 'POST', headers: { 'x-netclaw-handoff': bad } })).status, 401);
});

test('Itential signout cancels outstanding VS Code handoffs', async t => {
  const { url, key } = await start(t);
  const { cookie } = await navigate(borderLink(key, url));
  const session = { method: 'POST', headers: { cookie } };
  const minted = await fetch(url + '/api/hud/itential/vscode', session);
  const code = new URL((await minted.json()).uri).searchParams.get('code');
  assert.equal((await fetch(url + '/api/hud/signout', session)).status, 200);
  const response = await fetch(url + '/api/hud/itential/exchange', { method: 'POST', headers: { 'x-netclaw-handoff': code } });
  assert.equal(response.status, 401);
});

test('changing a stored Itential identity invalidates its session and pending handoff', async t => {
  const { url, key, home } = await start(t);
  const { cookie } = await navigate(borderLink(key, url));
  const session = { method: 'POST', headers: { cookie } };
  const minted = await fetch(url + '/api/hud/itential/vscode', session);
  assert.equal(minted.status, 200);
  const code = new URL((await minted.json()).uri).searchParams.get('code');
  const store = new Bindings(path.join(home, 'hud-bindings'), Date.now, { installationId: ID, kind: 'openclaw' });
  const value = cookie.split('=')[1];
  const state = store.read(value);
  state.identity.username = 'different@example.com';
  store.save(value, state);
  assert.equal((await fetch(url + '/api/hud/whoami', { headers: { cookie } })).status, 401);
  assert.equal((await fetch(url + '/api/hud/itential/vscode', session)).status, 401);
  const exchange = await fetch(url + '/api/hud/itential/exchange', { method: 'POST', headers: { 'x-netclaw-handoff': code } });
  assert.equal(exchange.status, 401);
});
