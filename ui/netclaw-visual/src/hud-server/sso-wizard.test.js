// Spec 227: the Entra wizard through the real protected server, SSO routes and spec 205 adapter.
// Entra itself is an in-process fake behind the adapter's request seam; ID tokens are real RS256 JWTs.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { createHash, createPublicKey, randomBytes, randomUUID } from 'node:crypto';
import { once } from 'node:events';
import { exportJWK, generateKeyPair, jwtVerify, SignJWT } from 'jose';
import { createProtectedServer } from './protected-server.js';
import { readSsoConfig, secret } from './sso-store.js';
import * as M from './sso-entra-manifest.js';

const origin = 'https://border.example.test', LOGIN = 'https://login.microsoftonline.com';
const TENANT = '0f0e0d0c-0b0a-4909-8807-060504030201', APP = '11111111-2222-4333-8444-555555555555';
const GROUP = 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee';
const ISSUER = LOGIN + '/' + TENANT + '/v2.0';
const urls = M.entraUrls(origin, 'entra');

async function fakeEntra() {
  const { publicKey, privateKey } = await generateKeyPair('RS256');
  const jwk = { ...(await exportJWK(publicKey)), kid: 'k1', alg: 'RS256', use: 'sig' };
  const codes = new Map(), seen = [], tokens = [];
  const fake = {
    certificatePem: null, secret: null, user: { sub: 'entra-subject-1', name: 'Test Engineer', roles: ['NetClaw.Engineer'] }, seen, tokens,
    issue(nonce) { const code = 'code-' + randomBytes(8).toString('hex'); codes.set(code, nonce); return code; },
    async request(url, opts = {}) {
      seen.push((opts.method || 'GET') + ' ' + url);
      if (url === ISSUER + '/.well-known/openid-configuration') return { issuer: ISSUER,
        authorization_endpoint: LOGIN + '/' + TENANT + '/oauth2/v2.0/authorize', token_endpoint: LOGIN + '/' + TENANT + '/oauth2/v2.0/token',
        jwks_uri: LOGIN + '/' + TENANT + '/discovery/v2.0/keys', end_session_endpoint: LOGIN + '/' + TENANT + '/oauth2/v2.0/logout',
        token_endpoint_auth_methods_supported: ['client_secret_post', 'private_key_jwt', 'client_secret_basic'] };
      if (url === LOGIN + '/' + TENANT + '/discovery/v2.0/keys') return { keys: [jwk] };
      if (url === LOGIN + '/' + TENANT + '/oauth2/v2.0/token' && opts.method === 'POST') {
        const form = new URLSearchParams(opts.body);
        const nonce = codes.get(form.get('code')); codes.delete(form.get('code'));
        if (!nonce || form.get('redirect_uri') !== urls.callback || form.get('client_id') !== APP || !form.get('code_verifier')) return { error: 'invalid_grant' };
        if (form.has('client_assertion')) {
          await jwtVerify(form.get('client_assertion'), createPublicKey(fake.certificatePem), { issuer: APP, subject: APP, audience: url, algorithms: ['PS256'] });
        } else if (form.get('client_secret') !== fake.secret) return { error: 'invalid_client' };
        const access = 'at-' + randomBytes(12).toString('hex');
        const id = await new SignJWT({ tid: TENANT, nonce, name: fake.user.name, ...(fake.user.roles ? { roles: fake.user.roles } : {}), ...(fake.user.groups ? { groups: fake.user.groups } : {}) })
          .setProtectedHeader({ alg: 'RS256', kid: 'k1' }).setIssuer(ISSUER).setAudience(APP).setSubject(fake.user.sub)
          .setIssuedAt().setExpirationTime('1h').sign(privateKey);
        tokens.push(access, id);
        return { token_type: 'Bearer', access_token: access, id_token: id };
      }
      throw Error('sso_invalid_response');
    },
  };
  return fake;
}

