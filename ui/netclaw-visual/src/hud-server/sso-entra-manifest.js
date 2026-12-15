// Spec 227: Microsoft Entra ID application manifests and NetClaw's non-secret SSO export.
// Pure functions only: no network, no file system. Nothing here ever returns secret material.
import { strictJson } from './protected-client.js';

export class WizardError extends Error {
  constructor(code, status = 400, extra = {}) { super(code); this.code = code; this.status = status; this.extra = extra; }
}
const fail = (code, extra, status = 400) => { throw new WizardError(code, status, extra); };

export const CONSUMER_TENANT = '9188040d-6c67-4c5b-b112-36a304b66dad';
export const GRAPH_APP_ID = '00000003-0000-0000-c000-000000000000';
// Delegated Microsoft Graph permission IDs (research.md R4). None needs admin consent.
export const GRAPH_SCOPES = Object.freeze({ openid: '37f7f235-527c-4136-accd-4a02d197296e',
  profile: '14dad69e-099b-42c9-810b-d002981feec1', 'User.Read': 'e1fe6dd8-ba31-4d61-89e7-88639da4683d' });
// The existing R17 roles (mcp-servers/protocol-mcp/bgp/federation/resource_policy.py ROLES).
export const RESOURCE_ROLES = Object.freeze({
  Viewer: ['read', 'diagnose'], Engineer: ['read', 'diagnose', 'prepare', 'execute'], Approver: ['approve'],
  Auditor: ['audit'], Administrator: ['read', 'diagnose', 'prepare', 'execute', 'approve', 'administer', 'audit'],
});
// Fixed IDs so a re-applied template never duplicates a role (app role IDs must be unique GUIDs).
export const APP_ROLES = Object.freeze([
  ['462fd3be-5bb5-444c-bd09-6127c531f669', 'NetClaw.SignIn', 'NetClaw sign-in', 'May sign in to NetClaw. Grants no resource permission.', null],
  ['e016002e-5ee5-43c1-abad-d1ac74bd8f12', 'NetClaw.Viewer', 'NetClaw Viewer', 'NetClaw R17 Viewer: read and diagnose.', 'Viewer'],
  ['ce6d3468-7cd4-489f-bb99-4a086d7dfc9f', 'NetClaw.Engineer', 'NetClaw Engineer', 'NetClaw R17 Engineer: read, diagnose, prepare and execute.', 'Engineer'],
  ['2e5df286-7c95-4356-9e01-af8455f6304a', 'NetClaw.Approver', 'NetClaw Approver', 'NetClaw R17 Approver: approve reviewed operations.', 'Approver'],
  ['a2d0ac2d-d1ff-4a1b-a37d-edb64449adb0', 'NetClaw.Auditor', 'NetClaw Auditor', 'NetClaw R17 Auditor: read the resource audit.', 'Auditor'],
  ['6934b2ac-e30b-48e0-a29f-f254a3e65e15', 'NetClaw.Administrator', 'NetClaw resource administrator',
    'NetClaw R17 resource Administrator. Does not make the person a NetClaw identity administrator.', 'Administrator'],
].map(([id, value, displayName, description, resourceRole]) => Object.freeze({ id, value, displayName, description, resourceRole })));

const GUID = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/;
const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const text = (v, max) => typeof v === 'string' && v.length > 0 && v.length <= max && !/[\x00-\x1f\x7f]/.test(v);
export const guid = v => typeof v === 'string' && GUID.test(v.toLowerCase()) ? v.toLowerCase() : null;
export const validProviderId = v => typeof v === 'string' && /^[a-z][a-z0-9_-]{0,31}$/.test(v);
export const validLabel = v => text(v, 80);
// Microsoft Graph appRole.value: at most 120 characters, printable ASCII without space, not starting with '.'.
export const validRoleValue = v => typeof v === 'string' && /^[!-~]{1,120}$/.test(v) && !v.startsWith('.');
export const entraIssuer = tenant => 'https://login.microsoftonline.com/' + tenant + '/v2.0';

