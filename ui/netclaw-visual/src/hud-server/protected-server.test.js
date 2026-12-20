import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import net from 'node:net';
import { createProtectedServer, readProtectedServerConfig, openLabAccess, PROTECTED_CSP } from './protected-server.js';
import { buildProtectedManifest, loadProtectedAssets, sha256 } from './protected-assets.js';
import { ProtectedError } from './protected-client.js';
const ID = '00000000-0000-4000-8000-000000000172', ORIGIN = 'https://r03.example.test', COOKIE = 'c'.repeat(43), CSRF = 's'.repeat(43), TICKET = 't'.repeat(43);
function files(t) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-172-hud-'))); t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const write = (name, value) => { const target = path.join(root, name); fs.mkdirSync(path.dirname(target), { recursive: true, mode: 0o700 }); fs.writeFileSync(target, typeof value === 'string' ? value : JSON.stringify(value), { mode: 0o600 }); return target; };
  write('dist/index.html', '<!doctype html><script type="module" src="/assets/hud.js"></script><link href="/assets/hud.css" rel="stylesheet"><link rel="icon" href="/logos/logo.png">');
  write('dist/assets/hud.js', 'document.body.dataset.ready="true";'); write('dist/assets/hud.css', 'body{color:white}'); write('dist/logos/logo.png', 'fixture');
  write('dist/.vite/manifest.json', { 'index.html': { file: 'assets/hud.js', isEntry: true, css: ['assets/hud.css'] } });
  write('home/netclaw-hud/installation.json', { schemaVersion: 1, installationId: ID });
  write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: ID } });
  write('home/netclaw-federation/protected-operator.json', { schemaVersion: 1, installationId: ID, port: 17777, generation: 'fixture', credentialVariable: 'NETCLAW_PROTECTED_OPERATOR_TOKEN' });
  write('home/netclaw-federation/protected-operator.env', 'NETCLAW_PROTECTED_OPERATOR_TOKEN=' + 'f'.repeat(43));
  const manifest = write('assets.json', buildProtectedManifest(path.join(root, 'dist')));
  // Spec 210 T034 hook: NETCLAW_ISOLATION_RUNTIME runs this suite against a Hermes Border.
  const config = { schemaVersion: 1, installationId: ID, kind: process.env.NETCLAW_ISOLATION_RUNTIME || 'openclaw', home: path.join(root, 'home'), origin: ORIGIN, host: '127.0.0.1', port: 18000, dist: path.join(root, 'dist'), manifest, manifestSha256: sha256(fs.readFileSync(manifest)) };
  const configFile = write('hud.json', config); return { root, write, config, configFile };
}
async function fixture(t, { lab = false, workspace, kind } = {}) {
  const f = files(t); if (kind) { f.config.kind = kind; f.write('hud.json', f.config); }
  const calls = [], state = { active: true, consumed: false, revokeDuringRead: false };
  if (lab) {
    f.config.access = { mode: 'open-lab' }; f.write('hud.json', f.config);
    f.write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: ID }, access: { mode: 'open-lab' } });
  }
  const principal = { issuer: 'local', subject: ID, display_name: 'Fixture owner', roles: ['owner'] };
  const projection = () => ({ installation_id: ID, principal, auth_generation: 1, session_hash: sha256(COOKIE), csrf_token: CSRF, expires_ms: Date.now() + 60000 });
  const client = { async call(method, params) {
    calls.push({ method, params });
    if (lab) {
      assert.ok(!method.startsWith('owner.'));
      assert.deepEqual(params.auth_context, { access_mode: 'open-lab', installation_id: ID });
      return method === 'catalog' ? { revision: 'fixture', members: [] } : { operation_id: 'fixture-operation', client_nonce: 'fixture-nonce' };
    }
    if (workspace && method==='owner.features') return {named:true};
    if (workspace && method==='owner.workspace_placement') return {placement:params.placement};
    if (method === 'owner.login') { if (state.consumed || params.ticket !== TICKET) throw new ProtectedError('ticket_refused', 401); state.consumed = true; return { cookie: COOKIE }; }
    if (method === 'owner.session') { if (!state.active || params.cookie !== COOKIE) throw new ProtectedError('session_refused', 401); return projection(); }
    if (method === 'owner.logout') { state.active = false; return {}; }
    assert.deepEqual(params.auth_context, { principal, auth_generation: 1, session_hash: sha256(COOKIE) });
    if (state.revokeDuringRead) state.active = false;
    return method === 'catalog' ? { revision: 'fixture', members: [] } : { operation_id: 'fixture-operation', client_nonce: 'fixture-nonce' };
  } };
  const server = createProtectedServer({...readProtectedServerConfig(f.configFile),...(workspace?{privateWorkspace:workspace}:{})}, { client }); server.listen(0, '127.0.0.1'); await new Promise(resolve => server.once('listening', resolve));
  t.after(() => { server.closeAllConnections(); return new Promise(resolve => server.close(resolve)); });
  const headers = { Host: 'r03.example.test', Origin: ORIGIN, 'X-NetClaw-Installation': ID, Cookie: `__Host-nc_owner_${ID}=${COOKIE}`, 'Content-Type': 'application/json', 'X-NetClaw-CSRF': CSRF };
  if (lab) { delete headers.Cookie; delete headers['X-NetClaw-CSRF']; }
  const request = (target, method = 'GET', body, extra = {}) => new Promise((resolve, reject) => {
    const req = http.request({ hostname: '127.0.0.1', port: server.address().port, path: target, method, headers: { ...headers, ...extra } }, res => {
      const chunks = []; res.on('data', chunk => chunks.push(chunk)); res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks).toString() }));
    }); req.on('error', reject); req.end(body === undefined ? undefined : typeof body === 'string' ? body : JSON.stringify(body));
  });
  return { ...f, request, server, calls, state };
}
test('startup requires explicit owned identity, Border role, exact HTTPS config and existing bridge', t => {
  const f = files(t); assert.equal(readProtectedServerConfig(f.configFile).installation.installationId, ID);
  for (const change of [{ origin: 'http://r03.example.test' }, { origin: ORIGIN + '/' }, { host: '0.0.0.0' }, { kind: 'nemoclaw' }, { extra: true }, { home: '' }, { port: 0 }, { manifestSha256: '0'.repeat(64) }]) { f.write('bad.json', { ...f.config, ...change }); assert.throws(() => readProtectedServerConfig(path.join(f.root, 'bad.json'))); }
  f.write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'member', identity: { installation_id: ID } }); assert.throws(() => readProtectedServerConfig(f.configFile));
  f.write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: ID }, runtime: {} }); assert.throws(() => readProtectedServerConfig(f.configFile));
});
test('manifest excludes alternate pages and refuses edits, symlinks, malformed or oversized closure', t => {
  const f = files(t); f.write('dist/classic.html', 'not exposed'); f.write('dist/.env', 'not exposed');
  const manifest = buildProtectedManifest(f.config.dist); assert.deepEqual(manifest.files.map(row => row.path), ['assets/hud.css', 'assets/hud.js', 'index.html', 'logos/logo.png']);
  const loaded = loadProtectedAssets(f.config); f.write('dist/assets/hud.js', 'changed'); assert.match(loaded.get('/assets/hud.js').toString(), /dataset/); assert.throws(() => loadProtectedAssets(f.config), /changed/);
  fs.unlinkSync(path.join(f.root, 'dist/assets/hud.js')); fs.symlinkSync(path.join(f.root, 'dist/index.html'), path.join(f.root, 'dist/assets/hud.js')); assert.throws(() => buildProtectedManifest(f.config.dist), /symlink/);
  const unsafe = { schemaVersion: 1, entry: 'index.html', files: [...manifest.files, { path: '../private.js', size: 1, sha256: '0'.repeat(64) }] };
  const name = f.write('unsafe.json', unsafe); assert.throws(() => loadProtectedAssets({ ...f.config, manifest: name, manifestSha256: sha256(fs.readFileSync(name)) }));
});
test('asset count, per-file size and total memory bounds are enforced before serving', t => {
  const f = files(t), base = buildProtectedManifest(f.config.dist);
  for (const value of [{ ...base, files: Array(257).fill(base.files[0]) }, { ...base, files: [{ ...base.files[0], size: 8 * 1024 * 1024 + 1 }, ...base.files.slice(1)] }]) {
    const manifest = f.write('bounded.json', value);
    assert.throws(() => loadProtectedAssets({ ...f.config, manifest, manifestSha256: sha256(fs.readFileSync(manifest)) }));
  }
  const huge = Buffer.alloc(8 * 1024 * 1024), extra = [];
  for (let i = 0; i < 4; i++) { const name = `assets/large-${i}.js`; fs.writeFileSync(path.join(f.config.dist, name), huge); extra.push({ path: name, size: huge.length, sha256: sha256(huge) }); }
  const manifest = f.write('total.json', { ...base, files: [...base.files, ...extra] });
  assert.throws(() => loadProtectedAssets({ ...f.config, manifest, manifestSha256: sha256(fs.readFileSync(manifest)) }), /asset_total/);
});
test('anonymous surface is only entry/assets/bootstrap; exact method routes reject legacy, traversal, HEAD APIs and WebSocket', async t => {
  const f = await fixture(t);
  for (const target of ['/', '/index.html', '/assets/hud.js', '/api/runtime']) { const res = await f.request(target, 'GET', undefined, { Cookie: '' }); assert.equal(res.status, 200); assert.equal(res.headers['cache-control'], 'no-store'); assert.equal(res.headers['content-security-policy'], PROTECTED_CSP); }
  assert.equal((await f.request('/api/hud/operations/catalog', 'GET', undefined, { Cookie: '' })).status, 401);
  for (const target of ['/classic.html', '/canvas.html', '/assessment.html', '/.env', '/assets/../.env', '/%2eenv', '/assets/hud.js?x=1', '/api/chat', '/api/hud/operations/catalog/', '/api/hud/operations/op/decision/']) assert.ok((await f.request(target)).status >= 400, target);
  for (const target of ['/api/runtime', '/api/hud/owner/session', '/api/hud/operations/catalog', '/api/hud/operations/op']) assert.equal((await f.request(target, 'HEAD')).status, 405);
  assert.equal((await f.request('/', 'HEAD')).status, 200);
  const wire = await new Promise((resolve, reject) => { const socket = net.connect(f.server.address().port, '127.0.0.1', () => socket.end('GET /ws HTTP/1.1\r\nHost: r03.example.test\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n')); let text = ''; socket.on('data', b => { text += b; }); socket.on('error', reject); socket.on('end', () => resolve(text)); });
  assert.match(wire, /403 Forbidden/);
});
test('public authority cannot be supplied by forwarded headers; duplicate raw Host and Origin refuse', async t => {
  const f = await fixture(t);
  for (const headers of [{ Host: 'wrong', 'X-Forwarded-Host': 'r03.example.test', 'X-Forwarded-Proto': 'https' }, { Origin: 'https://wrong', 'X-Forwarded-Origin': ORIGIN }, { Origin: 'null' }, { 'Sec-Fetch-Site': 'cross-site' }]) assert.equal((await f.request('/api/runtime', 'GET', undefined, headers)).status, 403);
  for (const pair of ['Host: r03.example.test\r\nHost: r03.example.test', 'Host: r03.example.test\r\nOrigin: ' + ORIGIN + '\r\nOrigin: ' + ORIGIN]) {
    const result = await new Promise((resolve, reject) => { const socket = net.connect(f.server.address().port, '127.0.0.1', () => socket.end(`GET /api/runtime HTTP/1.1\r\n${pair}\r\nConnection: close\r\n\r\n`)); let response = ''; socket.on('data', chunk => { response += chunk; }); socket.on('end', () => resolve(response)); socket.on('error', reject); }); assert.match(result, /HTTP\/1\.1 (?:400|403)/);
  }
});
test('load-balancer health probe: a bare connect gets no bytes; an anonymous bare-address request is refused without identity data', async t => {
  const f = await fixture(t);
  const port = f.server.address().port;
  const bare = await new Promise((resolve, reject) => { let n = 0; const socket = net.connect(port, '127.0.0.1', () => setTimeout(() => socket.end(), 50)); socket.on('data', b => { n += b.length; }); socket.on('error', reject); socket.on('close', () => resolve(n)); });
  assert.equal(bare, 0);
  const probe = await new Promise((resolve, reject) => { const socket = net.connect(port, '127.0.0.1', () => socket.end(`GET / HTTP/1.1\r\nHost: 203.0.113.7\r\nConnection: close\r\n\r\n`)); let text = ''; socket.on('data', b => { text += b; }); socket.on('error', reject); socket.on('end', () => resolve(text)); });
  assert.match(probe, /^HTTP\/1\.1 403/);
  for (const marker of [ID, 'principal', 'subject', 'installation', 'set-cookie', '__Host-']) assert.ok(!probe.toLowerCase().includes(String(marker).toLowerCase()), marker);
});
test('real HTTP facade preserves owner cookie, strict mutations, server-derived identity and post-I/O revocation', async t => {
  const f = await fixture(t);
  const login = await f.request('/api/hud/owner/session', 'POST', { ticket: TICKET }, { 'X-NetClaw-Owner-Bootstrap': '1', Cookie: '' });
  assert.equal(login.status, 200); assert.match(login.headers['set-cookie'][0], /^__Host-nc_owner_/); assert.match(login.headers['set-cookie'][0], /HttpOnly; SameSite=Strict;.*Secure/);
  assert.equal((await f.request('/api/hud/owner/session', 'POST', { ticket: TICKET }, { 'X-NetClaw-Owner-Bootstrap': '1' })).status, 401);
  const candidate = { client_nonce: 'fixture-nonce', catalog_revision: 'fixture', member_id: 'member', model_profile_id: 'model', tool: 'pyats_run_show_command', arguments: {} };
  assert.equal((await f.request('/api/hud/operations', 'POST', candidate, { 'X-NetClaw-CSRF': 'wrong' })).status, 403);
  assert.equal((await f.request('/api/hud/operations', 'POST', { ...candidate, principal: 'forged' })).status, 400);
  assert.equal((await f.request('/api/hud/operations', 'POST', candidate)).status, 200);
  assert.equal(f.calls.filter(row => row.method === 'prepare').length, 1);
  f.state.revokeDuringRead = true; assert.equal((await f.request('/api/hud/operations/catalog')).status, 401);
});
test('production connection and framing bounds are fixed, oversized bodies/headers refuse', async t => {
  const f = await fixture(t); assert.equal(f.server.maxConnections, 64); assert.equal(f.server.headersTimeout, 10000); assert.equal(f.server.requestTimeout, 30000); assert.equal(f.server.keepAliveTimeout, 5000);
  assert.equal((await f.request('/api/hud/owner/session', 'POST', 'x'.repeat(72 * 1024 + 1), { 'X-NetClaw-Owner-Bootstrap': '1' })).status, 413);
  assert.equal((await f.request('/api/runtime', 'GET', undefined, { 'X-Oversized': 'x'.repeat(17000) })).status, 400);
});

