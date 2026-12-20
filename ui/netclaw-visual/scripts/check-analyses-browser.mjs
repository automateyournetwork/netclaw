// Spec 280 (#481 AC45): real-browser qualification of the HUD "Analyses" workflow for a signed-in,
// authorized named user running a reachability analysis. Source qualification only: actual built
// pages/TLS/browser, synthetic Border bridge (identity, grants, review, result). No existing runtime,
// real credential, provider or device is used. Modelled on check-protected-browser.mjs.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import https from 'node:https';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { createProtectedServer, readProtectedServerConfig } from '../src/hud-server/protected-server.js';
import { buildProtectedManifest, sha256 } from '../src/hud-server/protected-assets.js';
import { ProtectedError } from '../src/hud-server/protected-client.js';

const args = process.argv.slice(2);
if (args.length !== 8 || args[0] !== '--playwright' || args[2] !== '--browser' || args[4] !== '--dist' || args[6] !== '--evidence' || [args[1], args[3], args[5], args[7]].some(value => !path.isAbsolute(value))) throw Error('Explicit --playwright MODULE --browser BINARY --dist DIR --evidence DIR required.');
const { chromium } = await import(pathToFileURL(args[1]));
fs.mkdirSync(args[7], { recursive: true, mode: 0o700 }); const evidence = fs.realpathSync(args[7]);
const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-280-browser-')));
const write = (name, value) => { const file = path.join(root, name); fs.mkdirSync(path.dirname(file), { recursive: true, mode: 0o700 }); fs.writeFileSync(file, typeof value === 'string' ? value : JSON.stringify(value), { mode: 0o600 }); return file; };

// Synthetic identities. Passwords and cookies are fixture values; none is a real credential.
const ID = '00000000-0000-4000-8000-000000000280', CSRF = 's'.repeat(43);
const users = {
  alice: { password: 'fixture-alice-password', cookie: 'a'.repeat(43), principal: { issuer: 'local', subject: '00000000-0000-4000-8000-0000000002a1', display_name: 'Alice Analyst', roles: ['operator'] } },
  bob: { password: 'fixture-bob-password', cookie: 'b'.repeat(43), principal: { issuer: 'local', subject: '00000000-0000-4000-8000-0000000002b2', display_name: 'Bob Bystander', roles: ['operator'] } },
};
const byCookie = cookie => Object.values(users).find(user => user.cookie === cookie);
const MEMBER = 'fixture/onprem', TOOLS = ['reachability_analyze'], RESOURCES = ['reachability'];
const TASK = 'Can 10.1.1.10 reach 10.2.2.20 on tcp/22?';
const ANSWER = 'Verdict: BLOCKED. tcp/22 from 10.1.1.10 to 10.2.2.20 is denied. Root cause: ACL EDGE-IN line 40 "deny tcp any any eq 22" on fw-edge-1 (Gi0/1 inbound) matches before the permit at line 90.';
const GRANT = { grant_id: '00000000-0000-4000-8000-00000000280a', grantee_subject: users.alice.principal.subject, member_id: MEMBER, tools: TOOLS, resources: RESOURCES, state: 'active', expires_at_ms: Date.now() + 8 * 3600000,
  limits: { max_model_calls: 20, max_input_tokens: 400000, max_output_tokens: 40000, max_tool_calls: 16, max_wall_seconds: 900, max_output_bytes: 1048576, max_devices: 4 } };
