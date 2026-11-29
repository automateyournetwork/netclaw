import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { createPrivateWorkspace } from './private-workspace.js';
import { ProtectedError } from './protected-client.js';
import { Bindings } from './bindings.js';
import { importLegacyWorkspace } from '../../../../scripts/workspace-import.mjs';

const allowed = async () => {};
const verified = async (_subject, operation) => ({ operation, route: 'a'.repeat(64) });
const command = (kind = 'conversation', parent = null, content = '', title = 'Incident') => ({
  action: 'create',
  nonce: randomUUID(),
  kind,
  parent,
  content,
  title,
});
function fixture(t, { runtime, limits, authority = 'group/test/generation' } = {}) {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  const calls = [];
  const store = {
    namespace: authority,
    verify: async () => {},
    query: async (sql, params) => db.prepare(sql).all(...params),
    async execute(batch) {
      db.exec('BEGIN IMMEDIATE');
      try {
        const result = batch.map(([sql, ...params]) => ({
          rows_affected: db.prepare(sql).run(...params).changes,
        }));
        db.exec('COMMIT');
        return result;
      } catch (error) {
        db.exec('ROLLBACK');
        throw error;
      }
    },
  };
  const worker = runtime || {
    verifySubject: verified,
    async dispatch(job) {
      calls.push(job);
      return { state: 'completed', content: 'response for ' + job.subject };
    },
  };
  const service = createPrivateWorkspace(store, worker, { limits });
  const request = (subject, body, check = allowed) => service.request(subject, body, check);
  return { request, db, calls, store };
}

test('each subject owns its conversations, child contents, runtime context, results and retries', async (t) => {
  const { request, calls, db } = fixture(t);
  const one = command(),
    two = { ...one, title: 'Other incident' };
  const [a, b] = await Promise.all([request('alice', one), request('bob', two)]);
  assert.notEqual(a.id, b.id);
  const secret = command('file', a.id, 'alice private diagnostic', 'notes.txt');
  const [file, retried] = await Promise.all([request('alice', secret), request('alice', secret)]);
  assert.deepEqual(file, retried);
  assert.deepEqual(await request('alice', { action: 'lookup', nonce: secret.nonce }), file);
  await assert.rejects(request('bob', { action: 'lookup', nonce: secret.nonce }), {
    code: 'workspace_not_found',
  });
  await assert.rejects(request('bob', { action: 'read', id: file.id }), { code: 'workspace_not_found' });
  await assert.rejects(request('bob', command('canvas', a.id)), { code: 'workspace_not_found' });
  await assert.rejects(request('alice', { ...secret, content: 'other intent' }), {
    code: 'workspace_nonce_conflict',
  });
  await assert.rejects(request('alice', { ...secret, subject: 'bob' }), { code: 'invalid_argument' });
  const msg = command('message', a.id, 'first question');
  const [m, n] = await Promise.all([request('alice', msg), request('alice', msg)]);
  assert.deepEqual(m, n);
  assert.equal(calls.length, 1);
  await request('bob', command('message', b.id, 'other investigation'));
  await request('alice', command('message', a.id, 'follow-up'));
  assert.deepEqual(calls[1].history, []);
  assert.deepEqual(calls[2].history, [
    { role: 'user', content: 'first question' },
    { role: 'assistant', content: 'response for alice' },
  ]);
  const list = await request('bob');
  assert.ok(list.items.every((x) => !('content' in x)));
  assert.ok(!JSON.stringify(list).includes(a.id));
  const events = db.prepare('SELECT subject,action,resource,outcome FROM nc_workspace_audit').all();
  assert.ok(events.some((e) => e.subject === 'bob' && e.outcome === 'workspace_not_found'));
  assert.ok(!JSON.stringify(events).includes(secret.content));
});

test('durable capacity reserves result space and rejects oversubscription independently', async (t) => {
  const { request } = fixture(t, { limits: { items: 3, bytes: 33000, active: 1 } });
  const { id } = await request('a', command());
  await request('a', command('job', id, 'short'));
  assert.equal((await request('a')).items.length, 3);
  await assert.rejects(request('a', command('file', id)), { code: 'workspace_capacity' });
  assert.ok((await request('b', command())).id);
});

