// The Border is the confidential OAuth client. Only the admission result crosses this boundary.
import https from 'node:https';
import { createHash, createPrivateKey, randomUUID, timingSafeEqual, X509Certificate } from 'node:crypto';
import { createLocalJWKSet, errors, jwtVerify, SignJWT } from 'jose';
import { boundedFile } from './protected-assets.js';
import { strictJson } from './protected-client.js';

const GOOGLE = 'https://accounts.google.com';
const APPLE = 'https://appleid.apple.com';
const CONSUMER_TENANT = '9188040d-6c67-4c5b-b112-36a304b66dad';
const GUID = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/;
const GROUP_SCOPE = 'https://www.googleapis.com/auth/cloud-identity.groups.readonly';
const TTL = 300_000;
const LOGOUT_EVENT = 'http://schemas.openid.net/event/backchannel-logout';
const SIGNING_ALGORITHMS = ['RS256', 'ES256', 'PS256'];
class UpstreamUnavailable extends Error {
  constructor() { super('sso_upstream_unavailable'); }
}
// Spec 209 T045 (FR-032, OPT-11): the provider asked us to slow down. `retryAfter` is in seconds.
export class UpstreamThrottled extends Error {
  constructor(retryAfter) { super('sso_upstream_throttled'); this.retryAfter = retryAfter; }
}
export const LOGIN_DEADLINE_MS = 20_000;
export const LOOKUP_CONCURRENCY = 4;
const RETRY_WITHIN_S = 2;
function retryAfterSeconds(value) {
  if (typeof value !== 'string' || !value) return null;
  if (/^\d{1,6}$/.test(value)) return Number(value);
  const at = Date.parse(value);
  return Number.isFinite(at) ? Math.max(0, Math.ceil((at - Date.now()) / 1000)) : null;
}
// Run `work` over `items` with at most `limit` in flight; `stop(result)` ends early (admission).
async function bounded(items, limit, work, stop = () => false) {
  const results = new Array(items.length);
  let next = 0, done = false;
  async function lane() {
    while (!done && next < items.length) {
      const index = next++;
      results[index] = await work(items[index]);
      if (stop(results[index])) done = true;
    }
  }
  await Promise.all(Array.from({length: Math.min(limit, items.length)}, lane));
  return results;
}
const deny = () => { throw Error('sso_provider_denied'); };
// Spec 209 FR-007: an explicit "this person is not allowed" decision, made only after the
// token or profile has been verified. The exchange attaches the verified subject.
const policyDeny = () => { throw Error('sso_policy_denied'); };
async function withSubject(subject, work) {
  try { return await work(); }
  catch (error) { throw error.message === 'sso_policy_denied' ? Object.assign(Error('sso_policy_denied'), {subject}) : error; }
}
// Entra stamps ID-token iat and nbf five minutes before issuance. Undo that fixed offset so token age
// and the proof time handed to the Border measure from the real issuance, never from the future.
const ENTRA_IAT_BACKDATE_MS = 5 * 60_000;
const textValue = (value, max) => typeof value === 'string' && value.length > 0 && value.length <= max
  && !/[\x00-\x1f\x7f]/.test(value);
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const digest = value => createHash('sha256').update(value).digest();
function equal(left, right) {
  return typeof left === 'string' && typeof right === 'string' && timingSafeEqual(digest(left), digest(right));
}

function secureUrl(value) {
  if (!textValue(value, 2048)) deny();
  const url = new URL(value);
  if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash
      || (url.href !== value && url.origin !== value)) deny();
  return url;
}

function compactJwt(token) {
  if (!textValue(token, 32768)) deny();
  const parts = token.split('.');
  if (parts.length !== 3 || !parts.every(p => /^[A-Za-z0-9_-]+$/.test(p))) deny();
  for (const part of parts.slice(0, 2)) {
    const bytes = Buffer.from(part, 'base64url');
    if (bytes.toString('base64url') !== part || !object(strictJson(new TextDecoder('utf-8', {fatal:true}).decode(bytes)))) deny();
  }
}