const model = { profile_id: 'fixture-model', runtime_kind: 'openclaw', provider: 'synthetic', model: 'fixture-no-provider' };
const analysisCatalog = { member_id: MEMBER, bindings: [{ tools: TOOLS, resources: RESOURCES }], model_profiles: [model] };
const operations = new Map(), calls = [], checks = [];
let browser, api, tls, opCount = 0;
const live = new Set();
const session = user => ({ principal: user.principal, installation_id: ID, csrf_token: CSRF, session_hash: sha256(user.cookie), auth_generation: 1, expires_ms: Date.now() + 3600000 });
const client = { async call(method, params) {
  calls.push({ method, params });
  if (method === 'owner.features') return { named: true };
  if (method === 'owner.login') {
    const user = users[params.username];
    if (!user || params.password !== user.password) throw new ProtectedError('login_refused', 401);
    live.add(user.cookie); return { cookie: user.cookie };
  }
  if (method === 'owner.session') { const user = byCookie(params.cookie); if (!user || !live.has(user.cookie)) throw new ProtectedError('session_refused', 401); return session(user); }
  if (method === 'owner.logout') { live.delete(params.cookie); return {}; }
  const caller = Object.values(users).find(user => user.principal.subject === params.auth_context?.principal?.subject);
  assert.ok(caller, 'bridge call without a known principal');
  assert.deepEqual(params.auth_context, { principal: caller.principal, auth_generation: 1, session_hash: sha256(caller.cookie) });
  // The synthetic Border decides authority: grants are visible to and usable by their grantee only.
  const mine = [GRANT].filter(grant => grant.grantee_subject === caller.principal.subject);
  if (method === 'analysis_grants') return { grants: mine };
  if (method === 'analysis_catalog') { if (!mine.some(grant => grant.member_id === params.member_id)) throw new ProtectedError('grant_required', 403); return analysisCatalog; }
  if (method === 'analysis_prepare') {
    // The real Border calls the member over iN2N before the row exists. A status lookup by
    // nonce during that interval races the insert and used to strand the browser at a 404.
    await new Promise(resolve => setTimeout(resolve, 350));
    const grant = mine.find(value => value.grant_id === params.grant_id);
    if (!grant || params.member_id !== grant.member_id || !params.tools.every(tool => grant.tools.includes(tool)) || !params.resources.every(resource => grant.resources.includes(resource))) throw new ProtectedError('grant_refused', 403);
    const id = `00000000-0000-4000-8000-${String(++opCount).padStart(12, '0')}`;
    const op = { operation_id: id, client_nonce: params.client_nonce, owner: caller.principal.subject, revision: 1, review_digest: 'd'.repeat(64), state: 'review_pending', attempt_count: 0, may_have_executed: false, reconciliation_required: false, allowed_actions: ['approve', 'deny'],
      review: { principal: caller.principal, border: { identity: 'fixture/border', installation_id: ID }, member: { member_id: MEMBER }, model_profile: model, grant_id: grant.grant_id,
        analysis: { task: params.task, tools: params.tools, resources: params.resources }, limits: { ...params.limits, expires_at_ms: Date.now() + 300000 } } };
    operations.set(id, op); return op;
  }
  const op = params.operation_id ? operations.get(params.operation_id) : [...operations.values()].find(value => value.client_nonce === params.client_nonce);
  if (!op || op.owner !== caller.principal.subject) throw new ProtectedError('operation_not_found', 404);
  if (method === 'analysis_decision') {
    assert.equal(op.state, 'review_pending'); assert.equal(params.revision, op.revision); assert.equal(params.review_digest, op.review_digest);
    if (params.decision !== 'approve') Object.assign(op, { state: 'refused', allowed_actions: [] });
    else Object.assign(op, { state: 'running', revision: 2, attempt_count: 1, may_have_executed: true, allowed_actions: ['revoke', 'reconcile'] });
    return op;
  }
  if (method === 'reconcile' && op.state === 'running') Object.assign(op, { state: 'completed', allowed_actions: ['reconcile'], result: { verified: true, durable_ack: true, ack_delivery_pending: false, digest: 'synthetic-receipt',
    evidence: { operation_id: op.operation_id, outcome: 'succeeded', steps: [{ ordinal: 1, tool: 'reachability_analyze', resource: 'reachability', outcome: 'succeeded' }], output: { model_answer: ANSWER } } } });
  if (['status', 'reconcile'].includes(method)) return op;
  throw new ProtectedError('unexpected_method', 400);
} };
const count = method => calls.filter(call => call.method === method).length;
try {
  const key = path.join(root, 'fixture.key'), cert = path.join(root, 'fixture.crt');
  execFileSync('/usr/bin/openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1', '-subj', '/CN=127.0.0.1', '-keyout', key, '-out', cert], { stdio: 'ignore' }); fs.chmodSync(key, 0o600);
  tls = https.createServer({ key: fs.readFileSync(key), cert: fs.readFileSync(cert) }, (req, res) => {
    const upstream = http.request({ host: '127.0.0.1', port: api.address().port, path: req.url, method: req.method, headers: req.headers }, response => { res.writeHead(response.statusCode, response.headers); response.pipe(res); });
    upstream.on('error', () => { res.writeHead(503); res.end(); }); req.pipe(upstream);
  }); tls.listen(0, '127.0.0.1'); await new Promise(resolve => tls.once('listening', resolve));
  const origin = `https://127.0.0.1:${tls.address().port}`;
  write('home/netclaw-hud/installation.json', { schemaVersion: 1, installationId: ID });
  write('home/netclaw-federation/protected-profile.json', { schemaVersion: 1, role: 'border', identity: { installation_id: ID } });
  write('home/netclaw-federation/protected-operator.json', { schemaVersion: 1, installationId: ID, port: 17777, generation: 'fixture', credentialVariable: 'NETCLAW_PROTECTED_OPERATOR_TOKEN' });
  write('home/netclaw-federation/protected-operator.env', 'NETCLAW_PROTECTED_OPERATOR_TOKEN=' + 'f'.repeat(43));
  const manifest = write('assets.json', buildProtectedManifest(args[5]));
  const configFile = write('hud.json', { schemaVersion: 1, installationId: ID, home: path.join(root, 'home'), kind: 'openclaw', origin, host: '127.0.0.1', port: 18000, dist: args[5], manifest, manifestSha256: sha256(fs.readFileSync(manifest)) });
  api = createProtectedServer(readProtectedServerConfig(configFile), { client }); api.listen(0, '127.0.0.1'); await new Promise(resolve => api.once('listening', resolve));
  browser = await chromium.launch({ executablePath: args[3], headless: true, args: ['--disable-background-networking', '--disable-component-update', '--disable-sync', '--no-first-run'] });
  const context = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1440, height: 1100 } });
  const page = await context.newPage(), errors = [], requests = [], expectedRefusals = [];
  await context.route('**/*', route => route.request().url().startsWith(origin + '/') ? route.continue() : route.abort());
  page.on('pageerror', error => errors.push(error.message)); page.on('console', message => {
    if (message.type() !== 'error') return;
    if (message.location().url === origin + '/api/hud/owner/session' && /status of 401 \(Unauthorized\)/.test(message.text())) expectedRefusals.push('expected anonymous session 401');
    // Pre-existing (spec 222): src/shared/itential-session.js probes /api/hud/whoami on every page; the
    // protected server does not serve it, so local mode gets a 404 and shows no Itential banner.
    else if (message.location().url === origin + '/api/hud/whoami' && /status of 404 \(Not Found\)/.test(message.text())) expectedRefusals.push('expected local-mode whoami 404 (no Itential identity)');
    else errors.push(message.text() + ' @ ' + message.location().url);
  });
  page.on('request', request => requests.push({ method: request.method(), path: new URL(request.url()).pathname }));

  // (1) Anonymous: the analyses routes refuse without a session.
  await page.goto(origin); await page.getByRole('heading', { name: 'Sign in to the Border' }).waitFor();
  const anonymous = await page.request.get(origin + '/api/hud/analyses/grants', { headers: { 'X-NetClaw-Installation': ID } });
  assert.equal(anonymous.status(), 401, `anonymous analyses grants returned ${anonymous.status()} ${await anonymous.text()}`);
  assert.equal(calls.filter(call => call.method.startsWith('analysis_')).length, 0); checks.push('anonymous analyses request refused (401) before the bridge');

  // (2) The named user signs in.
  const signIn = async user => {
    await page.getByLabel('Username').fill(user); await page.getByLabel('Password', { exact: true }).fill(users[user].password);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await page.getByRole('button', { name: 'Sign out', exact: true }).waitFor();
  };
  await signIn('alice');
  const cookie = (await context.cookies()).find(value => value.name.startsWith('__Host-nc_owner_')); assert.ok(cookie?.secure && cookie.httpOnly && cookie.sameSite === 'Strict'); checks.push('named sign-in sets a Secure HttpOnly Strict __Host cookie');

  // (3) Her grant is listed; the new-analysis form is offered.
  await page.getByRole('heading', { name: 'My analysis grants' }).waitFor();
  await page.getByRole('heading', { name: 'New analysis' }).waitFor();
  assert.equal(await page.locator('tbody tr').filter({ hasText: 'reachability_analyze' }).filter({ hasText: MEMBER }).count(), 1); checks.push('signed-in named user sees her active reachability grant');

  // (4) Pick the grant, describe the task, prepare the review.
  await page.getByRole('combobox', { name: /^Grant/ }).selectOption(GRANT.grant_id);
  await page.getByRole('combobox', { name: /^Model/ }).waitFor();
  assert.ok(calls.some(call => call.method === 'analysis_catalog' && call.params.member_id === MEMBER));
  await page.getByRole('textbox', { name: /^Task/ }).fill(TASK);
  await page.getByRole('button', { name: 'Prepare review', exact: true }).click();
  await page.getByRole('button', { name: 'Run once', exact: true }).waitFor({ timeout: 8000 });
  assert.ok(!calls.some(c => c.method === 'status' && c.params.client_nonce));
  checks.push('delayed preparation renders the original review without a premature nonce lookup');
  assert.equal(count('analysis_prepare'), 1);
  const prepared = calls.find(call => call.method === 'analysis_prepare').params;
  assert.equal(prepared.grant_id, GRANT.grant_id); assert.equal(prepared.member_id, MEMBER); assert.equal(prepared.task, TASK); assert.equal(prepared.model_profile_id, model.profile_id);
  assert.ok(prepared.tools.includes('reachability_analyze')); assert.ok(prepared.resources.includes('reachability'));
  assert.ok(prepared.limits.max_tool_calls <= GRANT.limits.max_tool_calls && prepared.limits.max_inference_calls === prepared.limits.max_tool_calls + 1);
  checks.push('one analysis_prepare with the grant, reachability_analyze tool and reachability resource');

  // (5) The review shows task, tools and resources; run once.
  const article = page.locator('article.analysis');
  const facts = article.locator('dl.facts');
  assert.equal(await facts.locator('div').filter({ hasText: 'Task' }).locator('dd').innerText(), TASK);
  assert.equal(await facts.locator('div').filter({ hasText: 'Tools' }).locator('dd').innerText(), 'reachability_analyze');
  assert.equal(await facts.locator('div').filter({ hasText: 'Resources' }).locator('dd').innerText(), 'reachability');
  assert.equal(count('analysis_decision'), 0); checks.push('review shows the task, tools and resources before anything runs');
  await page.screenshot({ path: path.join(evidence, 'analysis-review.png'), fullPage: true }); fs.chmodSync(path.join(evidence, 'analysis-review.png'), 0o600);
  await page.getByRole('button', { name: 'Run once', exact: true }).click();

  // (6) The completed result: evidence steps and the model's answer.
  await page.getByRole('heading', { name: 'Model answer' }).waitFor({ timeout: 20000 });
  assert.equal(count('analysis_decision'), 1); const decided = calls.find(call => call.method === 'analysis_decision').params;
  assert.equal(decided.decision, 'approve'); assert.equal(decided.operation_id, [...operations.keys()][0]); checks.push('one analysis_decision approve for that operation');
  assert.ok(count('reconcile') >= 1); checks.push('running analysis reconciled to completion without a new decision');
  const step = article.locator('tbody tr').filter({ hasText: 'reachability_analyze' });
  assert.equal(await step.count(), 1);
  assert.deepEqual(await step.locator('td').allInnerTexts(), ['1', 'reachability_analyze', 'reachability', 'succeeded']); checks.push('evidence step: reachability_analyze on reachability, succeeded');
  const answer = await article.locator('pre').last().innerText();
  assert.ok(answer.includes('BLOCKED') && answer.includes('Root cause') && answer.includes('EDGE-IN')); checks.push('model answer shows the verdict (BLOCKED) and root cause');
  assert.match(await article.locator('h3').innerText(), /completed$/); assert.ok(await article.getByText('Signature verified: yes').isVisible()); checks.push('analysis completed with verified signature');
  assert.equal(await page.getByRole('button', { name: 'Run once', exact: true }).count(), 0);
  await page.screenshot({ path: path.join(evidence, 'analysis-completed.png'), fullPage: true }); fs.chmodSync(path.join(evidence, 'analysis-completed.png'), 0o600);

  // (8a) Session storage holds identifiers only.
  const stored = await page.evaluate(() => Object.fromEntries(Object.keys(sessionStorage).map(key => [key, sessionStorage.getItem(key)])));
  const refs = JSON.parse(stored[`netclaw.analyses.${ID}.${users.alice.principal.subject}`]);
  assert.equal(refs.length, 1); assert.equal(Object.keys(refs[0]).sort().join(','), 'client_nonce,label,operation_id'); assert.equal(refs[0].operation_id, decided.operation_id);
  const all = JSON.stringify(stored);
  for (const secret of [CSRF, users.alice.cookie, users.bob.cookie, users.alice.password, users.bob.password, ANSWER, 'd'.repeat(64)]) assert.ok(!all.includes(secret));
  checks.push('session storage holds analysis identifiers only (no cookie, CSRF, password, review or result)');
  const aliceCalls = calls.length;

  // (7) Authorization: a different named user without a grant is offered no analysis.
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await page.getByRole('heading', { name: 'Sign in to the Border' }).waitFor();
  assert.ok(!live.has(users.alice.cookie)); checks.push('sign out ends the first session');
  await signIn('bob');
  await page.getByRole('heading', { name: 'My analysis grants' }).waitFor();
  await page.getByText('No grants.', { exact: true }).waitFor();
  assert.ok(calls.slice(aliceCalls).some(call => call.method === 'analysis_grants' && call.params.auth_context.principal.subject === users.bob.principal.subject));
  assert.equal(await page.getByRole('heading', { name: 'New analysis' }).count(), 0);
  assert.equal(await page.getByRole('button', { name: 'Prepare review', exact: true }).count(), 0);
  assert.equal(await page.getByRole('heading', { name: 'My analyses' }).count(), 0);
  assert.equal(await page.getByText('BLOCKED').count(), 0);
  assert.equal(count('analysis_prepare'), 1); assert.equal(count('analysis_decision'), 1);
  checks.push('second named user without a grant: no New analysis, no Prepare review, none of the first user\'s analyses');
  await page.screenshot({ path: path.join(evidence, 'analysis-unauthorized-user.png'), fullPage: true }); fs.chmodSync(path.join(evidence, 'analysis-unauthorized-user.png'), 0o600);

  // (8b) No legacy automatic requests, no browser errors, CSP rejects inline script.
  assert.ok(!requests.some(row => ['/api/chat', '/api/n2n', '/api/gateway/status', '/api/hud/runtime', '/ws'].includes(row.path))); checks.push('no legacy automatic network requests');
  assert.deepEqual(errors, []); checks.push('production asset closure and CSP load without browser errors');
  await page.evaluate(() => { const script = document.createElement('script'); script.textContent = 'window.__inlineExecuted=true'; document.body.append(script); });
  assert.equal(await page.evaluate(() => window.__inlineExecuted), undefined); checks.push('actual CSP rejects inline script');

  const report = { fixture: true, issue: '#481 AC45', realProviderCalls: 0, realDeviceCalls: 0, tls: 'local self-signed fixture accepted only by test browser; not public CA evidence', edge: 'local Node HTTPS proxy; not deployed Caddy evidence',
    browserVersion: browser.version(), checks, expectedRefusals, analysisPrepareCalls: count('analysis_prepare'), analysisDecisionCalls: count('analysis_decision'), reconcileCalls: count('reconcile'),
    bridgeMethods: [...new Set(calls.map(call => call.method))].sort(), screenshots: ['analysis-review.png', 'analysis-completed.png', 'analysis-unauthorized-user.png'], sourceBuildManifestSha256: sha256(fs.readFileSync(manifest)) };
  fs.writeFileSync(path.join(evidence, 'browser-report.json'), JSON.stringify(report, null, 2) + '\n', { mode: 0o600 });
  console.log(JSON.stringify({ passed: checks.length, analyses: 1, prepare: report.analysisPrepareCalls, decision: report.analysisDecisionCalls, fixture: true, realProviderCalls: 0, realDeviceCalls: 0 }));
} finally {
  if (browser) await browser.close();
  for (const server of [api, tls]) if (server) { server.closeAllConnections(); await new Promise(resolve => server.close(resolve)); }
  fs.rmSync(root, { recursive: true, force: true });
}
