import express from 'express';
import crypto from 'node:crypto';
import { mountSso } from './sso-routes.js';
import { createSsoWizard } from './sso-wizard.js';
import { WizardError } from './sso-entra-manifest.js';
import { confirmationMethod, createProtectedClient, ProtectedError, strictJson } from './protected-client.js';
import { clientAddress, createRateLimiter, retryAfterHeader } from './rate-limit.js';

const SESSION = '/api/hud/owner/session', OPERATIONS = '/api/hud/operations';
// Spec 250: contract v3 analyses for named users. Status, reconcile and revoke use OPERATIONS/:id.
export const ANALYSES = '/api/hud/analyses';
export const ANALYSIS_LIMIT_KEYS = ['inference_timeout_ms', 'tool_timeout_ms', 'max_inference_calls', 'max_tool_calls', 'max_output_bytes', 'max_input_tokens', 'max_output_tokens', 'max_wall_seconds', 'max_devices'];
export const GRANT_LIMIT_KEYS = ['max_model_calls', 'max_input_tokens', 'max_output_tokens', 'max_tool_calls', 'max_wall_seconds', 'max_output_bytes', 'max_devices'];
const ACCOUNTS = '/api/hud/owner/accounts';
export const RESOURCE_ACCESS = '/api/hud/operator/access';
const DEVICE_ACTIONS = new Set(['device_bind_ticket', 'device_list', 'device_revoke']);
// Spec 210 FR-012: administrator screens. The Border requires an identity administrator for each and
// audits refusals; break-glass actions (open recovery, restore) are deliberately absent (host CLI only).
export const ADMIN_ACTIONS = new Set(['account_links', 'identity_audit', 'retention_read', 'retention_write', 'recovery_status']);
export const PRIVATE_WORKSPACE = '/api/hud/workspace';
// Spec 227: guided Entra ID setup; identity administrators only.
export const SSO_WIZARD = '/api/hud/sso/wizard';
const token = value => typeof value === 'string' && /^[A-Za-z0-9_-]{43}$/.test(value);
const identifier = value => typeof value === 'string' && /^[A-Za-z0-9_.:-]{1,200}$/.test(value);
// Enrolled iN2N names include risk/member (unlike route operation IDs).
const memberIdentifier = value => typeof value === 'string' && value.length > 0 && value.length <= 200 && !/[\u0000-\u001f\u007f]/.test(value);
const object = value => value && typeof value === 'object' && !Array.isArray(value);
const exact = (value, keys) => object(value) && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
const positiveIntegers = (value, keys) => exact(value, keys) && keys.every(key => Number.isSafeInteger(value[key]) && value[key] > 0);
const sortedNames = (value, max) => Array.isArray(value) && value.length >= 1 && value.length <= max && value.every(identifier) && value.every((item, index) => index === 0 || value[index - 1] < item);
const uuid = value => typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value);
const task = value => typeof value === 'string' && value.length >= 1 && value.length <= 2000 && value.trim() === value && !/[\u0000-\u0008\u000b-\u001f\u007f]/.test(value);
const equal = (a, b) => typeof a === 'string' && typeof b === 'string' && a.length <= 256 && b.length <= 256 && Buffer.byteLength(a) === Buffer.byteLength(b) && crypto.timingSafeEqual(Buffer.from(a), Buffer.from(b));

export function protectedHudConfig(environment = process.env) {
  if (environment.N2N_PROTECTED_OPERATIONS !== '1') return { enabled: false, origins: [] };
  try {
    const origins = String(environment.NETCLAW_PROTECTED_HUD_ORIGINS || '').split(',').map(value => value.trim());
    if (!origins.length || origins.some(origin => {
      const url = new URL(origin);
      return origin !== url.origin || url.username || url.password || !(url.protocol === 'https:' || url.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname));
    }) || new Set(origins.map(origin => new URL(origin).protocol)).size !== 1) throw Error();
    return { enabled: true, origins, secure: origins[0].startsWith('https:') };
  } catch { return { enabled: false, origins: [] }; }
}

export function protectedDocumentHeaders(enabled) {
  return (req, res, next) => {
    if (enabled && ['/', '/index.html'].includes(new URL(req.url, 'http://localhost').pathname)) {
      res.setHeader('X-Frame-Options', 'DENY');
      res.setHeader('Content-Security-Policy', "frame-ancestors 'none'");
      res.setHeader('Cache-Control', 'no-store');
    }
    next();
  };
}