function checkAudience(claims, clientId) {
  const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (audiences.length !== 1 || audiences[0] !== clientId || claims.azp !== undefined && claims.azp !== clientId) deny();
}

function origins(config, issuer) {
  const allowed = new Set([secureUrl(issuer).origin]);
  if (config.kind === 'google') {
    allowed.add('https://oauth2.googleapis.com');
    allowed.add('https://www.googleapis.com');
  }
  if (config.endpointOrigins !== undefined) {
    if (config.kind !== 'oidc' || !Array.isArray(config.endpointOrigins) || config.endpointOrigins.length > 8) deny();
    for (const item of config.endpointOrigins) {
      if (secureUrl(item).origin !== item) deny();
      allowed.add(item);
    }
  }
  return allowed;
}

function privateText(file, limit = 32_768) {
  return boundedFile(file, limit, true).toString('utf8').trimEnd();
}

function readJson(url, { method = 'GET', headers = {}, body, ca, signal } = {}) {
  return new Promise((resolve, reject) => {
    const limit = AbortSignal.timeout(8000);
    const req = https.request(url, {
      method, headers: { Accept: 'application/json', 'User-Agent': 'NetClaw-Border-SSO', ...headers },
      minVersion: 'TLSv1.2', rejectUnauthorized: true, ca, signal: signal ? AbortSignal.any([limit, signal]) : limit,
    }, res => {
      if (res.statusCode !== 200) {
        res.destroy();
        const retry = retryAfterSeconds(res.headers['retry-after']);
        if (res.statusCode === 429 || res.statusCode === 503 && retry !== null
            || res.statusCode === 403 && res.headers['x-ratelimit-remaining'] === '0') {
          reject(new UpstreamThrottled(retry));
          return;
        }
        const transient = res.statusCode >= 500 || res.statusCode === 408 || res.statusCode === 429;
        reject(transient ? new UpstreamUnavailable() : Error('sso_invalid_response'));
        return;
      }
      const chunks = [];
      let size = 0;
      res.on('error', () => reject(new UpstreamUnavailable()));
      res.on('data', chunk => {
        size += chunk.length;
        if (size > 512 * 1024) { req.destroy(Error('sso_response_limit')); return; }
        chunks.push(chunk);
      });
      res.on('end', () => {
        try { resolve(strictJson(Buffer.concat(chunks).toString('utf8'))); }
        catch { reject(Error('sso_invalid_response')); }
      });
    });
    req.on('error', () => reject(new UpstreamUnavailable()));
    req.end(body);
  });
}

function cached(load) {
  let result, pending, expires = 0;
  return async (refresh = false) => {
    if (!refresh && result && expires > Date.now()) return result;
    if (!pending) pending = load().then(value => {
      result = value; expires = Date.now() + TTL;
      return result;
    }).finally(() => { pending = undefined; });
    return pending;
  };
}

