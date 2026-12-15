// Spec 227: Entra manifest import, template, mappings and the NetClaw export.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as M from './sso-entra-manifest.js';

const LOGIN = 'https://border.example.test', ID = 'entra';
const APP = '11111111-2222-4333-8444-555555555555', TENANT = '0f0e0d0c-0b0a-4909-8807-060504030201';
const GROUP = 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee';
const urls = M.entraUrls(LOGIN, ID);

function graphManifest(extra = {}) {
  return {
    id: '99999999-8888-4777-8666-555555555555', appId: APP, displayName: 'NetClaw Border', signInAudience: 'AzureADMyOrg',
    web: { redirectUris: [urls.callback, urls.signedOut], logoutUrl: null, homePageUrl: null,
      implicitGrantSettings: { enableIdTokenIssuance: false, enableAccessTokenIssuance: false } },
    spa: { redirectUris: [] }, publicClient: { redirectUris: [] },
    appRoles: M.APP_ROLES.map(r => ({ allowedMemberTypes: ['User'], description: r.description, displayName: r.displayName, id: r.id, isEnabled: true, origin: 'Application', value: r.value })),
    groupMembershipClaims: 'SecurityGroup',
    optionalClaims: { idToken: [{ name: 'groups', source: null, essential: false, additionalProperties: [] }], accessToken: [], saml2Token: [] },
    requiredResourceAccess: [{ resourceAppId: M.GRAPH_APP_ID, resourceAccess: [{ id: M.GRAPH_SCOPES['User.Read'], type: 'Scope' }] }],
    keyCredentials: [{ customKeyIdentifier: 'AB'.repeat(20), displayName: 'CN=NetClaw entra SSO', endDateTime: '2027-12-15T00:00:00Z',
      key: null, keyId: '12121212-3434-4565-8787-909090909090', startDateTime: '2026-12-15T00:00:00Z', type: 'AsymmetricX509Cert', usage: 'Verify' }],
    passwordCredentials: [{ customKeyIdentifier: null, displayName: 'old', endDateTime: '2025-01-01T00:00:00Z', hint: 'Abc', keyId: '13131313-3434-4565-8787-909090909090', secretText: null, startDateTime: '2024-01-01T00:00:00Z' }],
    ...extra,
  };
}

function legacyManifest() {
  return {
    objectId: '99999999-8888-4777-8666-555555555555', appId: APP, name: 'NetClaw Border', signInAudience: 'AzureADMyOrg',
    replyUrlsWithType: [{ url: urls.callback, type: 'Web' }, { url: urls.signedOut, type: 'Web' }, { url: 'https://spa.example.test/', type: 'Spa' }],
    logoutUrl: null, oauth2AllowImplicitFlow: false, oauth2AllowIdTokenImplicitFlow: false,
    appRoles: [{ allowedMemberTypes: ['User'], description: 'x', displayName: 'Engineer', id: M.APP_ROLES[2].id, isEnabled: true, value: 'NetClaw.Engineer' }],
    groupMembershipClaims: 'SecurityGroup, DirectoryRole', optionalClaims: null, requiredResourceAccess: [],
    keyCredentials: [{ customKeyIdentifier: null, endDateTime: '2027-12-15T00:00:00Z', keyId: '12121212-3434-4565-8787-909090909090',
      startDateTime: '2026-12-15T00:00:00Z', type: 'AsymmetricX509Cert', usage: 'Verify', value: 'MIIB' + 'A'.repeat(40) }],
    passwordCredentials: [],
  };
}

const code = (fn, expected) => assert.throws(fn, e => e instanceof M.WizardError && e.code === expected, expected);

