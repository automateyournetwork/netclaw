import fs from 'node:fs';
import path from 'node:path';
import https from 'node:https';
import tls from 'node:tls';
import { createHash, X509Certificate } from 'node:crypto';
import { boundedFile } from './protected-assets.js';
import { strictJson } from './protected-client.js';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const NAME = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}$/;
const MAX_WIRE = 2 * 1024 * 1024;
const MARKER = 'SELECT cohort_id, namespace FROM nc_workspace_cohort WHERE singleton=1';

function denied(code = 'workspace_store_unavailable') {
  return Object.assign(new Error(code), { code, status: 503 });
}
function exact(value, keys) {
  return value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}
function credentialFile(file, limit) {
  if (typeof file !== 'string' || !path.isAbsolute(file) || path.normalize(file) !== file) throw denied();
  const parent = fs.lstatSync(path.dirname(file));
  const stat = fs.lstatSync(file);
  if (!parent.isDirectory() || parent.uid !== process.getuid() || (parent.mode & 0o777) !== 0o700 ||
      stat.nlink !== 1) throw denied();
  return boundedFile(file, limit, true);
}

export function readWorkspaceCohort(file, installation, cluster = null) {
  try {
    const config = strictJson(credentialFile(file, 64 * 1024).toString('utf8'));
    const installationId = typeof installation === 'string' ? installation : installation.installationId;
    if (!UUID.test(installationId) || cluster && (!UUID.test(cluster.cluster_id) || !UUID.test(cluster.generation))) throw denied();
    const namespace = cluster ? `group/${cluster.cluster_id}/${cluster.generation}` : `installation/${installationId}`;
    if (config.namespace !== namespace) throw denied();
    return createWorkspaceCohort(config, installation, cluster);
  } catch { throw denied('workspace_store_config_invalid'); }
}

