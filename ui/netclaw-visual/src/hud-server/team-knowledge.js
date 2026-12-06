import { createHash } from 'node:crypto';
import { confirmationMethod, ProtectedError } from './protected-client.js';

const collection = 'knowledge:team';
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const isId = (value) => typeof value === 'string' && uuid.test(value);
const digestPattern = /^[a-f0-9]{64}$/;
const kinds = [
  'topology',
  'inventory',
  'dependency',
  'procedure',
  'root_cause',
  'solution',
  'workaround',
  'standard',
  'incident',
];
const confidence = ['low', 'medium', 'high'];
const fields = [
  'kind',
  'title',
  'summary',
  'recommendation',
  'technologies',
  'profile',
  'confidence',
  'supersedes',
];
const sourceFields = ['memoryId', 'memoryRevision', 'entry'];
const actions = {
  knowledge_suggestions: [],
  knowledge_preview: sourceFields,
  knowledge_confirm: [...sourceFields, 'id', 'digest'],
  knowledge_search: ['query'],
  knowledge_inbox: [],
  knowledge_verify: ['id', 'digest'],
  knowledge_decide: ['id', 'digest', 'decision'],
  knowledge_card: ['id', 'digest'],
};
const exact = (obj, keys) =>
  obj &&
  !Array.isArray(obj) &&
  typeof obj === 'object' &&
  Object.keys(obj).length === keys.length &&
  keys.every((k) => Object.hasOwn(obj, k));
const fail = (code, status) => {
  throw new ProtectedError(code, status);
};
const hash = (obj) => createHash('sha256').update(JSON.stringify(obj)).digest('hex');
const text = (s, max) =>
  typeof s === 'string' &&
  s.trim().length > 0 &&
  Buffer.byteLength(s) <= max &&
  !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/u.test(s);
const same = (a, b) => a.id === b.id && a.digest === b.digest && a.state === b.state;
const dot = (a, b) => a.reduce((sum, f, i) => sum + f * b[i], 0);
const reusable =
  /\b(?:resolved|root causes?|fixed|workarounds?|standards?|policy|policies|depends on|topology|inventory|platforms?|procedures?|incidents?|failures?|configured|upgraded|replaced|mitigated|restored|validated)\b/i;
function normalized(e) {
  if (
    !exact(e, fields) ||
    !kinds.includes(e.kind) ||
    !text(e.title, 160) ||
    !text(e.summary, 2048) ||
    typeof e.recommendation !== 'string' ||
    (e.recommendation !== '' && !text(e.recommendation, 2048)) ||
    !Array.isArray(e.technologies) ||
    e.technologies.length > 12 ||
    !e.technologies.every((t) => text(t, 80)) ||
    typeof e.profile !== 'string' ||
    (e.profile && !/^[a-z][a-z0-9-]{0,63}$/.test(e.profile)) ||
    !confidence.includes(e.confidence) ||
    (e.supersedes !== null && !isId(e.supersedes))
  )
    fail('invalid_argument', 400);
  return Object.fromEntries(fields.map((key) => [key, e[key]]));
}
const statement = `CREATE TABLE IF NOT EXISTS nc_team_knowledge (
  ns TEXT NOT NULL, digest TEXT NOT NULL, document TEXT NOT NULL, embedding TEXT NOT NULL,
  PRIMARY KEY(ns,digest))`;

