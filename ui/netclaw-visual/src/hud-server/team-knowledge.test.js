import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { createPrivateWorkspace } from './private-workspace.js';
import { createPersonalMemory } from './personal-memory.js';
import { createHash } from 'node:crypto';
import { createTeamKnowledge, MAX_ENTRIES } from './team-knowledge.js';
import { ProtectedError } from './protected-client.js';

function fixture(t) {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  const store = {
    namespace: 'group/unit',
    placementDigest: 'a'.repeat(64),
    verify: async () => {},
    query: (sql, p) => db.prepare(sql).all(...p),
    execute: async (batch) => batch.map(([sql, ...params]) => db.prepare(sql).run(...params)),
  };
  const encoder = async () => [1, ...Array(383).fill(0)];
  const clock = { now: 1_000_000 };
  const service = createTeamKnowledge(store, encoder, { now: () => clock.now });
  const calls = [];
  const feed = [];
  const rows = new Map(),
    src = {
      id: randomUUID(),
      revision: randomUUID(),
      created: 1,
      content: 'Resolved outage. Secret private incident detail.',
    };
  const memory = {
    source: async (s, id, rev) => (s === 'alice' && id === src.id && rev === src.revision ? src : null),
    request: async (s) => ({ memories: s === 'alice' ? [src] : [] }),
  };
  let reader = true,
    valid = true;
  const decided = [];
  function bind(subject, sourceMemory = memory) {
    async function call(q) {
      calls.push(q.op);
      const p = rows.get(q.id);
      if (q.op === 'preview') return { devices: [], baseline: '' };
      if (q.op === 'confirm') {
        rows.set(q.id, {
          ...q,
          state: 'pending',
          author: subject,
          reviewer: null,
          created: 100,
          reviewed: null,
          devices: [],
        });
        return { id: q.id, state: 'pending' };
      }
      if (q.op === 'list')
        return { entries: reader ? [...rows.values()].filter((p) => p.state === 'approved') : [] };
      if (q.op === 'inbox')
        return {
          entries: subject === 'reviewer' ? [...rows.values()].filter((p) => p.state === 'pending') : [],
        };
      if (q.op === 'inspect' && reader && p) return p;
      if (q.op === 'inspect_many') {
        const entries = q.items.map((i) => rows.get(i.id)).filter((r) => r && reader);
        return { entries, unavailable: q.items.length - entries.length };
      }
      if (q.op === 'purged') {
        const purged = feed.filter((e) => e.at > q.after);
        return { purged, now: clock.now };
      }
      if (q.op === 'delete' && subject === 'admin' && p) {
        rows.delete(q.id);
        return { id: q.id, deleted: true };
      }
      if (q.op === 'decide' && subject === 'reviewer') {
        decided.push(q);
        p.state = 'approved';
        p.reviewer = subject;
        p.reviewed = 200;
        return { id: p.id, state: p.state };
      }
      if (q.op === 'verify') return { verified: valid, stale: !valid, checkedAt: 300, reason: 'current check' };
      if (q.op === 'export' && subject === 'admin') return p;
      throw new ProtectedError('knowledge_not_found', 404);
    }
    return service.bind(call, subject, sourceMemory, async () => {}).request;
  }
  const entry = {
    kind: 'incident',
    title: 'Sample incident',
    summary: 'Authentication interrupted on campus.',
    recommendation: 'Reviewed remedy.',
    technologies: ['ISE'],
    profile: '',
    confidence: 'medium',
    supersedes: null,
  };
  return {
    db,
    src,
    entry,
    bind,
    rows,
    calls,
    feed,
    clock,
    revoke: () => {
      reader = false;
    },
    drift: () => {
      valid = false;
    },
    decided: () => decided,
  };
}

