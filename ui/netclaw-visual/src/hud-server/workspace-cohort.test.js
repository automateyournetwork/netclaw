import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import https from 'node:https';
import net from 'node:net';
import { promisify } from 'node:util';
import { spawn, execFile } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout as sleep } from 'node:timers/promises';
import { createHash, X509Certificate, randomBytes, randomUUID } from 'node:crypto';
import { readWorkspaceCohort } from './workspace-cohort.js';

import { createGrantStore } from './sso-store.js';

const run = promisify(execFile);
const file = (p, bytes) => fs.writeFileSync(p, bytes, { mode: 0o600 });
async function until(fn) {
  const end = Date.now() + 18000;
  let err;
  do {
    try { return await fn(); } catch (error) { err = error; await sleep(150); }
  } while (Date.now() < end);
  throw err;
}
async function allocatePorts(n) {
  const held = [];
  try {
    for (let i = 0; i < n; i++) {
      const s = net.createServer(); s.listen(0, '127.0.0.1'); await once(s, 'listening'); held.push(s);
    }
    return held.map(s => s.address().port);
  } finally { for (const s of held) await new Promise(resolve => s.close(resolve)); }
}
async function issue(dir, name, ca) {
  const cert = path.join(dir, name + '.crt'), key = path.join(dir, name + '.key');
  const req = path.join(dir, name + '.csr');
  const base = ['req', '-new', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes',
    '-subj', '/CN=' + name, '-keyout', key];
  if (!ca) await run('openssl', [...base, '-x509', '-days', '1', '-addext', 'basicConstraints=critical,CA:TRUE', '-out', cert]);
  else {
    await run('openssl', [...base, '-out', req]);
    const ext = path.join(dir, name + '.ext');
    file(ext, 'basicConstraints=critical,CA:FALSE\nsubjectAltName=IP:127.0.0.1\nextendedKeyUsage=clientAuth,serverAuth\n');
    await run('openssl', ['x509', '-req', '-in', req, '-CA', ca.cert, '-CAkey', ca.key, '-set_serial', '0x' + randomBytes(14).toString('hex'), '-days', '1', '-extfile', ext, '-out', cert]);
  }
  fs.chmodSync(cert, 0o600); fs.chmodSync(key, 0o600);
  const der = new X509Certificate(fs.readFileSync(cert)).publicKey.export({ type: 'spki', format: 'der' });
  return { cert, key, pin: createHash('sha256').update(der).digest('hex') };
}
function adminRequest(origin, tlsConfig, auth, route, payload) {
  return new Promise((resolve, reject) => {
    const req = https.request(origin + route, { ...tlsConfig, method: payload ? 'POST' : 'GET', agent: false,
      headers: { Authorization: 'Basic ' + Buffer.from(auth).toString('base64'), 'Content-Type': 'application/json' } }, res => {
      let raw = ''; res.on('data', chunk => raw += chunk); res.on('error', reject);
      res.on('end', () => {
        try { assert.equal(res.statusCode, 200); resolve(JSON.parse(raw)); } catch (e) { reject(e); }
      });
    });
    req.setTimeout(1800, () => req.destroy(Error('timeout'))); req.on('error', reject);
    req.end(payload ? JSON.stringify(payload) : undefined);
  });
}

test('workspace cohort refuses an absent private deployment profile', () => {
  assert.throws(() => readWorkspaceCohort('/no/campaign/config.json', randomUUID()), /workspace_store_config_invalid/);
});