test('a pending operation reconciles after losing its reply without a second dispatch', async (t) => {
  let sends = 0,
    statusChecks = 0;
  const runtime = {
    verifySubject: verified,
    async dispatch() {
      sends++;
      throw Error('lost reply');
    },
    async status() {
      statusChecks++;
      return { state: 'completed', content: 'original answer' };
    },
  };
  const { request } = fixture(t, { runtime });
  const { id } = await request('a', command());
  const job = command('job', id, 'private job');
  const original = await request('a', job);
  assert.deepEqual(await request('a', job), original);
  assert.equal((await request('a', { action: 'read', id: original.id })).item.state, 'completed');
  assert.equal(sends, 1);
  assert.equal(statusChecks, 1);
  assert.equal((await request('a')).items.filter((i) => i.kind === 'result').length, 1);
});

test('revocation at final delivery suppresses previously loaded data', async (t) => {
  const { request, store } = fixture(t);
  const { id } = await request('a', command('conversation', null, 'private result'));
  let active = true;
  const verify = async () => {
    if (!active) throw new ProtectedError('session_expired', 401);
  };
  const query = store.query;
  store.query = async (sql, params) => {
    const rows = await query(sql, params);
    active = false;
    return rows;
  };
  await assert.rejects(request('a', { action: 'read', id }, verify), { code: 'session_expired' });
});

test('approved text and binary attachments have distinct terminal exposure', async (t) => {
  const { request, calls } = fixture(t);
  const { id } = await request('a', command());
  const blob = {
    ...command('file', id, Buffer.from([0, 255, 7]).toString('base64'), 'image.dat'),
    encoding: 'base64',
  };
  const stored = await request('a', blob);
  assert.equal((await request('a', { action: 'read', id: stored.id })).item.encoding, 'base64');
  await assert.rejects(request('a', { ...blob, content: 'bad padding' }), { code: 'invalid_argument' });
  await request('a', command('file', id, 'normal public interface log', 'network.txt'));
  const second = (await request('a', command())).id;
  await request('a', command('file', second, 'other conversation', 'other.txt'));
  await request('a', command('terminal', id, 'ls'));
  assert.deepEqual(calls[0].files, [{ name: 'network.txt', content: 'normal public interface log' }]);
});

test('daily provider budget survives completion and is separate for each principal', async (t) => {
  const { request } = fixture(t, { limits: { items: 16, bytes: 100000, active: 2, dailyRuns: 1 } });
  const a = (await request('a', command())).id,
    b = (await request('b', command())).id;
  await request('a', command('message', a, 'first'));
  await assert.rejects(request('a', command('job', a, 'over daily budget')), { code: 'workspace_capacity' });
  await request('b', command('job', b, 'within daily budget'));
});

test('upgrade receipts are atomic, immutable and replay without a provider invocation', async (t) => {
  const { store, calls } = fixture(t);
  const workspace = createPrivateWorkspace(store, {});
  const source = 'c'.repeat(64),
    turns = [
      { role: 'user', content: 'saved' },
      { role: 'assistant', content: 'original reply' },
    ];
  const result = await workspace.importHistory('alice', source, 'Legacy', turns, allowed);
  assert.deepEqual(await workspace.importHistory('alice', source, 'Legacy', turns, allowed), result);
  await assert.rejects(workspace.importHistory('bob', source, 'Legacy', turns, allowed), {
    code: 'workspace_import_conflict',
  });
  await assert.rejects(workspace.importHistory('alice', source, 'Changed', turns, allowed), {
    code: 'workspace_import_conflict',
  });
  assert.deepEqual((await workspace.request('bob', undefined, allowed)).items, []);
  assert.equal((await workspace.request('alice', undefined, allowed)).items.length, 3);
  assert.equal(calls.length, 0);
});