test('explicit lab mode publishes audit attribution and has no owner/session bridge or cookie flow', async t => {
  const f = await fixture(t, { lab: true });
  const value = JSON.parse((await f.request('/api/runtime')).body);
  assert.deepEqual(value.access, openLabAccess(ID));
  assert.equal(value.access.principal.subject, '660b776f-65b3-5b6f-8bbb-5f6f2c972241');
  assert.equal(value.access.principal.display_name, 'Unauthenticated lab operator');
  assert.equal(value.capabilities.protectedProduction, true);
  for (const [target, method, body] of [
    ['/api/hud/operations/catalog', 'GET'],
    ['/api/hud/operations?client_nonce=same-reference', 'GET'],
    ['/api/hud/operations/old-operation', 'GET'],
    ['/api/hud/operations/old-operation/reconcile', 'POST', {}],
    ['/api/hud/operations/new-operation/decision', 'POST', { revision: 1, review_digest: 'd'.repeat(64), decision: 'approve' }],
    ['/api/hud/operations', 'POST', { client_nonce: 'explicit-new-review', catalog_revision: 'fixture', member_id: 'risk/member', model_profile_id: 'model', tool: 'netbox_get_object_by_id', arguments: { object_id: 1 } }],
  ]) {
    const response = await f.request(target, method, body, { Cookie: 'malformed; duplicate=x; duplicate=y' });
    assert.equal(response.status, 200, response.body); assert.equal(response.headers['set-cookie'], undefined);
  }
  const count = f.calls.length;
  for (const method of ['GET', 'POST', 'DELETE']) {
    const response = await f.request('/api/hud/owner/session', method, method === 'GET' ? undefined : {});
    assert.equal(response.status, 404); assert.equal(response.headers['set-cookie'], undefined);
  }
  assert.equal(f.calls.length, count); assert.ok(f.calls.every(call => !call.method.startsWith('owner.')));
});

