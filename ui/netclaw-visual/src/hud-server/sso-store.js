import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { createCipheriv, createDecipheriv, createHash, randomBytes } from 'node:crypto';
import { boundedFile, noSymlink } from './protected-assets.js';
import { strictJson } from './protected-client.js';
import { readWorkspaceCohort } from './workspace-cohort.js';
import { createSsoProvider } from './sso-providers.js';

export const secret = () => randomBytes(32).toString('base64url');
export const hash = value => createHash('sha256').update(value).digest('base64url');
export const grantLifetime = 300_000;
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
  const table = 'CREATE TABLE IF NOT EXISTS nc_sso_grants (scope TEXT NOT NULL, id TEXT NOT NULL, stage TEXT NOT NULL, expiry INTEGER NOT NULL, device TEXT, human TEXT, upstream TEXT, data TEXT NOT NULL, PRIMARY KEY(scope,id), UNIQUE(scope,device), UNIQUE(scope,human), UNIQUE(scope,upstream))';
  const ready = () => initialized ??= db.execute([[table]]).catch(error => { initialized = undefined; throw error; });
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
      await db.execute([['DELETE FROM nc_sso_grants WHERE scope=? AND expiry<=?',namespace,now()]]);
    },
    async create(request, value, deviceCode, userCode) {
      await ready();
      const id = hash(request), at = now(), stage = 'created';
      const results = await db.execute([
        ['DELETE FROM nc_sso_grants WHERE scope=? AND expiry<=?',namespace,at],
        ['INSERT INTO nc_sso_grants (scope,id,stage,expiry,device,human,data) SELECT ?,?,?,?,?,?,? WHERE (SELECT COUNT(*) FROM nc_sso_grants WHERE scope=?)<256',
          namespace,id,stage,at+grantLifetime,deviceCode ? hash(deviceCode) : null,userCode ? hash(userCode) : null,encrypt(id,stage,value),namespace]
      ]);
      if (results[1].rows_affected !== 1) throw Error('sso_capacity');
    },
    async get(column, token) {
      if (!['id','upstream','device','human'].includes(column)) throw Error('invalid_grant');
      await ready();
      const rows = await db.query('SELECT id,stage,data FROM nc_sso_grants WHERE scope=? AND '+column+'=? AND expiry>?',[namespace,hash(token),now()]);
      return rows.length === 1 ? decrypt(rows[0]) : null;
    },
    async move(row, stage, data, upstream = null, completion = null) {
      const result = await db.execute([['UPDATE nc_sso_grants SET stage=?,data=?,upstream=?,device=COALESCE(?,device) WHERE scope=? AND id=? AND stage=? AND expiry>?',
        stage,encrypt(row.id,stage,data),upstream ? hash(upstream) : null,completion ? hash(completion) : null,namespace,row.id,row.stage,now()]]);
      if (result[0].rows_affected !== 1) throw Error('sso_grant_spent');
    },
  };
}

export function readSsoConfig(ref, installation, cluster, origin) {
  if (!fields(ref,['configFile'])) invalid();
  const c = strictJson(boundedFile(ref.configFile,64*1024,true).toString('utf8'));
  const keys = ['schemaVersion','loginOrigin','keyFile','providers',...(cluster ? ['cohortFile'] : [])];
  if (!fields(c,keys) || c.schemaVersion !== 1 || !Array.isArray(c.providers) || !c.providers.length || c.providers.length > 32) invalid();
  const url = new URL(c.loginOrigin);
  if (url.origin !== c.loginOrigin || url.protocol !== 'https:' || !cluster && origin !== c.loginOrigin) invalid();
  const key = boundedFile(c.keyFile,32,true);
  if (key.length !== 32) invalid();
  const providers = new Map(), registrations = new Set();
  const allowedFields = new Set(['id','label','kind','issuer','clientId','clientSecretFile','caFile','groupClaim',
    'allow','jit','resourceEntitlements','endpointOrigins','privateKeyFile','certificateFile','keyId','teamId']);
  for (const p of c.providers) {
    if (!p || typeof p !== 'object' || Array.isArray(p) || Object.keys(p).some(k=>!allowedFields.has(k)) ||
        typeof p.jit !== 'boolean' || providers.has(p.id)) invalid();
    const registration = JSON.stringify([p.issuer,p.clientId]);
    if (registrations.has(registration)) invalid();
    registrations.add(registration);
    const adapter = createSsoProvider(p,{redirectUri:c.loginOrigin+'/auth/sso/callback/'+p.id});
    const policyKey = hash(JSON.stringify([p.id,p.kind,p.issuer,p.clientId,p.allow,p.groupClaim ?? null,p.endpointOrigins ?? [],p.jit === true, ...(p.resourceEntitlements ? [p.resourceEntitlements] : [])]));
    providers.set(p.id,{...adapter,clientId:p.clientId,jit:p.jit === true,policyKey});
  }
  const db = cluster ? readWorkspaceCohort(c.cohortFile,installation,cluster) : privateLocalStore(installation.home);
  const namespace = cluster ? 'group/'+cluster.cluster_id+'/'+cluster.generation : 'installation/'+installation.installationId;
  return {loginOrigin:c.loginOrigin,providers,store:createGrantStore(db,namespace,key)};
}