export function entraUrls(loginOrigin, providerId) {
  return { callback: loginOrigin + '/auth/sso/callback/' + providerId, signedOut: loginOrigin + '/auth/sso/signed-out' };
}

/** Microsoft Graph format fragment to merge into the app's manifest. */
export function manifestFragment({ loginOrigin, providerId, groups = true }) {
  const urls = entraUrls(loginOrigin, providerId);
  const scopes = [GRAPH_SCOPES.openid, GRAPH_SCOPES.profile, ...(groups ? [GRAPH_SCOPES['User.Read']] : [])];
  return {
    signInAudience: 'AzureADMyOrg',
    web: { redirectUris: [urls.callback, urls.signedOut], logoutUrl: null,
      implicitGrantSettings: { enableIdTokenIssuance: false, enableAccessTokenIssuance: false } },
    appRoles: APP_ROLES.map(r => ({ allowedMemberTypes: ['User'], description: r.description, displayName: r.displayName,
      id: r.id, isEnabled: true, value: r.value })),
    groupMembershipClaims: groups ? 'SecurityGroup' : 'None',
    optionalClaims: { idToken: groups ? [{ name: 'groups', source: null, essential: false, additionalProperties: [] }] : [],
      accessToken: [], saml2Token: [] },
    requiredResourceAccess: [{ resourceAppId: GRAPH_APP_ID, resourceAccess: scopes.map(id => ({ id, type: 'Scope' })) }],
  };
}

export function requiredPermissions({ groups }) {
  const rows = [
    { api: 'OpenID Connect', permission: 'openid', type: 'Delegated', adminConsent: false, purpose: 'Sign the person in and return a signed ID token.' },
    { api: 'OpenID Connect', permission: 'profile', type: 'Delegated', adminConsent: false, purpose: 'Show the person’s display name in NetClaw.' },
  ];
  if (groups) rows.push({ api: 'Microsoft Graph', permission: 'User.Read', type: 'Delegated', adminConsent: false,
    purpose: 'Only when a person is in more than 200 groups: check the mapped groups with /me/checkMemberGroups, as the signed-in person.' });
  return rows;
}

// ---------------------------------------------------------------- manifest import

export const MANIFEST_LIMIT = 64 * 1024;
const SECRET_KEYS = new Set(['password', 'secret', 'secrettext', 'clientsecret', 'privatekey', 'accesstoken', 'refreshtoken',
  'idtoken', 'clientassertion', 'assertion', 'apikey', 'sharedkey']);
const JWT = /^eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\./;

/** Refuse any secret value anywhere. Report the JSON path, never the value. */
export function findSecret(node, path = '$') {
  if (typeof node === 'string') return /-----BEGIN [A-Z ]*PRIVATE KEY-----/.test(node) || JWT.test(node) ? path : null;
  if (Array.isArray(node)) { for (let i = 0; i < node.length; i++) { const hit = findSecret(node[i], path + '[' + i + ']'); if (hit) return hit; } return null; }
  if (!object(node)) return null;
  for (const [key, value] of Object.entries(node)) {
    const name = key.toLowerCase().replace(/[^a-z]/g, '');
    const here = path + '.' + key;
    if ((SECRET_KEYS.has(name) || name.endsWith('secret') || name.includes('privatekey') || name.endsWith('password'))
        && typeof value === 'string' && value.length > 0) return here;
    const hit = findSecret(value, here);
    if (hit) return hit;
  }
  return null;
}

export function parseJsonText(source, limit, prefix) {
  if (typeof source !== 'string') fail(prefix + '_invalid_json');
  if (Buffer.byteLength(source, 'utf8') > limit) fail(prefix + '_too_large', { limit });
  let value;
  try { value = strictJson(source.replace(/^﻿/, '')); } catch { fail(prefix + '_invalid_json'); }
  if (!object(value)) fail(prefix + '_not_object');
  return value;
}

