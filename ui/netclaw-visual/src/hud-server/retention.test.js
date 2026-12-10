// Spec 209 T042 (A-15, FR-022, D-5, D-6): HUD purges of conversation trees and workspace audit,
// expired reads, memory retention reconciliation, and erasure redaction in model history.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import test from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { createPrivateWorkspace } from './private-workspace.js';

const DAY = 86_400_000;
const allowed = async () => {};
const command = (kind = 'conversation', parent = null, content = '', title = 'Incident') =>
  ({ action: 'create', nonce: randomUUID(), kind, parent, content, title });

function storeFor(db) {
  return {
    namespace: 'group/test/generation',
    verify: async () => {},
    query: async (sql, params) => db.prepare(sql).all(...params),
    async execute(batch) {
      db.exec('BEGIN IMMEDIATE');
      try {
        const result = batch.map(([sql, ...params]) => ({ rows_affected: db.prepare(sql).run(...params).changes }));
        db.exec('COMMIT');
        return result;
      } catch (error) { db.exec('ROLLBACK'); throw error; }
    },
  };
}

function fixture(t, options = {}) {
  const db = options.db || new DatabaseSync(':memory:');
  if (!options.db) t.after(() => db.close());
  const clock = options.clock || { ms: 1_800_000_000_000 };
  const calls = [];
  const worker = {
    verifySubject: async (_s, operation) => ({ operation, route: 'a'.repeat(64) }),
    async dispatch(job) { calls.push(job); return { state: 'completed', content: 'reply to ' + job.id }; },
  };
  const service = createPrivateWorkspace(storeFor(db), worker, { now: () => clock.ms, ...options.workspace });
  const request = (subject, body) => service.request(subject, body, allowed);
  return { db, clock, calls, service, request };
}

const count = (db, sql, ...args) => db.prepare(sql).get(...args).n;