test('lab mode still requires exact installation, Host, Origin, body and allowlisted routes', async t => {
  const f = await fixture(t, { lab: true });
  for (const extra of [{ 'X-NetClaw-Installation': 'changed' }, { Host: 'other.example.test' }, { Origin: 'https://other.example.test' }, { 'Sec-Fetch-Site': 'cross-site' }]) {
    const response = await f.request('/api/hud/operations/catalog', 'GET', undefined, extra);
    assert.ok([403, 409].includes(response.status));
  }
  for (const route of ['/api/chat', '/api/hud/mobile/enroll', '/api/admin', '/api/hud/operations/x/execute']) assert.equal((await f.request(route)).status, 404);
  assert.equal((await f.request('/api/hud/operations/x/reconcile', 'POST', { execute: true })).status, 400);
  assert.equal((await f.request('/api/hud/operations', 'POST', { auth_context: { principal: {} } })).status, 400);
  assert.equal(f.calls.length, 0);
});

test('lab opt-in must be exact and bound in both private server and Border profile', t => {
  const f = files(t);
  f.write('hud.json', { ...f.config, access: { mode: 'open-lab' } });
  assert.throws(() => readProtectedServerConfig(f.configFile), /access_mismatch/);
  f.write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: ID }, access: { mode: 'open-lab' } });
  assert.equal(readProtectedServerConfig(f.configFile).access.mode, 'open-lab');
  for (const access of [null, {}, { mode: 'owner' }, { mode: 'open-lab', principal: {} }]) {
    f.write('hud.json', { ...f.config, access }); assert.throws(() => readProtectedServerConfig(f.configFile), /invalid_access/);
  }
  f.write('hud.json', f.config); assert.throws(() => readProtectedServerConfig(f.configFile), /access_mismatch/);
});
test('spec 209 FR-005: open-lab is exclusive, its execution opt-in is exact, and it is shown as unauthenticated', async t => {
  const f = files(t);
  const lab = access => {
    f.write('hud.json', { ...f.config, access });
    f.write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: ID }, access });
  };
  lab({ mode: 'open-lab', protected_execution: 'read-only' });
  assert.equal(readProtectedServerConfig(f.configFile).labReadOnlyExecution, true);
  for (const access of [{ mode: 'open-lab', protected_execution: 'read-write' }, { mode: 'named-local', protected_execution: 'read-only' }, { mode: 'open-lab', protected_execution: 'read-only', extra: 1 }]) {
    lab(access); assert.throws(() => readProtectedServerConfig(f.configFile), /invalid_access/);
  }
  lab({ mode: 'open-lab' });
  assert.equal(readProtectedServerConfig(f.configFile).labReadOnlyExecution, false);
  const database = f.write('home/netclaw-federation/protected-owner.sqlite', '');
  assert.throws(() => readProtectedServerConfig(f.configFile), /open_lab_conflict/);
  fs.rmSync(database);
  for (const extra of [{ sso: {} }, { privateWorkspace: {} }, { teamKnowledge: {} }]) {
    f.write('hud.json', { ...f.config, access: { mode: 'open-lab' }, ...extra });
    assert.throws(() => readProtectedServerConfig(f.configFile), /open_lab_conflict/);
  }
  // Runtime warning and phone enrollment: only open-lab warns; only the opt-in enrolls phones.
  const plain = await fixture(t, { lab: true });
  const runtime = JSON.parse((await plain.request('/api/runtime')).body);
  assert.equal(runtime.capabilities.unauthenticatedDeployment, true);
  assert.equal(JSON.parse((await plain.request('/api/hud/mobile/enrollment')).body).available, false);
  assert.equal((await plain.request('/api/hud/mobile/enrollment', 'POST', { client_nonce: 'n'.repeat(32), replace_client_nonce: null })).status, 404);
  const owner = await fixture(t);
  assert.equal(JSON.parse((await owner.request('/api/runtime')).body).capabilities.unauthenticatedDeployment, undefined);
});