/** Private server adapter. Callers supply fixed SQL and separate, bounded values. */
export function createWorkspaceCohort(config, installation, cluster = null) {
  const installationId = typeof installation === 'string' ? installation : installation?.installationId;
  const fields = ['schemaVersion', 'installationId', 'namespace', 'cohortId', 'approvedLocations', 'nodes',
    'caFile', 'certFile', 'keyFile', 'username', 'passwordFile'];
  if (!exact(config, fields) || config.schemaVersion !== 1 || config.installationId !== installationId ||
      !UUID.test(installationId) || !UUID.test(config.cohortId) || !NAME.test(config.username) ||
      (cluster && (!UUID.test(cluster.cluster_id) || !UUID.test(cluster.generation))) ||
      config.namespace !== (cluster ? `group/${cluster.cluster_id}/${cluster.generation}` : `installation/${installationId}`)) throw denied('workspace_store_config_invalid');
  const locations = config.approvedLocations;
  const voters = config.nodes;
  if (!Array.isArray(locations) || locations.length < 1 || locations.length > 9 ||
      !locations.every(value => typeof value === 'string' && NAME.test(value)) || new Set(locations).size !== locations.length ||
      !Array.isArray(voters) || ![1, 3, 5, 7, 9].includes(voters.length)) throw denied('workspace_store_config_invalid');

  const nodes = voters.map(node => {
    if (!exact(node, ['id', 'location', 'origin', 'raftAddress', 'spkiSha256']) || typeof node.id !== 'string' ||
        !NAME.test(node.id) || !locations.includes(node.location) || !/^[a-f0-9]{64}$/.test(node.spkiSha256) ||
        typeof node.raftAddress !== 'string' || !/^(?:[a-zA-Z0-9.-]+|\[[0-9a-f:]+\]):[1-9][0-9]{0,4}$/.test(node.raftAddress) ||
        Number(node.raftAddress.split(':').at(-1)) > 65535) throw denied('workspace_store_config_invalid');
    const u = new URL(node.origin);
    if (u.protocol !== 'https:' || u.origin !== node.origin) throw denied('workspace_store_config_invalid');
    return Object.freeze({ ...node });
  });
  if (['id','raftAddress','origin','spkiSha256'].some(field => new Set(nodes.map(node => node[field])).size !== nodes.length))
    throw denied('workspace_store_config_invalid');
  const ca = credentialFile(config.caFile, 64 * 1024);
  const cert = credentialFile(config.certFile, 64 * 1024);
  const key = credentialFile(config.keyFile, 64 * 1024);
  const password = credentialFile(config.passwordFile, 1024).toString('utf8').replace(/\n$/, '');
  if (!password || /[\p{C}]/u.test(password)) throw denied('workspace_store_config_invalid');
  const authorization = 'Basic ' + Buffer.from(config.username + ':' + password).toString('base64');
  const { namespace, cohortId } = config;
  let preferred = 0;
  // Spec 209 T039 (A-14): one keep-alive agent per voter. The SPKI pin is checked by the
  // agent on every new TLS socket; a reused socket was pinned when it was created.
  const agents = new Map(nodes.map(node => [node.id, new https.Agent({
    keepAlive: true, keepAliveMsecs: 1000, maxSockets: 8, maxFreeSockets: 2, timeout: 30000,
    ca, cert, key, minVersion: 'TLSv1.3',
    checkServerIdentity(hostname, peer) {
      const hostnameError = tls.checkServerIdentity(hostname, peer);
      if (hostnameError) return hostnameError;
      const publicKey = new X509Certificate(peer.raw).publicKey.export({ type: 'spki', format: 'der' });
      if (createHash('sha256').update(publicKey).digest('hex') !== node.spkiSha256) return denied();
    },
  })]));
  const LEADER_TTL_MS = 1000;
  let leaderCache = null;

  function request(node, route, payload) {
    const body = payload === undefined ? null : Buffer.from(JSON.stringify(payload));
    if (body && body.length > MAX_WIRE) throw denied('workspace_store_capacity');
    return new Promise((resolve, reject) => {
      const req = https.request(new URL(route, node.origin), {
        method: body ? 'POST' : 'GET', agent: agents.get(node.id),
        headers: { Authorization: authorization, Accept: 'application/json', ...(body ? {
          'Content-Type': 'application/json', 'Content-Length': body.length } : {}) },
      }, res => {
        if (res.statusCode !== 200) { res.destroy(); reject(denied()); return; }
        const chunks = [];
        let size = 0;
        res.on('data', chunk => {
          size += chunk.length;
          if (size > MAX_WIRE) { res.destroy(); reject(denied('workspace_store_capacity')); return; }
          chunks.push(chunk);
        });
        res.on('error', () => reject(denied()));
        res.on('aborted', () => reject(denied()));
        res.on('end', () => {
          try { resolve(strictJson(Buffer.concat(chunks).toString('utf8'))); }
          catch { reject(denied()); }
        });
      });
      const deadline = setTimeout(() => req.destroy(denied()), 4000);
      req.on('close', () => clearTimeout(deadline));
      req.on('error', () => reject(denied()));
      req.end(body);
    });
  }

  function resultRows(reply) {
    if (!Array.isArray(reply?.results) || reply.results.length !== 1) throw denied();
    const rowset = reply.results[0];
    if (rowset.error || !Array.isArray(rowset.columns) || !rowset.columns.every(c => typeof c === 'string') ||
        new Set(rowset.columns).size !== rowset.columns.length || !Array.isArray(rowset.values ?? [])) throw denied();
    return (rowset.values || []).map(row => {
      if (!Array.isArray(row) || row.length !== rowset.columns.length) throw denied();
      return Object.fromEntries(rowset.columns.map((name, i) => [name, row[i]]));
    });
  }
  const queryAt = async (node, sql, params) => resultRows(await request(node,
    '/db/query?level=linearizable&linearizable_timeout=2s', [[sql, ...params]]));

  async function inspect(node) {
    const roster = await request(node, '/nodes?ver=2&nonvoters&timeout=1s');
    if (!Array.isArray(roster?.nodes) || roster.nodes.length !== nodes.length ||
        new Set(roster.nodes.map(item => item.id)).size !== nodes.length) throw denied('workspace_residency_refused');
    for (const item of roster.nodes) {
      const allowed = nodes.find(peer => peer.id === item.id);
      if (!allowed || item.addr !== allowed.raftAddress || item.voter !== true ||
          (item.api_addr && item.api_addr !== allowed.origin) || (item.reachable && !item.api_addr))
        throw denied('workspace_residency_refused');
    }
    const leader = roster.nodes.find(item => item.leader && item.reachable);
    if (!leader || roster.nodes.filter(item => item.reachable).length < Math.floor(nodes.length / 2) + 1) throw denied();
    const active = nodes.find(peer => peer.id === leader.id);
    const rows = await queryAt(active, MARKER, []);
    if (rows.length !== 1 || rows[0].cohort_id !== cohortId || rows[0].namespace !== namespace)
      throw denied('workspace_residency_refused');
    return active;
  }
  async function select(fresh = false) {
    // A leader confirmed within the last second is reused; any failure forgets it.
    if (!fresh && leaderCache && Date.now() - leaderCache.at < LEADER_TTL_MS) return leaderCache.node;
    leaderCache = null;
    for (let i = 0; i < nodes.length; i++) {
      const index = (preferred + i) % nodes.length;
      try {
        const leader = await inspect(nodes[index]);
        preferred = nodes.indexOf(leader);
        leaderCache = { node: leader, at: Date.now() };
        return leader;
      } catch (error) {
        if (error.code === 'workspace_residency_refused') throw error;
      }
    }
    throw denied();
  }

  return Object.freeze({
    namespace, cohortId, placementDigest: createHash('sha256').update(JSON.stringify([
      namespace,cohortId,[...locations].sort(),nodes.map(n=>[n.id,n.location,n.spkiSha256]).sort((a,b)=>a[0].localeCompare(b[0],'en'))
    ])).digest('hex'), approvedLocations: Object.freeze([...locations]), preferredLocation: nodes[0].location,
    // verify() always checks the live cohort; it never answers from the leader cache.
    async verify() { await select(true); return true; },
    async query(sql, params = []) {
      const cached = Boolean(leaderCache);
      const node = await select();
      try { return await queryAt(node, sql, params); }
      catch (error) {
        leaderCache = null;
        // A read is safe to repeat: a stale cached leader gets one fresh selection.
        if (!cached || error.code === 'workspace_residency_refused') throw error;
        return queryAt(await select(true), sql, params);
      }
    },
    close() { for (const agent of agents.values()) agent.destroy(); },
    async execute(statements) {
      if (!Array.isArray(statements) || !statements.length || statements.length > 128 ||
          !statements.every(stmt => Array.isArray(stmt) && typeof stmt[0] === 'string')) throw denied();
      const node = await select();
      // Send once. A dropped reply may represent a committed transaction.
      let reply;
      try { reply = await request(node, '/db/execute?transaction', statements); }
      catch (error) { leaderCache = null; throw error; }
      if (!Array.isArray(reply?.results) || reply.results.length !== statements.length ||
          reply.results.some(result => !result || typeof result !== 'object' || Object.hasOwn(result, 'error')))
        throw denied('workspace_store_statement_refused');
      return reply.results.map(result => ({ rows_affected: result.rows_affected ?? 0, last_insert_id: result.last_insert_id ?? null }));
    },
  });
}
