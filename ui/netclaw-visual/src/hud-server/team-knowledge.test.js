import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { createPrivateWorkspace } from './private-workspace.js';
import { createPersonalMemory } from './personal-memory.js';
import { createTeamKnowledge } from './team-knowledge.js';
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
  const service = createTeamKnowledge(store, encoder);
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
    { now: () => clock },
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