test('full lab workspace preserves identity and protected catalog while normal writes require exact Origin and installation', async t => {
  const f=files(t), forwarded=[], features=['chat','canvas','operations'];
  const backend=http.createServer(async(req,res)=>{let body='';for await(const c of req)body+=c;forwarded.push({url:req.url,headers:req.headers,body});res.setHeader('Content-Type','application/json');res.end(JSON.stringify(req.url==='/api/runtime'?{installationId:ID,kind:'openclaw',remoteHudBackend:{schema:1,features}}:{response:'fixture chat',fromGateway:true}));});
  backend.listen(0,'127.0.0.1');await new Promise(r=>backend.once('listening',r));t.after(()=>{backend.closeAllConnections();return new Promise(r=>backend.close(r));});
  const conversationConfig=f.write('conversation/openclaw.json',{gateway:{port:18789}});f.config.access={mode:'open-lab'};
  f.write('home/netclaw-federation/protected-profile.json',{schemaVersion:1,role:'border',identity:{installation_id:ID},access:{mode:'open-lab'}});
  const workspace=f.write('workspace.json',{schemaVersion:1,installationId:ID,upstream:`http://127.0.0.1:${backend.address().port}`,conversationHome:path.dirname(conversationConfig),conversationConfig,features});
  f.config.workspace={path:workspace,sha256:sha256(fs.readFileSync(workspace))};f.config.kind='openclaw'; // remote HUD needs an OpenClaw upstream (T033)
  f.write('dist/canvas.html','<!doctype html><script type="module" src="/assets/canvas.js"></script>');f.write('dist/assets/canvas.js','/* canvas fixture */');
  f.write('dist/.vite/manifest.json',{'index.html':{file:'assets/hud.js',isEntry:true,css:['assets/hud.css']},'canvas.html':{file:'assets/canvas.js',isEntry:true}});
  f.write('assets.json',buildProtectedManifest(f.config.dist,{workspace:true}));f.config.manifestSha256=sha256(fs.readFileSync(f.config.manifest));f.write('hud.json',f.config);
  const calls=[],server=createProtectedServer(readProtectedServerConfig(f.configFile),{client:{call:async(method,params)=>{calls.push(method);assert.equal(params.auth_context.access_mode,'open-lab');return {members:[]};}}});
  server.listen(0,'127.0.0.1');await new Promise(r=>server.once('listening',r));t.after(()=>{server.closeAllConnections();return new Promise(r=>server.close(r));});
  const request=(route,method='GET',headers={})=>new Promise((resolve,reject)=>{const req=http.request({hostname:'127.0.0.1',port:server.address().port,path:route,method,headers:{Host:'r03.example.test',...headers}},res=>{let body='';res.on('data',d=>body+=d);res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,body}));});req.on('error',reject);req.end(method==='POST'?'{}':undefined);});
  const runtime=await request('/api/runtime');assert.equal(runtime.status,200);assert.equal(JSON.parse(runtime.body).installationId,ID);assert.deepEqual(JSON.parse(runtime.body).capabilities.remoteHud,{schema:1,features});
  assert.equal((await request('/canvas.html?embedded=1')).status,200);assert.equal((await request('/classic.html')).status,404);
  const headers={Origin:ORIGIN,'X-NetClaw-Installation':ID,'Content-Type':'application/json'};
  assert.equal((await request('/api/chat','POST',{'X-NetClaw-Installation':ID})).status,403);assert.equal((await request('/api/chat','POST',{Origin:ORIGIN})).status,409);
  assert.equal((await request('/api/chat','POST',{...headers,Origin:'https://wrong.test'})).status,403);
  assert.equal((await request('/api/chat','POST',{...headers,Cookie:'legacy=never-forward',Authorization:'Bearer never-forward'})).status,200);
  assert.equal(forwarded.filter(r=>r.url==='/api/chat').length,1);assert.equal(forwarded.at(-1).headers.cookie,undefined);assert.equal(forwarded.at(-1).headers.authorization,undefined);
  assert.equal((await request('/api/hud/operations/catalog','GET',headers)).status,200);assert.deepEqual(calls,['catalog']);
  for(const route of ['/api/hud/session','/api/hud/owner/session','/api/n2n/chat','/api/terminal/terra'])assert.equal((await request(route,'POST',headers)).status,404);
});