test('three real voters preserve committed content and refuse stale minority and foreign cohorts', {
  skip: !process.env.NETCLAW_TEST_RQLITED && 'set NETCLAW_TEST_RQLITED to the qualified rqlited binary',
  timeout: 100000
}, async t => {
  const bin = process.env.NETCLAW_TEST_RQLITED;
  const root = fs.realpathSync(os.tmpdir());
  const dir = fs.mkdtempSync(path.join(root, 'nc203-cohort-'));
  const processes = new Map(), logs = [];
  async function stop(i) {
    const child = processes.get(i);
    if (child && child.exitCode === null && child.signalCode === null) {
      const done = once(child, 'exit'); child.kill('SIGTERM'); await done;
    }
    processes.delete(i);
  }
  t.after(async () => {
    await Promise.all([...processes.keys()].map(stop));
    for (const fd of logs) fs.closeSync(fd);
    fs.rmSync(dir, { recursive: true, force: true });
  });
  const [apiCA, peerCA] = await Promise.all([issue(dir,'api-ca'), issue(dir,'raft-ca')]);
  const userTLS = await issue(dir,'border',apiCA);
  const apiTLS = await Promise.all([0,1,2].map(i => issue(dir, 'api-' + i, apiCA)));
  const peerTLS = await Promise.all([0,1,2].map(i => issue(dir, 'peer-' + i, peerCA)));
  const ports = await allocatePorts(6);
  const nodes = apiTLS.map((c, i) => ({ id: 'node' + i, location: 'location-' + i,
    origin: 'https://127.0.0.1:' + ports[i*2], raftAddress: '127.0.0.1:' + ports[i*2+1], spkiSha256: c.pin }));
  const install = randomUUID(), cohort = randomUUID(), namespace = 'installation/' + install;
  const secret = randomBytes(32).toString('hex'), admin = randomBytes(32).toString('hex');
  const auth = path.join(dir, 'acl.json'), pass = path.join(dir, 'border.password');
  file(pass, secret);
  file(auth, JSON.stringify([{ username: 'border', password: secret, perms: ['query','execute','status'] },
    { username: 'operator', password: admin, perms: ['all'] }]));
  const tlsConfig = { ca: fs.readFileSync(apiCA.cert), cert: fs.readFileSync(userTLS.cert), key: fs.readFileSync(userTLS.key) };
  const raw = (i, route, payload) => adminRequest(nodes[i].origin,tlsConfig,'operator:' + admin,route,payload);
  function start(i, join) {
    const n = nodes[i], fd = fs.openSync(path.join(dir, n.id + '.log'), 'a', 0o600); logs.push(fd);
    const child = spawn(bin, ['-node-id',n.id,'-http-addr','127.0.0.1:' + ports[i*2],'-raft-addr',n.raftAddress,
      '-http-ca-cert',apiCA.cert,'-http-cert',apiTLS[i].cert,'-http-key',apiTLS[i].key,'-http-verify-client',
      '-node-ca-cert',peerCA.cert,'-node-cert',peerTLS[i].cert,'-node-key',peerTLS[i].key,'-node-verify-client',
      '-auth',auth,'-fk', ...(join ? ['-join',nodes[0].raftAddress,'-join-as','operator','-join-interval','250ms'] : []),
      path.join(dir, n.id)], { stdio: ['ignore', fd, fd] });
    processes.set(i, child);
  }
  start(0, false);
  const roster = i => raw(i, '/nodes?ver=2&nonvoters&timeout=1s');
  await until(async () => assert.ok((await roster(0)).nodes.some(n => n.leader)));
  start(1,true); start(2,true);
  await until(async () => assert.equal((await roster(0)).nodes.filter(n => n.reachable && n.voter).length,3));
  const marker = await raw(0,'/db/execute?transaction',[
    ['CREATE TABLE nc_workspace_cohort(singleton INTEGER PRIMARY KEY CHECK(singleton=1),cohort_id TEXT NOT NULL,namespace TEXT NOT NULL)'],
    ['INSERT INTO nc_workspace_cohort VALUES(1,?,?)',cohort,namespace]]);
  assert.ok(marker.results.every(entry => !entry.error));
  const profile = { schemaVersion:1, installationId:install, namespace, cohortId:cohort, approvedLocations:nodes.map(n=>n.location),
    nodes, caFile:apiCA.cert,certFile:userTLS.cert,keyFile:userTLS.key,username:'border',passwordFile:pass };
  const profileFile = path.join(dir,'workspace-cohort.json');
  const use = (value = profile) => { file(profileFile,JSON.stringify(value)); return readWorkspaceCohort(profileFile,install); };
  const db = use(); assert.equal(await db.verify(), true);
  assert.equal(db.preferredLocation, nodes[0].location);
  assert.deepEqual(db.approvedLocations, profile.approvedLocations);
  assert.ok(Object.isFrozen(db.approvedLocations));
  await db.execute([['CREATE TABLE proof(id INTEGER PRIMARY KEY, value TEXT NOT NULL)'],
    ['INSERT INTO proof VALUES(1,?)','private case A']]);
  assert.deepEqual(await db.query('SELECT value FROM proof WHERE id=?',[1]), [{ value:'private case A' }]);
  await assert.rejects(db.execute([['INSERT INTO proof VALUES(2,?)','must roll back'], ['INSERT INTO proof VALUES(1,?)','duplicate']]));
  assert.deepEqual(await db.query('SELECT value FROM proof WHERE id=?',[2]),[]);
  await assert.rejects(use({...profile,cohortId:randomUUID()}).verify(),/workspace_residency_refused/);
  assert.throws(() => use({...profile,approvedLocations:[nodes[0].location]}),/workspace_store_config_invalid/);
  await assert.rejects(use({...profile,nodes:nodes.map((n,i)=>i===1?{...n,id:'foreign'}:n)}).verify(),/workspace_residency_refused/);
  const badPins = nodes.map((n,i) => ({...n, spkiSha256: (i+1).toString().padStart(64,'0')}));
  await assert.rejects(use({...profile,nodes:badPins}).verify(),/workspace_store_unavailable/);
  const grantKey = randomBytes(32), request = randomBytes(32).toString('base64url');
  const issuingBorder = createGrantStore(db,namespace,grantKey);
  const receivingBorder = createGrantStore(use(),namespace,grantKey);
  await issuingBorder.create(request,{kind:'browser',request});
  const pendingGrant = await receivingBorder.get('id',request);
  assert.equal(pendingGrant.value.request,request);
  const leader = (await roster(0)).nodes.find(n=>n.leader);
  const leaderIndex = nodes.findIndex(n=>n.id===leader.id);
  await stop(leaderIndex);
  await until(() => db.verify());
  assert.deepEqual(await db.query('SELECT value FROM proof WHERE id=?',[1]), [{ value:'private case A' }]);
  await db.execute([['INSERT INTO proof VALUES(2,?)','after approved-location failover']]);
  const claims = await Promise.allSettled([issuingBorder,receivingBorder].map(border => border.move(pendingGrant,'spent',{})));
  assert.equal(claims.filter(result=>result.status==='fulfilled').length,1);
  assert.equal((await receivingBorder.get('id',request)).stage,'spent');
  const remaining = [...processes.keys()];
  await stop(remaining[0]);
  await assert.rejects(receivingBorder.get('id',request),/workspace_store_unavailable/);
  await assert.rejects(db.query('SELECT value FROM proof WHERE id=?',[1]),/workspace_store_unavailable/);
  await assert.rejects(db.execute([['INSERT INTO proof VALUES(3,?)','must not commit']]),/workspace_store_unavailable/);
  start(remaining[0],false);
  await until(() => db.verify());
  assert.deepEqual(await db.query('SELECT id FROM proof ORDER BY id'),[{id:1},{id:2}]);
  start(leaderIndex,false);
  const elected = await until(async () => {
    const {nodes: members} = await roster(leaderIndex);
    assert.equal(members.filter(n => n.reachable && n.voter).length,3);
    const leaders = members.filter(n => n.reachable && n.leader);
    assert.equal(leaders.length,1);
    return leaders[0];
  });
  const formerLeader = nodes.findIndex(n => n.id === elected.id);
  await Promise.all([...processes.keys()].filter(i => i !== formerLeader).map(stop));
  await assert.rejects(db.query('SELECT value FROM proof WHERE id=?',[2]),/workspace_store_unavailable/);
  await assert.rejects(db.execute([['INSERT INTO proof VALUES(3,?)','stale former leader']]),/workspace_store_unavailable/);
  await stop(formerLeader);
  const listeners = await Promise.all(ports.map(port => new Promise(resolve => {
    const socket = net.connect({host:'127.0.0.1',port});
    socket.on('connect',()=>{socket.destroy();resolve(true);});
    socket.on('error',()=>resolve(false));
  })));
  assert.ok(listeners.every(active => !active));
  t.diagnostic('All campaign child processes exited and all six store ports closed.');
  t.diagnostic('Three voting stores, TLS and credential checks, refused foreign placement, transaction rollback, leader failover, minority refusal and majority recovery passed.');
});