test('a conversation tree past the cutoff goes whole with its related rows; in-flight and recent trees stay', async t => {
  const { db, clock, service, request } = fixture(t);
  const old = await request('alice', command());
  await request('alice', command('message', old.id, 'The Atlas uplink uses the orange optic.'));
  const busy = await request('alice', command());
  const busyMessage = await request('alice', command('message', busy.id, 'The Pulsar uplink uses the blue optic.'));
  db.prepare("UPDATE nc_workspace_item SET state='running' WHERE id=?").run(busyMessage.id);
  clock.ms += 40 * DAY;
  const recent = await request('alice', command());
  const before = count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_command WHERE id IN (SELECT id FROM nc_workspace_item WHERE parent=? OR id=?)', old.id, old.id);
  assert.ok(before >= 2);
  const removed = await service.purgeRetention({ conversationCutoff: clock.ms - 30 * DAY });
  assert.equal(removed.trees, 1);
  assert.ok(removed.items >= 3);   // conversation, message and its result
  assert.equal(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item WHERE id=? OR parent=?', old.id, old.id), 0);
  assert.equal(count(db, "SELECT COUNT(*) AS n FROM nc_workspace_item WHERE kind='result' AND parent NOT IN (SELECT id FROM nc_workspace_item)"), 0);
  assert.equal(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_command WHERE id NOT IN (SELECT id FROM nc_workspace_item)'), 0);
  assert.equal(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item WHERE id IN (?,?,?)', busy.id, busyMessage.id, recent.id), 3);
  assert.equal(count(db, "SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE action='retention_purge' AND outcome='conversations'"), 1);
  assert.deepEqual(await service.purgeRetention({ conversationCutoff: clock.ms - 30 * DAY }), { trees: 0, items: 0, audit: 0 });
});

test('a tree past its retention reads as expired, never as a partial tree', async t => {
  const { clock, request } = fixture(t, { workspace: { conversationDays: 1 } });
  const conversation = await request('alice', command());
  const message = await request('alice', command('message', conversation.id, 'The Atlas uplink uses the orange optic.'));
  assert.equal((await request('alice', { action: 'read', id: message.id })).item.id, message.id);
  clock.ms += 2 * DAY;
  for (const id of [conversation.id, message.id])
    await assert.rejects(request('alice', { action: 'read', id }), { code: 'workspace_expired', status: 410 });
});

test('T046: the expired-tree check reads only the named tree, so a read never scans the whole workspace', async t => {
  const { db, clock, request } = fixture(t, { workspace: { conversationDays: 1 } });
  const plans = [];
  const query = db.prepare.bind(db);
  db.prepare = sql => {
    if (sql.includes('RECURSIVE up(')) plans.push(query('EXPLAIN QUERY PLAN ' + sql).all(...new Array(4).fill(null)));
    return query(sql);
  };
  t.after(() => { db.prepare = query; });
  // Another subject's history is not this tree's activity.
  const bob = await request('bob', command());
  const alice = await request('alice', command());
  const message = await request('alice', command('message', alice.id, 'The Atlas uplink uses the orange optic.'));
  clock.ms += 2 * DAY;
  await request('bob', command('message', bob.id, 'The Pulsar uplink uses the blue optic.'));
  await assert.rejects(request('alice', { action: 'read', id: message.id }), { code: 'workspace_expired', status: 410 });
  assert.equal((await request('bob', { action: 'read', id: bob.id })).item.id, bob.id);
  assert.ok(plans.length >= 2);
  // Every access to the item table is bounded to this subject (the old check walked the whole namespace).
  for (const plan of plans) {
    const items = plan.filter(step => /^(SCAN|SEARCH) (i|r|nc_workspace_item)\b/.test(step.detail));
    assert.ok(items.length && items.every(step => step.detail.startsWith('SEARCH') && step.detail.includes('subject=?')),
      JSON.stringify(plan.map(step => step.detail)));
  }
});

test('T046: a corrupted parent cycle ends the expired-tree walk instead of hanging the request', async t => {
  const { db, clock, request } = fixture(t, { workspace: { conversationDays: 1 } });
  const root = await request('alice', command());
  const message = await request('alice', command('message', root.id, 'The Atlas uplink uses the orange optic.'));
  // Point the conversation at its own message: up() would otherwise recurse forever.
  db.prepare('UPDATE nc_workspace_item SET parent=? WHERE id=?').run(message.id, root.id);
  clock.ms += 2 * DAY;
  // No root is reachable, so the tree is not expired-by-retention; the read completes either way.
  const outcome = await request('alice', { action: 'read', id: message.id }).then(() => 'read', e => e.code);
  assert.ok(['read', 'workspace_expired', 'workspace_not_found'].includes(outcome), outcome);
});

test('workspace audit is pruned only when delivered, past the cutoff, at or below the watermark, and never the highest row', async t => {
  const { db, clock, service, request } = fixture(t);
  for (let i = 0; i < 3; i++) await request('alice', command());
  const destination = 'installation-1';
  const project = async rows => rows.map(row => ({ event: row.event, commit: 'c'.repeat(40) }));
  while (await service.flushAudit(destination, project)) { /* drain */ }
  const total = count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_audit');
  clock.ms += 100 * DAY;
  const cutoff = clock.ms - 90 * DAY;
  // No verified export: nothing goes.
  assert.equal((await service.purgeRetention({ auditCutoff: cutoff, watermarkMs: null, destination })).audit, 0);
  // Undelivered rows (after the cursor) stay even with a watermark.
  await request('alice', command());   // new rows, not yet delivered, newer than the cutoff anyway
  const removed = await service.purgeRetention({ auditCutoff: clock.ms + 1, watermarkMs: clock.ms + 1, destination });
  assert.ok(removed.audit >= 1 && removed.audit <= total);
  const cursor = db.prepare('SELECT seq FROM nc_workspace_audit_cursor WHERE destination=?').get(destination).seq;
  assert.equal(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE rowid<=? AND action<>?', cursor, 'retention_purge') , 0);
  assert.ok(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE rowid>?', cursor) >= 1);
  assert.equal(count(db, "SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE action='retention_purge' AND outcome='audit'"), 1);
});

test('the highest audit row survives even when every row qualifies', async t => {
  const { db, clock, service, request } = fixture(t);
  await request('alice', command());
  const destination = 'installation-1';
  while (await service.flushAudit(destination, async rows => rows.map(r => ({ event: r.event, commit: 'c'.repeat(40) })))) { /* drain */ }
  const highest = db.prepare('SELECT MAX(rowid) AS n FROM nc_workspace_audit').get().n;
  clock.ms += DAY;
  await service.purgeRetention({ auditCutoff: clock.ms, watermarkMs: clock.ms, destination });
  assert.ok(db.prepare('SELECT 1 FROM nc_workspace_audit WHERE rowid=?').get(highest));
});

test('the delivery cursor advances only over the confirmed prefix and adopts the legacy table', async t => {
  const { db, service, request } = fixture(t);
  await request('alice', command());
  await request('alice', command());
  const rows = db.prepare('SELECT rowid AS seq,event FROM nc_workspace_audit ORDER BY rowid').all();
  // Legacy: the first row was delivered through the old anti-join table.
  db.prepare('INSERT INTO nc_workspace_audit_delivery VALUES(?,?,?)').run('dest', rows[0].event, 'c'.repeat(40));
  let seen = [];
  await service.flushAudit('dest', async batch => { seen = batch; return [{ event: batch[1].event, commit: 'x' }]; });
  assert.equal(seen[0].event, rows[1].event);                         // the legacy-delivered row is skipped
  assert.deepEqual(Object.keys(seen[0]).sort(), ['action', 'at', 'event', 'ns', 'outcome', 'resource', 'subject']);
  assert.equal(db.prepare('SELECT seq FROM nc_workspace_audit_cursor').get().seq, rows[0].seq);   // row 2 unconfirmed: no advance
  await service.flushAudit('dest', async batch => batch.map(r => ({ event: r.event, commit: 'x' })));
  assert.ok(db.prepare('SELECT seq FROM nc_workspace_audit_cursor').get().seq >= rows.at(-1).seq);
});

test('D-5: a shorter retention shortens existing memories with an audit row; a longer one only affects new captures', async t => {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  const clock = { ms: 1_800_000_000_000 };
  const first = fixture(t, { db, clock, workspace: { retentionDays: 90 } });
  const conversation = await first.request('alice', command());
  await first.request('alice', command('message', conversation.id, 'The Atlas uplink uses the orange optic.'));
  const [entry] = (await first.request('alice', { action: 'memory_list' })).memories;
  assert.equal(entry.expires - entry.created, 90 * DAY);
  const longer = fixture(t, { db, clock, workspace: { retentionDays: 120 } });
  await longer.service.purgeMemories();
  assert.equal((await longer.request('alice', { action: 'memory_list' })).memories[0].expires, entry.expires);
  assert.equal(count(db, "SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE action='memory_retention_changed'"), 0);
  const shorter = fixture(t, { db, clock, workspace: { retentionDays: 30 } });
  await shorter.service.purgeMemories();
  assert.equal((await shorter.request('alice', { action: 'memory_list' })).memories[0].expires, entry.created + 30 * DAY);
  assert.equal(count(db, "SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE action='memory_retention_changed'"), 1);
  await shorter.service.purgeMemories();   // idempotent: no second audit row
  assert.equal(count(db, "SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE action='memory_retention_changed'"), 1);
});

test('D-6: an erased memory and the replies to it leave model history; the user still sees their text', async t => {
  const { db, calls, request } = fixture(t);
  const conversation = await request('alice', command());
  const secretish = 'The Atlas uplink uses the orange optic.';
  const source = await request('alice', command('message', conversation.id, secretish));
  const [entry] = (await request('alice', { action: 'memory_list' })).memories;
  assert.equal(entry.id, source.id);
  await request('alice', { action: 'memory_erase', id: entry.id, revision: entry.revision });
  await request('alice', command('message', conversation.id, 'Which optic does the Atlas uplink use now?'));
  const history = calls.at(-1).history;
  assert.ok(!JSON.stringify(calls.at(-1).references).includes('orange'));
  assert.ok(!JSON.stringify(history).includes('orange'));
  assert.ok(!JSON.stringify(history).includes('reply to ' + source.id));
  const read = (await request('alice', { action: 'read', id: source.id })).item;
  assert.equal(read.content, secretish);
  assert.equal(read.erasedFromMemory, true);
  assert.equal(count(db, "SELECT COUNT(*) AS n FROM nc_workspace_audit WHERE action='memory_source_redacted' AND resource=?", source.id), 1);
  assert.ok(!JSON.stringify(db.prepare('SELECT * FROM nc_workspace_audit').all()).includes('orange'));
});

test('a memory correction carrying a secret is refused without echoing it', async t => {
  const { db, request } = fixture(t);
  const conversation = await request('alice', command());
  await request('alice', command('message', conversation.id, 'The Atlas uplink uses the orange optic.'));
  const [entry] = (await request('alice', { action: 'memory_list' })).memories;
  const content = 'The Atlas password: hunter2-fixture';
  await assert.rejects(request('alice', { action: 'memory_correct', id: entry.id, revision: entry.revision, content }),
    { code: 'secret_in_text', status: 400 });
  assert.ok(!JSON.stringify(db.prepare('SELECT * FROM nc_workspace_audit').all()).includes('hunter2'));
  // Automatic capture skips a secret-bearing message silently.
  await request('alice', command('message', conversation.id, 'Bearer abc.def is the uplink credential for Atlas.'));
  assert.equal((await request('alice', { action: 'memory_list' })).memories.length, 1);
});