async function fixture(t, { sso = true, extraProviders = [] } = {}) {
  const home = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-227-')));
  t.after(() => fs.rmSync(home, { recursive: true, force: true }));
  const write = (name, data) => { const file = path.join(home, name); fs.writeFileSync(file, data, { mode: 0o600 }); return file; };
  const installationId = randomUUID(), installation = { installationId, home };
  const company = { id: 'company', kind: 'oidc', label: 'Company', issuer: 'https://identity.example.test', clientId: 'web',
    allow: { groups: ['engineers'] }, jit: true, clientSecretFile: write('company.secret', secret()) };
  let ssoConfig, configFile;
  if (sso) {
    configFile = write('sso.json', JSON.stringify({ schemaVersion: 1, loginOrigin: origin, keyFile: write('grants.key', randomBytes(32)),
      providers: [company, ...extraProviders.map(p => typeof p === 'function' ? p(write) : p)] }));
    ssoConfig = readSsoConfig({ configFile }, installation, null, origin);
  }
  const entra = await fakeEntra();
  const sessions = new Map(), calls = [], audits = [], texts = [];
  const principal = role => ({ issuer: 'local', subject: randomUUID(), roles: [role], display_name: role });
  const login = role => {
    const cookie = secret(), csrf = secret();
    sessions.set(cookie, { principal: principal(role), installation_id: installationId, csrf_token: csrf, auth_generation: 1,
      expires_ms: Date.now() + 600_000, session_hash: createHash('sha256').update(cookie).digest('hex') });
    return { cookie: '__Host-nc_owner_' + installationId + '=' + cookie, csrf };
  };
  const client = { async call(method, args) {
    calls.push(method);
    if (method === 'owner.features') return { named: true };
    if (method === 'owner.session') return sessions.get(args.cookie);
    return { recorded: true };
  } };
  const app = createProtectedServer({ origin, authority: new URL(origin).host, sso: ssoConfig, installation, files: new Map(),
    ssoWizardRequest: entra.request, ssoWizardAudit: (event, detail) => audits.push(JSON.stringify({ event, ...detail })) }, { client });
  app.listen(0, '127.0.0.1'); await once(app, 'listening');
  t.after(async () => { app.closeAllConnections(); await new Promise(r => app.close(r)); });
  function send(url, { method = 'GET', body, headers = {} } = {}) {
    const u = new URL(url, origin);
    return new Promise((resolve, reject) => {
      const req = http.request({ hostname: '127.0.0.1', port: app.address().port, path: u.pathname + u.search, method,
        headers: { Host: u.host, ...(body ? { 'Content-Type': 'application/json', Origin: origin, 'X-NetClaw-Installation': installationId } : {}), ...headers } }, res => {
        let text = ''; res.setEncoding('utf8').on('data', s => text += s).on('end', () => {
          texts.push(text);
          resolve({ status: res.statusCode, location: res.headers.location, cookies: (res.headers['set-cookie'] || []).map(c => c.split(';')[0]), text,
            value: res.headers['content-type']?.startsWith('application/json') ? JSON.parse(text) : null });
        });
      });
      req.on('error', reject); req.end(body ? JSON.stringify(body) : undefined);
    });
  }
  const owner = login('owner');
  let revision = 0, returnCookie;
  const NO_REVISION = ['status', 'prepare', 'rollback', 'export', 'enable_routes', 'start', 'load_active', 'import_export'];
  async function wizard(body, who = owner) {
    const r = await send('/api/hud/sso/wizard', { method: 'POST', body, headers: { Cookie: who.cookie, 'X-NetClaw-CSRF': who.csrf } });
    if (r.cookies.length) returnCookie = r.cookies[0];
    if (r.value?.state) revision = r.value.state.revision;
    return r;
  }
  async function step(body, status = 200) {
    const r = await wizard({ ...body, ...(NO_REVISION.includes(body.action) ? {} : { revision }) });
    assert.equal(r.status, status, body.action + ': ' + r.text);
    return r.value;
  }
  async function signIn() {
    const { authorizationUrl } = await step({ action: 'test' });
    assert.equal(new URL(authorizationUrl).origin, origin);
    const launch = await send(authorizationUrl, { headers: { Cookie: returnCookie } });
    assert.equal(launch.status, 303, launch.text);
    const authorize = await send(launch.location);
    assert.equal(authorize.status, 303, authorize.text);
    const upstream = new URL(authorize.location);
    assert.equal(upstream.origin + upstream.pathname, LOGIN + '/' + TENANT + '/oauth2/v2.0/authorize');
    assert.equal(upstream.searchParams.get('redirect_uri'), urls.callback);
    assert.equal(upstream.searchParams.get('client_id'), APP);
    assert.equal(upstream.searchParams.get('code_challenge_method'), 'S256');
    const code = entra.issue(upstream.searchParams.get('nonce'));
    const done = await send(urls.callback + '?code=' + code + '&state=' + upstream.searchParams.get('state'), { headers: { Cookie: authorize.cookies[0] } });
    assert.equal(done.status, 200, done.text);
    assert.match(done.text, /test sign-in finished/);
    return (await step({ action: 'status' })).state.draft.test;
  }
  return { home, configFile, sso: ssoConfig, entra, calls, audits, texts, send, wizard, step, signIn, login, get revision() { return revision; } };
}