const field = name => fail('manifest_invalid_field', { field: name });
const urlList = (value, name) => {
  if (value === undefined || value === null) return [];
  if (!Array.isArray(value) || value.length > 256 || !value.every(u => text(u, 2048))) field(name);
  return [...value];
};
const dateText = v => v === undefined || v === null ? null : text(v, 64) ? v : undefined;
const AUDIENCES = new Set(['AzureADMyOrg', 'AzureADMultipleOrgs', 'AzureADandPersonalMicrosoftAccount', 'PersonalMicrosoftAccount']);
const CLAIM_TOKENS = new Map(['None', 'SecurityGroup', 'DirectoryRole', 'ApplicationGroup', 'All'].map(v => [v.toLowerCase(), v]));

export function parseManifest(source, { loginOrigin, providerId } = {}) {
  const m = parseJsonText(source, MANIFEST_LIMIT, 'manifest');
  const secret = findSecret(m);
  if (secret) fail('manifest_contains_secret', { path: secret });
  const legacy = ['replyUrlsWithType', 'oauth2AllowImplicitFlow', 'oauth2AllowIdTokenImplicitFlow', 'oauth2Permissions'].some(k => Object.hasOwn(m, k));
  const graph = ['web', 'spa', 'publicClient', 'api'].some(k => object(m[k]));
  if (legacy && graph) fail('manifest_format_ambiguous');
  if (!legacy && !graph) fail('manifest_format_unknown');
  const appId = guid(m.appId);
  if (!appId) field('appId');
  const warnings = [];
  const record = { format: graph ? 'microsoft-graph' : 'aad-graph', appId, displayName: null, signInAudience: null,
    webRedirectUris: [], otherRedirectUris: [], logoutUrl: null, appRoles: [], groupMembershipClaims: [],
    idTokenOptionalClaims: [], graphDelegatedScopes: [], keyCredentials: [], passwordCredentials: [], warnings };
  const name = graph ? m.displayName : m.displayName ?? m.name;
  if (name !== undefined && name !== null) { if (!text(name, 256)) field('displayName'); record.displayName = name; }
  if (m.signInAudience !== undefined && m.signInAudience !== null) {
    if (!AUDIENCES.has(m.signInAudience)) field('signInAudience');
    record.signInAudience = m.signInAudience;
  }
  let implicit = false;
  if (graph) {
    if (m.web !== undefined && m.web !== null && !object(m.web)) field('web');
    record.webRedirectUris = urlList(m.web?.redirectUris, 'web.redirectUris');
    for (const platform of ['spa', 'publicClient']) {
      if (m[platform] !== undefined && m[platform] !== null && !object(m[platform])) field(platform);
      for (const url of urlList(m[platform]?.redirectUris, platform + '.redirectUris')) record.otherRedirectUris.push({ platform, url });
    }
    const logout = m.web?.logoutUrl;
    if (logout !== undefined && logout !== null) { if (!text(logout, 2048)) field('web.logoutUrl'); record.logoutUrl = logout; }
    const grant = m.web?.implicitGrantSettings;
    implicit = object(grant) && (grant.enableIdTokenIssuance === true || grant.enableAccessTokenIssuance === true);
  } else {
    const rows = m.replyUrlsWithType ?? [];
    if (!Array.isArray(rows) || rows.length > 256) field('replyUrlsWithType');
    rows.forEach((row, i) => {
      if (!object(row) || !text(row.url, 2048) || !['Web', 'InstalledClient', 'Spa'].includes(row.type)) field('replyUrlsWithType[' + i + ']');
      if (row.type === 'Web') record.webRedirectUris.push(row.url);
      else record.otherRedirectUris.push({ platform: row.type === 'Spa' ? 'spa' : 'publicClient', url: row.url });
    });
    if (m.logoutUrl !== undefined && m.logoutUrl !== null) { if (!text(m.logoutUrl, 2048)) field('logoutUrl'); record.logoutUrl = m.logoutUrl; }
    implicit = m.oauth2AllowImplicitFlow === true || m.oauth2AllowIdTokenImplicitFlow === true;
    warnings.push({ code: 'legacy_format', message: 'This is the legacy Azure AD Graph manifest format. The Entra portal now uses the Microsoft Graph format; both import the same way.' });
  }
  const roles = m.appRoles ?? [];
  if (!Array.isArray(roles) || roles.length > 256) field('appRoles');
  const seenRoles = new Set();
  roles.forEach((r, i) => {
    const at = 'appRoles[' + i + ']';
    if (!object(r)) field(at);
    const id = guid(r.id);
    if (!id || seenRoles.has(id)) field(at + '.id');
    seenRoles.add(id);
    if (r.value !== null && r.value !== undefined && !validRoleValue(r.value)) field(at + '.value');
    if (!Array.isArray(r.allowedMemberTypes) || !r.allowedMemberTypes.every(t => ['User', 'Application'].includes(t))) field(at + '.allowedMemberTypes');
    if (typeof r.isEnabled !== 'boolean') field(at + '.isEnabled');
    if (r.displayName !== undefined && r.displayName !== null && !text(r.displayName, 256)) field(at + '.displayName');
    record.appRoles.push({ id, value: r.value ?? null, displayName: r.displayName ?? null, isEnabled: r.isEnabled,
      allowedMemberTypes: [...r.allowedMemberTypes] });
  });
  const claims = m.groupMembershipClaims;
  if (claims !== undefined && claims !== null) {
    if (typeof claims !== 'string' || claims.length > 128) field('groupMembershipClaims');
    for (const token of claims.split(',').map(t => t.trim()).filter(Boolean)) {
      const value = CLAIM_TOKENS.get(token.toLowerCase());
      if (!value) field('groupMembershipClaims');
      record.groupMembershipClaims.push(value);
    }
  }
  if (m.optionalClaims !== undefined && m.optionalClaims !== null) {
    if (!object(m.optionalClaims)) field('optionalClaims');
    const idToken = m.optionalClaims.idToken ?? [];
    if (!Array.isArray(idToken) || idToken.length > 64) field('optionalClaims.idToken');
    idToken.forEach((c, i) => { if (!object(c) || !text(c.name, 128)) field('optionalClaims.idToken[' + i + ']'); record.idTokenOptionalClaims.push(c.name); });
  }
  const access = m.requiredResourceAccess ?? [];
  if (!Array.isArray(access) || access.length > 50) field('requiredResourceAccess');
  let applicationPermissions = false;
  access.forEach((row, i) => {
    if (!object(row) || !guid(row.resourceAppId) || !Array.isArray(row.resourceAccess) || row.resourceAccess.length > 400) field('requiredResourceAccess[' + i + ']');
    for (const item of row.resourceAccess) {
      if (!object(item) || !guid(item.id) || !['Scope', 'Role'].includes(item.type)) field('requiredResourceAccess[' + i + '].resourceAccess');
      if (item.type === 'Role') applicationPermissions = true;
      else if (guid(row.resourceAppId) === GRAPH_APP_ID) record.graphDelegatedScopes.push(guid(item.id));
    }
  });
  const keys = m.keyCredentials ?? [];
  if (!Array.isArray(keys) || keys.length > 64) field('keyCredentials');
  keys.forEach((k, i) => {
    const at = 'keyCredentials[' + i + ']';
    if (!object(k)) field(at);
    const row = { keyId: guid(k.keyId), displayName: k.displayName ?? null, type: k.type ?? null, usage: k.usage ?? null,
      startDateTime: dateText(k.startDateTime ?? k.startDate), endDateTime: dateText(k.endDateTime ?? k.endDate),
      customKeyIdentifier: k.customKeyIdentifier ?? null };
    if (!row.keyId || row.startDateTime === undefined || row.endDateTime === undefined
        || [row.displayName, row.type, row.usage, row.customKeyIdentifier].some(v => v !== null && !text(v, 512))) field(at);
    record.keyCredentials.push(row);   // `key`/`value` (the certificate blob) is never kept.
  });
  const passwords = m.passwordCredentials ?? [];
  if (!Array.isArray(passwords) || passwords.length > 64) field('passwordCredentials');
  passwords.forEach((p, i) => {
    if (!object(p) || !guid(p.keyId)) field('passwordCredentials[' + i + ']');
    const end = dateText(p.endDateTime ?? p.endDate);
    if (end === undefined || p.displayName !== undefined && p.displayName !== null && !text(p.displayName, 256)) field('passwordCredentials[' + i + ']');
    record.passwordCredentials.push({ keyId: guid(p.keyId), displayName: p.displayName ?? null, endDateTime: end });
  });
  if (record.signInAudience && record.signInAudience !== 'AzureADMyOrg')
    warnings.push({ code: 'sign_in_audience', message: 'The app accepts accounts outside one directory (' + record.signInAudience + '). NetClaw still pins one tenant per provider row.' });
  if (implicit) warnings.push({ code: 'implicit_grant', message: 'Implicit grant is on. NetClaw uses the authorization code flow; turn implicit grant off.' });
  if (applicationPermissions) warnings.push({ code: 'application_permissions', message: 'The app requests application permissions. NetClaw needs none; consider removing them.' });
  if (loginOrigin && providerId) {
    const urls = entraUrls(loginOrigin, providerId);
    if (record.otherRedirectUris.some(r => r.url === urls.callback))
      warnings.push({ code: 'callback_platform', message: 'The NetClaw callback is registered under a SPA or mobile platform. Register it under Web.' });
    if (record.logoutUrl && record.logoutUrl !== urls.signedOut)
      warnings.push({ code: 'logout_url', message: 'The front-channel logout URL points elsewhere. NetClaw does not use it; leave it empty.' });
  }
  return record;
}