for (const lab of [false, true]) test(`actual protected server admits only exact combined routes (${lab ? 'open lab' : 'owner'})`, async t => {
  const f = await fixture(t, { lab }), route = '/api/hud/operations/combined';
  const body = { client_nonce: 'combined-nonce', children: [4, 6].map(family => ({ family, member_id: `risk/member${family}`, profile_revision: `profile${family}`, cidr: family === 4 ? '192.0.2.0/26' : '2001:db8::/64' })) };
  for (const [target, method, payload, expected] of [
    [route, 'POST', body, 'combined_prepare'],
    [route + '?client_nonce=combined-nonce', 'GET', undefined, 'combined_status'],
    [route + '/parent1', 'GET', undefined, 'combined_status'],
    [route + '/parent1/cancel', 'POST', {}, 'combined_cancel'],
  ]) {
    const before = f.calls.filter(call => !call.method.startsWith('owner.')).length;
    const response = await f.request(target, method, payload);
    assert.equal(response.status, 200, response.body);
    const calls = f.calls.filter(call => !call.method.startsWith('owner.'));
    assert.equal(calls.length, before + 1); assert.equal(calls.at(-1).method, expected);
  }
  const forwarded = () => f.calls.filter(call => !call.method.startsWith('owner.')).length, before = forwarded();
  for (const target of [route + '/', route + '/parent1/', route + '/parent1/cancel/', route + '/parent1/approve', route + '/parent1/decision', route + '/%70arent1/cancel']) assert.equal((await f.request(target, 'POST', {})).status, 404, target);
  assert.equal((await f.request(route + '/parent1', 'HEAD')).status, 405);
  assert.equal((await f.request(route, 'POST', body, { Origin: 'https://foreign.test' })).status, 403);
  assert.equal((await f.request(route, 'POST', body, { 'X-NetClaw-Installation': 'foreign' })).status, 409);
  assert.equal((await f.request(route, 'POST', { ...body, auth_context: {} })).status, 400);
  assert.equal((await f.request(route + '/parent1/cancel', 'POST', { decision: 'approve' })).status, 400);
  assert.equal(forwarded(), before);
});