test('URLs, template and permissions follow the login origin and the fixed roles', () => {
  assert.deepEqual(urls, { callback: LOGIN + '/auth/sso/callback/entra', signedOut: LOGIN + '/auth/sso/signed-out' });
  const t = M.manifestFragment({ loginOrigin: LOGIN, providerId: ID, groups: true });
  assert.deepEqual(t.web.redirectUris, [urls.callback, urls.signedOut]);
  assert.equal(t.web.logoutUrl, null);
  assert.equal(t.groupMembershipClaims, 'SecurityGroup');
  assert.deepEqual(t.optionalClaims.idToken.map(c => c.name), ['groups']);
  assert.equal(t.appRoles.length, 6);
  assert.ok(t.appRoles.every(r => M.validRoleValue(r.value) && M.guid(r.id) && !('origin' in r)));
  assert.deepEqual(t.requiredResourceAccess[0].resourceAccess.map(r => r.type), ['Scope', 'Scope', 'Scope']);
  const none = M.manifestFragment({ loginOrigin: LOGIN, providerId: ID, groups: false });
  assert.equal(none.groupMembershipClaims, 'None');
  assert.equal(none.requiredResourceAccess[0].resourceAccess.length, 2);
  assert.deepEqual(M.requiredPermissions({ groups: false }).map(p => p.permission), ['openid', 'profile']);
  const withGroups = M.requiredPermissions({ groups: true });
  assert.deepEqual(withGroups.map(p => p.permission), ['openid', 'profile', 'User.Read']);
  assert.ok(withGroups.every(p => p.type === 'Delegated' && p.adminConsent === false && p.purpose));
  // A second render is identical: fixed role IDs, nothing random.
  assert.deepEqual(M.manifestFragment({ loginOrigin: LOGIN, providerId: ID }), M.manifestFragment({ loginOrigin: LOGIN, providerId: ID }));
});

test('Microsoft Graph manifest import extracts the registration and drops key blobs', () => {
  const r = M.parseManifest(JSON.stringify(graphManifest()), { loginOrigin: LOGIN, providerId: ID });
  assert.equal(r.format, 'microsoft-graph');
  assert.equal(r.appId, APP);
  assert.deepEqual(r.webRedirectUris, [urls.callback, urls.signedOut]);
  assert.equal(r.appRoles.length, 6);
  assert.ok(r.appRoles.every(a => !('origin' in a) && !('description' in a)));
  assert.deepEqual(r.groupMembershipClaims, ['SecurityGroup']);
  assert.deepEqual(r.idTokenOptionalClaims, ['groups']);
  assert.deepEqual(r.graphDelegatedScopes, [M.GRAPH_SCOPES['User.Read']]);
  assert.equal(r.keyCredentials[0].customKeyIdentifier, 'AB'.repeat(20));
  assert.ok(!JSON.stringify(r).includes('"key"'));
  assert.equal(r.passwordCredentials.length, 1);
  assert.ok(!JSON.stringify(r).includes('Abc'), 'the secret hint is not kept');
  assert.deepEqual(r.warnings, []);
});

test('legacy Azure AD Graph manifest import yields the same fields', () => {
  const r = M.parseManifest('﻿' + JSON.stringify(legacyManifest()), { loginOrigin: LOGIN, providerId: ID });
  assert.equal(r.format, 'aad-graph');
  assert.equal(r.appId, APP);
  assert.equal(r.displayName, 'NetClaw Border');
  assert.deepEqual(r.webRedirectUris, [urls.callback, urls.signedOut]);
  assert.deepEqual(r.otherRedirectUris, [{ platform: 'spa', url: 'https://spa.example.test/' }]);
  assert.deepEqual(r.groupMembershipClaims, ['SecurityGroup', 'DirectoryRole']);
  assert.equal(r.keyCredentials.length, 1);
  assert.ok(!JSON.stringify(r).includes('MIIB'));
  assert.ok(r.warnings.some(w => w.code === 'legacy_format'));
});

test('import warns about audience, implicit grant, application permissions, callback platform and logout URL', () => {
  const m = graphManifest({ signInAudience: 'AzureADMultipleOrgs',
    requiredResourceAccess: [{ resourceAppId: M.GRAPH_APP_ID, resourceAccess: [{ id: '7ab1d382-f21e-4acd-a863-ba3e13f7da61', type: 'Role' }] }] });
  m.web.implicitGrantSettings.enableIdTokenIssuance = true;
  m.web.logoutUrl = 'https://elsewhere.example.test/logout';
  m.web.redirectUris = [];
  m.spa.redirectUris = [urls.callback];
  const codes = M.parseManifest(JSON.stringify(m), { loginOrigin: LOGIN, providerId: ID }).warnings.map(w => w.code).sort();
  assert.deepEqual(codes, ['application_permissions', 'callback_platform', 'implicit_grant', 'logout_url', 'sign_in_audience']);
});