function policy(config, tenant) {
  const kinds = {
    oidc: ['groups'], entra: ['tenants', 'groups', 'roles'], google: ['domains', 'groups'],
    apple: [], github: ['organizations', 'teams'],
  };
  const allow = config.allow;
  if (!object(allow) || !Object.keys(allow).length || !Object.hasOwn(kinds, config.kind)) deny();
  for (const [key, values] of Object.entries(allow)) {
    if (key === 'prelinked') {
      if (values !== true || config.jit !== false) deny();
      continue;
    }
    if (!['subjects', ...kinds[config.kind]].includes(key) || !Array.isArray(values)
        || !values.length || values.length > 64 || !values.every(v => textValue(v, 255))) deny();
    if (config.kind === 'entra' && ['groups','tenants'].includes(key) && !values.every(v => GUID.test(v))) deny();
    if (config.kind === 'github' && !values.every(v => /^[1-9]\d{0,15}$/.test(v))) deny();
    if (key === 'domains' && !values.every(v => /^(?:[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?\.)+[a-z]{2,63}$/.test(v))) deny();
    if (config.kind === 'google' && key === 'groups' && !values.every(v => /^groups\/[a-zA-Z\d_-]{1,128}$/.test(v))) deny();
  }
  if (tenant === CONSUMER_TENANT && (allow.groups || allow.roles || !allow.subjects && !allow.prelinked)) deny();
  if (allow.tenants && !allow.tenants.includes(tenant)) deny();
  return structuredClone(allow);
}

function anyMatch(wanted, observed) {
  return Array.isArray(observed) && observed.some(id => wanted.includes(id));
}

function githubId(value) {
  return Number.isSafeInteger(value) && value > 0 ? String(value) : undefined;
}

async function githubIdentity(issuer, allow, bearer) {
  const api = issuer === 'https://github.com' ? 'https://api.github.com' : issuer + '/api/v3';
  const profile = await bearer(api + '/user');
  const subject = githubId(profile.id);
  if (!subject) deny();
  async function membership(path, wanted, id) {
    for (let page = 1; page <= 20; page++) {
      const rows = await bearer(api + path + 'per_page=100&page=' + page);
      if (!Array.isArray(rows) || rows.length > 100) deny();
      if (rows.some(row => wanted.includes(id(row)))) return;
      if (rows.length < 100) return policyDeny();
    }
    deny();
  }
  await withSubject(subject, async () => {
    if (allow.subjects && !allow.subjects.includes(subject)) policyDeny();
    if (allow.organizations) await membership('/user/memberships/orgs?state=active&', allow.organizations,
      row => row?.state === 'active' && githubId(row.organization?.id));
    if (allow.teams) await membership('/user/teams?', allow.teams, row => githubId(row?.id));
  });
  return { sub: subject, name: profile.name || profile.login };
}

function googleMembership(group, email) {
  const url = new URL('https://cloudidentity.googleapis.com/v1/' + group + '/memberships:checkTransitiveMembership');
  url.searchParams.set('query', "member_key_id == '" + email + "'");
  return url.href;
}

async function admitGroups(kind, allow, claims, groupPath, bearer) {
  if (allow.domains && !allow.domains.includes(claims.hd)) policyDeny();
  if (allow.roles && !anyMatch(allow.roles, claims.roles)) policyDeny();
  if (!allow.groups) return;
  if (kind === 'google') {
    // The signed Workspace email is only the member key for Google's directory lookup.
    if (!textValue(claims.hd, 253) || claims.email_verified !== true
        || !textValue(claims.email, 254) || !/^[A-Za-z\d._%+-]+@[A-Za-z\d.-]+$/.test(claims.email)) deny();
    const found = await bounded(allow.groups, LOOKUP_CONCURRENCY,
      async group => (await bearer(googleMembership(group, claims.email))).hasMembership === true, hit => hit);
    if (found.some(Boolean)) return;
    policyDeny();
  }
  if (kind === 'entra' && (claims.hasgroups === true || Object.hasOwn(claims._claim_names ?? {}, 'groups'))) {
    for (let i = 0; i < allow.groups.length; i += 20) {
      const groupIds = allow.groups.slice(i, i + 20);
      const reply = await bearer('https://graph.microsoft.com/v1.0/me/checkMemberGroups', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({groupIds}),
      });
      if (anyMatch(groupIds, reply.value)) return;
    }
    policyDeny();
  }
  const groups = groupPath.reduce((node, key) => object(node) && Object.hasOwn(node, key) ? node[key] : null, claims);
  if (!anyMatch(allow.groups, groups)) policyDeny();
}