test('R08 verified cluster bootstrap and exact private context survive no quorum without accepting missing audience', async t => {
  const golden = JSON.parse(fs.readFileSync(new URL('../../../../tests/fixtures/ha-179/cluster-golden.json',import.meta.url),'utf8'));
  const descriptor=golden.descriptors[0], origin=descriptor.manifest.manifest.nodes[0].endpoints.https, installation={installationId:descriptor.installation_id};
  const calls=[], state={descriptor};
  const cluster={cluster_id:descriptor.cluster_id,generation:descriptor.generation,anchor_key_id:descriptor.anchor_key_id,manifest_revision:1};
  const server=createProtectedServer({origin,authority:new URL(origin).host,installation,cluster,access:openLabAccess(cluster.cluster_id),files:new Map()}, {client:{async call(method,params){calls.push({method,params});assert.deepEqual(params.auth_context,{access_mode:'open-lab',installation_id:installation.installationId,cluster_id:cluster.cluster_id,generation:cluster.generation});return method==='cluster.info'?state.descriptor:{revision:'fixture',members:[],capabilities:['cluster_execution_v2']};}}});
  server.listen(0,'127.0.0.1');await new Promise(resolve=>server.once('listening',resolve));t.after(()=>{server.closeAllConnections();return new Promise(resolve=>server.close(resolve));});
  const headers={Host:new URL(origin).host,Origin:origin,'X-NetClaw-Installation':installation.installationId,'X-NetClaw-Cluster-ID':cluster.cluster_id,'X-NetClaw-Cluster-Generation':cluster.generation};
  const request=(route,extra={})=>new Promise((resolve,reject)=>{const req=http.request({hostname:'127.0.0.1',port:server.address().port,path:route,headers:{...headers,...extra}},res=>{const chunks=[];res.on('data',c=>chunks.push(c));res.on('end',()=>resolve({status:res.statusCode,value:JSON.parse(Buffer.concat(chunks))}));});req.on('error',reject);req.end();});
  const runtime=await request('/api/runtime');assert.equal(runtime.status,200);assert.equal(runtime.value.cluster.node_id,descriptor.node_id);assert.deepEqual(runtime.value.access.principal,golden.principal);
  assert.equal((await request('/api/hud/cluster')).status,200);
  const before=calls.length;assert.equal((await request('/api/hud/cluster',{'X-NetClaw-Cluster-Generation':'wrong'})).status,409);assert.equal(calls.length,before);
  state.descriptor=golden.no_quorum;assert.equal((await request('/api/runtime')).value.cluster.authority.state,'no_quorum');
  state.descriptor=structuredClone(descriptor);state.descriptor.anchor_key_id='0'.repeat(64);assert.equal((await request('/api/runtime')).status,503);
});