test('import refuses secrets without echoing them, and bad input precisely', () => {
  const leak = 'Zx9~verysecretvalue~0123456789';
  for (const [mutate, path] of [
    [m => { m.passwordCredentials[0].secretText = leak; }, '$.passwordCredentials[0].secretText'],
    [m => { m.clientSecret = leak; }, '$.clientSecret'],
    [m => { m.notes = '-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----'; }, '$.notes'],
    [m => { m.info = { refresh_token: leak }; }, '$.info.refresh_token'],
    [m => { m.tag = 'eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.sig'; }, '$.tag'],
  ]) {
    const m = graphManifest(); mutate(m);
    try { M.parseManifest(JSON.stringify(m)); assert.fail('accepted'); }
    catch (error) {
      assert.equal(error.code, 'manifest_contains_secret');
      assert.equal(error.extra.path, path);
      assert.ok(!JSON.stringify({ message: error.message, ...error.extra }).includes(leak));
    }
  }
  code(() => M.parseManifest('x'.repeat(M.MANIFEST_LIMIT + 1)), 'manifest_too_large');
  code(() => M.parseManifest('{"appId":"' + APP + '","appId":"' + APP + '","web":{}}'), 'manifest_invalid_json');
  code(() => M.parseManifest('[]'), 'manifest_not_object');
  code(() => M.parseManifest('{"a":' + '['.repeat(80) + ']'.repeat(80) + '}'), 'manifest_invalid_json');
  code(() => M.parseManifest(JSON.stringify({ appId: APP })), 'manifest_format_unknown');
  code(() => M.parseManifest(JSON.stringify({ ...graphManifest(), replyUrlsWithType: [] })), 'manifest_format_ambiguous');
  code(() => M.parseManifest(JSON.stringify(graphManifest({ appId: 'not-a-guid' }))), 'manifest_invalid_field');
  const bad = graphManifest(); bad.appRoles[0].value = 'has space';
  assert.throws(() => M.parseManifest(JSON.stringify(bad)), e => e.extra.field === 'appRoles[0].value');
  const dup = graphManifest(); dup.appRoles[1].id = dup.appRoles[0].id;
  assert.throws(() => M.parseManifest(JSON.stringify(dup)), e => e.extra.field === 'appRoles[1].id');
  code(() => M.parseManifest(JSON.stringify(graphManifest({ groupMembershipClaims: 'Everything' }))), 'manifest_invalid_field');
});

test('mapping rules: one admission kind, prelinked without JIT, valid IDs', () => {
  const ok = M.normalizeMapping({ mode: 'mapped', jit: true }, [
    { kind: 'role', id: 'NetClaw.Engineer', label: 'Engineers', admit: true, resourceRole: 'Engineer' },
    { kind: 'group', id: GROUP.toUpperCase(), label: '', admit: false, resourceRole: 'Auditor' },
  ]);
  assert.equal(ok.mappings[1].id, GROUP);
  assert.deepEqual(M.deriveAllow(TENANT, ok.admission, ok.mappings), { tenants: [TENANT], roles: ['NetClaw.Engineer'] });
  assert.deepEqual(M.deriveEntitlements(ok.mappings), { groups: [GROUP], roles: ['NetClaw.Engineer'] });
  code(() => M.normalizeMapping({ mode: 'mapped', jit: true }, [
    { kind: 'role', id: 'NetClaw.SignIn', label: '', admit: true, resourceRole: null },
    { kind: 'group', id: GROUP, label: '', admit: true, resourceRole: null }]), 'mixed_admission');
  code(() => M.normalizeMapping({ mode: 'prelinked', jit: true }, []), 'mapping_invalid');
  code(() => M.normalizeMapping({ mode: 'tenant', jit: true }, [{ kind: 'group', id: GROUP, label: '', admit: true, resourceRole: null }]), 'mapping_invalid');
  code(() => M.normalizeMapping({ mode: 'mapped', jit: true }, []), 'mapping_invalid');
  code(() => M.normalizeMapping({ mode: 'tenant', jit: true }, [{ kind: 'group', id: 'devs', label: '', admit: false, resourceRole: 'Viewer' }]), 'mapping_invalid');
  code(() => M.normalizeMapping({ mode: 'tenant', jit: true }, [{ kind: 'role', id: 'x', label: '', admit: false, resourceRole: 'Owner' }]), 'mapping_invalid');
  code(() => M.normalizeMapping({ mode: 'tenant', jit: true }, Array.from({ length: 33 }, (_, i) => ({ kind: 'role', id: 'r' + i, label: '', admit: false, resourceRole: 'Viewer' }))), 'mapping_invalid');
});