// Resolve exactly the configured authorization attributes. A partial lookup cannot
// turn an unknown membership into a negative claim. Keep this private to the Border.
async function resourceMembership(kind, mapping, claims, groupPath, bearer, issuer) {
  const result = [];
  const record = (type, id, present) => result.push({kind:type, id, present});
  const signed = (type, wanted, observed) => {
    if (!Array.isArray(observed) || !observed.every(v => textValue(v, 255))) deny();
    for (const id of wanted) record(type, id, observed.includes(id));
  };
  // Entra omits the signed `roles` claim when the person holds no app role: in a verified Entra token,
  // absence means none. Every other provider still needs the claim present (no unknown becomes a negative).
  if (mapping.roles) signed('role', mapping.roles, kind === 'entra' && claims.roles === undefined ? [] : claims.roles);
  if (mapping.groups && kind === 'google') {
    if (!textValue(claims.hd, 253) || claims.email_verified !== true ||
        !/^[A-Za-z\d._%+-]+@[A-Za-z\d.-]+$/.test(claims.email || '')) deny();
    // Entitlements need complete evidence: every configured group, at most 4 lookups in flight.
    const replies = await bounded(mapping.groups, LOOKUP_CONCURRENCY, id => bearer(googleMembership(id, claims.email)));
    mapping.groups.forEach((id, index) => {
      if (typeof replies[index]?.hasMembership !== 'boolean') deny();
      record('group', id, replies[index].hasMembership);
    });
  } else if (mapping.groups && kind === 'entra' && (claims.hasgroups === true || Object.hasOwn(claims._claim_names ?? {}, 'groups'))) {
    for (let i = 0; i < mapping.groups.length; i += 20) {
      const ids = mapping.groups.slice(i, i + 20);
      const reply = await bearer('https://graph.microsoft.com/v1.0/me/checkMemberGroups', {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({groupIds:ids}),
      });
      if (!Array.isArray(reply?.value) || !reply.value.every(id => ids.includes(id))) deny();
      for (const id of ids) record('group', id, reply.value.includes(id));
    }
  } else if (mapping.groups) {
    const claim = groupPath.reduce((node, key) => object(node) && Object.hasOwn(node, key) ? node[key] : undefined, claims);
    signed('group', mapping.groups, claim);
  }
  if (kind === 'github') {
    const api = issuer === 'https://github.com' ? 'https://api.github.com' : issuer + '/api/v3';
    for (const field of ['organizations','teams']) {
      if (!mapping[field]) continue;
      const found = new Set();
      const org = field === 'organizations';
      for (let page = 1; page <= 20; page++) {
        const route = org ? '/user/memberships/orgs?state=active&' : '/user/teams?';
        const rows = await bearer(api + route + 'per_page=100&page=' + page);
        if (!Array.isArray(rows) || rows.length > 100) deny();
        for (const row of rows) {
          const id = githubId(org ? row?.organization?.id : row?.id);
          if (!id || org && row?.state !== 'active') deny();
          if (mapping[field].includes(id)) found.add(id);
        }
        if (rows.length < 100 || found.size === mapping[field].length) break;
        if (page === 20) deny();
      }
      // Organization policy or token visibility can hide a membership. An omitted
      // GitHub row supplies no negative evidence for a resource deny.
      for (const id of found) record('group', (org ? 'org:' : 'team:') + id, true);
    }
  }
  return result;
}