test('original version-two binding imports embedded files privately and leaves external references alone', async (t) => {
  const { store } = fixture(t);
  const home = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'bound-upgrade-')));
  t.after(() => fs.rmSync(home, { recursive: true, force: true }));
  const installation = { home, installationId: randomUUID(), kind: 'openclaw' };
  const bindings = new Bindings(path.join(home, 'hud-bindings'), Date.now, installation);
  const cookie = bindings.create();
  const task = bindings.task(cookie, 'original');
  const sessions = path.join(home, 'agents', 'main', 'sessions');
  fs.mkdirSync(sessions, { recursive: true });
  fs.writeFileSync(
    path.join(sessions, 'sessions.json'),
    JSON.stringify({ [task.gatewayKey]: { sessionId: 'original' } })
  );
  const original = Buffer.from([0, 15, 255]).toString('base64');
  const blocks = [
    { type: 'text', text: 'Incident image' },
    { type: 'image', mimeType: 'image/png', data: original },
    { type: 'image_url', image_url: { url: 'https://example.invalid/outside.png' } },
  ];
  fs.writeFileSync(
    path.join(sessions, 'original.jsonl'),
    JSON.stringify({ type: 'message', message: { role: 'user', content: blocks } })
  );
  const workspace = { ...createPrivateWorkspace(store, {}), placementDigest: 'a'.repeat(64) };
  const principal = { issuer: 'local', subject: 'alice', roles: ['owner'] };
  const results = {
    'owner.features': { named: true },
    'owner.login': { principal, cookie: 'test-only', csrf_token: 'test-only' },
    'owner.session': { principal, installation_id: installation.installationId },
    'owner.workspace_placement': { placement: workspace.placementDigest },
    'owner.logout': {},
  };
  const run = () =>
    importLegacyWorkspace({
      config: { installation, privateWorkspace: { select: () => workspace } },
      bridge: { call: async (method) => results[method] },
      cookie,
      username: 'alice',
      password: 'test-only',
      sourceKind: 'openclaw',
    });
  await run();
  await run();
  const { items } = await workspace.request('alice', undefined, allowed);
  assert.equal(items.length, 3);
  const [file] = items.filter((i) => i.kind === 'file');
  const { item } = await workspace.request('alice', { action: 'read', id: file.id }, allowed);
  assert.equal(item.encoding, 'base64');
  assert.equal(item.content, original);
  await assert.rejects(workspace.request('bob', { action: 'read', id: file.id }, allowed), {
    code: 'workspace_not_found',
  });
  // Only the original gateway's installation-owned inbound media may be opened.
  const outside = path.join(home, `private---${randomUUID()}.png`);
  fs.writeFileSync(outside, 'unrelated', { mode: 0o600 });
  fs.writeFileSync(
    path.join(sessions, 'original.jsonl'),
    JSON.stringify({
      type: 'message',
      message: {
        role: 'user',
        content: 'attachment',
        MediaPath: outside,
        MediaPaths: [outside],
        MediaType: 'image/png',
        MediaTypes: ['image/png'],
      },
    })
  );
  await assert.rejects(run(), /workspace_import_refused/);
  assert.equal((await workspace.request('alice', undefined, allowed)).items.length, 3);
  const ambiguous = bindings.read(cookie);
  ambiguous.version = 1;
  bindings.save(cookie, ambiguous);
  await assert.rejects(run(), /workspace_import_refused/);
});

test('terminal input requires its original owner and keeps the approved worker route', async (t) => {
  const { request, calls } = fixture(t);
  const { id } = await request('a', command());
  const terminal = await request('a', command('terminal', id, 'pwd'));
  const next = { action: 'input', id: terminal.id, nonce: randomUUID(), content: 'ls' };
  await assert.rejects(request('b', next), { code: 'workspace_not_found' });
  const input = await request('a', next);
  assert.deepEqual(await request('a', next), input);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].route, calls[0].route);
  assert.equal(calls[1].parent, id);
  assert.equal((await request('a', { action: 'read', id: input.id })).item.parent, terminal.id);
});

test('unprovisioned worker produces a confirmed pre-admission refusal', async (t) => {
  const runtime = {
    async verifySubject() {
      const error = Error('unprovisioned');
      error.code = 'workspace_runtime_unprovisioned';
      error.status = 409;
      throw error;
    },
  };
  const { request } = fixture(t, { runtime });
  const { id } = await request('a', command()),
    job = command('job', id, 'diagnose');
  await assert.rejects(request('a', job), {
    admission: 'not_submitted',
    code: 'workspace_runtime_unprovisioned',
  });
  await assert.rejects(request('a', { action: 'lookup', nonce: job.nonce }), { code: 'workspace_not_found' });
});

test('file and Canvas edits compare the original revision, enforce ownership and prevent stale overwrites', async (t) => {
  const { request } = fixture(t);
  const { id: root } = await request('a', command());
  for (const kind of ['file', 'canvas']) {
    const { id } = await request('a', command(kind, root, 'original'));
    const { item } = await request('a', { action: 'read', id });
    assert.equal(item.revision, id);
    const op = { action: 'revise', id, nonce: randomUUID(), revision: item.revision, content: 'edited' };
    await assert.rejects(request('b', op), { code: 'workspace_not_found' });
    await request('a', op);
    assert.deepEqual(await request('a', op), { id });
    const fresh = (await request('a', { action: 'read', id })).item;
    assert.equal(fresh.content, 'edited');
    assert.notEqual(fresh.revision, id);
    await assert.rejects(request('a', { ...op, nonce: randomUUID() }), {
      code: 'workspace_revision_changed',
    });
  }
});
