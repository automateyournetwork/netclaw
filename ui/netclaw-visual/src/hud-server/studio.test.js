import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { once } from 'node:events';
import express from 'express';
import { Bindings } from './bindings.js';
import { createLocalAccess } from '../security/local-access.js';
import { createLocalAuth, ensureLocalAccess } from '../security/local-auth.js';
import { mountStudio, studioAvailable, studioReader } from './studio.js';

const linux = { skip: process.platform !== 'linux' };
const id = '00000000-0000-4000-8000-000000000001';
const runs = '/runs?name=morning&version=1';
const page = { name: 'morning', version: 1, definition: 'a'.repeat(64),
  offset: 0, hasMore: false, runs: [], comparisons: {} };

async function fixture(t, read) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'hud-studio-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, '.openclaw');
  const configPath = path.join(home, 'openclaw.json');
  const installation = { home, configPath, kind: 'openclaw', installationId: id };
  const env = { HOME: root, OPENCLAW_STATE_DIR: home, OPENCLAW_CONFIG_PATH: configPath, NETCLAW_RUNTIME: 'openclaw' };
  for (const dir of [home, path.join(home, 'workflow-studio'), path.join(root, 'scripts')]) {
    fs.mkdirSync(dir, { mode: 0o700 });
  }
  const key = ensureLocalAccess(home, id);
  const write = (file, data) => fs.writeFileSync(file, JSON.stringify(data), { mode: 0o600 });
  write(configPath, { gateway: { mode: 'local', bind: 'loopback' } });
  write(path.join(home, 'netclaw-hud/installation.json'), { schemaVersion: 1, installationId: id });
  write(path.join(home, 'workflow-studio/library.sqlite'), {});
  write(path.join(root, 'scripts/workflow-hud.py'), {});
  const bindings = new Bindings(path.join(home, 'hud-bindings'), Date.now, installation);
  const localAuth = createLocalAuth({ key, installation, mode: 'local', bindings: () => bindings });
  const app = express();
  app.use(localAuth.middleware);
  localAuth.mount(app);
  // The main HUD normalizes its verified installation cookie for downstream route handlers.
  app.use((req, _res, next) => {
    req.headers.cookie = req.headers.cookie?.replace(bindings.cookieName + '=', 'nc_hud=') || '';
    next();
  });
  const calls = [];
  let allowed;
  const options = { installation, env, localAuth, root, bindings, allowedRequest: req => allowed(req) };
  const available = mountStudio(app, options, async args => {
    calls.push(args);
    if (read) return read(args);
    return args[0] === 'index' ? { workflows: [] } : { ...page, offset: Number(args[4]) };
  });
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); server.close(); });
  const port = server.address().port;
  allowed = createLocalAccess({ api: port, ui: port + 1 }, { host: '127.0.0.1' });
  const base = 'http://127.0.0.1:' + port;
  const auth = await fetch(base + '/api/hud/session', { method: 'POST', headers: { 'x-netclaw-local-key': key } });
  assert.equal(auth.status, 200);
  const cookie = auth.headers.get('set-cookie').split(';')[0];
  await auth.text();
  const headers = { cookie, 'x-netclaw-installation': id };
  const get = (suffix = '', overrides = {}, method = 'GET') =>
    fetch(base + '/api/hud/studio' + suffix, { headers: { ...headers, ...overrides }, method });
  return { get, options, root, home, key, calls, env, available, bindings, cookie, write };
}

test('Studio requires an authenticated owner cookie, trusted origin and matching installation', linux, async t => {
  const f = await fixture(t);
  assert.equal(f.available(), true);
  assert.equal((await f.get('', { cookie: '' })).status, 401);
  for (const headers of [{ 'x-netclaw-installation': '' }, { 'x-netclaw-installation': 'other' },
    { cookie: '', 'x-netclaw-local-key': f.key }, { origin: 'https://example.org' },
    { cookie: 'nc_hud=' + f.bindings.create(), 'x-netclaw-local-key': f.key }]) {
    assert.equal((await f.get('', headers)).status, 403);
  }
  assert.equal(f.calls.length, 0);
  const response = await f.get();
  assert.equal(response.headers.get('cache-control'), 'no-store');
  assert.deepEqual(await response.json(), { workflows: [] });
  assert.deepEqual(f.calls, [['index']]);
});