function graphManifest(extra = {}) {
  return { appId: APP, displayName: 'NetClaw', signInAudience: 'AzureADMyOrg',
    web: { redirectUris: [urls.callback, urls.signedOut], logoutUrl: null, implicitGrantSettings: { enableIdTokenIssuance: false, enableAccessTokenIssuance: false } },
    appRoles: M.APP_ROLES.map(r => ({ allowedMemberTypes: ['User'], description: r.description, displayName: r.displayName, id: r.id, isEnabled: true, value: r.value })),
    groupMembershipClaims: 'SecurityGroup', optionalClaims: { idToken: [{ name: 'groups', source: null, essential: false, additionalProperties: [] }] },
    requiredResourceAccess: [{ resourceAppId: M.GRAPH_APP_ID, resourceAccess: [{ id: M.GRAPH_SCOPES['User.Read'], type: 'Scope' }] }],
    keyCredentials: [], passwordCredentials: [], ...extra };
}
const roleMapping = { admission: { mode: 'mapped', jit: true }, mappings: [{ kind: 'role', id: 'NetClaw.Engineer', label: 'Engineers', admit: true, resourceRole: 'Engineer' }] };

async function readyDraft(f, { credential = { method: 'generate' }, manifest = graphManifest(), mapping = roleMapping } = {}) {
  await f.step({ action: 'start', providerId: 'entra', label: 'Microsoft' });
  await f.step({ action: 'credential', ...credential });
  if (credential.method === 'generate') {
    const prep = await f.step({ action: 'prepare' });
    f.entra.certificatePem = prep.certificate.pem;
    if (manifest) manifest.keyCredentials = [{ customKeyIdentifier: prep.certificate.sha1, displayName: 'x', endDateTime: prep.certificate.notAfter,
      keyId: randomUUID(), startDateTime: prep.certificate.notBefore, type: 'AsymmetricX509Cert', usage: 'Verify', key: null }];
  } else f.entra.secret = credential.secret;
  if (manifest) await f.step({ action: 'import_manifest', manifest: JSON.stringify(manifest) });
  else await f.step({ action: 'set_details', clientId: APP });
  await f.step({ action: 'set_details', tenantId: TENANT });
  await f.step({ action: 'set_mapping', ...mapping });
}

test('only an identity administrator with CSRF reaches the wizard', async t => {
  const f = await fixture(t);
  const operator = f.login('operator');
  assert.equal((await f.wizard({ action: 'status' }, operator)).value.code, 'administrator_required');
  assert.equal((await f.wizard({ action: 'status' }, { cookie: operator.cookie, csrf: 'x' })).value.code, 'csrf_refused');
  assert.equal((await f.send('/api/hud/sso/wizard', { method: 'POST', body: { action: 'status' } })).status, 401);
  assert.equal((await f.wizard({ action: 'status', extra: 1 })).value.code, 'invalid_wizard_request');
  const status = await f.step({ action: 'status' });
  assert.deepEqual(status.state.active, [{ id: 'company', label: 'Company', kind: 'oidc' }]);
  assert.equal(status.state.draft, null);
});

