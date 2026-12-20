import path from 'node:path';
import http from 'node:http';
import crypto from 'node:crypto';
import express from 'express';
import { verifyClusterDescriptor } from '../shared/cluster-binding.js';
import { boundedFile, noSymlink, loadProtectedAssets } from './protected-assets.js';
import { strictJson, readProtectedDescriptor, createProtectedClient, ProtectedError } from './protected-client.js';
import { identityCapabilities, mountProtectedOperations, PRIVATE_WORKSPACE, RESOURCE_ACCESS, SSO_WIZARD } from './protected-operations.js';
import { mountMobileEnrollment, createLocalEnrollmentClient } from './mobile-enrollment.js';
import { daemonFetcher, daemonKeySource } from './runtime/daemon-key.js';
import { readCloudFederationConfig, ordinaryFederationCapability } from './cloud-federation.js';
import { readRemoteHudConfig, remoteHudRoute, createRemoteHud } from './remote-hud.js';

import { readSsoConfig } from './sso-store.js';
import { ssoApiRoute, ssoCanonicalRoute } from './sso-routes.js';
import { workspaceAuditProjector } from './workspace-audit.js';
import { createTeamKnowledge } from './team-knowledge.js';
import { localEncoder } from './team-embedding.js';
import { createPrivateWorkspace } from './private-workspace.js';
import { readRetention, purgeRetention, readExportWatermark, retentionCutoffs } from './retention-config.js';
import { readWorkspaceCohort } from './workspace-cohort.js';
import { readWorkspaceRuntime } from './workspace-runtime.js';