function clientAuth(config) {
  const { kind, clientId, privateKeyFile, certificateFile, keyId, teamId, clientSecretFile } = config;
  if (privateKeyFile) {
    if (clientSecretFile || !['apple', 'entra'].includes(kind)) deny();
    const key = createPrivateKey(privateText(privateKeyFile));
    if (kind === 'apple') {
      if (key.asymmetricKeyDetails?.namedCurve !== 'prime256v1' || !/^[A-Z\d]{10}$/.test(keyId) || !/^[A-Z\d]{10}$/.test(teamId) || certificateFile) deny();
      return async form => {
        const assertion = await new SignJWT({}).setProtectedHeader({ alg: 'ES256', kid: keyId })
          .setIssuer(teamId).setAudience(APPLE).setSubject(clientId).setIssuedAt().setExpirationTime('5m')
          .sign(key);
        form.set('client_secret', assertion);
      };
    }
    const cert = new X509Certificate(boundedFile(certificateFile, 32_768));
    if (key.asymmetricKeyType !== 'rsa' || key.asymmetricKeyDetails?.modulusLength < 2048 || !cert.checkPrivateKey(key)) deny();
    const thumbprint = digest(cert.raw).toString('base64url');
    return async (form, endpoint) => {
      const assertion = await new SignJWT({}).setProtectedHeader({ alg: 'PS256', typ: 'JWT', 'x5t#S256': thumbprint })
        .setIssuer(clientId).setSubject(clientId).setAudience(endpoint).setIssuedAt().setNotBefore(Math.floor(Date.now() / 1000))
        .setExpirationTime('5m').setJti(randomUUID()).sign(key);
      form.set('client_assertion_type', 'urn:ietf:params:oauth:client-assertion-type:jwt-bearer');
      form.set('client_assertion', assertion);
    };
  }
  if (kind === 'apple' || certificateFile || keyId || teamId) deny();
  const secret = privateText(clientSecretFile, 8192);
  if (!textValue(secret, 8192)) deny();
  return async (form, endpoint, basic) => {
    if (!basic) { form.set('client_secret', secret); return; }
    const encode = value => new URLSearchParams([['', value]]).toString().slice(1);
    return 'Basic ' + Buffer.from(encode(clientId) + ':' + encode(secret)).toString('base64');
  };
}