test('only exact owner projection is staged, visible after approval, deduplicated, and recommendations and optional export are gated', async (t) => {
  const f = fixture(t),
    author = f.bind('alice'),
    review = f.bind('reviewer'),
    reader = f.bind('reader');
  const args = { memoryId: f.src.id, memoryRevision: f.src.revision, entry: f.entry };
  await assert.rejects(reader({ action: 'knowledge_preview', ...args }), { code: 'knowledge_source_changed' });
  const preview = await author({ action: 'knowledge_preview', ...args });
  assert(!JSON.stringify(preview).includes('Secret private'));
  assert.equal(f.db.prepare('SELECT count(*) AS n FROM nc_team_knowledge').get().n, 0);
  const confirm = { action: 'knowledge_confirm', ...args, id: preview.id, digest: preview.digest };
  await assert.rejects(author({ ...confirm, entry: { ...f.entry, title: 'Substitution' } }), {
    code: 'knowledge_revision_changed',
  });
  await author(confirm);
  assert.deepEqual((await reader({ action: 'knowledge_search', query: '' })).entries, []);
  const queue = await review({ action: 'knowledge_inbox' });
  const item = queue.entries[0];
  assert.equal(item.recommendation, 'Reviewed remedy.');
  const ref = { id: item.id, digest: item.digest };
  await review({ action: 'knowledge_decide', ...ref, decision: 'approve' });
  const visible = (await reader({ action: 'knowledge_search', query: 'campus' })).entries[0];
  assert.equal(visible.recommendation, undefined);
  assert.equal((await reader({ action: 'knowledge_verify', ...ref })).recommendation, 'Reviewed remedy.');
  f.drift();
  assert.equal((await reader({ action: 'knowledge_verify', ...ref })).recommendation, undefined);
  await assert.rejects(reader({ action: 'knowledge_card', ...ref }), { code: 'knowledge_not_found' });
  const card = await f.bind('admin')({ action: 'knowledge_card', ...ref });
  assert.deepEqual(Object.keys(card).sort(), ['approvedAt', 'digest', 'id', 'title', 'type']);
  const second = { ...args, entry: { ...f.entry, title: 'Related finding' } };
  const related = await author({ action: 'knowledge_preview', ...second });
  await author({ action: 'knowledge_confirm', ...second, id: related.id, digest: related.digest });
  assert.deepEqual((await review({ action: 'knowledge_inbox' })).entries[0].duplicates, [item.id]);
  f.revoke();
  assert.equal((await reader({ action: 'knowledge_search', query: '' })).entries.length, 0);
  f.src.revision = randomUUID();
  await assert.rejects(author(confirm), { code: 'knowledge_source_changed' });
});

test('at six weeks the approved projection survives the purge of its private 30-day source', async (t) => {
  const f = fixture(t);
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  let clock = 1700000000000;
  const store = {
    namespace: 'private',
    verify: async () => {},
    query: (sql, p) => db.prepare(sql).all(...p),
    execute: async (statements) =>
      statements.map(([sql, ...args]) => ({ rows_affected: db.prepare(sql).run(...args).changes })),
  };
  const memory = createPersonalMemory(store, () => clock, 30);
  const privateWorkspace = createPrivateWorkspace(
    store,
    {
      verifySubject: async () => ({ operation: 'message', route: 'a'.repeat(64) }),
      dispatch: async () => ({ state: 'completed', content: 'Acknowledged.' }),
    },
    { now: () => clock, retentionDays: 30 },   // spec 209: the default is now 90; this test keeps a 30-day source
  );
  const create = (kind, parent, content) =>
    privateWorkspace.request(
      'alice',
      { action: 'create', nonce: randomUUID(), kind, title: 'Observation', parent, content },
      async () => {},
    );
  const conversation = await create('conversation', null, '');
  await create(
    'message',
    conversation.id,
    'Intermittent campus failures were resolved. Private source detail.',
  );
  const {
    memories: [src],
  } = await memory.request('alice', { action: 'memory_list' });
  const author = f.bind('alice', memory);
  const args = { memoryId: src.id, memoryRevision: src.revision, entry: f.entry };
  const { id, digest } = await author({ action: 'knowledge_preview', ...args });
  await author({ action: 'knowledge_confirm', ...args, id, digest });
  await f.bind('reviewer')({ action: 'knowledge_decide', id, digest, decision: 'approve' });
  clock += 42 * 86400000;
  await privateWorkspace.purgeMemories();
  assert.equal(await memory.source('alice', src.id, src.revision), null);
  const [hit] = (
    await f.bind('reader', memory)({ action: 'knowledge_search', query: 'campus endpoint issues' })
  ).entries;
  assert.equal(hit.id, id);
  assert(!JSON.stringify(hit).includes('Private source detail.'));
  assert.equal(hit.sourceAt, src.created);
});