import { requireHumanEntry } from '../../../../scripts/lib/human-entry.mjs';
const LOOPBACK = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1']);
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.woff': 'font/woff', '.woff2': 'font/woff2' };
export const PROTECTED_CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; frame-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'";
const exact = (v, keys) => v && typeof v === 'object' && !Array.isArray(v) && Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v, k));
export function openLabAccess(installationId) {
  // UUIDv5 with the installation UUID as namespace: stable audit attribution,
  // not a login, credential or assertion about the person using this lab.
  const bytes = crypto.createHash('sha1').update(Buffer.from(installationId.replaceAll('-', ''), 'hex')).update('netclaw.open-lab.operator').digest().subarray(0, 16);
  bytes[6] = (bytes[6] & 0x0f) | 0x50; bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = bytes.toString('hex'), subject = [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-');
  return { mode: 'open-lab', principal: { issuer: 'open-lab', subject, display_name: 'Unauthenticated lab operator', roles: ['lab-operator'] } };
}
const privateJson = target => strictJson(boundedFile(target, 65536, true).toString('utf8'));
export function readProtectedServerConfig(file) {
  const config = privateJson(file);
  if (config.mode === 'ordinary-federation') {
    const ordinary = readCloudFederationConfig(config);
    requireHumanEntry(config.home);
    return { ...ordinary, access: openLabAccess(config.installationId) };
  }
  if (!exact(config, ['schemaVersion', 'installationId', 'home', 'kind', 'origin', 'host', 'port', 'dist', 'manifest', 'manifestSha256', ...('access' in config ? ['access'] : []), ...('sso' in config ? ['sso'] : []), ...('workspace' in config ? ['workspace'] : []), ...('privateWorkspace' in config ? ['privateWorkspace'] : []), ...('teamKnowledge' in config ? ['teamKnowledge'] : []), ...('memoryRetentionDays' in config ? ['memoryRetentionDays'] : []), ...('trustedClientAddressHeader' in config ? ['trustedClientAddressHeader'] : [])]) || config.schemaVersion !== 1 || !['openclaw', 'hermes'].includes(config.kind) || config.host !== '127.0.0.1' || !Number.isSafeInteger(config.port) || config.port < 1 || config.port > 65535 || !/^[a-f0-9-]{36}$/.test(config.installationId)) throw Error('invalid_configuration');
  // Spec 209 FR-005: open-lab may carry the explicit read-only execution opt-in; nothing else may.
  if ('access' in config && !(exact(config.access, ['mode']) && ['open-lab','named-local'].includes(config.access.mode) ||
      exact(config.access, ['mode', 'protected_execution']) && config.access.mode === 'open-lab' && config.access.protected_execution === 'read-only')) throw Error('invalid_access');
  // Open-lab is exclusive with SSO, private workspaces, team knowledge and any owner identity store.
  if (config.access?.mode === 'open-lab' && ('sso' in config || 'privateWorkspace' in config || 'teamKnowledge' in config ||
      fs.existsSync(path.join(config.home, 'netclaw-federation/protected-owner.sqlite')))) throw Error('open_lab_conflict');
  const origin = new URL(config.origin);
  if (origin.protocol !== 'https:' || origin.origin !== config.origin || origin.username || origin.password) throw Error('invalid_origin');
  noSymlink(config.home);
  const home = fs.lstatSync(config.home);
  if (!home.isDirectory() || home.uid !== process.getuid() || (home.mode & 0o777) !== 0o700) throw Error('invalid_home');
  const identity = privateJson(path.join(config.home, 'netclaw-hud/installation.json'));
  const profile = privateJson(path.join(config.home, 'netclaw-federation/protected-profile.json'));
  if (!exact(identity, ['schemaVersion', 'installationId']) || identity.schemaVersion !== 1 || identity.installationId !== config.installationId || !exact(profile, ['schemaVersion', 'role', 'identity', ...('access' in profile ? ['access'] : []), ...(profile.schemaVersion === 2 ? ['ha'] : [])]) || ![1, 2].includes(profile.schemaVersion) || profile.role !== 'border' || profile.identity?.installation_id !== config.installationId) throw Error('invalid_installation');
  requireHumanEntry(config.home);
  if (JSON.stringify(profile.access) !== JSON.stringify(config.access)) throw Error('access_mismatch');
  let cluster;
  const named = config.access?.mode === 'named-local';
  if (named && profile.schemaVersion !== 2) throw Error('invalid_cluster_configuration');
  if (profile.schemaVersion === 2) {
    if (!['open-lab','named-local'].includes(config.access?.mode) || !exact(profile.ha, ['config_file', 'config_sha256'])) throw Error('invalid_cluster_configuration');
    const raw = boundedFile(profile.ha.config_file, 128 * 1024, true);
    if (crypto.createHash('sha256').update(raw).digest('hex') !== profile.ha.config_sha256) throw Error('cluster_configuration_changed');
    const configured = strictJson(raw.toString('utf8')), marker = privateJson(path.join(config.home, 'netclaw-federation/ha-required.json'));
    if (!exact(marker, ['schema_version', 'cluster_id', 'generation']) || marker.schema_version !== 1 || !/^[a-f0-9-]{36}$/.test(marker.cluster_id) || !/^[a-f0-9-]{36}$/.test(marker.generation) || !/^[a-f0-9]{64}$/.test(configured.anchor_key_id)) throw Error('invalid_cluster_marker');
    const envelope = strictJson(boundedFile(configured.manifest_file, 128 * 1024, true).toString('utf8'));
    if (envelope.manifest?.identity_policy !== (named ? 'named-local-v1' : undefined)) throw Error('cluster_access_changed');
    if (envelope.manifest?.cluster_id !== marker.cluster_id || envelope.manifest?.generation !== marker.generation) throw Error('cluster_changed');
    cluster = { cluster_id: marker.cluster_id, generation: marker.generation, anchor_key_id: configured.anchor_key_id, manifest_revision: envelope.manifest.revision };
  }
  const installation = Object.freeze({ home: config.home, kind: config.kind, installationId: config.installationId });
  let workspace;
  if ('workspace' in config) {
    // Spec 210 T033: a Hermes Border is control-only; the remote HUD workspace still needs an OpenClaw upstream.
    if (config.access?.mode !== 'open-lab' || config.kind !== 'openclaw' || !exact(config.workspace, ['path', 'sha256'])) throw Error('invalid_workspace');
    workspace = readRemoteHudConfig(config.workspace.path, installation, config.workspace.sha256);
    if (new URL(workspace.upstream).port === String(config.port)) throw Error('workspace_loop');
  }
  // Spec 209 FR-027: the loopback front sets X-NetClaw-Client-Address; it is believed only when this is true.
  if ('trustedClientAddressHeader' in config && config.trustedClientAddressHeader !== true) throw Error('invalid_client_address_header');
  if ('memoryRetentionDays' in config && (!config.privateWorkspace || !Number.isInteger(config.memoryRetentionDays) ||
      config.memoryRetentionDays < 1 || config.memoryRetentionDays > 3650)) throw Error('invalid_memory_retention');
  // Spec 209 T026: one retention policy shared with the Border; `memoryRetentionDays` is a deprecated alias.
  const retention = readRetention(config.home, 'memoryRetentionDays' in config ? { alias: config.memoryRetentionDays } : {});
  let teamKnowledge;
  if ('teamKnowledge' in config) {
    const opt = config.teamKnowledge;
    if (!config.privateWorkspace || config.access?.mode === 'open-lab' ||
        !exact(opt,['cohortFile','embeddingPython','modelDirectory'])) throw Error('invalid_team_knowledge');
    teamKnowledge = createTeamKnowledge(readWorkspaceCohort(opt.cohortFile,installation,cluster),
      localEncoder(opt.embeddingPython,opt.modelDirectory));
  }
  let privateWorkspace;
  if ('privateWorkspace' in config) {
    if (workspace || config.access?.mode === 'open-lab') throw Error('invalid_private_workspace');
    const load = opt => {
      if (!exact(opt, ['cohortFile','runtimeFile']) || ![opt.cohortFile,opt.runtimeFile].every(file =>
          typeof file === 'string' && path.isAbsolute(file))) throw Error('invalid_private_workspace');
      const cohort = readWorkspaceCohort(opt.cohortFile,installation,cluster);
      const runtime = readWorkspaceRuntime(opt.runtimeFile,{...installation,authority:cohort.namespace,approvedLocations:cohort.approvedLocations});
      return createPrivateWorkspace(cohort,runtime,{retentionDays:retention.captureDays.memory,conversationDays:retention.policy?.days.conversations ?? null,teamKnowledge});
    };
    const opt=config.privateWorkspace;
    if (exact(opt,['cohorts'])) {
      if (!Array.isArray(opt.cohorts) || !opt.cohorts.length || opt.cohorts.length>256) throw Error('invalid_private_workspace');
      const owners=new Map(), services=[];
      for (const row of opt.cohorts) {
        if (!exact(row,['cohortFile','runtimeFile','subjects']) || !Array.isArray(row.subjects) ||
            !row.subjects.length || row.subjects.length>256) throw Error('invalid_private_workspace');
        const service=load({cohortFile:row.cohortFile,runtimeFile:row.runtimeFile});
        for (const subject of row.subjects) {
          if (typeof subject!=='string' || !/^[a-zA-Z0-9_.:-]{1,200}$/.test(subject) || owners.has(subject)) throw Error('invalid_private_workspace');
          owners.set(subject,service);
        }
        services.push(service);
      }
      const selected=subject=>{
        const service=owners.get(subject);
        if (!service) throw new ProtectedError('workspace_location_unassigned',403);
        return service;
      };
      privateWorkspace={select:selected, ready:()=>Promise.any(services.map(s=>s.ready())),
        purgeMemories:()=>Promise.allSettled(services.map(s=>s.purgeMemories())),
        purgeRetention:(...args)=>Promise.allSettled(services.map(s=>s.purgeRetention(...args))),
        flushAudit:(...args)=>Promise.allSettled(services.map(s=>s.flushAudit(...args)))};
    } else {
      const service=load(opt);
      privateWorkspace={...service,select:()=>service};
    }
  }
  readProtectedDescriptor(installation); // Existing private binding is required, never initialized.
  if ('sso' in config && config.access?.mode === 'open-lab') throw Error('invalid_sso_profile');
  const sso = 'sso' in config ? readSsoConfig(config.sso,installation,cluster,config.origin) : undefined;
  return { ...config, sso, ...(config.access?.mode === 'open-lab' ? { access: openLabAccess(cluster?.cluster_id || config.installationId), labReadOnlyExecution: config.access.protected_execution === 'read-only' } : {}), ...(cluster ? { cluster } : {}), authority: origin.host, installation, workspace, privateWorkspace, retention, files: loadProtectedAssets({ ...config, workspace }) };
}

export function createProtectedServer(config, { client = config.mode === 'ordinary-federation' ? createLocalEnrollmentClient(config.installation, config.daemonUrl, daemonFetcher(daemonKeySource({ home: config.home }))) : createProtectedClient(config.installation) } = {}) {
  const ordinary = config.mode === 'ordinary-federation';
  let clusterPin;
  const clusterInfo = async () => {
    const c = config.cluster; if (!c) return undefined;
    const named = config.access?.mode === 'named-local';
    const descriptor = named ? await client.call('cluster.discovery', {}) : await client.call('cluster.info', { auth_context: { access_mode: 'open-lab', installation_id: config.installation.installationId, cluster_id: c.cluster_id, generation: c.generation } });
    const verified = await verifyClusterDescriptor(descriptor, { pin: clusterPin, acceptedAnchor: c.anchor_key_id, origin: config.origin, installationId: config.installation.installationId });
    if (descriptor.manifest.manifest.identity_policy !== (named ? 'named-local-v1' : undefined)) throw Error('cluster_access_changed');
    if (descriptor.cluster_id !== c.cluster_id || descriptor.generation !== c.generation || descriptor.manifest_revision < c.manifest_revision) throw Error('cluster_changed');
    if (clusterPin && (verified.pin.manifest_revision < clusterPin.manifest_revision || verified.pin.manifest_revision === clusterPin.manifest_revision && verified.pin.manifest_sha256 !== clusterPin.manifest_sha256)) throw Error('stale_manifest');
    clusterPin = verified.pin; return verified.descriptor;
  };
  const workspaceRoute = req => remoteHudRoute(req.method, req.url, config.workspace?.features || [], ordinary);
  const remote = config.workspace ? createRemoteHud(config.workspace, config.installation) : null;
  const csp = remote ? PROTECTED_CSP.replace("style-src 'self'", "style-src 'self' 'unsafe-inline'").replace("img-src 'self' data:", "img-src 'self' data: blob:").replace("frame-src 'none'", "frame-src 'self'").replace("frame-ancestors 'none'", "frame-ancestors 'self'") : PROTECTED_CSP;
  const app = express(); app.disable('x-powered-by'); app.disable('etag'); app.set('strict routing', true); app.set('case sensitive routing', true);
  const once = (req, name) => req.rawHeaders.filter((_, i) => i % 2 === 0 && req.rawHeaders[i].toLowerCase() === name).length === 1;
  app.use((req, res, next) => {
    res.set({ 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'X-Frame-Options': remote ? 'SAMEORIGIN' : 'DENY', 'Content-Security-Policy': csp });
    const sso = config.sso && !ordinary && config.access?.mode !== 'open-lab' ? config.sso : null;
    const canonical = sso && ssoCanonicalRoute(sso,req.method,req.path) && req.headers.host === new URL(sso.loginOrigin).host;
    const returnNavigation = sso && req.method === 'GET' && req.headers.host === config.authority &&
      ['/auth/sso/finish','/auth/sso/launch','/auth/sso/verify','/auth/sso/approve'].includes(req.path);
    if (!LOOPBACK.has(req.socket.remoteAddress) || !once(req, 'host') || req.headers.host !== config.authority && !canonical ||
        req.headers.origin !== undefined && (!once(req, 'origin') || req.headers.origin !== config.origin) ||
        req.headers['sec-fetch-site'] === 'cross-site' && !canonical && !returnNavigation) return res.status(403).json({ code: 'ingress_refused' });
    if (typeof req.url !== 'string' || !req.url.startsWith('/') || req.url.startsWith('//') || /[\\#\u0000-\u0020\u007f]/.test(req.url) || req.url.split('?')[0].includes('%') && !(remote && workspaceRoute(req))) return res.status(404).json({ code: 'route_unavailable' });
    if (req.method === 'HEAD' && req.path.startsWith('/api/') || !['GET', 'HEAD', 'POST', 'DELETE'].includes(req.method)) return res.status(405).json({ code: 'method_refused' });
    if (req.path.startsWith('/api/')) {
      const id = '[A-Za-z0-9_.:-]{1,200}', pathname = req.url.split('?')[0];
      const resourceRoute = !ordinary && config.access?.mode !== 'open-lab' && req.method === 'POST' && req.url === RESOURCE_ACCESS;
      const privateRoute = Boolean(config.privateWorkspace) && !ordinary && config.access?.mode !== 'open-lab' && req.url === PRIVATE_WORKSPACE && ['GET','POST'].includes(req.method);
      // Spec 227: the Entra wizard is available on any named Border, with or without SSO loaded.
      const ssoRoute = sso && ssoApiRoute(req.method,req.url) || !ordinary && config.access?.mode !== 'open-lab' && req.method === 'POST' && req.url === SSO_WIZARD;
      // Spec 250 analyses (#481 AC45): named users only; shapes are checked again by mountProtectedOperations.
      const uuid = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}';
      const analysesRoute = !ordinary && config.access?.mode !== 'open-lab' && (req.method === 'GET' && ['/api/hud/analyses/grants', '/api/hud/analyses/catalog'].includes(pathname)
        || req.method === 'POST' && (['/api/hud/analyses', '/api/hud/analyses/grants'].includes(pathname) || new RegExp(`^/api/hud/analyses/grants/${uuid}/(?:amend|revoke)$`).test(pathname) || new RegExp(`^/api/hud/analyses/${uuid}/decision$`).test(pathname)));
      if (!resourceRoute && !privateRoute && !ssoRoute && config.access?.mode === 'named-local' && !['/api/runtime','/api/hud/owner/session','/api/hud/owner/accounts'].includes(pathname)) return res.status(404).json({ code: 'route_unavailable' });
      if (ordinary && (pathname.startsWith('/api/hud/operations') || pathname.startsWith('/api/hud/owner/'))) return res.status(404).json({ code: 'route_unavailable' });
      const allowed = resourceRoute || analysesRoute || req.method === 'GET' && (['/api/runtime', '/api/hud/cluster', '/api/hud/owner/session', '/api/hud/owner/accounts', '/api/hud/operations', '/api/hud/operations/catalog', '/api/hud/operations/combined', '/api/hud/mobile/enrollment'].includes(pathname) || new RegExp(`^/api/hud/operations/${id}$`).test(pathname) || new RegExp(`^/api/hud/operations/combined/${id}$`).test(pathname) || /^\/api\/hud\/mobile\/enrollment\/[a-f0-9-]{36}$/.test(pathname))
        || req.method === 'POST' && (['/api/hud/owner/session', '/api/hud/owner/accounts', '/api/hud/operations', '/api/hud/operations/combined', '/api/hud/mobile/enrollment'].includes(pathname) || new RegExp(`^/api/hud/operations/${id}/(?:decision|reconcile|revoke)$`).test(pathname) || new RegExp(`^/api/hud/operations/combined/${id}/cancel$`).test(pathname))
        || req.method === 'DELETE' && pathname === '/api/hud/owner/session';
      if (config.access?.mode === 'open-lab' && pathname === '/api/hud/owner/session') return res.status(404).json({ code: 'route_unavailable' });
      if (remote && workspaceRoute(req) && req.method !== 'GET' && (!once(req, 'origin') || req.headers.origin !== config.origin)) return res.status(403).json({ code: 'origin_refused' });
      if (!allowed && !privateRoute && !ssoRoute && !(remote && workspaceRoute(req))) return res.status(404).json({ code: 'route_unavailable' });
    }
    next();
  });
  let protectedOps = null;
  app.get('/api/runtime', async (req, res) => {
    if (req.url !== '/api/runtime') return res.status(400).json({ code: 'invalid_argument' });
    if (remote) { try { await remote.verify(); } catch { return res.status(503).json({ code: 'workspace_unavailable' }); } }
    let cluster; try { cluster = await clusterInfo(); } catch { return res.status(503).json({ code: 'cluster_unavailable' }); }
    const identity = !ordinary && config.access?.mode !== 'open-lab' ? await identityCapabilities(client, protectedOps?.ownerCookie(req)) : {};
    let privateCapability = {};
    if (config.privateWorkspace && identity.identityAdministration) {
      try { await config.privateWorkspace.ready(); privateCapability = { privateWorkspace: { schema: 1 } }; }
      catch { /* Identity administration remains reachable during a storage outage. */ }
    }
    res.json({ ...(cluster ? { cluster } : {}), ...(config.access ? { access: config.access } : {}), installationId: config.installation.installationId, kind: config.installation.kind ?? 'openclaw', role: 'border', label: remote ? 'NetClaw Border' : 'Control-only Border', readiness: { ready: true, executionVerified: false }, capabilities: { ...(!ordinary && config.access?.mode === 'open-lab' ? { unauthenticatedDeployment: true } : {}), ...identity, ...(config.sso && identity.identityAdministration ? {sso:{schema:1}} : {}), ...privateCapability, mobileEnrollment: { schema: 1 }, ...(ordinary ? { externalFederation: ordinaryFederationCapability } : { protectedProfile: true, protectedOperations: config.access?.mode !== 'named-local', protectedProduction: true }), ...(remote ? { remoteHud: { schema: 1, features: config.workspace.features } } : {}), convergence: false, attachments: Boolean(remote), modelSelection: Boolean(remote), effort: Boolean(remote), federation: true, hostedAvatar: false, writes: false } });
  });
  if (!ordinary) protectedOps = mountProtectedOperations(app, { installation: config.installation, config: { enabled: true, secure: true, exactRoutes: true, sso: config.sso, privateWorkspace: config.privateWorkspace, access: config.access, cluster: config.cluster, contentSecurityPolicy: csp, origins: [config.origin], trustedClientAddressHeader: config.trustedClientAddressHeader === true, ...(config.ssoWizardRequest ? { ssoWizardRequest: config.ssoWizardRequest } : {}), ...(config.ssoWizardAudit ? { ssoWizardAudit: config.ssoWizardAudit } : {}) }, client });
  mountMobileEnrollment(app, { installation: config.installation, client,
    config: { enabled: config.access?.mode === 'open-lab' && config.labReadOnlyExecution === true, origins: [config.origin], ...(config.cluster ? { cluster: config.cluster } : {}),
              access: ordinary ? undefined : config.access, reason: 'owner_issuance_unqualified' } });
  if (remote) app.use(async (req, res, next) => { if (!await remote.handle(req, res)) next(); });
  app.use((req, res) => {
    if (!['GET', 'HEAD'].includes(req.method)) return res.status(405).json({ code: 'method_refused' });
    const target = req.url === '/' ? '/index.html' : remote && req.url === '/canvas.html?embedded=1' ? '/canvas.html' : req.url, body = config.files.get(target);
    if (!body) return res.status(404).json({ code: 'route_unavailable' });
    res.set('Content-Type', TYPES[path.extname(target)]).send(body);
  });
  app.use((_error, _req, res, _next) => { if (!res.headersSent) res.status(503).json({ code: 'protected_service_unavailable' }); else res.destroy(); });
  const server = http.createServer({ maxHeaderSize: 16 * 1024, headersTimeout: 10000, requestTimeout: 30000, keepAliveTimeout: 5000, connectionsCheckingInterval: 1000 }, app);
  if (config.privateWorkspace?.purgeMemories) {
    // Spec 209 T026: the single HUD purge timer. An invalid retention file purges nothing
    // (readers still check each row's expiry deadline).
    // Spec 209 T041: memories, then conversation trees and workspace audit, on the same timer.
    const run = async () => {
      await config.privateWorkspace.purgeMemories();
      const policy = config.retention?.policy;
      if (policy && config.privateWorkspace.purgeRetention) {
        const cutoffs = retentionCutoffs(policy);
        await config.privateWorkspace.purgeRetention({ conversationCutoff: cutoffs.conversations, auditCutoff: cutoffs.audit,
          watermarkMs: readExportWatermark(config.home), destination: config.installation.installationId });
      }
    };
    const purge = purgeRetention(run, { enabled: config.retention?.purge !== false });
    server.on('listening', () => purge.start());
    server.on('close', () => purge.stop());
  }
  if (config.privateWorkspace?.flushAudit) {
    const project = workspaceAuditProjector(config.installation);
    const tick = () => config.privateWorkspace.flushAudit(config.installation.installationId, project).catch(() => {});
    let timer;
    server.on('listening', () => { tick(); timer=setInterval(tick,5000); timer.unref(); });
    server.on('close', () => clearInterval(timer));
  }
  if (config.sso) {
    let purgeTimer, purging = false;
    const purge = async () => {
      if (purging) return;
      purging = true;
      try { await config.sso.store.purge(); } catch { /* Expiry is also enforced on every access. */ }
      finally { purging = false; }
    };
    server.on('listening',()=>{ purgeTimer=setInterval(purge,60_000); purgeTimer.unref(); });
    server.on('close',()=>{ clearInterval(purgeTimer); config.sso.store.close(); });
  }
  server.maxConnections = 64;
  server.on('request', (_req, res) => { const timer = setTimeout(() => res.destroy(), remote ? 600000 : 30000); timer.unref(); res.once('close', () => clearTimeout(timer)); });
  server.on('upgrade', (_req, socket) => socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n'));
  server.on('clientError', (_error, socket) => { if (socket.writable) socket.end('HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n'); });
  return server;
}
import fs from 'node:fs';
