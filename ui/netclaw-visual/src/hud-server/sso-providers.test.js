import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { createHash, generateKeyPairSync, randomBytes, X509Certificate } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import https from 'node:https';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { CompactSign, exportJWK, jwtVerify, SignJWT } from 'jose';
import { createSsoProvider, LOOKUP_CONCURRENCY, UpstreamThrottled } from './sso-providers.js';

const directory = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-provider-test-')));
const secretFile = path.join(directory, 'client-secret');
fs.writeFileSync(secretFile, randomBytes(32).toString('base64url'), { mode: 0o600 });
const caFile = path.join(directory, 'localhost.pem');
const keyFile = path.join(directory, 'localhost.key');
const redirectUri = 'https://border.example.test/api/sso/callback/provider';
const issuer = 'https://identity.example.test/realms/test';
const apple = 'https://appleid.apple.com';
const google = 'https://accounts.google.com';
const tenant = 'bfcabd01-bfc1-4001-9001-bfcabd000001';
const group = 'bfcabd01-bfc1-4001-9001-bfcabd000002';
const personalTenant = '9188040d-6c67-4c5b-b112-36a304b66dad';
const entra = id => 'https://login.microsoftonline.com/' + id + '/v2.0';
const bind = () => randomBytes(32).toString('base64url');
const nonce = bind(), verifier = bind(), state = bind();
const accessToken = bind();
const profile = {id: 'provider', label: 'Engineering', clientId: 'test-netclaw-client', clientSecretFile: secretFile};
const subject = 'pairwise-subject';
const b64Hash = value => createHash('sha256').update(value).digest('base64url');
const signer = () => ({kid: bind(), ...generateKeyPairSync('rsa', {modulusLength: 2048})});
const jwk = async signing => ({ ...await exportJWK(signing.publicKey), kid: signing.kid, alg: 'RS256' });
let signing;

before(() => {
  signing = signer();
  const opensslConfig = path.join(directory, 'tls.cnf');
  fs.writeFileSync(opensslConfig, '[req]\ndistinguished_name=dn\nx509_extensions=ext\n[dn]\n[ext]\nsubjectAltName=DNS:localhost\nbasicConstraints=critical,CA:TRUE\n');
  execFileSync('openssl', ['req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost',
    '-config', opensslConfig, '-keyout', keyFile, '-out', caFile], {stdio: 'ignore'});
  fs.chmodSync(keyFile, 0o600);
});
after(() => fs.rmSync(directory, {recursive: true, force: true}));

async function idToken(iss, overrides = {}, key = signing) {
  const now = Math.floor(Date.now() / 1000);
  return new SignJWT({iss, aud: profile.clientId, sub: subject, nonce, name:'Alice', iat:now, exp:now + 120, ...overrides})
    .setProtectedHeader({alg: 'RS256', kid: key.kid}).sign(key.privateKey);
}

function discovery(iss) {
  return {
    issuer: iss, token_endpoint: iss + '/token', authorization_endpoint: iss + '/authorize', jwks_uri: iss + '/keys',
    token_endpoint_auth_methods_supported: ['client_secret_post','private_key_jwt'], code_challenge_methods_supported: ['S256'],
  };
}

function fakeOidc(kind, iss, allow, extra = {}) {
  const fixture = {
    claims: {}, api: async () => { throw Error('unexpected external API'); }, signing, calls: [], metadata: discovery(iss),
  };
  const request = async (url, opts) => {
    fixture.calls.push({url, ...opts});
    if (url.endsWith('/.well-known/openid-configuration')) return fixture.metadata;
    if (url === fixture.metadata.token_endpoint) return {
      token_type: 'Bearer', access_token: accessToken, id_token: await idToken(iss, fixture.claims, fixture.signing),
    };
    if (url === fixture.metadata.jwks_uri) return {keys: [await jwk(fixture.signing)]};
    assert.equal(opts.headers.Authorization, 'Bearer ' + accessToken);
    return fixture.api(url, opts);
  };
  fixture.provider = createSsoProvider({...profile, kind, issuer: iss, allow, ...extra}, {redirectUri, request});
  fixture.exchange = () => fixture.provider.exchange({code: 'one-time-code', verifier, nonce});
  return fixture;
}

