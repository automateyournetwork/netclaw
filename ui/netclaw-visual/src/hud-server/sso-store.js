import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { createCipheriv, createDecipheriv, createHash, createHmac, randomBytes } from 'node:crypto';
import { boundedFile, noSymlink } from './protected-assets.js';
import { strictJson } from './protected-client.js';
import { readWorkspaceCohort } from './workspace-cohort.js';
import { createSsoProvider } from './sso-providers.js';

export const secret = () => randomBytes(32).toString('base64url');
export const hash = value => createHash('sha256').update(value).digest('base64url');
export const grantLifetime = 300_000;
// Spec 209 FR-027: live grant reservations per namespace.
export const GRANT_LIMITS = Object.freeze({ total: 256, device: 64, perAddress: 8 });
const DEVICE_KINDS = "('cli','editor')";
const invalid = () => { throw Error('sso_configuration_invalid'); };
const fields = (v, names) => v && typeof v === 'object' && !Array.isArray(v) &&
  Object.keys(v).length === names.length && names.every(n => Object.hasOwn(v, n));

function privateLocalStore(home) {
  const dir = path.join(home, 'netclaw-hud', 'sso');
  fs.mkdirSync(dir, {mode: 0o700, recursive: true});
  noSymlink(dir);
  const stat = fs.statSync(dir);
  if (stat.uid !== process.getuid() || (stat.mode & 0o777) !== 0o700) invalid();
  const file = path.join(dir, 'grants.sqlite');
  const fd = fs.openSync(file, fs.constants.O_CREAT | fs.constants.O_RDWR | fs.constants.O_NOFOLLOW, 0o600);
  try {
    const s = fs.fstatSync(fd);
    if (!s.isFile() || s.nlink !== 1 || s.uid !== process.getuid() || (s.mode & 0o777) !== 0o600) invalid();
  } finally { fs.closeSync(fd); }
  const db = new DatabaseSync(file);
  db.exec('PRAGMA busy_timeout=2500');
  // Spec 209 FR-030: deleted grant pages are overwritten, not left in free pages.
  db.exec('PRAGMA secure_delete=ON');
  return {
    query: async (sql, args) => db.prepare(sql).all(...args),
    async execute(statements) {
      db.exec('BEGIN IMMEDIATE');
      try {
        const results = statements.map(([sql, ...args]) => ({rows_affected: db.prepare(sql).run(...args).changes}));
        db.exec('COMMIT');
        return results;
      } catch (error) { db.exec('ROLLBACK'); throw error; }
    },
    close: () => db.close(),
  };
}

export function createGrantStore(db, namespace, key, now = Date.now) {
  let initialized;
  // Spec 209 FR-030: the v1 table could hold a renewing session's raw cookie. It is dropped on
  // upgrade (grants live 5 minutes); v2 rows hold only the old session's hash. FR-027 adds the
  // grant kind and a keyed digest of the source address for reservations.
  const table = 'CREATE TABLE IF NOT EXISTS nc_sso_grants_v2 (scope TEXT NOT NULL, id TEXT NOT NULL, stage TEXT NOT NULL, expiry INTEGER NOT NULL, device TEXT, human TEXT, upstream TEXT, kind TEXT, source TEXT, data TEXT NOT NULL, PRIMARY KEY(scope,id), UNIQUE(scope,device), UNIQUE(scope,human), UNIQUE(scope,upstream))';
  const ready = () => initialized ??= db.execute([['DROP TABLE IF EXISTS nc_sso_grants'],[table]]).catch(error => { initialized = undefined; throw error; });
  const source = address => typeof address === 'string' ? createHmac('sha256', key).update('sso-source\u0000'+namespace+'\u0000'+address).digest('base64url') : null;
  function encrypt(id, stage, value) {
    const iv = randomBytes(12), cipher = createCipheriv('aes-256-gcm', key, iv);
    cipher.setAAD(Buffer.from(JSON.stringify([namespace,id,stage])));
    const ciphertext = Buffer.concat([cipher.update(JSON.stringify(value),'utf8'),cipher.final()]);
    return Buffer.concat([iv,cipher.getAuthTag(),ciphertext]).toString('base64url');
  }
  function decrypt(row) {
    const data = Buffer.from(row.data,'base64url');
    const cipher = createDecipheriv('aes-256-gcm',key,data.subarray(0,12));
    cipher.setAAD(Buffer.from(JSON.stringify([namespace,row.id,row.stage])));
    cipher.setAuthTag(data.subarray(12,28));
    return {id:row.id,stage:row.stage,value:strictJson(Buffer.concat([cipher.update(data.subarray(28)),cipher.final()]).toString('utf8'))};
  }
  return {
    close: () => db.close?.(),
    async purge() {
      await ready();
      await db.execute([['DELETE FROM nc_sso_grants_v2 WHERE scope=? AND expiry<=?',namespace,now()]]);
    },
    async create(request, value, deviceCode, userCode, {address} = {}) {
      await ready();
      const id = hash(request), at = now(), stage = 'created', kind = typeof value?.kind === 'string' ? value.kind : null, from = source(address);
      const device = ['cli','editor'].includes(kind);
      const count = (where, ...args) => ['(SELECT COUNT(*) FROM nc_sso_grants_v2 WHERE scope=?'+where+')', namespace, ...args];
      const total = count(''), devices = count(' AND kind IN '+DEVICE_KINDS), sourced = count(' AND source=?', from);
      const conditions = [total, ...(device ? [devices] : []), ...(from ? [sourced] : [])];
      const limits = [GRANT_LIMITS.total, ...(device ? [GRANT_LIMITS.device] : []), ...(from ? [GRANT_LIMITS.perAddress] : [])];
      const results = await db.execute([
        ['DELETE FROM nc_sso_grants_v2 WHERE scope=? AND expiry<=?',namespace,at],
        ['INSERT INTO nc_sso_grants_v2 (scope,id,stage,expiry,device,human,kind,source,data) SELECT ?,?,?,?,?,?,?,?,? WHERE '+conditions.map(c=>c[0]+'<?').join(' AND '),
          namespace,id,stage,at+grantLifetime,deviceCode ? hash(deviceCode) : null,userCode ? hash(userCode) : null,kind,from,encrypt(id,stage,value),
          ...conditions.flatMap((c,i)=>[...c.slice(1),limits[i]])]
      ]);
      if (results[1].rows_affected === 1) return;
      // Name the reservation that was full: the caller's own bucket first.
      const [row] = await db.query('SELECT '+[sourced, devices].map(c=>c[0]).join(',')+' ',[...sourced.slice(1),...devices.slice(1)]).catch(() => [null]);
      const values = row ? Object.values(row) : [];
      if (from && values[0] >= GRANT_LIMITS.perAddress) throw Error('sso_address_capacity');
      if (device && values[1] >= GRANT_LIMITS.device) throw Error('sso_device_capacity');
      throw Error('sso_capacity');
    },
    async get(column, token) {
      if (!['id','upstream','device','human'].includes(column)) throw Error('invalid_grant');
      await ready();
      const rows = await db.query('SELECT id,stage,data FROM nc_sso_grants_v2 WHERE scope=? AND '+column+'=? AND expiry>?',[namespace,hash(token),now()]);
      return rows.length === 1 ? decrypt(rows[0]) : null;
    },
    async move(row, stage, data, upstream = null, completion = null) {
      const result = await db.execute([['UPDATE nc_sso_grants_v2 SET stage=?,data=?,upstream=?,device=COALESCE(?,device) WHERE scope=? AND id=? AND stage=? AND expiry>?',
        stage,encrypt(row.id,stage,data),upstream ? hash(upstream) : null,completion ? hash(completion) : null,namespace,row.id,row.stage,now()]]);
      if (result[0].rows_affected !== 1) throw Error('sso_grant_spent');
    },
  };
}