// ---------------------------------------------------------------- mappings and the spec 205 row

/** Normalize admission and mappings, or refuse with a precise reason. */
export function normalizeMapping(admission, mappings) {
  if (!object(admission) || Object.keys(admission).some(k => !['mode', 'jit'].includes(k))
      || !['tenant', 'mapped', 'prelinked'].includes(admission.mode) || typeof admission.jit !== 'boolean') fail('mapping_invalid', { field: 'admission' });
  if (admission.mode === 'prelinked' && admission.jit) fail('mapping_invalid', { field: 'admission.jit', reason: 'prelinked_requires_no_jit' });
  if (!Array.isArray(mappings) || mappings.length > 32) fail('mapping_invalid', { field: 'mappings' });
  const seen = new Set();
  const rows = mappings.map((m, index) => {
    if (!object(m) || Object.keys(m).sort().join() !== 'admit,id,kind,label,resourceRole') fail('mapping_invalid', { index, field: 'keys' });
    if (!['group', 'role'].includes(m.kind)) fail('mapping_invalid', { index, field: 'kind' });
    const id = m.kind === 'group' ? guid(m.id) : validRoleValue(m.id) ? m.id : null;
    if (!id) fail('mapping_invalid', { index, field: 'id' });
    if (seen.has(m.kind + '\u0000' + id)) fail('mapping_invalid', { index, field: 'id', reason: 'duplicate' });
    seen.add(m.kind + '\u0000' + id);
    if (m.label !== '' && !text(m.label, 80)) fail('mapping_invalid', { index, field: 'label' });
    if (typeof m.admit !== 'boolean') fail('mapping_invalid', { index, field: 'admit' });
    if (m.resourceRole !== null && !Object.hasOwn(RESOURCE_ROLES, m.resourceRole)) fail('mapping_invalid', { index, field: 'resourceRole' });
    // admit:false with no R17 role still forwards verified evidence for existing Named access bindings.
    return { kind: m.kind, id, label: m.label, admit: m.admit, resourceRole: m.resourceRole };
  });
  const admitted = rows.filter(r => r.admit);
  if (admission.mode === 'mapped') {
    if (!admitted.length) fail('mapping_invalid', { field: 'mappings', reason: 'mapped_admission_needs_a_mapping' });
    // spec 205: every configured restriction must pass, so groups+roles would mean "group AND role".
    if (new Set(admitted.map(r => r.kind)).size > 1) fail('mixed_admission');
  } else if (admitted.length) fail('mapping_invalid', { field: 'mappings', reason: 'admit_only_in_mapped_mode' });
  return { admission: { mode: admission.mode, jit: admission.jit }, mappings: rows };
}