test('certificate flow: prepare, import, validate, test sign-in, activate and roll back', async t => {
  const f = await fixture(t);
  const original = fs.readFileSync(f.configFile);
  const companyEntry = f.sso.providers.get('company');
  await readyDraft(f);
  const prep = await f.step({ action: 'prepare' });
  assert.deepEqual(prep.urls, urls);
  assert.match(prep.certificate.pem, /BEGIN CERTIFICATE/);
  assert.ok(!JSON.stringify(prep).includes('PRIVATE KEY'));
  assert.deepEqual(prep.permissions.map(p => p.permission), ['openid', 'profile']);
  assert.equal(prep.bindings[0].role, 'Engineer');
  assert.deepEqual(prep.bindings[0].subject, { issuer: ISSUER, client: APP, kind: 'role', id: 'NetClaw.Engineer' });

  // Activation before validation and test is refused, and the active file is untouched.
  assert.equal((await f.step({ action: 'activate' }, 409)).code, 'validation_required');
  const validated = (await f.step({ action: 'validate' })).state.draft;
  assert.ok(validated.validation.ok, JSON.stringify(validated.validation.checks));
  const byId = Object.fromEntries(validated.validation.checks.map(c => [c.id, c.status]));
  assert.deepEqual(byId, { tenant: 'pass', client_id: 'pass', credential: 'pass', provider_config: 'pass', discovery: 'pass', redirect_uri: 'pass',
    signout_uri: 'pass', logout_url: 'pass', sign_in_audience: 'pass', claims: 'pass', permissions: 'pass', mappings: 'pass' });
  assert.equal((await f.step({ action: 'activate' }, 409)).code, 'test_required');
  assert.deepEqual(fs.readFileSync(f.configFile), original);

  const result = await f.signIn();
  assert.equal(result.ok, true, JSON.stringify(result));
  assert.deepEqual(result.observed.roles, [{ id: 'NetClaw.Engineer', present: true }]);
  assert.deepEqual(result.observed.resourceRoles, ['Engineer']);
  assert.equal(result.observed.displayName, 'Test Engineer');
  assert.match(result.observed.subjectDigest, /^[a-f0-9]{12}$/);
  assert.ok(!f.calls.some(m => ['owner.sso_login', 'owner.sso_refresh', 'owner.sso_denied'].includes(m)), 'a test creates no session');
  assert.ok(f.entra.seen.some(s => s.startsWith('POST ' + LOGIN)));
  assert.ok(!f.sso.providers.has('entra'), 'staged provider is not active');

  const activated = await f.step({ action: 'activate' });
  assert.equal(activated.activated, true);
  const doc = JSON.parse(fs.readFileSync(f.configFile, 'utf8'));
  assert.deepEqual(doc.providers.map(p => p.id), ['company', 'entra']);
  const row = doc.providers[1];
  assert.deepEqual(row.allow, { tenants: [TENANT], roles: ['NetClaw.Engineer'] });
  assert.equal(row.issuer, ISSUER);
  assert.ok(path.dirname(row.privateKeyFile) === path.join(f.home, 'netclaw-hud', 'sso'));
  assert.equal(fs.statSync(row.privateKeyFile).mode & 0o777, 0o600);
  assert.equal(fs.statSync(f.configFile).mode & 0o777, 0o600);
  assert.equal(f.sso.providers.get('company'), companyEntry, 'unchanged providers keep their live entry');
  assert.equal(f.sso.providers.get('entra').clientId, APP);
  assert.equal(activated.state.draft, null);
  assert.equal(activated.state.history.length, 1);

  // A real sign-in started against the activated provider, then the provider is rolled back: it fails closed.
  const started = await f.send('/api/hud/sso/start', { method: 'POST', body: { provider: 'entra' }, headers: { 'X-NetClaw-Owner-Bootstrap': '1' } });
  assert.equal(started.status, 200, started.text);
  const launch = await f.send(started.value.authorizationUrl, { headers: { Cookie: started.cookies[0] } });
  const authorize = await f.send(launch.location);
  const upstream = new URL(authorize.location);
  assert.equal(upstream.searchParams.get('client_id'), APP);
  const restored = await f.step({ action: 'rollback' });
  const late = await f.send(urls.callback + '?code=' + f.entra.issue(upstream.searchParams.get('nonce')) + '&state=' + upstream.searchParams.get('state'), { headers: { Cookie: authorize.cookies[0] } });
  assert.ok([400, 403].includes(late.status), late.text);
  assert.ok(!f.calls.includes('owner.sso_login'));
  assert.equal(restored.restored, true);
  assert.deepEqual(fs.readFileSync(f.configFile), original);
  assert.ok(!f.sso.providers.has('entra'));
  assert.equal(f.sso.providers.get('company'), companyEntry);
  assert.equal(restored.state.history.length, 0);
  assert.equal((await f.step({ action: 'rollback' }, 409)).code, 'no_history');
  const events = f.audits.map(a => JSON.parse(a).event);
  for (const e of ['sso_wizard_start', 'sso_wizard_credential', 'sso_wizard_import', 'sso_wizard_validate', 'sso_wizard_test_started', 'sso_wizard_test_result', 'sso_wizard_activate', 'sso_wizard_rollback'])
    assert.ok(events.includes(e), e);
});

