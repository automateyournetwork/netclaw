// Spec 209 T046 / SC-005 (HUD part): 100 subjects over three years of private-workspace use stay
// bounded. Every week each subject opens a conversation and sends a message (a real request, so the
// memory capture, workspace audit and command rows are the production ones). The weekly purge runs
// the real conversation, audit and memory retention with the 90-day defaults after the audit is
// delivered and exported. Retained rows track 90 days of volume, nothing recent is lost, and no
// conversation is ever left partially purged.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import test from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { createPrivateWorkspace } from './private-workspace.js';

const DAY = 86_400_000;
const WEEK = 7 * DAY;
const START = Date.UTC(2027, 0, 1);
const SUBJECTS = 100;
const WEEKS = Math.floor(1095 / 7) + 1;
const RETENTION_DAYS = 90;
const allowed = async () => {};

function storeFor(db) {
  return {
    namespace: 'group/growth/generation',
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

const count = (db, sql, ...args) => db.prepare(sql).get(...args).n;
const memoryRows = db => db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'nc_memory_%' AND name<>'nc_memory_collection'")
  .all().reduce((sum, { name }) => sum + count(db, `SELECT COUNT(*) AS n FROM ${name}`), 0);

test('three years of 100 subjects keep workspace, audit and memory rows within 90 days of volume', async t => {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  const clock = { ms: START };
  const worker = {
    verifySubject: async (_s, operation) => ({ operation, route: 'a'.repeat(64) }),
    async dispatch(job) { return { state: 'completed', content: 'reply to ' + job.id }; },
  };
  const service = createPrivateWorkspace(storeFor(db), worker,
    { now: () => clock.ms, retentionDays: RETENTION_DAYS, conversationDays: RETENTION_DAYS });
  await service.ready();
  const subjects = Array.from({ length: SUBJECTS }, (_, i) => `subject-${String(i).padStart(3, '0')}`);
  const destination = 'installation-growth';
  const deliver = async rows => rows.map(row => ({ event: row.event, commit: 'c'.repeat(40) }));
  const roots = [];
  let perWeekItems = 0;
  let perWeekAudit = 0;   // the busiest week: memory recall adds reference rows once memories exist
  const top = () => db.prepare('SELECT COALESCE(MAX(rowid), 0) AS n FROM nc_workspace_audit').get().n;
  let peak = { items: 0, audit: 0, memory: 0 };

  for (let week = 0; week < WEEKS; week++) {
    clock.ms = START + week * WEEK;
    const items = count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item');
    const auditTop = top();
    for (const subject of subjects) {
      clock.ms += 1000;
      const conversation = await service.request(subject, { action: 'create', nonce: randomUUID(), kind: 'conversation',
        parent: null, content: '', title: `Week ${week}` }, allowed);
      await service.request(subject, { action: 'create', nonce: randomUUID(), kind: 'message', parent: conversation.id,
        content: `Week ${week}: the uplink for ${subject} uses optic ${week % 7}.`, title: 'Incident' }, allowed);
      roots.push({ subject, id: conversation.id, week });
    }
    if (week === 0) perWeekItems = count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item') - items;
    clock.ms = START + (week + 1) * WEEK - DAY;
    while (await service.flushAudit(destination, deliver)) { /* drain to GAIT */ }
    const cutoff = clock.ms - RETENTION_DAYS * DAY;
    await service.purgeRetention({ conversationCutoff: cutoff, auditCutoff: cutoff, watermarkMs: clock.ms - DAY, destination });
    await service.purgeMemories();
    perWeekAudit = Math.max(perWeekAudit, top() - auditTop);
    // Nothing older than 90 days survives a purge, except the kept highest audit row.
    const oldest = db.prepare("SELECT MIN(at) AS at FROM nc_workspace_audit WHERE rowid<(SELECT MAX(rowid) FROM nc_workspace_audit)").get().at;
    if (oldest !== null) assert.ok(oldest >= cutoff, `week ${week}: audit row older than the cutoff`);
    assert.equal(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item WHERE created<? AND parent IS NULL AND id NOT IN ' +
      '(SELECT parent FROM nc_workspace_item WHERE parent IS NOT NULL AND created>=?)', cutoff, cutoff), 0, `week ${week}: expired tree kept`);
    peak = {
      items: Math.max(peak.items, count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item')),
      audit: Math.max(peak.audit, count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_audit')),
      memory: Math.max(peak.memory, memoryRows(db)),
    };
  }

  const window = Math.ceil(RETENTION_DAYS / 7) + 1;   // 90 days plus the week between purges
  assert.ok(perWeekItems >= 2 * SUBJECTS && perWeekAudit >= 2 * SUBJECTS, `${perWeekItems} ${perWeekAudit}`);
  assert.ok(peak.items <= window * perWeekItems, `items ${peak.items} > ${window} weeks of ${perWeekItems}`);
  assert.ok(peak.audit <= window * perWeekAudit, `audit ${peak.audit} > ${window} weeks of ${perWeekAudit}`);
  assert.ok(peak.memory <= window * SUBJECTS, `memories ${peak.memory}`);
  // Commands, revisions and knowledge use go with their items.
  const items = count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item');
  assert.ok(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_command') <= items);
  assert.ok(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_revision') <= items);

  // Purge correctness: a tree is either whole or gone; the last 90 days are whole.
  const recentWeek = WEEKS - Math.floor(RETENTION_DAYS / 7) + 1;
  for (const { subject, id, week } of roots.filter((_, i) => i % 97 === 0)) {
    const tree = count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item WHERE subject=? AND (id=? OR parent=?)', subject, id, id);
    if (week >= recentWeek) assert.ok(tree >= 2, `recent tree ${id} (week ${week}) lost rows`);
    const orphans = count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_item WHERE subject=? AND parent=? AND NOT EXISTS ' +
      '(SELECT 1 FROM nc_workspace_item p WHERE p.subject=? AND p.id=?)', subject, id, subject, id);
    assert.equal(orphans, 0, `partial tree ${id}`);
  }
  // The delivery table never outgrows the audit it confirms, and the highest audit row survives.
  assert.ok(count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_audit_delivery') <= count(db, 'SELECT COUNT(*) AS n FROM nc_workspace_audit'));
});