export function deriveAllow(tenantId, admission, mappings) {
  if (admission.mode === 'prelinked') return { prelinked: true };
  const allow = { tenants: [tenantId] };
  if (admission.mode === 'mapped') {
    const admitted = mappings.filter(m => m.admit);
    allow[admitted[0].kind === 'group' ? 'groups' : 'roles'] = admitted.map(m => m.id);
  }
  return allow;
}

export function deriveEntitlements(mappings) {
  const groups = mappings.filter(m => m.kind === 'group').map(m => m.id), roles = mappings.filter(m => m.kind === 'role').map(m => m.id);
  return groups.length || roles.length ? { ...(groups.length ? { groups } : {}), ...(roles.length ? { roles } : {}) } : null;
}

/** The spec 205 `entra` provider row. `files` holds server-side credential paths only. */
export function deriveRow({ providerId, label, tenantId, clientId, admission, mappings }, files) {
  const row = { id: providerId, label, kind: 'entra', issuer: entraIssuer(tenantId), clientId,
    allow: deriveAllow(tenantId, admission, mappings), jit: admission.mode === 'prelinked' ? false : admission.jit };
  const entitlements = deriveEntitlements(mappings);
  if (entitlements) row.resourceEntitlements = entitlements;
  if (files.secretFile) row.clientSecretFile = files.secretFile;
  else { row.privateKeyFile = files.keyFile; row.certificateFile = files.certificateFile; }
  return row;
}

