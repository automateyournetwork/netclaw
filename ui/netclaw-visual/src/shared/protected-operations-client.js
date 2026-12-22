import { clusterCanAdmit, clusterCanDecide, clusterErrorMessage, clusterReviewMatches, clusterAudience, verifyFederatedOperation } from './cluster-binding.js';
import { validOperationReference, cleanOperationReference, mergeOperationReference } from './protected-operation-references.js';
/** Session authority remains in memory; browser persistence holds identifiers only. */
export function isOpenLabAccess(access) {
  const p = access?.principal;
  return access?.mode === 'open-lab' && Object.keys(access).sort().join() === 'mode,principal'
    && p && Object.keys(p).sort().join() === 'display_name,issuer,roles,subject'
    && p.issuer === 'open-lab' && p.display_name === 'Unauthenticated lab operator'
    && /^[a-f0-9]{8}-[a-f0-9]{4}-5[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(p.subject)
    && Array.isArray(p.roles) && p.roles.length === 1 && p.roles[0] === 'lab-operator';
}
// Spec 210 FR-012. Break-glass actions are deliberately absent: they stay on the Border host CLI.
export const ADMIN_ACTIONS = Object.freeze(['account_links', 'identity_audit', 'retention_read', 'retention_write', 'recovery_status']);

export function createProtectedOperationsApi(installationId, onSessionLost = () => {}, access, initialCluster, resourceAuthorization = false) {
  let cluster = initialCluster;
  if (access !== undefined && !isOpenLabAccess(access)) throw Error('Unsupported protected access mode.');
  const openLab = isOpenLabAccess(access);
  let csrf = null, sessionPrincipal = null, epoch = 0;
  const identityRoutes = ['/api/hud/owner/session', '/api/hud/owner/accounts', '/api/hud/sso/providers', '/api/hud/sso/start', '/api/hud/sso/link', '/api/hud/sso/wizard'];
  const request = async (path, method = 'GET', body, bootstrap = false, adminCall = false) => {
    const resource = path === '/api/hud/operator/access';
    const workspace = path === '/api/hud/workspace', started = epoch, bound = csrf;
    if (resource && !adminCall && (!resourceAuthorization || openLab || !bound || sessionPrincipal?.issuer !== 'local')) throw Error('Named resource authorization is unavailable.');
    // Spec 210 FR-012: administrator screens need named accounts, not an R17 resource policy.
    if (adminCall && (openLab || !bound || sessionPrincipal?.issuer !== 'local')) throw Error('Sign in as an identity administrator.');
    if (workspace && (openLab || !bound || sessionPrincipal?.issuer !== 'local')) throw Error('Sign in to your private workspace.');
    const headers = { 'X-NetClaw-Installation': installationId, ...(cluster ? { 'X-NetClaw-Cluster-ID': cluster.cluster_id, 'X-NetClaw-Cluster-Generation': cluster.generation } : {}) };
    if (cluster?.manifest?.manifest?.identity_policy === 'named-local-v1' && !workspace && !resource && !identityRoutes.includes(path)) throw Error('This group connection supports account access only.');
    if (cluster && !workspace && !resource && !identityRoutes.includes(path) && method !== 'GET' && !path.endsWith('/reconcile') && !clusterCanAdmit(cluster)) throw Object.assign(Error(clusterErrorMessage('no_quorum')), { code: 'no_quorum' });
    if (cluster && path.includes('/combined')) throw Error('Combined execution is unavailable for this cluster.');
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (openLab && path === '/api/hud/owner/session') throw Error('Owner sessions are unavailable in this open lab.');
    if (path === '/api/hud/owner/session' && method === 'DELETE') headers['X-NetClaw-Provider-Logout-Option'] = '1';
    if (bootstrap) headers['X-NetClaw-Owner-Bootstrap'] = '1';
    else if (!openLab && (workspace || method !== 'GET')) headers['X-NetClaw-CSRF'] = csrf || '';
    let response, value;
    try {
      response = await fetch(path, { method, headers, credentials: openLab ? 'omit' : 'same-origin', cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(resource && ['reachability','baseline'].includes(body?.action) ? 135000 : 35000), ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
      value = await response.json();
    } catch {
      throw Object.assign(Error('The response was not confirmed. Check this operation’s status; nothing was resent.'), { uncertain: true });
    }
    if ((workspace || resource) && (started !== epoch || csrf !== bound)) throw Error('Workspace session changed.');
    if (!response.ok) {
      if ((workspace || resource) && response.status === 403 && value.code === 'csrf_refused') { epoch++; csrf = null; sessionPrincipal = null; onSessionLost(); }
      if (response.status === 401 || response.status === 409 && value.code === 'installation_changed') { csrf = null; sessionPrincipal = null; onSessionLost(); }
      const prepareNotSubmitted = ['/api/hud/operations', '/api/hud/operations/combined', '/api/hud/analyses'].includes(path) && method === 'POST' && value.admission === 'not_submitted';
      const message = (workspace && value.code === 'workspace_revision_changed' ? 'This item has changed. Reopen it before editing again.' : null) || clusterErrorMessage(value.code) || (prepareNotSubmitted ? 'The review was rejected before submission. Nothing was executed.' : response.status === 401 && !openLab ? 'Your owner session expired. Sign in again to recover this operation.' : response.status === 403 ? 'The request was refused. Check the configured HUD origin and access mode.' : response.status === 404 ? 'No owned operation was found. Nothing was resent.' : response.status === 429 ? 'Too many sign-in attempts. Wait one minute before trying again.' : 'The request was not confirmed. Check the same operation’s status before continuing.');
      throw Object.assign(Error(message), { ...(path === '/api/hud/sso/wizard' ? { details: value } : {}), status: response.status, code: value.code, workspaceNotSubmitted:workspace && value.admission === 'not_submitted', uncertain: response.status >= 500, prepareNotSubmitted });
    }
    if(value?.remote)await verifyFederatedOperation(cluster,value,access?.principal);
    return value;
  };
  const retainSession = value => {
    if (value?.authenticated !== true || value.installation_id !== installationId || typeof value.csrf_token !== 'string') throw Error('The selected owner session is unavailable.');
    csrf = value.csrf_token; sessionPrincipal = value.principal;
    const { csrf_token: _private, ...publicState } = value;
    return publicState;
  };
  return {
    access: (subject, command) => {
      if (!csrf || sessionPrincipal?.subject !== subject) throw Error('Border session changed.');
      return request('/api/hud/operator/access', 'POST', command);
    },
    admin: (subject, command) => {
      if (!csrf || sessionPrincipal?.subject !== subject) throw Error('Border session changed.');
      if (!ADMIN_ACTIONS.includes(command?.action)) throw Error('Unknown administrator action.');
      return request('/api/hud/operator/access', 'POST', command, false, true);
    },
    // Spec 227: the Entra single sign-on wizard (identity administrators only; the Border checks again).
    ssoWizard: (subject, command) => {
      if (!csrf || sessionPrincipal?.subject !== subject) throw Error('Border session changed.');
      return request('/api/hud/sso/wizard', 'POST', command, false, true);
    },
    workspace: (subject, command) => {
      if (!csrf || sessionPrincipal?.subject !== subject) throw Error('Workspace session changed.');
      return request('/api/hud/workspace', command ? 'POST' : 'GET', command);
    },
    ssoProviders: async () => {
      if (openLab) throw Error('This Border does not use SSO.');
      const { providers } = await request('/api/hud/sso/providers');
      if (!Array.isArray(providers) || providers.length > 64 || providers.some(p => !p || typeof p.id !== 'string' || !/^[A-Za-z0-9_.-]{1,64}$/.test(p.id) || typeof p.label !== 'string' || !p.label.trim() || p.label.length > 128)) throw Error('Invalid Border provider list.');
      return providers;
    },
    ssoStart: async (provider, renew = false) => {
      if (openLab) throw Error('This Border does not use SSO.');
      const started = epoch;
      const { authorizationUrl } = await request('/api/hud/sso/start', 'POST', renew ? { provider, renew: true } : { provider }, !renew);
      const destination = new URL(authorizationUrl);
      if (epoch !== started || destination.protocol !== 'https:' || destination.origin !== window.location.origin || destination.username || destination.password || destination.hash) throw Error('Invalid Border sign-in destination.');
      return destination.href;
    },
    accounts: () => request('/api/hud/owner/accounts'),
    changeAccount: change => request(['link','unlink'].includes(change.action) ? '/api/hud/sso/link' : '/api/hud/owner/accounts', 'POST', change),
    get clusterBinding() { return cluster; },
    get referenceAudience() { return cluster ? clusterAudience(cluster, access?.principal || sessionPrincipal) : installationId; },
    setCluster(value) { if (!cluster || value.cluster_id !== cluster.cluster_id || value.generation !== cluster.generation || value.anchor_key_id !== cluster.anchor_key_id || value.manifest_revision < cluster.manifest_revision) throw Error('Cluster identity changed.'); cluster = value; },
    cluster: () => request('/api/hud/cluster'),
    reviewMatches: review => cluster ? clusterReviewMatches(cluster, review, access?.principal || sessionPrincipal) : review?.border?.installation_id === installationId,
    canDecide: operation => clusterCanDecide(cluster, operation),
    inspect: async () => retainSession(await request('/api/hud/owner/session')),
    loginNamed: async (username, password) => retainSession(await request('/api/hud/owner/session', 'POST', { username, password }, true)),
    login: async ticket => retainSession(await request('/api/hud/owner/session', 'POST', { ticket }, true)),
    logout: async () => { try { return await request('/api/hud/owner/session', 'DELETE', {}); } finally { epoch++; csrf = null; sessionPrincipal = null; onSessionLost(); } },
    forget: () => { epoch++; csrf = null; sessionPrincipal = null; },
    catalog: () => request('/api/hud/operations/catalog'),
    prepareCombined: body => request('/api/hud/operations/combined', 'POST', body),
    combinedStatus: ref => request(ref.parent_id ? '/api/hud/operations/combined/' + encodeURIComponent(ref.parent_id) : '/api/hud/operations/combined?client_nonce=' + encodeURIComponent(ref.client_nonce)),
    cancelCombined: id => request('/api/hud/operations/combined/' + encodeURIComponent(id) + '/cancel', 'POST', {}),
    prepare: body => request('/api/hud/operations', 'POST', body),
    status: record => request(record.operation_id ? '/api/hud/operations/' + encodeURIComponent(record.operation_id) : '/api/hud/operations?client_nonce=' + encodeURIComponent(record.client_nonce)),
    decision: (id, body) => request('/api/hud/operations/' + encodeURIComponent(id) + '/decision', 'POST', body),
    reconcile: id => request('/api/hud/operations/' + encodeURIComponent(id) + '/reconcile', 'POST', {}),
    revoke: id => request('/api/hud/operations/' + encodeURIComponent(id) + '/revoke', 'POST', {}),
    // Spec 250: contract v3 analyses for named users. Status, reconcile and revoke use the routes above.
    analysisGrants: () => request('/api/hud/analyses/grants'),
    analysisGrant: body => request('/api/hud/analyses/grants', 'POST', body),
    analysisAmendGrant: (id, body) => request('/api/hud/analyses/grants/' + encodeURIComponent(id) + '/amend', 'POST', body),
    analysisRevokeGrant: id => request('/api/hud/analyses/grants/' + encodeURIComponent(id) + '/revoke', 'POST', {}),
    analysisCatalog: memberId => request('/api/hud/analyses/catalog?member_id=' + encodeURIComponent(memberId)),
    analysisPrepare: body => request('/api/hud/analyses', 'POST', body),
    analysisDecision: (id, body) => request('/api/hud/analyses/' + encodeURIComponent(id) + '/decision', 'POST', body),
  };
}

/** Spec 250: identifiers of one user's analyses (several conversations). Never reviews or results. */
export function analysisReferences(audience, subject, storage = globalThis.sessionStorage) {
  const key = `netclaw.analyses.${audience}.${subject}`;
  const valid = row => row && typeof row.client_nonce === 'string' && /^[A-Za-z0-9_.:-]{1,200}$/.test(row.client_nonce)
    && (row.operation_id === undefined || /^[0-9a-f-]{36}$/.test(row.operation_id)) && typeof row.label === 'string' && row.label.length <= 80;
  return {
    list() { const raw = storage.getItem(key); if (raw === null) return []; const value = JSON.parse(raw); if (!Array.isArray(value) || !value.every(valid)) throw Error('Retained analysis identities are invalid.'); return value; },
    upsert(row) { if (!valid(row)) throw Error('Invalid analysis identity.'); const rows = this.list().filter(item => item.client_nonce !== row.client_nonce); rows.unshift(row); storage.setItem(key, JSON.stringify(rows.slice(0, 50))); },
    remove(nonce) { storage.setItem(key, JSON.stringify(this.list().filter(item => item.client_nonce !== nonce))); },
  };
}

export function operationReference(installationId, storage = globalThis.sessionStorage) {
  const key = `netclaw.protected.${installationId}.operation`;
  return {
    read() {
      const raw = storage.getItem(key); if (raw === null) return null;
      const value = JSON.parse(raw);
      if (!validOperationReference(value)) throw Error('Retained operation identity is invalid. Preserve it for recovery.');
      return value;
    },
    write(value) {
      const next = mergeOperationReference(this.read(), value);
      storage.setItem(key, JSON.stringify(cleanOperationReference(next)));
    },
    markSent(ref, action) {
      const row = this.read();
      if (!['decision', 'revoke'].includes(action) || !row?.operation_id || row.operation_id !== ref.operation_id || row.client_nonce !== ref.client_nonce || row[action + '_sent']) throw Error('This action was already sent or is unavailable. Recover the same operation.');
      this.write({ ...row, [action + '_sent']: true }); return this.read();
    },
    clear() { storage.removeItem(key); },
  };
}