test('spec 209 T039: keep-alive voter connections are pinned per socket and the leader is cached for 1 s', async t => {
  const root = fs.realpathSync(os.tmpdir());
  const dir = fs.mkdtempSync(path.join(root, 'nc209-cohort-'));
  const ca = await issue(dir, 'api-ca');
  const [server, other, client] = await Promise.all([issue(dir, 'api-0', ca), issue(dir, 'api-1', ca), issue(dir, 'border', ca)]);
  const install = randomUUID(), cohort = randomUUID(), namespace = 'installation/' + install;
  const counts = { tls: 0, nodes: 0, queries: 0 };
  const fake = https.createServer({ key: fs.readFileSync(server.key), cert: fs.readFileSync(server.cert),
    ca: fs.readFileSync(ca.cert), requestCert: true, rejectUnauthorized: true, minVersion: 'TLSv1.3' }, (req, res) => {
    let raw = '';
    req.on('data', chunk => raw += chunk);
    req.on('end', () => {
      let reply;
      if (req.url.startsWith('/nodes')) {
        counts.nodes++;
        reply = { nodes: [{ id: 'node0', addr: '127.0.0.1:4002', voter: true, api_addr: origin, reachable: true, leader: true }] };
      } else {
        counts.queries++;
        const [[sql]] = JSON.parse(raw);
        reply = sql.includes('nc_workspace_cohort')
          ? { results: [{ columns: ['cohort_id', 'namespace'], values: [[cohort, namespace]] }] }
          : { results: [{ columns: ['n'], values: [[1]] }] };
      }
      const body = JSON.stringify(reply);
      res.writeHead(200, { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) });
      res.end(body);
    });
  });
  fake.on('secureConnection', () => counts.tls++);
  fake.listen(0, '127.0.0.1');
  await once(fake, 'listening');
  const origin = 'https://127.0.0.1:' + fake.address().port;
  const pass = path.join(dir, 'border.password');
  file(pass, randomBytes(16).toString('hex'));
  const profileFile = path.join(dir, 'workspace-cohort.json');
  const node = { id: 'node0', location: 'location-0', origin, raftAddress: '127.0.0.1:4002', spkiSha256: server.pin };
  const use = pin => {
    file(profileFile, JSON.stringify({ schemaVersion: 1, installationId: install, namespace, cohortId: cohort,
      approvedLocations: ['location-0'], nodes: [{ ...node, spkiSha256: pin }], caFile: ca.cert, certFile: client.cert,
      keyFile: client.key, username: 'border', passwordFile: pass }));
    return readWorkspaceCohort(profileFile, install);
  };
  const db = use(server.pin);
  const wrong = use(other.pin);
  t.after(() => {
    db.close(); wrong.close();
    fake.closeAllConnections(); fake.close();
    fs.rmSync(dir, { recursive: true, force: true });
  });
  for (let i = 0; i < 5; i++) assert.deepEqual(await db.query('SELECT 1 AS n'), [{ n: 1 }]);
  assert.equal(counts.nodes, 1);       // one leader check within the second
  assert.equal(counts.tls, 1);         // one pinned TLS connection, reused
  await sleep(1100);
  await db.query('SELECT 1 AS n');
  assert.equal(counts.nodes, 2);       // the cached leader expired
  // A voter presenting a key other than the pinned one is refused on its first socket.
  await assert.rejects(wrong.query('SELECT 1 AS n'), /workspace_store_unavailable/);
});