/** The cohort stores content. Only the named authority can make its digest visible. */
export function createTeamKnowledge(store, embed) {
  const placement = store.placementDigest;
  const ns = store.namespace;
  let setup;
  async function ready() {
    await store.verify();
    setup ??= store.execute([[statement]]).catch((e) => {
      setup = undefined;
      throw e;
    });
    await setup;
  }
  function pointerId(digest) {
    return [
      digest.slice(0, 8),
      digest.slice(8, 12),
      '5' + digest.slice(13, 16),
      'a' + digest.slice(17, 20),
      digest.slice(20, 32),
    ].join('-');
  }
  async function hydrate(pointers) {
    if (!pointers.length) return [];
    if (pointers.length > 1024 || pointers.some((p) => !digestPattern.test(p.digest) || !isId(p.id)))
      fail('knowledge_directory_invalid', 503);
    // Fetch only the cohort rows the authority selected for this principal.
    // Bound each rqlite response below the store transport limit.
    const docs = new Map();
    for (let i = 0; i < pointers.length; i += 32) {
      const keys = pointers.slice(i, i + 32).map((p) => p.digest);
      for (const row of await store.query(
        `SELECT digest,document,embedding FROM nc_team_knowledge
        WHERE ns=? AND digest IN (SELECT value FROM json_each(?))`,
        [ns, JSON.stringify(keys)],
      )) {
        const doc = JSON.parse(row.document),
          vector = JSON.parse(row.embedding);
        if (
          hash(doc) !== row.digest ||
          !Array.isArray(vector) ||
          vector.length !== 384 ||
          !vector.every(Number.isFinite)
        )
          fail('knowledge_revision_invalid', 503);
        docs.set(row.digest, { doc, vector });
      }
    }
    return pointers.map((p) => {
      const item = docs.get(p.digest);
      if (!item || p.id !== pointerId(p.digest)) fail('knowledge_revision_invalid', 503);
      return { ...item, p };
    });
  }
  function bind(call, subject, memory, authorize) {
    const rpc = (op, value = {}) => call({ op, collection, placement, ...value });
    async function projection(body) {
      const entry = normalized(body.entry);
      const sourceRow = await memory.source(subject, body.memoryId, body.memoryRevision);
      if (!sourceRow) fail('knowledge_source_changed', 409);
      const facts = await rpc('preview', { profile: entry.profile });
      if (!Array.isArray(facts?.devices) || typeof facts.baseline !== 'string')
        fail('knowledge_profile_unavailable', 503);
      const source = hash([ns, subject, sourceRow.id, sourceRow.revision]);
      const doc = {
        schema: 1,
        collection,
        placement,
        author: subject,
        source,
        sourceAt: sourceRow.created,
        devices: facts.devices,
        baseline: facts.baseline,
        ...(facts.evidenceKind ? { evidenceKind: facts.evidenceKind } : {}),
        entry,
      };
      const digest = hash(doc);
      return { doc, digest, id: pointerId(digest) };
    }
    async function directory(inbox) {
      const result = await rpc(inbox ? 'inbox' : 'list');
      if (!Array.isArray(result?.entries)) fail('knowledge_directory_invalid', 503);
      return result.entries;
    }
    function describe(row, inbox, others) {
      const { p, doc, score } = row;
      const { recommendation, ...article } = doc.entry;
      return {
        ...article,
        id: p.id,
        digest: p.digest,
        state: p.state,
        author: p.author,
        reviewer: p.reviewer,
        created: p.created,
        reviewed: p.reviewed,
        devices: p.devices,
        source: doc.source,
        sourceAt: doc.sourceAt,
        stale: p.stale ?? null,
        evidenceKind: p.evidenceKind ?? doc.evidenceKind ?? null,
        canExport: p.canExport === true,
        duplicates: others
          .filter((other) => other.p.id !== p.id && dot(row.vector, other.vector) >= 0.85)
          .map((other) => other.p.id),
        reason:
          score == null
            ? inbox
              ? 'Awaiting independent review'
              : 'Reviewed team finding'
            : 'Semantic similarity ' +
              score.toFixed(2) +
              ' to the reviewed ' +
              article.kind.replace('_', ' ') +
              ' “' +
              article.title +
              '”' +
              (article.technologies.length ? ' concerning ' + article.technologies.join(', ') : ''),
        ...(inbox ? { recommendation } : {}),
      };
    }
    async function search(query, inbox = false) {
      const rows = await hydrate(await directory(inbox));
      const searchVector = query && rows.length ? await embed(query) : null;
      const results = rows
        .map((row) => ({ ...row, score: searchVector ? dot(searchVector, row.vector) : null }))
        .filter((row) => row.score === null || row.score >= 0.35)
        .sort(
          (a, b) =>
            (b.score ?? 0) - (a.score ?? 0) || b.p.created - a.p.created || a.p.id.localeCompare(b.p.id),
        )
        .slice(0, 32);
      const approved = inbox && results.length ? await hydrate(await directory(false)) : [];
      if (inbox) {
        for (const row of results) {
          const checked = await rpc('inspect', { id: row.p.id, digest: row.p.digest });
          if (!same(row.p, checked)) fail('knowledge_revision_changed', 409);
        }
      }
      const current = await directory(inbox);
      const visible = await (inbox && approved.length ? directory(false) : Promise.resolve(current));
      const comparable = [
        ...rows.filter((r) => current.some((p) => same(p, r.p))),
        ...approved.filter((r) => visible.some((p) => same(p, r.p))),
      ];
      return {
        entries: results
          .filter((r) => current.some((p) => same(p, r.p)))
          .map((r) => describe({ ...r, p: current.find((p) => same(p, r.p)) }, inbox, comparable)),
      };
    }
    async function verify(id, digest) {
      const ref = { id, digest };
      const pointer = await rpc('inspect', ref);
      if (pointer.state !== 'approved')
        return {
          verified: false,
          stale: pointer.state === 'superseded',
          checkedAt: Date.now(),
          reason: 'This revision is historical.',
        };
      const [row] = await hydrate([pointer]);
      const checked = await rpc('verify', ref);
      const current = await rpc('inspect', ref);
      if (!same(pointer, current)) fail('knowledge_revision_changed', 409);
      return {
        verified: checked.verified === true && checked.stale === false,
        stale: checked.stale === true,
        checkedAt: checked.checkedAt,
        reason: checked.reason,
        evidenceKind: checked.evidenceKind ?? row.doc.evidenceKind ?? null,
        ...(checked.verified === true && checked.stale === false
          ? { recommendation: row.doc.entry.recommendation }
          : {}),
      };
    }
    async function suggestions() {
      const { memories } = await memory.request(subject, { action: 'memory_list' }, authorize);
      return memories.filter((row) => reusable.test(row.content));
    }
    async function request(body) {
      if (
        !Object.hasOwn(actions, body.action) ||
        !exact(body, ['action', ...actions[body.action], ...(body.action === 'knowledge_decide' && Object.hasOwn(body, 'confirmation_method') ? ['confirmation_method'] : [])]) ||
        !confirmationMethod(body) ||
        ('id' in body &&
          (!isId(body.id) || typeof body.digest !== 'string' || !digestPattern.test(body.digest))) ||
        ('memoryId' in body && (!isId(body.memoryId) || !isId(body.memoryRevision)))
      )
        fail('invalid_argument', 400);
      await ready();
      if (body.action === 'knowledge_suggestions') {
        return { memories: await suggestions() };
      }
      if (body.action === 'knowledge_preview' || body.action === 'knowledge_confirm') {
        const { doc, id, digest } = await projection(body);
        if (body.action === 'knowledge_preview')
          return {
            id,
            digest,
            entry: doc.entry,
            devices: doc.devices,
            source: doc.source,
            sourceAt: doc.sourceAt,
            author: subject,
            baseline: doc.baseline,
            evidenceKind: doc.evidenceKind ?? null,
            audience: collection,
          };
        if (id !== body.id || digest !== body.digest) fail('knowledge_revision_changed', 409);
        const e = doc.entry;
        const vector = await embed([e.title, e.summary, ...e.technologies].join('\n'));
        await authorize();
        if (!(await memory.source(subject, body.memoryId, body.memoryRevision)))
          fail('knowledge_source_changed', 409);
        await store.execute([
          [
            `INSERT OR IGNORE INTO nc_team_knowledge(ns,digest,document,embedding)
          SELECT ?,?,?,? WHERE (SELECT count(*) FROM nc_team_knowledge WHERE ns=?)<1024`,
            ns,
            digest,
            JSON.stringify(doc),
            JSON.stringify(vector),
            ns,
          ],
        ]);
        const [stored] = await store.query('SELECT digest FROM nc_team_knowledge WHERE ns=? AND digest=?', [
          ns,
          digest,
        ]);
        if (!stored) fail('knowledge_capacity', 429);
        return rpc('confirm', {
          id,
          digest,
          profile: e.profile,
          baseline: doc.baseline,
          supersedes: e.supersedes,
        });
      }
      if (body.action === 'knowledge_search') {
        if (body.query !== '' && !text(body.query, 1024)) fail('invalid_argument', 400);
        return search(body.query.trim());
      }
      if (body.action === 'knowledge_inbox') return search('', true);
      if (body.action === 'knowledge_verify') return verify(body.id, body.digest);
      if (body.action === 'knowledge_card') {
        const ref = { id: body.id, digest: body.digest };
        const ptr = await rpc('inspect', ref);
        if (ptr.state !== 'approved') fail('knowledge_revision_changed', 409);
        const [{ doc }] = await hydrate([ptr]);
        if (!same(ptr, await rpc('export', ref))) fail('knowledge_revision_changed', 409);
        return {
          id: ptr.id,
          digest: ptr.digest,
          title: doc.entry.title,
          type: doc.entry.kind,
          approvedAt: ptr.reviewed,
        };
      }
      if (!['approve', 'reject'].includes(body.decision)) fail('invalid_argument', 400);
      return rpc('decide', { id: body.id, digest: body.digest, decision: body.decision,
        ...(Object.hasOwn(body, 'confirmation_method') ? { confirmation_method: body.confirmation_method } : {}) });
    }
    return {
      request,
      suggestions,
      async match(query) {
        await ready();
        const { entries } = await search(Buffer.from(query).subarray(0, 1024).toString('utf8'));
        const hit = entries.find((p) => p.state === 'approved') ?? entries[0];
        if (!hit) return null;
        const check = await verify(hit.id, hit.digest);
        const citation = `Team finding “${hit.title}” (${hit.id}), authored by ${hit.author}, reviewed by ${hit.reviewer}. ${hit.reason}. ${check.evidenceKind ?? 'Environment'} check for ${hit.devices.join(', ') || 'this reference'} at ${new Date(check.checkedAt).toISOString()}: ${check.reason}.`;
        return { check, citation, id: hit.id, digest: hit.digest };
      },
    };
  }
  return { bind, ready };
}