export const PROVIDER_FIELDS = Object.freeze(['id','label','kind','issuer','clientId','clientSecretFile','caFile','groupClaim',
  'allow','jit','resourceEntitlements','endpointOrigins','privateKeyFile','certificateFile','keyId','teamId']);

// Spec 227: one builder for startup and for the wizard (staged test provider, activation dry run).
// `request` is the adapter's trusted test seam (never configuration).
export function providerEntry(p, loginOrigin, {request} = {}) {
  const adapter = createSsoProvider(p,{redirectUri:loginOrigin+'/auth/sso/callback/'+p.id,...(request ? {request} : {})});
  const policyKey = hash(JSON.stringify([p.id,p.kind,p.issuer,p.clientId,p.allow,p.groupClaim ?? null,p.endpointOrigins ?? [],p.jit === true, ...(p.resourceEntitlements ? [p.resourceEntitlements] : [])]));
  return {...adapter,clientId:p.clientId,jit:p.jit === true,policyKey};
}

export function buildProviders(rows, loginOrigin, options = {}) {
  // Spec 227: an empty list is allowed (sign-in routes enabled, no provider yet).
  if (!Array.isArray(rows) || rows.length > 32) invalid();
  const providers = new Map(), registrations = new Set(), allowedFields = new Set(PROVIDER_FIELDS);
  for (const p of rows) {
    if (!p || typeof p !== 'object' || Array.isArray(p) || Object.keys(p).some(k=>!allowedFields.has(k)) ||
        typeof p.jit !== 'boolean' || providers.has(p.id)) invalid();
    const registration = JSON.stringify([p.issuer,p.clientId]);
    if (registrations.has(registration)) invalid();
    registrations.add(registration);
    providers.set(p.id,providerEntry(p,loginOrigin,options));
  }
  return providers;
}

/** Validate a parsed SSO document exactly as startup does, without opening the grant store. */
export function parseSsoDocument(c, {cluster, origin, request}) {
  const keys = ['schemaVersion','loginOrigin','keyFile','providers',...(cluster ? ['cohortFile'] : [])];
  if (!fields(c,keys) || c.schemaVersion !== 1 || !Array.isArray(c.providers)) invalid();
  const url = new URL(c.loginOrigin);
  if (url.origin !== c.loginOrigin || url.protocol !== 'https:' || !cluster && origin !== c.loginOrigin) invalid();
  const key = boundedFile(c.keyFile,32,true);
  if (key.length !== 32) invalid();
  return {key, providers: buildProviders(c.providers, c.loginOrigin, {request})};
}

export function readSsoConfig(ref, installation, cluster, origin) {
  if (!fields(ref,['configFile'])) invalid();
  const c = strictJson(boundedFile(ref.configFile,64*1024,true).toString('utf8'));
  const {key, providers} = parseSsoDocument(c, {cluster, origin});
  const db = cluster ? readWorkspaceCohort(c.cohortFile,installation,cluster) : privateLocalStore(installation.home);
  const namespace = cluster ? 'group/'+cluster.cluster_id+'/'+cluster.generation : 'installation/'+installation.installationId;
  return {loginOrigin:c.loginOrigin,providers,store:createGrantStore(db,namespace,key),configFile:ref.configFile};
}