test('a refused test account is reported, never suspended, and an edit invalidates the test', async t => {
  const f = await fixture(t);
  await readyDraft(f);
  await f.step({ action: 'validate' });
  f.entra.user = { sub: 'outsider', name: 'Outsider', roles: ['Something.Else'] };
  const result = await f.signIn();
  assert.deepEqual([result.ok, result.stage, result.code], [false, 'admission', 'sso_policy_denied']);
  assert.match(result.hint, /admission rules refused/);
  assert.ok(!f.calls.includes('owner.sso_denied'), 'no linked account is suspended by a test');
  assert.equal((await f.step({ action: 'activate' }, 409)).code, 'test_required');
  f.entra.user = { sub: 'entra-subject-1', name: 'Test Engineer', roles: ['NetClaw.Engineer'] };
  assert.equal((await f.signIn()).ok, true);
  assert.equal((await f.step({ action: 'status' })).state.draft.activatable, true);
  await f.step({ action: 'set_details', label: 'Microsoft Entra' });
  const after = (await f.step({ action: 'status' })).state.draft;
  assert.deepEqual([after.testCurrent, after.validationCurrent, after.activatable], [false, false, false]);
  assert.equal((await f.step({ action: 'activate' }, 409)).code, 'validation_required');
  // Stale revision.
  const stale = await f.wizard({ action: 'set_details', revision: f.revision - 1, label: 'x' });
  assert.deepEqual([stale.status, stale.value.code], [409, 'draft_revision_changed']);
});

test('validation names precise failures', async t => {
  const f = await fixture(t);
  const manifest = graphManifest();
  manifest.web.redirectUris = [urls.signedOut];
  manifest.appRoles = manifest.appRoles.filter(r => r.value !== 'NetClaw.Engineer');
  manifest.groupMembershipClaims = 'None';
  await readyDraft(f, { manifest, mapping: { admission: { mode: 'mapped', jit: true }, mappings: [
    { kind: 'role', id: 'NetClaw.Engineer', label: '', admit: true, resourceRole: null },
    { kind: 'group', id: GROUP, label: '', admit: false, resourceRole: 'Viewer' }] } });
  const checks = Object.fromEntries((await f.step({ action: 'validate' })).state.draft.validation.checks.map(c => [c.id, c]));
  assert.equal(checks.redirect_uri.status, 'fail');
  assert.match(checks.redirect_uri.fix, /auth\/sso\/callback\/entra/);
  assert.equal(checks.claims.status, 'fail');
  assert.match(checks.claims.message, /groupMembershipClaims is None/);
  assert.match(checks.claims.message, /NetClaw.Engineer is not defined/);
  assert.equal(checks.credential.status, 'pass');
  assert.equal((await f.step({ action: 'test' }, 409)).code, 'validation_required');
  await f.step({ action: 'set_details', tenantId: '01234567-89ab-4def-8123-456789abcdef' });
  const wrong = Object.fromEntries((await f.step({ action: 'validate' })).state.draft.validation.checks.map(c => [c.id, c]));
  assert.equal(wrong.discovery.status, 'fail');
  assert.match(wrong.discovery.message, /no OpenID configuration/);
  await f.step({ action: 'set_mapping', admission: { mode: 'tenant', jit: true }, mappings: [] });
  const broad = Object.fromEntries((await f.step({ action: 'validate' })).state.draft.validation.checks.map(c => [c.id, c]));
  assert.equal(broad.mappings.status, 'warn');
  assert.equal((await f.step({ action: 'set_mapping', admission: { mode: 'mapped', jit: true }, mappings: [
    { kind: 'role', id: 'A', label: '', admit: true, resourceRole: null }, { kind: 'group', id: GROUP, label: '', admit: true, resourceRole: null }] }, 400)).code, 'mixed_admission');
});

test('client secret flow keeps the secret, keys and tokens out of every response and audit line', async t => {
  const f = await fixture(t);
  const value = 'Q8~' + randomBytes(24).toString('base64url');
  await readyDraft(f, { credential: { method: 'secret', secret: value } });
  const draft = (await f.step({ action: 'validate' })).state.draft;
  assert.ok(draft.validation.ok, JSON.stringify(draft.validation.checks));
  assert.deepEqual(draft.credential, { method: 'secret', origin: 'entered', ready: true });
  assert.equal((await f.signIn()).ok, true);
  const exported = await f.step({ action: 'export', source: 'draft' });
  assert.equal(exported.document.credential.method, 'secret');
  await f.step({ action: 'activate' });
  const row = JSON.parse(fs.readFileSync(f.configFile, 'utf8')).providers.find(p => p.id === 'entra');
  assert.equal(fs.readFileSync(row.clientSecretFile, 'utf8'), value);
  const everything = f.texts.join('\n') + f.audits.join('\n');
  for (const leak of [value, ...f.entra.tokens, f.home, 'PRIVATE KEY', '.secret']) assert.ok(!everything.includes(leak), 'leaked ' + leak.slice(0, 12));
  const draftFiles = fs.readdirSync(path.join(f.home, 'netclaw-hud', 'sso', 'wizard'));
  assert.ok(!draftFiles.some(n => n.startsWith('draft-')), 'staged credential removed after activation');
});