test('named HA discovery verifies the signed policy and advertises account administration', async t => {
  const { namedGroupRuntime } = await import('../../../../tests/fixtures/ha-179/named-group.mjs');
  const runtime = namedGroupRuntime(), descriptor = runtime.cluster;
  const origin = descriptor.manifest.manifest.nodes[0].endpoints.https;
  const installation = { installationId:runtime.installationId }, calls = [];
  const cluster = { cluster_id:descriptor.cluster_id, generation:descriptor.generation, anchor_key_id:descriptor.anchor_key_id, manifest_revision:descriptor.manifest_revision };
  const server = createProtectedServer({origin,authority:new URL(origin).host,installation,cluster,access:runtime.access,files:new Map()},
    {client:{async call(method,params){ calls.push(method);
      if(method==='cluster.discovery'){assert.deepEqual(params,{});return descriptor;}
      if(method==='owner.login')return {cookie:COOKIE};
      if(method==='owner.session')return {installation_id:runtime.installationId,principal:{issuer:'local',subject:ID,display_name:'Named operator',roles:['operator']},auth_generation:1,session_hash:sha256(COOKIE),csrf_token:CSRF,expires_ms:Date.now()+60000};
      if(method==='owner.features')return {named:true};
      throw Error('unexpected bridge call');
    }}});
  server.listen(0,'127.0.0.1');await new Promise(resolve=>server.once('listening',resolve));
  t.after(()=>{server.closeAllConnections();return new Promise(resolve=>server.close(resolve));});
  const headers = {Host:new URL(origin).host,Origin:origin,'X-NetClaw-Installation':runtime.installationId,'X-NetClaw-Cluster-ID':cluster.cluster_id,'X-NetClaw-Cluster-Generation':cluster.generation,'Content-Type':'application/json','X-NetClaw-Owner-Bootstrap':'1'};
  const request = (route,body,extra={}) => new Promise((resolve,reject)=>{
    const req=http.request({hostname:'127.0.0.1',port:server.address().port,path:route,method:body?'POST':'GET',headers:{...headers,...extra}},res=>{
      const chunks=[];res.on('data',c=>chunks.push(c));res.on('end',()=>resolve({status:res.statusCode,value:JSON.parse(Buffer.concat(chunks))}));
    });req.on('error',reject);req.end(body && JSON.stringify(body));
  });
  const discovered=await request('/api/runtime');assert.equal(discovered.status,200);assert.deepEqual(discovered.value.access,runtime.access);
  assert.equal(discovered.value.capabilities.protectedOperations,false);
  assert.deepEqual(discovered.value.capabilities.identityAdministration,{schema:1});
  assert.equal((await request('/api/hud/owner/session',{ticket:COOKIE})).status,400);
  assert.equal((await request('/api/hud/owner/session',{username:'engineer',password:'fixture-password'},{'X-NetClaw-Cluster-Generation':'other'})).status,409);
  assert.equal((await request('/api/hud/operations/catalog')).status,404);
  assert.equal((await request('/api/hud/owner/session',{username:'engineer',password:'fixture-password'})).value.principal.roles[0],'operator');
  assert.deepEqual(calls,['cluster.discovery','owner.features','owner.login','owner.session','owner.features']); // spec 209 BDR-29: the session response asks for session-scoped features
  descriptor.manifest.manifest.identity_policy='invalid';
  assert.equal((await request('/api/runtime')).status,503);
});