test('Studio refuses remote, named, protected and mismatched runtime contexts', linux, async t => {
  const f = await fixture(t);
  for (const override of [{ remote: true }, { protectedMode: true }, { localAuth: { mode: 'itential' } },
    { installation: { ...f.options.installation, kind: 'hermes' } }]) {
    assert.equal(studioAvailable({ ...f.options, ...override }), false);
  }
  for (const key of ['NETCLAW_OPEN_LAB_WORKSPACE_CONFIG', 'NETCLAW_R17_NAMED_EXECUTION',
    'NETCLAW_PROTECTED_ROLE_CONTRACT', 'N2N_PROTECTED_OPERATIONS', 'HUD_AGENT_ID', 'N2N_GAIT_DIR']) {
    f.env[key] = '1';
    assert.equal((await f.get()).status, 409);
    delete f.env[key];
  }
  const envFile = path.join(f.home, '.env');
  fs.writeFileSync(envFile, 'N2N_PROTECTED_OPERATIONS=1\n');
  assert.equal(f.available(), false);
  fs.unlinkSync(envFile);
  const marker = path.join(f.home, 'netclaw-federation/protected-profile.json');
  fs.mkdirSync(path.dirname(marker));
  f.write(marker, {});
  assert.equal((await f.get()).status, 409);
  fs.unlinkSync(marker);
  f.write(f.options.installation.configPath, { agents: { list: [{ id: 'named', default: true }] } });
  assert.equal(f.available(), false);
  f.write(f.options.installation.configPath, {});
  f.write(path.join(f.home, 'netclaw-hud/installation.json'), { schemaVersion: 1, installationId: 'other' });
  assert.equal(f.available(), false);
  assert.equal(f.calls.length, 0);
});

test('Studio permits only GET and bounded, unambiguous selections', linux, async t => {
  const f = await fixture(t);
  for (const method of ['POST', 'DELETE', 'PATCH', 'HEAD', 'PUT']) {
    assert.equal((await f.get('', {}, method)).status, 405);
  }
  for (const suffix of ['?file=/tmp/file', '/fire', '/runs?name=morning', '/runs?name=..&version=1',
    runs + '&version=1', runs + '&limit[]=2', runs + '&limit=3', runs + '&offset=2',
    runs + '&offset=210', runs + '&cmd=run', runs + '&home=/tmp']) {
    assert.equal((await f.get(suffix)).status, 400);
  }
  assert.equal(f.calls.length, 0);
  assert.deepEqual(await (await f.get(runs)).json(), page);
  assert.deepEqual(await (await f.get(runs + '&offset=40&limit=40')).json(), { ...page, offset: 40 });
  assert.deepEqual(f.calls, [['runs', 'morning', '1', '10', '0'], ['runs', 'morning', '1', '40', '40']]);
});

test('Studio caps concurrent readers and checks sign-out while a read is pending', linux, async t => {
  let ready, done, started = 0;
  const barrier = new Promise(resolve => { ready = resolve; });
  const pending = new Promise(resolve => { done = resolve; });
  const f = await fixture(t, async () => {
    if (++started === 2) ready();
    await pending;
    return { workflows: [] };
  });
  const first = f.get(), second = f.get();
  try {
    await Promise.race([barrier, first.then(() => assert.fail('early response'))]);
    assert.equal((await f.get()).status, 429);
    f.bindings.revoke(f.cookie.split('=')[1]);
  } finally { done(); }
  assert.deepEqual((await Promise.all([first, second])).map(r => r.status), [403, 403]);
});

test('Studio hides reader diagnostics and fails closed on a mismatched response', linux, async t => {
  const f = await fixture(t, async args => {
    if (args[0] === 'index') throw Error('private provider stderr');
    return { ...page, name: 'private-other-graph' };
  });
  for (const route of ['', runs]) {
    const response = await f.get(route);
    assert.equal(response.status, 503);
    assert.doesNotMatch(await response.text(), /private/);
  }
});

test('Studio invokes a fixed isolated reader with a bounded environment and discards stderr', async () => {
  const options = { root: '/checkout', installation: { home: '/owner/.openclaw' } };
  let invocation;
  const read = studioReader(options, (exe, argv, opts, callback) => {
    invocation = { exe, argv, opts };
    callback(null, '{"workflows":[]}', 'private');
  });
  await assert.rejects(read(['index']), /Studio unavailable/);
  assert.equal(invocation.exe, '/usr/bin/python3');
  assert.deepEqual(invocation.argv, ['-I', '-B', '/checkout/scripts/workflow-hud.py', 'index']);
  assert.equal(invocation.opts.shell, false);
  assert.ok(invocation.opts.timeout > 0 && invocation.opts.maxBuffer <= 1024 * 1024);
  assert.deepEqual(Object.keys(invocation.opts.env).sort(), ['GIT_OPTIONAL_LOCKS', 'HOME', 'LANG',
    'NETCLAW_RUNTIME', 'OPENCLAW_STATE_DIR', 'PATH']);
});