test('spec 209 FR-034: knowledge_decide forwards an optional confirmation method and refuses unknown values', async (t) => {
  const f = fixture(t),
    author = f.bind('alice');
  const args = { memoryId: f.src.id, memoryRevision: f.src.revision, entry: f.entry };
  const { id, digest } = await author({ action: 'knowledge_preview', ...args });
  await author({ action: 'knowledge_confirm', ...args, id, digest });
  const review = f.bind('reviewer');
  await assert.rejects(review({ action: 'knowledge_decide', id, digest, decision: 'approve', confirmation_method: 'face' }), {
    code: 'invalid_argument',
  });
  await assert.rejects(review({ action: 'knowledge_inbox', confirmation_method: 'biometric' }), { code: 'invalid_argument' });
  assert.equal(
    (await review({ action: 'knowledge_decide', id, digest, decision: 'approve', confirmation_method: 'passcode' })).state,
    'approved',
  );
  assert.equal(f.decided().at(-1).confirmation_method, 'passcode');
});

const sha = (obj) => createHash('sha256').update(JSON.stringify(obj)).digest('hex');
const pointerOf = (digest) =>
  [digest.slice(0, 8), digest.slice(8, 12), '5' + digest.slice(13, 16), 'a' + digest.slice(17, 20), digest.slice(20, 32)].join('-');

async function staged(f, author, title = 'Sample incident') {
  const args = { memoryId: f.src.id, memoryRevision: f.src.revision, entry: { ...f.entry, title } };
  const preview = await author({ action: 'knowledge_preview', ...args });
  return { args, preview, confirm: { action: 'knowledge_confirm', ...args, id: preview.id, digest: preview.digest } };
}

test('spec 209 T039: confirm reaches the authority before the cohort, and a retry completes a lost write', async (t) => {
  const f = fixture(t),
    author = f.bind('alice');
  const { confirm } = await staged(f, author);
  const count = () => f.db.prepare('SELECT count(*) AS n FROM nc_team_knowledge').get().n;
  // The authority refuses: nothing is written to the cohort.
  const refusing = f.bind('alice');
  const original = f.rows.set.bind(f.rows);
  f.rows.set = (k, v) => {
    if (v?.op === 'confirm') throw Object.assign(new Error('team_knowledge_author_quota'), { code: 'team_knowledge_author_quota' });
    return original(k, v);
  };
  await assert.rejects(refusing(confirm), { code: 'team_knowledge_author_quota' });
  assert.equal(count(), 0);
  f.rows.set = original;
  assert.equal((await author(confirm)).state, 'pending');
  assert.equal(count(), 1);
  // A retry after the cohort row went missing writes it again.
  f.db.prepare('DELETE FROM nc_team_knowledge').run();
  assert.equal((await author(confirm)).state, 'pending');
  assert.equal(count(), 1);
});

test('spec 209 T039: the inbox re-checks the top results with one batched inspect_many and skips missing content', async (t) => {
  const f = fixture(t),
    author = f.bind('alice'),
    review = f.bind('reviewer');
  for (const title of ['First finding', 'Second finding', 'Third finding']) await author((await staged(f, author, title)).confirm);
  f.db.prepare("DELETE FROM nc_team_knowledge WHERE document LIKE '%Third finding%'").run();
  f.calls.length = 0;
  const queue = await review({ action: 'knowledge_inbox' });
  assert.equal(queue.entries.length, 2);
  assert.equal(queue.unavailable, 1);
  assert.deepEqual(f.calls.filter((op) => op.startsWith('inspect')), ['inspect_many']);
  assert.equal(f.calls.filter((op) => op === 'inbox').length, 1);
});