// `request` is a trusted adapter test seam, never a provider configuration property.
export function createSsoProvider(config, { redirectUri, request = readJson }) {
  const { kind, issuer, clientId, id, label } = config;
  secureUrl(redirectUri);
  const issuerUrl = secureUrl(issuer);
  if (!/^[a-z][a-z0-9_-]{0,31}$/.test(id) || !textValue(label, 80) || !textValue(clientId, 256)) deny();
  if (kind === 'google' && issuer !== GOOGLE || kind === 'apple' && issuer !== APPLE
      || kind === 'github' && issuer !== issuerUrl.origin) deny();
  let tenant;
  if (kind === 'entra') {
    tenant = issuerUrl.pathname.split('/')[1];
    if (!GUID.test(tenant) || issuer !== 'https://login.microsoftonline.com/' + tenant + '/v2.0') deny();
  }
  const allow = policy(config, tenant);
  let mapped;
  if (config.resourceEntitlements !== undefined) {
    const v = config.resourceEntitlements;
    if (!object(v) || Object.keys(v).some(k => !['groups','roles','organizations','teams'].includes(k))) deny();
    mapped = policy({...config, allow:v}, tenant);
    const ids = Object.values(mapped).flat();
    if (ids.length > 32 || Object.values(mapped).some(values => new Set(values).size !== values.length)) deny();
  }
  const groupClaim = config.groupClaim ?? 'groups';
  const groupPath = Array.isArray(groupClaim) ? [...groupClaim]
    : typeof groupClaim === 'string' ? groupClaim.split('.') : [];
  if (config.groupClaim !== undefined && kind !== 'oidc' || !groupPath.length || groupPath.length > 8
      || !groupPath.every(part => textValue(part, 256))) deny();
  const allowedOrigins = origins(config, issuer);
  // GitHub.com's RFC 8414 metadata distinguishes its authorization server from its account namespace.
  const githubDotCom = kind === 'github' && issuer === 'https://github.com';
  const callbackIssuer = githubDotCom ? issuer + '/login/oauth' : issuer;
  function acceptsCallbackIssuer(value) {
    if (value === undefined) return !githubDotCom;
    return value === callbackIssuer;
  }
  const ca = config.caFile ? boundedFile(config.caFile, 128 * 1024) : undefined;
  const get = (url, opts) => request(url, { ...opts, ca });
  const authenticate = clientAuth(config);
  const endpoints = cached(async () => {
    if (kind === 'github') return { authorization: issuer + '/login/oauth/authorize', token: issuer + '/login/oauth/access_token' };
    const data = await get(issuer.replace(/\/$/, '') + '/.well-known/openid-configuration');
    if (data.issuer !== issuer) deny();
    const mapped = { authorization: data.authorization_endpoint, token: data.token_endpoint, jwks: data.jwks_uri };
    if (data.end_session_endpoint !== undefined) mapped.endSession = data.end_session_endpoint;
    if (!Object.values(mapped).every(url => allowedOrigins.has(secureUrl(url).origin))) deny();
    mapped.backchannel = data.backchannel_logout_supported === true;
    const methods = data.token_endpoint_auth_methods_supported ?? ['client_secret_basic'];
    if (!Array.isArray(methods)) deny();
    mapped.basic = kind === 'oidc' && methods.includes('client_secret_basic');
    const required = kind === 'entra' && config.privateKeyFile ? 'private_key_jwt'
      : mapped.basic ? 'client_secret_basic' : 'client_secret_post';
    if (!methods.includes(required)) deny();
    if (kind !== 'apple' && data.code_challenge_methods_supported && !data.code_challenge_methods_supported.includes('S256')) deny();
    return mapped;
  });
  const keys = cached(async () => {
    const {jwks} = await endpoints();
    const doc = await get(jwks);
    if (!Array.isArray(doc.keys) || !doc.keys.length || doc.keys.length > 128) deny();
    // Microsoft publishes per-key issuers on shared sets. Match the approved tenant for each key.
    const candidates = kind === 'entra' ? doc.keys.filter(k => !k.issuer
      || k.issuer === issuer || k.issuer === 'https://login.microsoftonline.com/{tenantid}/v2.0') : doc.keys;
    return createLocalJWKSet({keys: candidates});
  });
  let nextForcedRefresh = 0;
  async function resolveKey(header, token) {
    if (!textValue(header.kid, 256)) deny();
    const resolve = await keys();
    try { return await resolve(header, token); }
    catch (error) {
      if (!(error instanceof errors.JWKSNoMatchingKey) || Date.now() < nextForcedRefresh) throw error;
      nextForcedRefresh = Date.now() + 1000;
      return (await keys(true))(header, token);
    }
  }
  const algorithms = kind === 'oidc' ? SIGNING_ALGORITHMS : ['RS256'];
  async function verifyLogoutToken(token) {
    if (!(await endpoints()).backchannel) deny();
    compactJwt(token);
    const { payload, protectedHeader } = await jwtVerify(token, resolveKey, {
      algorithms, issuer, audience: clientId, requiredClaims: ['iat','exp','jti','events'], clockTolerance: 60,
    });
    checkAudience(payload, clientId);
    const now = Date.now(), issuedAt = payload.iat * 1000;
    if (!Number.isSafeInteger(issuedAt) || issuedAt < now - TTL || issuedAt > now + 60_000
        || payload.exp * 1000 <= now || payload.exp < payload.iat || Object.hasOwn(payload, 'nonce')
        || !object(payload.events) || !Object.hasOwn(payload.events, LOGOUT_EVENT) || !object(payload.events[LOGOUT_EVENT])
        || protectedHeader.typ !== undefined && !['JWT','logout+jwt','application/logout+jwt'].includes(protectedHeader.typ)) deny();
    const proof = {issuer, client_id: clientId, jti: payload.jti, issued_at_ms: issuedAt};
    if (!textValue(proof.jti, 255) || payload.sid === undefined && payload.sub === undefined) deny();
    if (payload.sid !== undefined) {
      if (!textValue(payload.sid, 255)) deny();
      proof.sid = payload.sid;
    }
    if (payload.sub !== undefined) {
      if (!textValue(payload.sub, 255)) deny();
      proof.subject = payload.sub;
    }
    return proof;
  }
  async function endSessionUrl() {
    const {endSession} = await endpoints();
    if (!endSession) return null;
    const url = new URL(endSession);
    url.searchParams.set('client_id', clientId);
    url.searchParams.set('post_logout_redirect_uri', new URL(redirectUri).origin + '/auth/sso/signed-out');
    return url.href;
  }

  let scope = 'openid profile';
  if (kind === 'github') scope = allow.teams || allow.organizations || mapped?.teams || mapped?.organizations ? 'read:user read:org' : 'read:user';
  if (kind === 'apple') scope = '';
  if (kind === 'entra' && (allow.groups || mapped?.groups)) scope += ' https://graph.microsoft.com/User.Read';
  if (kind === 'google' && (allow.domains || allow.groups || mapped?.groups)) scope += ' email';
  if (kind === 'google' && (allow.groups || mapped?.groups)) scope += ' ' + GROUP_SCOPE;

  function binding(value) { return typeof value === 'string' && /^[\w.~-]{43,128}$/.test(value); }
  async function authorize({ state, nonce, verifier }) {
    if (!binding(state) || !binding(nonce) || !binding(verifier)) deny();
    const {authorization} = await endpoints();
    const url = new URL(authorization);
    url.searchParams.set('response_type', 'code');
    url.searchParams.set('client_id', clientId);
    url.searchParams.set('redirect_uri', redirectUri);
    url.searchParams.set('state', state);
    if (scope) url.searchParams.set('scope', scope);
    if (kind !== 'github') url.searchParams.set('nonce', nonce);
    if (kind !== 'apple') {
      url.searchParams.set('code_challenge_method', 'S256');
      url.searchParams.set('code_challenge', digest(verifier).toString('base64url'));
    } else url.searchParams.set('response_mode', 'query');
    return url.href;
  }

  // Spec 227: `trace.stage` names how far the exchange got, for the wizard's test sign-in diagnostics.
  async function exchange({ code, nonce, verifier }, trace = {}) {
    trace.stage = 'input';
    if (!textValue(code, 8192) || !binding(nonce) || !binding(verifier)) deny();
    // Spec 209 T045: one deadline for the whole login, on top of each call's own 8 s limit.
    const deadlineAt = Date.now() + LOGIN_DEADLINE_MS;
    const signal = AbortSignal.timeout(LOGIN_DEADLINE_MS);
    const lookups = new Map();   // one resolution per URL and body, shared by admission and entitlements
    async function call(url, opts = {}) {
      if (Date.now() >= deadlineAt) throw new UpstreamUnavailable();
      try { return await get(url, { ...opts, signal }); }
      catch (error) {
        if (!(error instanceof UpstreamThrottled)) throw error;
        const wait = error.retryAfter;
        if (wait === null || wait >= RETRY_WITHIN_S || Date.now() + wait * 1000 >= deadlineAt) throw error;
        await new Promise(resolve => setTimeout(resolve, wait * 1000));
        return get(url, { ...opts, signal });   // retried once
      }
    }
    trace.stage = 'discovery';
    const { token, basic } = await endpoints();
    trace.stage = 'token';
    const form = new URLSearchParams({grant_type: 'authorization_code', code, client_id: clientId, redirect_uri: redirectUri});
    if (kind !== 'apple') form.set('code_verifier', verifier);
    const authorization = await authenticate(form, token, basic);
    const headers = { 'Content-Type': 'application/x-www-form-urlencoded' };
    if (authorization) headers.Authorization = authorization;
    const tokens = await call(token, { method: 'POST', headers, body: form.toString() });
    if (tokens?.error === 'temporarily_unavailable' || tokens?.error === 'server_error') throw new UpstreamUnavailable();
    if (!object(tokens) || tokens.error) deny();
    const bearer = (url, opts = {}) => {
      if (url.startsWith('https://graph.microsoft.com/')) trace.stage = 'groups';
      if (String(tokens.token_type).toLowerCase() !== 'bearer' || !textValue(tokens.access_token, 32768)
          || !/^[A-Za-z\d._~+/=-]+$/.test(tokens.access_token)) deny();
      const key = (opts.method || 'GET') + ' ' + url + ' ' + (opts.body || '');
      if (!lookups.has(key)) {
        lookups.set(key, call(url, { ...opts, headers: { ...opts.headers, Authorization: 'Bearer ' + tokens.access_token } }));
        lookups.get(key).catch(() => {});
      }
      return lookups.get(key);
    };
    let claims;
    let issuedAtMs = Date.now();
    let validUntilMs = issuedAtMs + TTL;
    if (kind === 'github') {
      trace.stage = 'admission';
      claims = await githubIdentity(issuer, allow, bearer);
      issuedAtMs = Date.now();
      if (tokens.expires_in !== undefined) {
        if (!Number.isSafeInteger(tokens.expires_in) || tokens.expires_in <= 0) deny();
        validUntilMs = Math.min(validUntilMs, Date.now() + tokens.expires_in * 1000);
      }
    } else {
      trace.stage = 'id_token';
      compactJwt(tokens.id_token);
      const result = await jwtVerify(tokens.id_token, resolveKey, {
        algorithms,
        issuer: kind === 'google' ? [issuer, 'accounts.google.com'] : issuer, audience: clientId, clockTolerance: 30,
        requiredClaims: ['iat', 'exp', 'sub', 'nonce'], maxTokenAge: kind === 'entra' ? '10m' : '5m',
      });
      claims = result.payload;
      issuedAtMs = claims.iat * 1000;
      if (!Number.isSafeInteger(issuedAtMs)) deny();
      if (kind === 'entra') issuedAtMs = Math.min(issuedAtMs + ENTRA_IAT_BACKDATE_MS, Date.now());
      checkAudience(claims, clientId);
      if (!equal(claims.nonce, nonce) || claims.events !== undefined || claims.sid !== undefined && !textValue(claims.sid, 255)) deny();
      if (!textValue(claims.sub, 255)) deny();
      trace.stage = 'tenant';
      if (kind === 'entra' && claims.tid !== tenant) deny();
      trace.stage = 'id_token';
      if (claims.at_hash !== undefined && (!textValue(tokens.access_token, 32768)
          || !equal(claims.at_hash, digest(tokens.access_token).subarray(0,16).toString('base64url')))) deny();
      trace.stage = 'admission';
      await withSubject(claims.sub, async () => {
        if (allow.subjects && !allow.subjects.includes(claims.sub)) policyDeny();
        await admitGroups(kind, allow, claims, groupPath, bearer);
      });
      validUntilMs = Math.min(validUntilMs, claims.exp * 1000);
    }
    trace.stage = 'entitlements';
    const entitlements = mapped ? await resourceMembership(kind, mapped, claims, groupPath, bearer, issuer) : null;
    validUntilMs = Math.min(validUntilMs, issuedAtMs + TTL); // spec 209 BDR-20: freshness is bounded by the proof's issue time
    if (validUntilMs <= Date.now()) deny();
    return { issuer, client_id: clientId, issuedAtMs, ...(entitlements ? {entitlements} : {}), ...(claims.sid === undefined ? {} : {sid:claims.sid}), subject: claims.sub, displayName: textValue(claims.name, 96) ? claims.name : label, validUntilMs };
  }
  // Errors are intentionally independent of HTTP response bodies, identities and authorization codes.
  // Spec 227: only a fixed stage name is added; never a message, body or identifier.
  async function safe(action, input) {
    const trace = {};
    try { return await action(input, trace); }
    catch (error) {
      const stage = typeof trace.stage === 'string' ? trace.stage : undefined;
      if (error instanceof UpstreamUnavailable || error instanceof UpstreamThrottled) { error.stage = stage; throw error; }
      // Spec 209 FR-007: a verified person's refusal keeps only its subject; nothing else crosses.
      if (error.message === 'sso_policy_denied' && typeof error.subject === 'string' && error.subject.length <= 255)
        throw Object.assign(Error('sso_policy_denied'), {subject: error.subject, stage});
      throw Object.assign(Error('sso_provider_denied'), {stage});
    }
  }
  return Object.freeze({ id, label, issuer, client_id: clientId, acceptsCallbackIssuer,
    authorize: input => safe(authorize, input), exchange: input => safe(exchange, input),
    verifyLogoutToken: input => safe(verifyLogoutToken, input), endSessionUrl: () => safe(endSessionUrl),
  });
}

// Exposed for tests only: the real HTTPS reader, so status classification can be exercised.
export const readJsonForTest = readJson;