// R02's explicit protected profile has one reviewed execution surface. Missing
// owner configuration must not reopen ordinary local gateway/device routes.
export function protectedLegacyBoundary(requested) {
  return (req, res, next) => {
    if (!requested || !req.path.startsWith('/api/') || req.path === '/api/runtime') return next();
    return res.status(403).set('Cache-Control', 'no-store').json({ code: 'protected_route_required', error: 'Use the approved operation workspace.' });
  };
}

export function selectedEnvironmentFiles(installation, rootEnvironment, protectedProfile) {
  return installation.kind === 'hermes' || protectedProfile ? [installation.envPath] : [installation.envPath, rootEnvironment];
}

// Spec 209 BDR-29: without a session the Border reveals only whether named
// accounts are on (to choose the sign-in form); resource authorization and
// anything else needs the caller's own owner session cookie.
export async function identityCapabilities(client, cookie) {
  try {
    const features = await client.call('owner.features', token(cookie) ? { cookie } : {});
    return features?.named === true ? { identityAdministration: { schema: 1 },
      ...(features.resourceAuthorization === true ? {resourceAuthorization:{schema:1}} : {}) } : {};
  } catch { return {}; }
}

export function mountProtectedOperations(app, { installation, config = protectedHudConfig(), client = createProtectedClient(installation), now = Date.now } = {}) {
  const openLab = config.access?.mode === 'open-lab';
  const prepareForwarded = Symbol('prepareForwarded');
  const cookieName = `${config.secure ? '__Host-' : ''}nc_owner_${installation.installationId}`;
  const cookiePairs = req => {
    const pairs = String(req.headers.cookie || '').split(';').map(row => row.trim()).filter(Boolean);
    const names = new Set(); let selected;
    for (const pair of pairs) {
      const index = pair.indexOf('='); if (index < 1) throw new ProtectedError('invalid_session', 401);
      const key = pair.slice(0, index); if (names.has(key)) throw new ProtectedError('invalid_session', 401); names.add(key);
      if (key === cookieName) selected = pair.slice(index + 1);
    }
    return selected;
  };
  const cookie = req => { const selected = cookiePairs(req); if (!token(selected)) throw new ProtectedError('owner_session_required', 401); return selected; };
  const headerOnce = (req, name) => {
    const count = req.rawHeaders.filter((_, i) => i % 2 === 0 && req.rawHeaders[i].toLowerCase() === name.toLowerCase()).length;
    return count === 1 && typeof req.headers[name.toLowerCase()] === 'string';
  };
  const router = express.Router({ caseSensitive: config.exactRoutes === true, strict: config.exactRoutes === true });
  router.use((req, res, next) => {
    res.set({ 'Cache-Control': 'no-store', 'X-Frame-Options': 'DENY', 'Content-Security-Policy': config.contentSecurityPolicy || "frame-ancestors 'none'", 'X-Content-Type-Options': 'nosniff' });
    if (req.path === PRIVATE_WORKSPACE && (!config.privateWorkspace || openLab)) return res.status(404).json({ code: 'protected_route_unavailable' });
    if (config.access?.mode === 'named-local' && ![SESSION, ACCOUNTS, PRIVATE_WORKSPACE, RESOURCE_ACCESS, SSO_WIZARD].includes(req.path)) return res.status(404).json({ code: 'protected_route_unavailable' });
    if (openLab && [SESSION, ACCOUNTS, RESOURCE_ACCESS, SSO_WIZARD].includes(req.path)) return res.status(404).json({ code: 'protected_route_unavailable' });
    if (!config.enabled) return res.status(404).json({ code: 'protected_operations_disabled', error: 'Protected operations are unavailable.' });
    if (!headerOnce(req, 'X-NetClaw-Installation') || req.headers['x-netclaw-installation'] !== installation.installationId) return res.status(409).json({ code: 'installation_changed', error: 'Reload the selected installation.' });
    if (!config.cluster && ('x-netclaw-cluster-id' in req.headers || 'x-netclaw-cluster-generation' in req.headers)) return res.status(409).json({ code: 'cluster_changed' });
    if (config.cluster && (!headerOnce(req, 'X-NetClaw-Cluster-ID') || !headerOnce(req, 'X-NetClaw-Cluster-Generation') || req.headers['x-netclaw-cluster-id'] !== config.cluster.cluster_id || req.headers['x-netclaw-cluster-generation'] !== config.cluster.generation)) return res.status(409).json({ code: 'cluster_changed' });
    const origin = req.headers.origin;
    if (req.headers['sec-fetch-site'] === 'cross-site' || origin !== undefined && (!headerOnce(req, 'Origin') || !config.origins.includes(origin)) || !['GET', 'HEAD'].includes(req.method) && origin === undefined) return res.status(403).json({ code: 'origin_refused', error: 'The configured HUD origin is required.' });
    next();
  });
  // Spec 227: a 64 KiB manifest grows when JSON-escaped inside the request body.
  router.use(SSO_WIZARD, express.text({ type: 'application/json', limit: '160kb' }));
  router.use(express.text({ type: 'application/json', limit: '72kb' }));
  router.use((req, _res, next) => {
    try {
      if (!['GET', 'HEAD'].includes(req.method)) {
        if (!req.is('application/json') || typeof req.body !== 'string') throw new ProtectedError('invalid_json', 400);
        req.body = strictJson(req.body);
      }
      next();
    } catch (error) { next(error instanceof ProtectedError ? error : new ProtectedError('invalid_json', 400)); }
  });
  const session = async raw => {
    const value = await client.call('owner.session', { cookie: raw });
    const principal = value?.principal;
    if (value?.installation_id !== installation.installationId || !token(value.csrf_token) || value.session_hash !== crypto.createHash('sha256').update(raw).digest('hex') || !exact(principal, ['issuer', 'subject', 'display_name', 'roles']) || principal.issuer !== 'local' || !identifier(principal.subject) || typeof principal.display_name !== 'string' || principal.display_name.length > 200 || !Array.isArray(principal.roles) || principal.roles.length !== 1 || !['owner', 'operator'].includes(principal.roles[0]) || !Number.isSafeInteger(value.auth_generation) || value.auth_generation < 1 || !Number.isSafeInteger(value.expires_ms) || value.expires_ms <= now()) throw new ProtectedError('invalid_session', 401);
    if ('reference_subject' in value && value.reference_subject !== principal.subject) throw new ProtectedError('invalid_session', 401);
    return value;
  };
  let ssoRoutes;
  // Spec 209 BDR-29: the resource capability is session-scoped, so the authenticated
  // session response carries it; the public runtime probe never needs a cookie.
  const publicSession = async (value, raw) => ({ ...((await identityCapabilities(client, raw)).resourceAuthorization?.schema === 1 ? {resource_authorization:true} : {}), authenticated: true, ...(ssoRoutes?.sessionProvider(value) ? {sso_provider:ssoRoutes.sessionProvider(value).id} : {}), ...(value.reference_subject ? {reference_subject:value.reference_subject} : {}), principal: value.principal, csrf_token: value.csrf_token, expires_ms: value.expires_ms, installation_id: value.installation_id });
  const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res)).catch(next);
  const authenticate = async req => {
    const raw = cookie(req), state = await session(raw);
    if ((req.path === PRIVATE_WORKSPACE || !['GET', 'HEAD'].includes(req.method)) && (!headerOnce(req, 'X-NetClaw-CSRF') || !equal(req.headers['x-netclaw-csrf'], state.csrf_token))) throw new ProtectedError('csrf_refused', 403);
    return { raw, state, auth_context: { principal: state.principal, auth_generation: state.auth_generation, session_hash: state.session_hash } };
  };
  const noQuery = req => { if (Object.keys(req.query).length) throw new ProtectedError('invalid_argument', 400); };
  const setCookie = (res, value, expires) => res.set('Set-Cookie', `${cookieName}=${value}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${Math.max(0, Math.floor((expires - now()) / 1000))}${config.secure ? '; Secure' : ''}`);
  // Spec 209 FR-027: per username+address, per address and global buckets, with a break-glass
  // allowance for a direct request on the Border host. The Border keeps per-account lockout.
  const trustedHeader = config.trustedClientAddressHeader === true;
  const loginLimiter = config.loginLimiter || createRateLimiter({ code: 'bootstrap_rate_limited', now });
  router.post(SESSION, wrap(async (req, res) => {
    noQuery(req);
    cookiePairs(req);
    const named = exact(req.body, ['username','password']) && typeof req.body.username === 'string' && /^[a-z][a-z0-9._-]{0,63}$/.test(req.body.username) && typeof req.body.password === 'string' && req.body.password.length > 0 && req.body.password.length <= 256;
    const ticket = exact(req.body, ['ticket']) && token(req.body.ticket);
    if (!headerOnce(req, 'X-NetClaw-Owner-Bootstrap') || req.headers['x-netclaw-owner-bootstrap'] !== '1' || !(named || ticket && config.access?.mode !== 'named-local')) throw new ProtectedError('invalid_bootstrap', 400);
    const caller = clientAddress(req, { trustedHeader });
    loginLimiter.take({ ...caller, identity: named ? 'user:' + req.body.username : 'ticket' });
    const login = await client.call('owner.login', req.body);
    if (!token(login?.cookie)) throw new ProtectedError('invalid_session', 401);
    const state = await session(login.cookie); setCookie(res, login.cookie, state.expires_ms); res.json(await publicSession(state, login.cookie));
  }));
  router.get(SESSION, wrap(async (req, res) => { noQuery(req); const auth = await authenticate(req); res.json(await publicSession(auth.state, auth.raw)); }));
  router.get(ACCOUNTS, wrap(async (req, res) => {
    noQuery(req);
    const auth = await authenticate(req);
    const directory = await client.call('owner.accounts', { cookie: auth.raw });
    const current = await session(auth.raw);
    if (!current.principal.roles.includes('owner')) throw new ProtectedError('administrator_required', 403);
    if (!exact(directory, ['accounts']) || !Array.isArray(directory.accounts) || directory.accounts.length > 256 ||
        !directory.accounts.every(row => exact(row, ['name', 'subject', 'display_name', 'admin', 'disabled']) &&
          typeof row.name === 'string' && /^[a-z][a-z0-9._-]{0,63}$/.test(row.name) && identifier(row.subject) &&
          typeof row.display_name === 'string' && typeof row.admin === 'boolean' && typeof row.disabled === 'boolean')) {
      throw new ProtectedError('account_directory_unavailable', 503);
    }
    res.json(directory);
  }));
  router.post(RESOURCE_ACCESS, wrap(async (req, res) => {
    noQuery(req);
    if (req.url !== RESOURCE_ACCESS || openLab) throw new ProtectedError('protected_route_unavailable', 404);
    const auth = await authenticate(req);
    if (!object(req.body) || typeof req.body.action !== 'string' || !confirmationMethod(req.body)) throw new ProtectedError('invalid_access_request', 400);
    // Spec 209 FR-003: phone binding needs named accounts only, not an R17 resource policy.
    const capabilities = await identityCapabilities(client, auth.raw);
    const admin = ADMIN_ACTIONS.has(req.body.action);
    if (!(DEVICE_ACTIONS.has(req.body.action) || admin ? capabilities.identityAdministration : capabilities.resourceAuthorization)) throw new ProtectedError('protected_route_unavailable', 404);
    const result = await client.call(admin ? 'owner.admin' : 'owner.access', {cookie:auth.raw, csrf_token:auth.state.csrf_token, request:req.body});
    res.json(result);
  }));
  // Spec 227: the wizard needs a named Border, an identity administrator and that session's CSRF.
  const wizard = !openLab && config.secure === true && typeof installation.home === 'string'
    ? createSsoWizard({ installation, sso: config.sso, origin: config.origins[0], cluster: config.cluster, ...(config.ssoWizardRequest ? { request: config.ssoWizardRequest } : {}), ...(config.ssoWizardAudit ? { audit: config.ssoWizardAudit } : {}) })
    : null;
  router.post(SSO_WIZARD, wrap(async (req, res) => {
    noQuery(req);
    if (req.url !== SSO_WIZARD || !wizard) throw new ProtectedError('protected_route_unavailable', 404);
    const auth = await authenticate(req);
    if (!(await identityCapabilities(client, auth.raw)).identityAdministration) throw new ProtectedError('protected_route_unavailable', 404);
    if (!auth.state.principal.roles.includes('owner')) throw new ProtectedError('administrator_required', 403);
    try {
      res.json(await wizard.handle(req.body, { actor: auth.state.principal.subject,
        startTest: ssoRoutes ? (provider, meta) => ssoRoutes.startWizardTest(req, res, provider, meta) : null }));
    } catch (error) {
      if (!(error instanceof WizardError)) throw error;
      res.status(error.status).json({ code: error.code, ...error.extra });
    }
  }));
  router.post(ACCOUNTS, wrap(async (req, res) => {
    noQuery(req);
    const auth = await authenticate(req);
    const result = await client.call('owner.manage', { cookie: auth.raw, csrf_token: auth.state.csrf_token, change: req.body });
    if (result?.updated !== true) throw new ProtectedError('account_change_unconfirmed', 503);
    res.json({ updated: true });
  }));
  const privateWork = wrap(async (req, res) => {
    noQuery(req);
    if (req.url !== PRIVATE_WORKSPACE || !(await identityCapabilities(client)).identityAdministration)
      throw new ProtectedError('workspace_identity_required', 403);
    const auth = await authenticate(req);
    const workspace = config.privateWorkspace.select(auth.state.principal.subject);
    const binding = await client.call('owner.workspace_placement', {cookie:auth.raw, placement:workspace.placementDigest});
    if (!workspace.placementDigest || binding?.placement !== workspace.placementDigest) throw new ProtectedError('workspace_residency_refused',403);
    const authorize = async () => {
      const state = await session(auth.raw);
      if (state.principal.subject !== auth.state.principal.subject || state.auth_generation !== auth.state.auth_generation ||
          !equal(state.csrf_token, auth.state.csrf_token)) throw new ProtectedError('workspace_identity_changed', 401);
    };
    authorize.team = request => client.call('owner.team_knowledge', {cookie:auth.raw,csrf_token:auth.state.csrf_token,request});
    const result = await workspace.request(auth.state.principal.subject, req.method === 'GET' ? undefined : req.body, authorize);
    await authorize();
    res.json(result);
  });
  router.get(PRIVATE_WORKSPACE, privateWork);
  router.post(PRIVATE_WORKSPACE, privateWork);
  router.delete(SESSION, wrap(async (req, res) => {
    noQuery(req); if (!exact(req.body, [])) throw new ProtectedError('invalid_argument', 400);
    const auth = await authenticate(req); await client.call('owner.logout', { cookie: auth.raw, csrf_token: auth.state.csrf_token });
    setCookie(res, '', 0);
    let continuation = {};
    if (ssoRoutes && headerOnce(req,'X-NetClaw-Provider-Logout-Option') && req.get('X-NetClaw-Provider-Logout-Option')==='1') {
      try { continuation = await ssoRoutes.logoutContinuation(req,res,auth.state); }
      catch { /* Local logout is already committed. */ }
    }
    res.json({ authenticated: false, ...continuation });
  }));
  const operation = (method, parameters) => wrap(async (req, res) => {
    if (config.cluster && method.startsWith('combined_')) throw new ProtectedError('cluster_combined_unavailable', 403);
    const params = parameters(req), auth = openLab ? { auth_context: { access_mode: 'open-lab', installation_id: installation.installationId, ...(config.cluster ? { cluster_id: config.cluster.cluster_id, generation: config.cluster.generation } : {}) } } : await authenticate(req);
    // Once the bridge is called, even an error may follow durable admission.
    // Only this process's refusal before that boundary permits draft discard.
    if (['prepare', 'combined_prepare', 'analysis_prepare'].includes(method)) req[prepareForwarded] = true;
    const result = await client.call(method, { ...params, auth_context: auth.auth_context });
    if (!openLab) await session(auth.raw); // Revoked/expired sessions cannot receive late private output.
    res.json(result);
  });
  if (config.cluster) router.get('/api/hud/cluster', operation('cluster.info', req => { noQuery(req); return {}; }));
  router.get(`${OPERATIONS}/catalog`, operation('catalog', req => { noQuery(req); return {}; }));
  router.post(`${OPERATIONS}/combined`, operation('combined_prepare', req => {
    noQuery(req); const body = req.body;
    if (!exact(body, ['client_nonce', 'children']) || !identifier(body.client_nonce) || !Array.isArray(body.children) || body.children.length !== 2 || body.children.some((child, index) => !exact(child, ['family', 'member_id', 'profile_revision', 'cidr']) || child.family !== [4, 6][index] || !memberIdentifier(child.member_id) || !identifier(child.profile_revision) || typeof child.cidr !== 'string' || child.cidr.length > 100)) throw new ProtectedError('invalid_argument', 400);
    return body;
  }));
  router.get(`${OPERATIONS}/combined`, operation('combined_status', req => {
    if (!exact(req.query, ['client_nonce']) || !identifier(req.query.client_nonce)) throw new ProtectedError('invalid_argument', 400);
    return { client_nonce: req.query.client_nonce };
  }));
  const parentId = req => { noQuery(req); if (!identifier(req.params.parent)) throw new ProtectedError('invalid_argument', 400); return { parent_id: req.params.parent }; };
  router.get(`${OPERATIONS}/combined/:parent`, operation('combined_status', parentId));
  router.post(`${OPERATIONS}/combined/:parent/cancel`, operation('combined_cancel', req => {
    const params = parentId(req); if (!exact(req.body, [])) throw new ProtectedError('invalid_argument', 400); return params;
  }));
  router.post(OPERATIONS, operation('prepare', req => {
    noQuery(req);
    const body = req.body;
    if (!exact(body, ['client_nonce', 'catalog_revision', 'member_id', 'model_profile_id', 'tool', 'arguments']) || !['client_nonce', 'model_profile_id', 'tool'].every(key => identifier(body[key])) || !memberIdentifier(body.member_id) || !(identifier(body.catalog_revision) || Number.isSafeInteger(body.catalog_revision)) || !object(body.arguments) || Buffer.byteLength(JSON.stringify(body.arguments)) > 65536) throw new ProtectedError('invalid_argument', 400);
    return body;
  }));
  router.get(OPERATIONS, operation('status', req => {
    if (!exact(req.query, ['client_nonce']) || !identifier(req.query.client_nonce)) throw new ProtectedError('invalid_argument', 400);
    return { client_nonce: req.query.client_nonce };
  }));
  const operationId = req => { noQuery(req); if (!identifier(req.params.id)) throw new ProtectedError('invalid_argument', 400); return { operation_id: req.params.id }; };
  router.get(`${OPERATIONS}/:id`, operation('status', operationId));
  router.post(`${OPERATIONS}/:id/decision`, operation('decision', req => {
    const id = operationId(req), body = req.body;
    // Spec 209 FR-034: optional client-asserted confirmation method, audited by the Border, never authorization.
    if (!exact(body, ['revision', 'review_digest', 'decision', ...(object(body) && Object.hasOwn(body, 'confirmation_method') ? ['confirmation_method'] : [])]) || !confirmationMethod(body) || !Number.isSafeInteger(body.revision) || body.revision < 0 || !/^[a-f0-9]{64}$/.test(body.review_digest) || !['approve', 'deny'].includes(body.decision)) throw new ProtectedError('invalid_argument', 400);
    return { ...id, ...body };
  }));
  for (const method of ['reconcile', 'revoke']) router.post(`${OPERATIONS}/:id/${method}`, operation(method, req => {
    const id = operationId(req); if (!exact(req.body, [])) throw new ProtectedError('invalid_argument', 400); return id;
  }));
  // Spec 250: analyses. The Border decides who may do what (owner-only grants, grantee-only use); this
  // layer only refuses malformed input before the bridge, and never holds authority.
  router.get(`${ANALYSES}/grants`, operation('analysis_grants', req => { noQuery(req); return {}; }));
  router.post(`${ANALYSES}/grants`, operation('analysis_grant', req => {
    noQuery(req); const body = req.body;
    if (!exact(body, ['grantee_subject', 'member_id', 'tools', 'resources', 'limits', 'ttl_ms']) || !uuid(body.grantee_subject) || !memberIdentifier(body.member_id) || !sortedNames(body.tools, 4) || !sortedNames(body.resources, 256) || !positiveIntegers(body.limits, GRANT_LIMIT_KEYS) || !Number.isSafeInteger(body.ttl_ms) || body.ttl_ms <= 0) throw new ProtectedError('invalid_argument', 400);
    return body;
  }));
  // Spec 252 (AC13): the owner changes a grant's context; analyses approved under the old one stop.
  router.post(`${ANALYSES}/grants/:grant/amend`, operation('analysis_amend_grant', req => {
    noQuery(req); const body = req.body;
    if (!uuid(req.params.grant) || !exact(body, ['member_id', 'tools', 'resources', 'limits']) || !memberIdentifier(body.member_id) || !sortedNames(body.tools, 4) || !sortedNames(body.resources, 256) || !positiveIntegers(body.limits, GRANT_LIMIT_KEYS)) throw new ProtectedError('invalid_argument', 400);
    return { grant_id: req.params.grant, ...body };
  }));
  router.post(`${ANALYSES}/grants/:grant/revoke`, operation('analysis_revoke_grant', req => {
    noQuery(req); if (!uuid(req.params.grant) || !exact(req.body, [])) throw new ProtectedError('invalid_argument', 400);
    return { grant_id: req.params.grant };
  }));
  router.get(`${ANALYSES}/catalog`, operation('analysis_catalog', req => {
    if (!exact(req.query, ['member_id']) || !memberIdentifier(req.query.member_id)) throw new ProtectedError('invalid_argument', 400);
    return { member_id: req.query.member_id };
  }));
  router.post(ANALYSES, operation('analysis_prepare', req => {
    noQuery(req); const body = req.body;
    if (!exact(body, ['client_nonce', 'grant_id', 'member_id', 'model_profile_id', 'task', 'tools', 'resources', 'limits']) || !identifier(body.client_nonce) || !uuid(body.grant_id) || !memberIdentifier(body.member_id) || !identifier(body.model_profile_id) || !task(body.task) || !sortedNames(body.tools, 4) || !sortedNames(body.resources, 256) || !positiveIntegers(body.limits, ANALYSIS_LIMIT_KEYS)) throw new ProtectedError('invalid_argument', 400);
    return body;
  }));
  router.post(`${ANALYSES}/:id/decision`, operation('analysis_decision', req => {
    noQuery(req); const body = req.body;
    if (!uuid(req.params.id) || !exact(body, ['revision', 'review_digest', 'decision']) || !Number.isSafeInteger(body.revision) || body.revision < 0 || !/^[a-f0-9]{64}$/.test(body.review_digest) || !['approve', 'deny'].includes(body.decision)) throw new ProtectedError('invalid_argument', 400);
    return { operation_id: req.params.id, ...body };
  }));
  router.use((_req, res) => res.status(404).json({ code: 'protected_route_unavailable', error: 'The protected route is unavailable.' }));
  router.use((error, req, res, _next) => {
    const status = error?.type === 'entity.too.large' ? 413 : error instanceof ProtectedError ? error.status : 503;
    const code = error?.type === 'entity.too.large' ? 'payload_too_large' : error instanceof ProtectedError ? error.code : 'protected_operations_unavailable';
    retryAfterHeader(res, error);
    const notSubmitted = req.method === 'POST' && [OPERATIONS, `${OPERATIONS}/combined`, ANALYSES].includes(req.path) && !req[prepareForwarded];
    res.status(status).json({ code, ...(notSubmitted || req.path === PRIVATE_WORKSPACE && error instanceof ProtectedError && error.admission === 'not_submitted' ? { admission: 'not_submitted' } : {}), error: status === 401 ? 'Owner session expired or is unavailable. Sign in again.' : status === 503 ? 'Status is unavailable. The operation may have been accepted; check the same operation before continuing.' : 'The protected request was refused.' });
  });
  // Must precede express.json and the legacy conversation cookie rewrite.
  app.use((req, res, next) => ['/api/hud/cluster', SESSION, ACCOUNTS, OPERATIONS, PRIVATE_WORKSPACE, RESOURCE_ACCESS, SSO_WIZARD, ANALYSES].includes(req.path) || req.path.startsWith(OPERATIONS + '/') || req.path.startsWith(ANALYSES + '/') ? router(req, res, next) : next());
  if (config.enabled && config.secure && config.sso && !openLab) {
    ssoRoutes = mountSso(app,{sso:config.sso,origin:config.origins[0],installation,cluster:config.cluster,
      client,namedAvailable:async()=>Boolean((await identityCapabilities(client)).identityAdministration),
      session,authenticate,setCookie,publicSession,headerOnce,trustedHeader,limiter:config.ssoLimiter});
  }
  const ownerCookie = req => { try { const value = cookiePairs(req); return token(value) ? value : undefined; } catch { return undefined; } };
  return { enabled: config.enabled, cookieName, ownerCookie, identityCapabilities: req => identityCapabilities(client, req ? ownerCookie(req) : undefined) };
}