/** R17 binding rows for the existing Named access editor. Never applied by the wizard. */
export function deriveBindings({ tenantId, clientId, mappings }, now = Date.now()) {
  return mappings.filter(m => m.resourceRole).map(m => ({
    subject: { issuer: entraIssuer(tenantId), client: clientId, kind: m.kind, id: m.id },
    role: m.resourceRole, actions: [...RESOURCE_ROLES[m.resourceRole]], scope: { other: '*' }, effect: 'allow',
    from_ms: now, until_ms: now + 365 * 86_400_000 }));
}

/** An active hand-written row as a draft, if the wizard can represent it exactly. */
export function rowToDraft(row) {
  const no = reason => fail('active_row_not_representable', { reason }, 409);
  if (!object(row) || row.kind !== 'entra') no('not_entra');
  if (row.endpointOrigins !== undefined || row.caFile !== undefined || row.groupClaim !== undefined) no('unsupported_field');
  const tenantId = guid(row.issuer?.split('/')[3]);
  const clientId = guid(row.clientId);
  if (!tenantId || !clientId || row.issuer !== entraIssuer(tenantId)) no('issuer_or_client');
  const allow = row.allow ?? {};
  if (allow.subjects) no('subjects');
  let admission;
  const mappings = [];
  if (allow.prelinked === true) admission = { mode: 'prelinked', jit: false };
  else {
    if (allow.tenants && (allow.tenants.length !== 1 || guid(allow.tenants[0]) !== tenantId)) no('tenants');
    if (allow.groups && allow.roles) no('mixed_admission');
    const kind = allow.groups ? 'group' : allow.roles ? 'role' : null;
    for (const id of allow.groups ?? allow.roles ?? []) mappings.push({ kind, id, label: '', admit: true, resourceRole: null });
    admission = { mode: kind ? 'mapped' : 'tenant', jit: row.jit === true };
  }
  const ent = row.resourceEntitlements ?? {};
  for (const [key, kind] of [['groups', 'group'], ['roles', 'role']]) for (const id of ent[key] ?? [])
    if (!mappings.some(m => m.kind === kind && m.id === id)) mappings.push({ kind, id, label: '', admit: false, resourceRole: null });
  return { tenantId, clientId, label: row.label, admission, mappings,
    credential: row.clientSecretFile ? { method: 'secret', secretFile: row.clientSecretFile }
      : row.privateKeyFile && row.certificateFile ? { method: 'certificate', keyFile: row.privateKeyFile, certificateFile: row.certificateFile } : no('credential') };
}

