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
import { editorRunner } from './studio-editor.js';
import { mountStudio, studioAvailable, studioReader } from './studio.js';

const linux = { skip: process.platform !== 'linux' };
const id = '00000000-0000-4000-8000-000000000001';
const runs = '/runs?name=morning&version=1';
const page = { name: 'morning', version: 1, definition: 'a'.repeat(64),
  offset: 0, hasMore: false, runs: [], comparisons: {} };

async function fixture(t, read, edit) {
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
  app.use(express.json());
  const calls = [];
  let allowed;
  const options = { installation, env, localAuth, root, bindings, allowedRequest: req => allowed(req) };
  const available = mountStudio(app, options, async args => {
    calls.push(args);
    if (read) return read(args);
    return args[0] === 'index' ? { workflows: [] } : { ...page, offset: Number(args[4]) };
  }, edit);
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
  const post = (body, overrides = {}, suffix = '') => fetch(base + '/api/hud/studio/editor' + suffix, {
    method: 'POST', headers: { ...headers, 'content-type': 'application/json', origin: base, ...overrides },
    body: JSON.stringify(body),
  });
  const signIn = async () => (await fetch(base + '/api/hud/session', {
    method: 'POST', headers: { 'x-netclaw-local-key': key },
  })).headers.get('set-cookie').split(';')[0];
  return { get, post, signIn, options, root, home, key, calls, env, available, bindings, cookie, write };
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

const plan = { name: 'local-check', base: 0, engine: 'native', routers: [], steps: [
  { id: 'net', op: 'subnet-calculator.summary', argument: '192.0.2.0/24', after: [] },
  { id: 'out', op: 'studio.report', argument: '', after: ['net'] },
] };
const preview = { action: 'preview', draft: plan };
const definition = '1'.repeat(64);
const saved = { name: plan.name, version: 1, definition };
const prepare = { action: 'prepareRun', ...saved, engine: 'swamp' };
const reviewed = { draft: plan, version: 1, review: definition };
const prepared = { ...saved, routers: [], steps: plan.steps, engine: 'swamp' };

async function editing(t, execute) {
  const f = await fixture(t, undefined, execute);
  f.env.NETCLAW_STUDIO_EDITOR = '1';
  fs.mkdirSync(path.join(f.home, 'workspace'), { mode: 0o700 });
  f.write(path.join(f.root, 'scripts/workflow-editor.py'), {});
  assert.equal(f.available.editor(), true);
  return f;
}

test('editor requires a separate opt-in, owner browser session, same origin and exact deployment', linux, async t => {
  const f = await editing(t, () => assert.fail('no editor dispatch'));
  delete f.env.NETCLAW_STUDIO_EDITOR;
  assert.equal(f.available.editor(), false);
  assert.equal(f.available(), true);
  assert.equal((await f.post(preview)).status, 403);
  f.env.NETCLAW_STUDIO_EDITOR = '1';
  for (const headers of [{ origin: '' }, { origin: 'https://other.test' }, { 'sec-fetch-site': 'cross-site' },
    { 'x-netclaw-installation': '' }, { cookie: '', 'x-netclaw-local-key': f.key }]) {
    assert.equal((await f.post(preview, headers)).status, 403);
  }
  assert.equal((await f.get('/editor')).status, 405);
  assert.equal((await f.post(preview, {}, '?run=1')).status, 400);
  for (const key of ['remote', 'protectedMode']) {
    f.options[key] = true;
    assert.equal((await f.post(preview)).status, 403);
    delete f.options[key];
  }
  f.write(f.options.installation.configPath, { agents: { defaults: { workspace: '/different' } } });
  assert.equal(f.available.editor(), false);
});

test('a fresh editor can read an empty index without creating a library', linux, async t => {
  const f = await editing(t, () => ({ operations: [] }));
  const dir = path.join(f.home, 'workflow-studio');
  fs.rmSync(dir, { recursive: true });
  assert.deepEqual(await (await f.get()).json(), { workflows: [] });
  assert.equal(fs.existsSync(dir), false);
  assert.equal((await f.post({ action: 'catalog' })).status, 200);
  fs.symlinkSync('/no-private-store', dir);
  assert.equal(f.available.editor(), false);
});

test('no paths, user-supplied confirmations or unbounded graph input reach Python', linux, async t => {
  const f = await editing(t, () => assert.fail('invalid input'));
  for (const body of [{ action: 'run', ...saved, approve: true }, { action: 'save', draft: plan, review: definition },
    { ...preview, cmd: 'anything' }, { ...prepare, engine: 'automatic' }, { ...prepare, version: 'latest' },
    ...[{ routers: ['../lab'] }, { steps: Array(18).fill(plan.steps[0]) }, { name: '--flags' },
      { steps: [{ ...plan.steps[0], argument: 'x;pwd' }, plan.steps[1]] }].map(p => ({ action:'preview', draft:{ ...plan, ...p } }))]) {
    assert.equal((await f.post(body)).status, 400);
  }
});

test('review tickets are owner-bound, superseded by a new preview, scoped and consumed once', linux, async t => {
  const calls = [];
  const f = await editing(t, body => {
    calls.push(body);
    return body.action === 'preview' ? reviewed : saved;
  });
  const before = await (await f.post(preview)).json();
  const { ticket } = await (await f.post(preview)).json();
  assert.match(ticket, /^[0-9a-f]{64}$/);
  const save = { action: 'save', ticket };
  for (const bad of [{ ...save, ticket: before.ticket }, { ...save, action: 'run' }]) {
    assert.equal((await f.post(bad)).status, 409);
  }
  assert.equal((await f.post(save, { cookie: await f.signIn() })).status, 409);
  assert.equal((await f.post({ ...save, engine: 'swamp' })).status, 400);
  const response = await f.post(save);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  assert.deepEqual(await response.json(), saved);
  assert.equal((await f.post(save)).status, 409);
  assert.deepEqual(calls, [preview, preview, { action:'save', draft:plan, review:definition, approve:true }]);
});

test('expired review cannot commit', linux, async t => {
  const f = await editing(t, () => reviewed);
  const { ticket } = await (await f.post(preview)).json();
  const future = Date.now() + 301000;
  t.mock.method(Date, 'now', () => future);
  assert.deepEqual(await (await f.post({ action:'save', ticket })).json(), { error:'expired' });
});

test('a lost response cannot cause replay or a concurrent second dispatch', linux, async t => {
  let started, unblock;
  const ready = new Promise(resolve => { started = resolve; });
  const wait = new Promise(resolve => { unblock = resolve; });
  const writes = [];
  const f = await editing(t, async body => {
    if (body.action === 'prepareRun') return prepared;
    writes.push(body);
    started();
    await wait;
    throw Error('/private/runner details');
  });
  const other = { cookie:await f.signIn() };
  const action = async h => ({ action:'run', ticket:(await (await f.post(prepare, h)).json()).ticket });
  const first = await action(), second = await action(other);
  const reply = f.post(first);
  try {
    await Promise.race([ready, reply.then(() => assert.fail('unexpected early response'))]);
    assert.deepEqual(await (await f.post(first)).json(), { error:'expired' });
    assert.deepEqual(await (await f.post(second, other)).json(), { error:'busy' });
  } finally { unblock(); }
  assert.deepEqual(await (await reply).json(), { error:'uncertain' });
  assert.deepEqual(await (await f.post(first)).json(), { error:'expired' });
  assert.deepEqual(writes, [{...prepare, action:'run', approve:true}]);
});

test('failed results never expose diagnostics or accept a different saved version', linux, async t => {
  const f = await editing(t, b => b.action === 'preview' ? reviewed :
    b.action === 'save' ? { ...saved, version: 2 } : { error:'private details' });
  const { ticket } = await (await f.post(preview)).json();
  assert.deepEqual(await (await f.post({action:'save',ticket})).json(), {error:'uncertain'});
  assert.deepEqual(await (await f.post(prepare)).json(), {error:'unavailable'});
});

test('editor sends JSON only on stdin and keeps the environment isolated', async () => {
  let got;
  const runner = editorRunner({ installation: { home:'/owner/.openclaw' },root:'/checkout' },
    (binary, argv, settings, callback) => {
      got = { binary, argv, settings };
      return { stdin: { on() {}, end(data) { got.body = JSON.parse(data); callback(null, '{}', ''); } } };
    });
  await runner(preview);
  assert.equal(got.binary, '/usr/bin/python3');
  assert.deepEqual(got.argv, ['-I','-B','/checkout/scripts/workflow-editor.py']);
  assert.deepEqual(got.body, preview);
  assert.equal(got.settings.shell, false);
  assert.equal(got.settings.cwd, '/owner/.openclaw/workspace');
  assert.equal(got.settings.env.PATH, '/usr/bin:/bin');
  assert.equal(got.settings.env.OPENCLAW_GATEWAY_TOKEN, undefined);
});

test('a scope change in a preview or agent workspace cannot authorize a commit', linux, async t => {
  const f = await editing(t, () => ({...reviewed, draft:{...plan,routers:['R1']}}));
  assert.deepEqual(await (await f.post(preview)).json(), {error:'unavailable'});
  f.write(f.options.installation.configPath, { agents:{ defaults:{ workspace:'~/.openclaw/workspace' } } });
  assert.equal(f.available.editor(),true);
  f.options.env.OPENCLAW_HOME = '/different';
  assert.equal(f.available.editor(),false);
  delete f.options.env.OPENCLAW_HOME;
  for (const agents of [{entries:{main:{workspace:'/other'}}}, {list:[{id:'main', workspace:'/other'}]}]) {
    f.write(f.options.installation.configPath, { agents });
    assert.equal(f.available.editor(),false);
    assert.equal((await f.post(preview)).status,403);
  }
});

test('a missing explicitly selected Swamp CLI cannot be silently replaced', linux, async t => {
  const f = await editing(t);
  f.write(f.options.installation.configPath, { plugins: { entries: {
    'netclaw-studio-receipt': { config: { swampBinDir: path.join(f.home, 'missing') } },
  } } });
  let invoked = false;
  const call = editorRunner(f.options, () => { invoked = true; });
  await assert.rejects(call({action:'run',engine:'swamp'}));
  assert.equal(invoked,false);
});

const scheduled = {
  ...saved, id:'aaaa0000-bbbb-4000-8aaa-001122334455', engine:'swamp', source:'ops',
  when:['daily','08:45','America/Toronto'], state:'active', next:'2032-01-13T13:45:00Z', slot:null, run:null,
};
const addReview = {...prepare, action:'prepareSchedule', when:scheduled.when};
const removeReview = {action:'prepareRemove', id:scheduled.id, definition};
const binding = 'b'.repeat(64);

async function scheduler(t, invoke) {
  const f = await editing(t, invoke);
  f.write(path.join(f.root,'scripts/workflow-schedule.py'), {});
  assert.equal(f.available.schedules(),false);
  f.env.NETCLAW_STUDIO_SCHEDULES = '1';
  assert.equal(f.available.schedules(),true);
  return f;
}

test('schedules require both opt-ins, a trusted entry point, owner and exact origin', linux, async t => {
  const f = await scheduler(t, () => assert.fail('dispatch denied'));
  const body = {action:'schedules'};
  for (const key of ['NETCLAW_STUDIO_EDITOR','NETCLAW_STUDIO_SCHEDULES']) {
    delete f.env[key];
    assert.equal((await f.post(body)).status,403);
    f.env[key] = '1';
  }
  assert.equal((await f.post(addReview,{cookie:''})).status,401);
  for (const headers of [{origin:'https://other.invalid'}, {'x-netclaw-installation':''}]) {
    assert.equal((await f.post(addReview, headers)).status,403);
  }
  fs.chmodSync(path.join(f.root,'scripts/workflow-schedule.py'),0o666);
  assert.equal((await f.post(body)).status,403);
  assert.equal(f.available.editor(),true);
});

test('browser cannot set payload, cron expression, command, approval or gateway ID', linux, async t => {
  const f = await scheduler(t, () => assert.fail('invalid request'));
  for (const body of [{...addReview,source:'ops'}, {...removeReview, binding}, {action:'schedule',id:'../bad'},
    {action:'createSchedule', ticket:definition, approve:true}, {action:'schedules',command:'list'},
    {action:'removeSchedule',item:scheduled,approve:true}, {...addReview,engine:'automatic'}, {...addReview,version:'latest'},
    ...[['daily','08:45','../UTC'],['daily','25:15','UTC'],['daily','* * * * *','UTC'],
      ['once','2030-02-31T00:00:00Z'],['once','2030-02-01T09:00:00-05:00']].map(when => ({...addReview,when}))]) {
    assert.equal((await f.post(body)).status,400);
  }
});

test('one approval covers only the reviewed schedule and cannot be used from another session or action', linux, async t => {
  const calls = [];
  const f = await scheduler(t, b => {
    calls.push(b);
    if (b.action === 'prepareSchedule') return {...prepared,when:b.when};
    if (b.action === 'prepareRun') return prepared;
    return {status:'created',item:scheduled};
  });
  const ticket = async () => (await (await f.post(addReview)).json()).ticket;
  const stale = await ticket();
  await f.post(prepare);
  assert.equal((await f.post({action:'createSchedule',ticket:stale})).status,409);
  const commit = {action:'createSchedule',ticket:await ticket()};
  assert.equal((await f.post({...commit,action:'removeSchedule'})).status,409);
  assert.equal((await f.post(commit,{cookie:await f.signIn()})).status,409);
  assert.equal((await f.post(commit)).status,200);
  assert.equal((await f.post(commit)).status,409);
  assert.deepEqual(calls.filter(b => b.approve),[{...addReview,action:'createSchedule',approve:true}]);
});

test('removal ticket protects the reviewed job binding and consumes it even on a lost reply', linux, async t => {
  const calls = [];
  const f = await scheduler(t,b => {
    if (b.action === 'prepareRemove') return {item:scheduled,binding};
    calls.push(b);
    throw Error('gateway output');
  });
  const review = await (await f.post(removeReview)).json();
  assert.deepEqual(Object.keys(review).sort(),['item','ticket']);
  const body = {action:'removeSchedule',ticket:review.ticket};
  assert.deepEqual(await (await f.post(body)).json(),{error:'uncertain'});
  assert.equal((await f.post(body)).status,409);
  assert.deepEqual(calls,[{action:'removeSchedule',item:scheduled,binding,approve:true}]);
});

test('schedule reads reject changed, unbounded or private response fields', linux, async t => {
  let result;
  const f = await scheduler(t, () => result);
  result = {items:[scheduled]};
  assert.deepEqual(await (await f.post({action:'schedules'})).json(),result);
  for (const items of [[scheduled,scheduled],[{...scheduled,job:scheduled.id}],
    [{...scheduled,state:'completed'}],[{...scheduled,run:id}],[{...scheduled,source:'other'}],
    [{...scheduled,next:'not a date'}],Array(21).fill(scheduled)]) {
    result = {items};
    assert.deepEqual(await (await f.post({action:'schedules'})).json(),{error:'unavailable'});
  }
  result = {...prepared,when:['daily','08:45','UTC']};
  assert.equal((await f.post(addReview)).status,503);
  result = {item:{...scheduled,id:'aaaa0000-bbbb-4000-8aaa-001122334456'}};
  assert.equal((await f.post({action:'schedule',id:scheduled.id})).status,503);
});

test('a manual editor run leaves schedule removal available', linux, async t => {
  let begin, finish;
  const started = new Promise(r=>{begin=r;});
  const gate = new Promise(r=>{finish=r;});
  const f = await scheduler(t, async b => {
    if (b.action==='prepareRun') return prepared;
    if (b.action==='run') { begin(); await gate; return {error:'uncertain'}; }
    if (b.action==='prepareRemove') return {item:scheduled,binding};
    return {status:'removed',id:scheduled.id};
  });
  const {ticket} = await (await f.post(prepare)).json();
  const running = f.post({action:'run',ticket});
  try {
    await Promise.race([started,running.then(()=>assert.fail('run not started'))]);
    const remove = await (await f.post(removeReview)).json();
    assert.equal((await f.post({action:'removeSchedule',ticket:remove.ticket})).status,200);
  } finally { finish(); await running; }
});