test('provider row, R17 bindings and active-row round trip', () => {
  const draft = { providerId: ID, label: 'Microsoft', tenantId: TENANT, clientId: APP, admission: { mode: 'mapped', jit: true },
    mappings: [{ kind: 'group', id: GROUP, label: 'Ops', admit: true, resourceRole: 'Viewer' }] };
  const row = M.deriveRow(draft, { keyFile: '/k', certificateFile: '/c' });
  assert.deepEqual(row, { id: ID, label: 'Microsoft', kind: 'entra', issuer: M.entraIssuer(TENANT), clientId: APP,
    allow: { tenants: [TENANT], groups: [GROUP] }, jit: true, resourceEntitlements: { groups: [GROUP] }, privateKeyFile: '/k', certificateFile: '/c' });
  const [binding] = M.deriveBindings(draft, 1000);
  assert.deepEqual(binding.subject, { issuer: M.entraIssuer(TENANT), client: APP, kind: 'group', id: GROUP });
  assert.deepEqual(binding.actions, ['read', 'diagnose']);
  assert.deepEqual(binding.scope, { other: '*' });
  assert.equal(binding.until_ms - binding.from_ms, 365 * 86_400_000);
  const back = M.rowToDraft(row);
  assert.deepEqual([back.tenantId, back.clientId, back.admission.mode], [TENANT, APP, 'mapped']);
  assert.equal(back.credential.method, 'certificate');
  assert.throws(() => M.rowToDraft({ ...row, allow: { tenants: [TENANT], subjects: ['x'] } }), e => e.code === 'active_row_not_representable');
  assert.throws(() => M.rowToDraft({ ...row, allow: { groups: [GROUP], roles: ['r'] } }), e => e.extra.reason === 'mixed_admission');
  assert.throws(() => M.rowToDraft({ ...row, kind: 'oidc' }), e => e.extra.reason === 'not_entra');
  const prelinked = M.deriveRow({ ...draft, admission: { mode: 'prelinked', jit: false }, mappings: [] }, { secretFile: '/s' });
  assert.deepEqual(prelinked.allow, { prelinked: true });
  assert.equal(prelinked.jit, false);
  assert.equal(prelinked.clientSecretFile, '/s');
});

test('export holds no secret or path and imports back exactly', () => {
  const doc = M.buildExport({ providerId: ID, label: 'Microsoft', tenantId: TENANT, clientId: APP, loginOrigin: LOGIN,
    admission: { mode: 'mapped', jit: true }, mappings: [{ kind: 'role', id: 'NetClaw.Viewer', label: 'Viewers', admit: true, resourceRole: 'Viewer' }],
    credential: { method: 'certificate', keyFile: '/secret/k.pem', certificateFile: '/c.pem', certificate: { sha1: 'AB'.repeat(20), sha256: 'cd'.repeat(32), notAfter: '2027-12-15T00:00:00.000Z', subject: 'CN=x' } } }, Date.UTC(2026, 11, 15));
  const text = JSON.stringify(doc);
  assert.ok(!text.includes('/secret') && !text.includes('File'));
  assert.equal(doc.exportedAt, '2026-12-15T00:00:00Z');
  const back = M.parseExport(text);
  assert.deepEqual([back.providerId, back.tenantId, back.clientId, back.loginOrigin, back.credential.method], [ID, TENANT, APP, LOGIN, 'certificate']);
  assert.deepEqual(back.mappings, doc.mappings);
  for (const mutate of [d => { d.extra = 1; }, d => { d.format = 'other'; }, d => { d.provider.tenantId = 'x'; },
    d => { d.loginOrigin = 'http://border.example.test'; }, d => { d.credential.secret = 'abc'; }, d => { d.mappings[0].kind = 'user'; }]) {
    const d = structuredClone(doc); mutate(d);
    assert.throws(() => M.parseExport(JSON.stringify(d)), e => e.code === 'export_invalid');
  }
});