// ---------------------------------------------------------------- NetClaw export

export const EXPORT_FORMAT = 'netclaw-entra-sso';
const exact = (v, keys) => object(v) && Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v, k));

export function buildExport({ providerId, label, tenantId, clientId, admission, mappings, loginOrigin, credential }, now = Date.now()) {
  return { format: EXPORT_FORMAT, schemaVersion: 1, exportedAt: new Date(now).toISOString().replace(/\.\d{3}Z$/, 'Z'),
    provider: { id: providerId, label, tenantId, clientId }, loginOrigin,
    credential: credential?.method === 'certificate' && credential.certificate
      ? { method: 'certificate', certificate: { sha1: credential.certificate.sha1, sha256: credential.certificate.sha256, notAfter: credential.certificate.notAfter } }
      : { method: credential?.method === 'certificate' ? 'certificate' : 'secret' },
    admission: { ...admission }, mappings: mappings.map(m => ({ ...m })) };
}

export function parseExport(source) {
  const d = parseJsonText(source, MANIFEST_LIMIT, 'export');
  const bad = f => fail('export_invalid', { field: f });
  if (findSecret(d)) bad('secret');
  if (!exact(d, ['format', 'schemaVersion', 'exportedAt', 'provider', 'loginOrigin', 'credential', 'admission', 'mappings'])
      || d.format !== EXPORT_FORMAT || d.schemaVersion !== 1) bad('format');
  if (!text(d.exportedAt, 32)) bad('exportedAt');
  const p = d.provider;
  if (!exact(p, ['id', 'label', 'tenantId', 'clientId']) || !validProviderId(p.id) || !validLabel(p.label) || !guid(p.tenantId) || !guid(p.clientId)) bad('provider');
  let origin;
  try { origin = new URL(d.loginOrigin); } catch { bad('loginOrigin'); }
  if (origin.protocol !== 'https:' || origin.origin !== d.loginOrigin) bad('loginOrigin');
  const c = d.credential;
  if (!(exact(c, ['method']) && ['certificate', 'secret'].includes(c.method)
      || exact(c, ['method', 'certificate']) && c.method === 'certificate' && exact(c.certificate, ['sha1', 'sha256', 'notAfter'])
        && /^[A-F\d]{40}$/.test(c.certificate.sha1) && /^[a-f\d]{64}$/.test(c.certificate.sha256) && text(c.certificate.notAfter, 64))) bad('credential');
  let normalized;
  try { normalized = normalizeMapping(d.admission, d.mappings); } catch (error) { bad(error.extra?.field ? 'mappings.' + error.extra.field : 'mappings'); }
  return { providerId: p.id, label: p.label, tenantId: guid(p.tenantId), clientId: guid(p.clientId), loginOrigin: d.loginOrigin,
    credential: c, ...normalized };
}