test('spec 209 T039: an administrator delete removes the authority pointer and the cohort content', async (t) => {
  const f = fixture(t),
    author = f.bind('alice');
  const { preview, confirm } = await staged(f, author);
  await author(confirm);
  const ref = { id: preview.id, digest: preview.digest };
  await assert.rejects(f.bind('reader')({ action: 'knowledge_delete', ...ref }), { code: 'knowledge_not_found' });
  assert.equal(f.db.prepare('SELECT count(*) AS n FROM nc_team_knowledge').get().n, 1);
  assert.deepEqual(await f.bind('admin')({ action: 'knowledge_delete', ...ref }), { id: preview.id, deleted: true });
  assert.equal(f.db.prepare('SELECT count(*) AS n FROM nc_team_knowledge').get().n, 0);
});

test('spec 209 T039: the purge loop removes purged digests at most once a minute', async (t) => {
  const f = fixture(t),
    author = f.bind('alice');
  const { preview, confirm } = await staged(f, author);
  await author(confirm);
  const count = () => f.db.prepare('SELECT count(*) AS n FROM nc_team_knowledge').get().n;
  f.feed.push({ digest: preview.digest, at: f.clock.now + 1 });
  f.clock.now += 10;
  await author({ action: 'knowledge_search', query: '' });   // within the minute of the confirm's purge pass
  assert.equal(count(), 1);
  f.clock.now += 60_000;
  f.calls.length = 0;
  await author({ action: 'knowledge_search', query: '' });
  assert.equal(count(), 0);
  assert.equal(f.calls.filter((op) => op === 'purged').length, 1);
  await author({ action: 'knowledge_search', query: '' });
  assert.equal(f.calls.filter((op) => op === 'purged').length, 1);
});

test('spec 209 T040: 10,000 entries are searched in under 30 s with one embed call and documents for 32', async (t) => {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  let documentReads = 0;
  const store = {
    namespace: 'group/scale',
    placementDigest: 'b'.repeat(64),
    verify: async () => {},
    query: (sql, p) => {
      if (sql.includes('document') && !sql.includes('count')) documentReads += JSON.parse(p[1] ?? '[]').length;
      return db.prepare(sql).all(...p);
    },
    execute: async (batch) => batch.map(([sql, ...params]) => db.prepare(sql).run(...params)),
  };
  let embeds = 0;
  const service = createTeamKnowledge(store, async () => {
    embeds++;
    return [1, ...Array(383).fill(0)];
  });
  await service.ready();
  const pointers = [];
  const insert = db.prepare('INSERT INTO nc_team_knowledge(ns,digest,document,embedding) VALUES(?,?,?,?)');
  db.exec('BEGIN');
  for (let i = 0; i < MAX_ENTRIES; i++) {
    const doc = { schema: 1, n: i, entry: { kind: 'incident', title: 'Finding ' + i, summary: 's', technologies: [], recommendation: '' } };
    const digest = sha(doc);
    const vector = Array(384).fill(0);
    vector[0] = 0.4 + (i % 100) / 200;
    vector[1] = Math.sqrt(1 - vector[0] ** 2);
    insert.run('group/scale', digest, JSON.stringify(doc), JSON.stringify(vector));
    pointers.push({ id: pointerOf(digest), digest, state: 'approved', author: 'a', reviewer: 'r', created: i,
      reviewed: i, devices: [] });
  }
  db.exec('COMMIT');
  let listings = 0;
  const call = async (q) => {
    if (q.op === 'list') {
      listings++;
      return { entries: pointers };
    }
    if (q.op === 'purged') return { purged: [], now: 1 };
    throw new ProtectedError('knowledge_not_found', 404);
  };
  const request = service.bind(call, 'reader', {}, async () => {}).request;
  const started = Date.now();
  const result = await request({ action: 'knowledge_search', query: 'campus outage' });
  assert(Date.now() - started < 30000);
  assert.equal(embeds, 1);
  assert.equal(listings, 1);
  assert.equal(result.entries.length, 32);
  assert.equal(documentReads, 32);
  assert.equal(service.cacheSize(), MAX_ENTRIES);
  // A second search is served from the vector cache.
  await request({ action: 'knowledge_search', query: 'campus outage' });
  assert.equal(embeds, 2);
  assert.equal(listings, 2);
});