test('export, import on another draft, and load of a hand-written row', async t => {
  const f = await fixture(t, { extraProviders: [write => ({ id: 'manual', kind: 'entra', label: 'Manual Entra', issuer: ISSUER,
    clientId: '22222222-2222-4333-8444-555555555555', allow: { tenants: [TENANT], groups: [GROUP] }, jit: true, clientSecretFile: write('manual.secret', 'manual-' + secret()) })] });
  const active = await f.step({ action: 'export', source: 'active', providerId: 'manual' });
  assert.ok(!JSON.stringify(active).includes(f.home));
  assert.deepEqual(active.document.mappings, [{ kind: 'group', id: GROUP, label: '', admit: true, resourceRole: null }]);
  const loaded = (await f.step({ action: 'load_active', providerId: 'manual' })).state.draft;
  assert.deepEqual([loaded.source, loaded.credential.origin, loaded.credential.method, loaded.admission.mode], ['active', 'active', 'secret', 'mapped']);
  await f.step({ action: 'start', providerId: 'entra', label: 'Microsoft' }, 409);
  const imported = (await f.step({ action: 'import_export', document: JSON.stringify(active.document), replace: true })).state.draft;
  assert.deepEqual([imported.source, imported.providerId, imported.tenantId, imported.credential], ['export', 'manual', TENANT, null]);
  assert.equal(imported.imported.sameLoginOrigin, true);
  const bad = await f.wizard({ action: 'import_export', document: JSON.stringify({ ...active.document, clientSecret: 'x' }), replace: true });
  assert.deepEqual([bad.status, bad.value.code], [400, 'export_invalid']);
  const big = await f.wizard({ action: 'import_manifest', revision: f.revision, manifest: 'x'.repeat(70 * 1024) });
  assert.deepEqual([big.status, big.value.code], [400, 'manifest_too_large']);
  const leak = await f.wizard({ action: 'import_manifest', revision: f.revision, manifest: JSON.stringify(graphManifest({ passwordCredentials: [{ keyId: randomUUID(), secretText: 'leaky-value-123' }] })) });
  assert.deepEqual([leak.status, leak.value.code, leak.value.path], [400, 'manifest_contains_secret', '$.passwordCredentials[0].secretText']);
  assert.ok(!leak.text.includes('leaky-value-123'));
  await f.step({ action: 'discard' });
  assert.equal((await f.step({ action: 'status' })).state.draft, null);
});

test('a Border without SSO can prepare, refuses a test, and enables the base sign-in file', async t => {
  const f = await fixture(t, { sso: false });
  await f.step({ action: 'start', providerId: 'entra', label: 'Microsoft' });
  await f.step({ action: 'set_details', clientId: APP });
  await f.step({ action: 'set_details', tenantId: TENANT });
  await f.step({ action: 'credential', method: 'secret', secret: 'abc-' + secret() });
  assert.equal((await f.step({ action: 'status' })).state.routes, false);
  assert.ok((await f.step({ action: 'validate' })).state.draft.validation.ok);
  assert.equal((await f.step({ action: 'test' }, 409)).code, 'sso_routes_not_enabled');
  const enabled = await f.step({ action: 'enable_routes' });
  assert.equal(enabled.written, true);
  assert.match(enabled.next[0], /enterprise-setup\.py hud-config/);
  const file = path.join(f.home, 'netclaw-hud', 'sso.json');
  const base = JSON.parse(fs.readFileSync(file, 'utf8'));
  assert.deepEqual(base.providers, []);
  const loaded = readSsoConfig({ configFile: file }, { installationId: randomUUID(), home: f.home }, null, origin);
  assert.equal(loaded.providers.size, 0);
  loaded.store.close();
  assert.equal((await f.step({ action: 'enable_routes' }, 409)).code, 'sso_file_exists');
});