test('registered TLS origin and redirect, S256 exchange, one-time code and signing key rotation over HTTPS', async t => {
  let key = signing, issuerUrl, liveCode, challenge, jwksReads = 0, tokenStatus = 200;
  const server = https.createServer({key:fs.readFileSync(keyFile), cert:fs.readFileSync(caFile)}, async (req, res) => {
    const send = (status, value) => res.writeHead(status, {'Content-Type':'application/json'}).end(JSON.stringify(value));
    if (req.url.endsWith('/.well-known/openid-configuration')) {
      return send(200, {...discovery(issuerUrl), token_endpoint_auth_methods_supported: ['client_secret_basic']});
    }
    if (req.url.endsWith('/keys')) { jwksReads++; return send(200, {keys:[await jwk(key)]}); }
    if (req.url.endsWith('/token')) {
      if (tokenStatus !== 200) return send(tokenStatus, {});
      let data = '';
      for await (const chunk of req) data += chunk;
      const form = new URLSearchParams(data);
      const authorization = 'Basic ' + Buffer.from(profile.clientId + ':' + fs.readFileSync(secretFile, 'utf8')).toString('base64');
      if (req.headers.authorization !== authorization || form.has('client_secret') || form.get('redirect_uri') !== redirectUri
          || form.get('code') !== liveCode || b64Hash(form.get('code_verifier')) !== challenge) return send(400, {});
      liveCode = null;
      return send(200, {id_token: await idToken(issuerUrl, {resource: {roles: ['engineer']}}, key)});
    }
    return send(404, {});
  });
  await new Promise(resolve => server.listen(0, 'localhost', resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  issuerUrl = 'https://localhost:' + server.address().port + '/realms/company';
  const config = {...profile, kind: 'oidc', issuer:issuerUrl, allow: {groups:['engineer']}, groupClaim:'resource.roles', caFile};
  const adapter = createSsoProvider(config, {redirectUri});
  async function start() {
    const url = new URL(await adapter.authorize({verifier, nonce, state}));
    assert.equal(url.origin + url.pathname, issuerUrl + '/authorize');
    assert.equal(url.searchParams.get('redirect_uri'), redirectUri);
    assert.equal(url.searchParams.get('nonce'), nonce);
    assert.equal(url.searchParams.get('state'), state);
    assert.equal(url.searchParams.get('code_challenge_method'), 'S256');
    challenge = url.searchParams.get('code_challenge');
    assert.equal(challenge, b64Hash(verifier));
    return liveCode = bind();
  }
  const code = await start();
  await assert.rejects(adapter.exchange({code, nonce, verifier: bind()}), /sso_provider_denied/);
  const admitted = await adapter.exchange({code, nonce, verifier});
  assert.deepEqual(Object.keys(admitted).sort(), ['client_id','displayName','issuedAtMs','issuer','subject','validUntilMs']);
  assert.equal(admitted.subject, subject);
  assert.equal(admitted.displayName, 'Alice');
  assert.ok(admitted.validUntilMs > Date.now() && admitted.validUntilMs <= Date.now() + 120000);
  await assert.rejects(adapter.exchange({code, nonce, verifier}), /sso_provider_denied/);
  key = signer();
  assert.equal((await adapter.exchange({code:await start(), nonce, verifier})).subject, subject);
  assert.equal(jwksReads, 2);
  tokenStatus = 503;
  const unavailableCode = await start();
  await assert.rejects(adapter.exchange({code:unavailableCode, nonce, verifier}), /sso_upstream_unavailable/);
  tokenStatus = 400;
  await assert.rejects(adapter.exchange({code:unavailableCode, nonce, verifier}), /sso_provider_denied/);
  await assert.rejects(createSsoProvider({...config, caFile: undefined}, {redirectUri}).authorize({verifier, nonce, state}),
    /sso_upstream_unavailable/);
});

test('OIDC checks issuer, signature, audience, azp, nonce, expiry, freshness, access-token hash and required membership', async () => {
  const f = fakeOidc('oidc', issuer, {groups:['staff']});
  const now = Math.floor(Date.now()/1000);
  for (const fields of [{iss:'https://other.test'}, {aud:'another-client'}, {aud:[profile.clientId,'other-client']},
    {azp:'other-client'}, {nonce:bind()}, {exp:now-31}, {iat:now-400}, {iat:now+60}, {sub:''},
    {at_hash:'wrong'}]) {
    f.claims = {groups:['staff'], ...fields};
    await assert.rejects(f.exchange(), /sso_provider_denied/);
  }
  f.claims = {groups:['visitors']};   // spec 209 FR-007: verified, then refused by membership
  await assert.rejects(f.exchange(), /sso_policy_denied/);
  const untrustedKey = signer();
  f.signing = {...untrustedKey, kid: signing.kid};
  f.claims = {groups:['staff']};
  await assert.rejects(f.exchange(), /sso_provider_denied/);
  f.signing = signing;
  assert.equal((await f.exchange()).issuer, issuer);
});

test('generic OIDC can use exact namespaced claim keys containing dots and slashes', async () => {
  const name = 'https://claims.example.test/netclaw';
  const f = fakeOidc('oidc', issuer, {groups:['staff']}, {groupClaim:[name, 'cognito:groups']});
  f.claims = {[name]:{'cognito:groups':['staff']}};
  assert.equal((await f.exchange()).subject, subject);
  f.claims = {groups:['staff']};
  await assert.rejects(f.exchange(), /sso_policy_denied/);   // spec 209 FR-007: a verified person, not in the group
});

test('discovery pins every upstream endpoint and requires exact configured issuer', async () => {
  for (const changes of [{issuer: issuer+'/'}, {jwks_uri:'http://example.test/keys'},
    {token_endpoint:'https://other.test/token'}, {authorization_endpoint:'https://other.test/authorize'},
    {code_challenge_methods_supported:['plain']}]) {
    const f = fakeOidc('oidc', issuer, {subjects:[subject]});
    Object.assign(f.metadata, changes);
    await assert.rejects(f.provider.authorize({verifier, nonce, state}), /sso_provider_denied/);
    assert.equal(f.calls.length, 1);
  }
});

test('Microsoft uses signed tenant/roles, direct groups and Graph overage with configured IDs', async () => {
  const f = fakeOidc('entra', entra(tenant), {tenants:[tenant], groups:[group], roles:['operator']});
  f.claims = {tid:tenant, groups:[group], roles:['operator']};
  assert.equal((await f.exchange()).subject, subject);
  f.claims = {tid:tenant, roles:['operator'], _claim_names:{groups:'src'}, _claim_sources:{src:{endpoint:'https://not-used.test/me'}}};
  f.api = async (url, opts) => {
    assert.equal(url, 'https://graph.microsoft.com/v1.0/me/checkMemberGroups');
    assert.deepEqual(JSON.parse(opts.body), {groupIds:[group]});
    assert.equal(opts.method,'POST');
    return {value:[group]};
  };
  assert.equal((await f.exchange()).subject, subject);
  f.api = async () => ({value:[]});
  await assert.rejects(f.exchange());
  f.claims = {tid:personalTenant, roles:['operator'], groups:[group]};
  await assert.rejects(f.exchange());
  f.claims = {tid:tenant, roles:[], groups:[group]};
  await assert.rejects(f.exchange());
  const publicAccount = fakeOidc('entra', entra(personalTenant), {subjects:[subject]});
  publicAccount.claims = {tid:personalTenant};
  assert.equal((await publicAccount.exchange()).issuer, entra(personalTenant));
  assert.throws(() => fakeOidc('entra', entra(personalTenant), {tenants:[personalTenant]}));
});

test('Microsoft backdated iat counts from real issuance without widening the freshness window', async () => {
  const f = fakeOidc('entra', entra(tenant), {subjects:[subject]});
  const now = Math.floor(Date.now() / 1000);
  // Live Entra ID tokens arrive with iat and nbf 300 s in the past.
  f.claims = {tid:tenant, iat:now - 301, nbf:now - 301, exp:now + 3600};
  const before = Date.now(), identity = await f.exchange();
  assert.ok(identity.issuedAtMs >= before - 2000 && identity.issuedAtMs <= Date.now(), 'proof time is the real issuance');
  f.claims = {tid:tenant, iat:now - 300 - 290, exp:now + 3600};
  assert.ok((await f.exchange()).issuedAtMs <= Date.now() - 280_000, 'a token issued about 290 s ago keeps its age');
  f.claims = {tid:tenant, iat:now - 300 - 400, exp:now + 3600};
  await assert.rejects(f.exchange(), /sso_provider_denied/);
  f.claims = {tid:tenant, iat:now};
  assert.ok((await f.exchange()).issuedAtMs <= Date.now(), 'an undated token is never placed in the future');
  const other = fakeOidc('oidc', 'https://idp.example.test', {subjects:[subject]});
  other.claims = {iat:now - 400};
  await assert.rejects(other.exchange(), /sso_provider_denied/);
});

test('Microsoft confidential certificate assertion verifies using the registered certificate', async () => {
  const f = fakeOidc('entra', entra(tenant), {subjects:[subject]}, {
    certificateFile:caFile, privateKeyFile:keyFile, clientSecretFile:undefined,
  });
  f.claims = {tid:tenant};
  assert.equal((await f.exchange()).subject, subject);
  const cert = new X509Certificate(fs.readFileSync(caFile));
  const form = new URLSearchParams(f.calls.find(row => row.url.endsWith('/token')).body);
  const assertion = await jwtVerify(form.get('client_assertion'), cert.publicKey,
    {algorithms:['PS256'], issuer:profile.clientId, audience:entra(tenant) + '/token'});
  assert.equal(assertion.payload.sub, profile.clientId);
  assert.equal(assertion.protectedHeader['x5t#S256'], b64Hash(cert.raw));
  assert.ok(assertion.payload.jti);
});

test('Google admits Workspace using signed hd and its directory; personal uses a separate immutable-subject allowlist', async () => {
  const f = fakeOidc('google', google, {domains:['example.test'], groups:['groups/teamA']});
  f.claims = {hd:'example.test', email:'alice@example.test', email_verified:true};
  f.api = async url => {
    const call = new URL(url);
    assert.equal(call.origin + call.pathname, 'https://cloudidentity.googleapis.com/v1/groups/teamA/memberships:checkTransitiveMembership');
    assert.equal(call.searchParams.get('query'), "member_key_id == 'alice@example.test'");
    return {hasMembership:true};
  };
  assert.equal((await f.exchange()).subject, subject);
  f.api = async () => ({hasMembership:false});
  await assert.rejects(f.exchange());
  f.api = async () => { throw Error('directory unavailable'); };
  await assert.rejects(f.exchange());
  f.claims.hd = 'other.test';
  await assert.rejects(f.exchange());
  f.claims = {email:'alice@example.test', email_verified:true};
  await assert.rejects(f.exchange());
  const personal = fakeOidc('google', google, {subjects:[subject]});
  personal.claims = {iss:'accounts.google.com'};
  assert.equal((await personal.exchange()).issuer, google);
  personal.claims = {sub:'some-other-subject', email:'alice@example.test', email_verified:true};
  await assert.rejects(personal.exchange());
});

test('GitHub and GHES retain numeric ID across rename and require active organization and team checks', async () => {
  for (const host of ['https://github.com', 'https://enterprise.example.test']) {
    let renamed = false, active = true, team = true;
    const api = host === 'https://github.com' ? 'https://api.github.com' : host + '/api/v3';
    const request = async (url, opts) => {
      if (url === host+'/login/oauth/access_token') {
        const form = new URLSearchParams(opts.body);
        assert.equal(form.get('code_verifier'),verifier);
        return {access_token:accessToken,token_type:'bearer'};
      }
      assert.equal(opts.headers.Authorization, 'Bearer '+accessToken);
      if (url === api + '/user') return {id:125,login: renamed ? 'renamed-user' : 'original-user'};
      if (url.startsWith(api+'/user/memberships/orgs?')) return [{state:active ? 'active' : 'pending', organization:{id:60}}];
      if (url.startsWith(api+'/user/teams?')) return team ? [{id:80}] : [];
      throw Error('unexpected API');
    };
    const adapter = createSsoProvider({...profile, kind:'github', issuer:host, allow:{organizations:['60'], teams:['80']}},
      {redirectUri, request});
    const auth = new URL(await adapter.authorize({verifier, nonce, state}));
    assert.equal(auth.searchParams.get('code_challenge'),b64Hash(verifier));
    assert.match(auth.searchParams.get('scope'), /read:org/);
    const exchange = () => adapter.exchange({code:'sample',verifier,nonce});
    assert.equal((await exchange()).subject,'125');
    renamed=true;
    assert.equal((await exchange()).subject,'125');
    active=false;
    await assert.rejects(exchange());
    active=true; team=false;
    await assert.rejects(exchange());
  }
});

test('Sign in with Apple verifies nonce and subject and authenticates the service with a short-lived ES256 JWT', async () => {
  const key = generateKeyPairSync('ec', {namedCurve:'P-256'});
  const file = path.join(directory,'apple-key');
  fs.writeFileSync(file,key.privateKey.export({format:'pem',type:'pkcs8'}),{mode:0o600});
  const f = fakeOidc('apple', apple, {subjects:[subject]}, {
    clientSecretFile:undefined, privateKeyFile:file, keyId:'ABCDEF1234', teamId:'TEAMABC123',
  });
  const auth = new URL(await f.provider.authorize({verifier, nonce, state}));
  assert.equal(auth.searchParams.get('response_mode'), 'query');
  assert.equal(auth.searchParams.get('nonce'), nonce);
  assert.equal(auth.searchParams.has('scope'), false);
  assert.equal(auth.searchParams.has('code_challenge'), false);
  assert.equal((await f.exchange()).subject, subject);
  const form = new URLSearchParams(f.calls.find(row => row.url.endsWith('/token')).body);
  assert.equal(form.has('code_verifier'),false);
  const assertion = await jwtVerify(form.get('client_secret'), key.publicKey, {algorithms:['ES256'], issuer:'TEAMABC123', audience:apple});
  assert.equal(assertion.protectedHeader.kid,'ABCDEF1234');
  assert.equal(assertion.payload.sub,profile.clientId);
  assert.ok(assertion.payload.exp - assertion.payload.iat <= 300);
  f.claims = {nonce:bind()};
  await assert.rejects(f.exchange());
});

test('empty and unsupported rules, insecure addresses and JIT prelink-only combinations fail at setup', () => {
  for (const allow of [{},{members:['any']},{subjects:[]},{subjects:['']},{prelinked:true}]) {
    assert.throws(() => fakeOidc('oidc',issuer,allow));
  }
  const config = {...profile, kind:'oidc', issuer, allow:{prelinked:true}, jit:false};
  assert.ok(createSsoProvider(config,{redirectUri}));
  assert.throws(() => createSsoProvider({...config, jit:true},{redirectUri}));
  assert.throws(() => createSsoProvider(config,{redirectUri:'http://localhost/callback'}));
  assert.throws(() => createSsoProvider({...config, issuer:'https://user@idp.test'},{redirectUri}));
});


test('verified back-channel proof binds the issuer, client, subject/session, event id and issuance time', async () => {
  const f = fakeOidc('oidc', issuer, {subjects:[subject]});
  f.metadata.backchannel_logout_supported = true;
  f.metadata.end_session_endpoint = issuer+'/logout';
  const now = Math.floor(Date.now()/1000);
  const event = {'http://schemas.openid.net/event/backchannel-logout':{}};
  const payload = {iss:issuer, aud:profile.clientId, sub:subject, sid:'external-session', events:event, exp:now+200, iat:now, jti:'event-one'};
  const sign = (fields, type='logout+jwt') => new SignJWT(fields).setProtectedHeader({alg:'RS256',kid:signing.kid,typ:type}).sign(signing.privateKey);
  assert.deepEqual(await f.provider.verifyLogoutToken(await sign(payload)), {issuer, client_id:profile.clientId, subject,
    sid:payload.sid, jti:payload.jti, issued_at_ms:now*1000});
  for (const change of [{aud:'another-client'}, {sub:undefined,sid:undefined}, {nonce:'present'},
    {jti:undefined}, {events:{}}, {exp:undefined}, {iat:now-305}, {iat:now+70}, {iss:issuer+'/other'}]) {
    await assert.rejects(f.provider.verifyLogoutToken(await sign({...payload,...change})), /sso_provider_denied/);
  }
  await assert.rejects(f.provider.verifyLogoutToken(await sign(payload,'at+jwt')));
  const duplicate = JSON.stringify(payload).replace('"jti":"event-one"', '"jti":"one","jti":"two"');
  const signed = await new CompactSign(Buffer.from(duplicate)).setProtectedHeader({alg:'RS256',kid:signing.kid}).sign(signing.privateKey);
  await assert.rejects(f.provider.verifyLogoutToken(signed));
  const logout = new URL(await f.provider.endSessionUrl());
  assert.equal(logout.origin + logout.pathname, issuer+'/logout');
  assert.equal(logout.searchParams.get('post_logout_redirect_uri'),new URL(redirectUri).origin+'/auth/sso/signed-out');
  assert.equal(logout.searchParams.get('client_id'),profile.clientId);
  const personal=fakeOidc('google',google,{subjects:[subject]});
  assert.equal(await personal.provider.endSessionUrl(),null);
  await assert.rejects(personal.provider.verifyLogoutToken(await sign(payload)));
});

test('resource entitlement projection is limited to checked registered groups', async () => {
  const f = fakeOidc('oidc', issuer, {subjects:[subject]}, {resourceEntitlements:{groups:['a','b']}});
  f.claims = {groups:['a','unrelated']};
  assert.deepEqual((await f.exchange()).entitlements, [
    {kind:'group',id:'a',present:true}, {kind:'group',id:'b',present:false},
  ]);
  f.claims = {};
  await assert.rejects(f.exchange(), /sso_provider_denied/);
});

test('spec 209 T063: an Entra token without a roles claim means no app roles, not a malformed token', async () => {
  const f = fakeOidc('entra', entra(tenant), {tenants:[tenant]}, {resourceEntitlements:{roles:['operator']}});
  f.claims = {tid:tenant};
  assert.deepEqual((await f.exchange()).entitlements, [{kind:'role',id:'operator',present:false}]);
  f.claims = {tid:tenant, roles:'operator'};
  await assert.rejects(f.exchange(), /sso_provider_denied/);
});

test('spec 209 FR-007: only an explicit refusal of a verified person carries the subject', async () => {
  const f = fakeOidc('oidc', issuer, {groups:['staff']});
  f.claims = {groups:['visitors']};
  await assert.rejects(f.exchange(), error => error.message === 'sso_policy_denied' && error.subject === subject);
  f.claims = {groups:['staff'], nonce: bind()};
  await assert.rejects(f.exchange(), error => error.message === 'sso_provider_denied' && error.subject === undefined);
  const listed = fakeOidc('oidc', issuer, {subjects:['someone-else']});
  listed.claims = {};
  await assert.rejects(listed.exchange(), error => error.message === 'sso_policy_denied' && error.subject === subject);
  // BDR-20: freshness never outlives the token's own issue time.
  const fresh = fakeOidc('oidc', issuer, {groups:['staff']});
  const iat = Math.floor(Date.now()/1000) - 120;
  fresh.claims = {groups:['staff'], iat};
  const admitted = await fresh.exchange();
  assert.ok(admitted.validUntilMs <= iat * 1000 + 300_000);
});

test('spec 209 T045: one membership resolution, at most four lookups in flight, one login deadline', async () => {
  const groups = Array.from({length: 10}, (_, i) => 'groups/team' + i);
  const f = fakeOidc('google', google, {domains:['example.test'], groups}, {resourceEntitlements:{groups}});
  f.claims = {hd:'example.test', email:'alice@example.test', email_verified:true};
  let inFlight = 0, peak = 0, calls = 0;
  const signals = new Set();
  f.api = async (url, opts) => {
    calls++; inFlight++; peak = Math.max(peak, inFlight);
    signals.add(opts.signal);
    await new Promise(resolve => setTimeout(resolve, 5));
    inFlight--;
    return {hasMembership: url.includes('team9')};
  };
  const identity = await f.exchange();
  assert.equal(identity.entitlements.filter(e => e.present).length, 1);
  assert.equal(calls, groups.length);                 // admission and entitlements share every lookup
  assert.ok(peak <= LOOKUP_CONCURRENCY && peak > 1, 'peak ' + peak);
  const tokenCall = f.calls.find(c => c.url === f.metadata.token_endpoint);
  assert.ok(tokenCall.signal instanceof AbortSignal && signals.has(tokenCall.signal));   // one deadline per login
});

test('spec 209 T045: admission stops at the first match', async () => {
  const groups = Array.from({length: 12}, (_, i) => 'groups/team' + i);
  const f = fakeOidc('google', google, {domains:['example.test'], groups});
  f.claims = {hd:'example.test', email:'alice@example.test', email_verified:true};
  let calls = 0;
  f.api = async url => { calls++; return {hasMembership: url.includes('team0')}; };
  await f.exchange();
  assert.ok(calls <= LOOKUP_CONCURRENCY, 'calls ' + calls);
});

test('spec 209 T045: a short Retry-After is retried once; otherwise the login reports sso_upstream_throttled', async () => {
  const f = fakeOidc('google', google, {domains:['example.test'], groups:['groups/teamA']});
  f.claims = {hd:'example.test', email:'alice@example.test', email_verified:true};
  let attempts = 0;
  f.api = async () => { attempts++; if (attempts === 1) throw new UpstreamThrottled(0); return {hasMembership:true}; };
  assert.equal((await f.exchange()).subject, subject);
  assert.equal(attempts, 2);
  attempts = 0;
  f.api = async () => { attempts++; throw new UpstreamThrottled(30); };
  await assert.rejects(f.exchange(), error => error.message === 'sso_upstream_throttled' && error.retryAfter === 30);
  assert.equal(attempts, 1);
  attempts = 0;
  f.api = async () => { attempts++; throw new UpstreamThrottled(0); };
  await assert.rejects(f.exchange(), /sso_upstream_throttled/);
  assert.equal(attempts, 2);                           // retried once only
});

test('spec 209 T045: readJson classifies 429, 503 with Retry-After and the GitHub rate limit as throttled', async t => {
  const { readJsonForTest } = await import('./sso-providers.js');
  const key = fs.readFileSync(keyFile), cert = fs.readFileSync(caFile);
  const replies = [[429, {'retry-after':'1'}], [503, {'retry-after':'5'}], [403, {'x-ratelimit-remaining':'0'}], [503, {}], [403, {}]];
  const server = https.createServer({key, cert}, (req, res) => {
    const [status, headers] = replies.shift();
    res.writeHead(status, headers); res.end('{}');
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  t.after(() => server.close());
  const url = 'https://localhost:' + server.address().port + '/x';
  const seen = [];
  for (let i = 0; i < 5; i++) {
    try { await readJsonForTest(url, {ca: cert, signal: AbortSignal.timeout(5000)}); seen.push('ok'); }
    catch (error) { seen.push(error.message + ':' + (error.retryAfter ?? '')); }
  }
  assert.deepEqual(seen, ['sso_upstream_throttled:1', 'sso_upstream_throttled:5', 'sso_upstream_throttled:',
    'sso_upstream_unavailable:', 'sso_invalid_response:']);
});