test('standalone session endpoint refuses credentials intended for a group', async t => {
  const f = await fixture(t), before = f.calls.length;
  const result = await f.request('/api/hud/owner/session', 'POST',
    { username:'engineer', password:'fixture-password' }, {'X-NetClaw-Owner-Bootstrap':'1','X-NetClaw-Cluster-ID':ID});
  assert.equal(result.status,409);
  assert.equal(f.calls.length,before);
});


test('named workspace requires the current tab credential on GET and rechecks before releasing private output',async t=>{
  let active, seen=0;
  const service={placementDigest:'f'.repeat(64),request:async(subject,body,authorize)=>{
    assert.equal(subject,ID);assert.equal(body,undefined);await authorize();seen++;
    if (active) active.active=false;
    return {items:[{title:'private sentinel'}]};
  }};
  const f=await fixture(t,{workspace:{select:()=>service,ready:async()=>{}}});
  assert.equal((await f.request('/api/hud/workspace','GET',undefined,{'X-NetClaw-CSRF':'x'.repeat(43)})).status,403);
  assert.equal(seen,0);
  assert.equal((await f.request('/api/hud/workspace')).status,200);
  active=f.state;
  const refused=await f.request('/api/hud/workspace');
  assert.equal(refused.status,401);assert.ok(!refused.body.includes('private sentinel'));
  const single=await fixture(t);
  assert.equal((await single.request('/api/hud/workspace')).status,404);
});

test('spec 210 T033: a control-only Hermes Border is accepted and reports its runtime kind', async t => {
  const f = files(t); f.write('hermes.json', { ...f.config, kind: 'hermes' });
  assert.equal(readProtectedServerConfig(path.join(f.root, 'hermes.json')).installation.kind, 'hermes');
  // The open-lab remote HUD workspace still needs an OpenClaw upstream.
  f.write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: ID }, access: { mode: 'open-lab' } });
  f.write('hermes-remote.json', { ...f.config, kind: 'hermes', access: { mode: 'open-lab' }, workspace: { path: path.join(f.root, 'remote.json'), sha256: '0'.repeat(64) } });
  assert.throws(() => readProtectedServerConfig(path.join(f.root, 'hermes-remote.json')), /invalid_workspace/);
  const h = await fixture(t, { kind: 'hermes' });
  const runtime = JSON.parse((await h.request('/api/runtime', 'GET', undefined, { Cookie: '' })).body);
  assert.equal(runtime.kind, 'hermes'); assert.equal(runtime.role, 'border'); assert.equal(runtime.capabilities.protectedProfile, true);
});
test('spec 280 (#481 AC45): the analyses routes reach the bridge through the real server, and nothing near them does', async t => {
  const f = await fixture(t);
  assert.equal((await f.request('/api/hud/analyses/grants', 'GET', undefined, { Cookie: '' })).status, 401);   // anonymous
  assert.equal((await f.request('/api/hud/analyses/grants')).status, 200);
  assert.equal((await f.request('/api/hud/analyses/catalog?member_id=risk%2Fmember')).status, 200);
  assert.deepEqual(f.calls.filter(c => c.method.startsWith('analysis_')).map(c => c.method), ['analysis_grants', 'analysis_catalog']);
  for (const [target, method] of [['/api/hud/analyses/grants', 'DELETE'], ['/api/hud/analyses/x/decision', 'POST'], ['/api/hud/analyses/grants/x/revoke', 'POST'],
    ['/api/hud/analyses/grants/', 'GET'], ['/api/hud/analyses/00000000-0000-4000-8000-000000000001/run', 'POST']]) assert.ok((await f.request(target, method, method === 'POST' ? {} : undefined)).status >= 400, target);
  assert.equal(f.calls.filter(c => c.method.startsWith('analysis_')).length, 2);
});
