import { createHash } from 'node:crypto';
import { confirmationMethod, ProtectedError } from './protected-client.js';
import { screenFreeText } from './secret-screen.js';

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
  knowledge_delete: ['id', 'digest'],
};
// Spec 209 T039 (A-12, A-14): the authority admits up to 10,000 active entries.
export const MAX_ENTRIES = 10000;
const TOP = 32;
const VECTOR_BATCH = 128;
const DOCUMENT_CACHE = 1024;
const PURGE_INTERVAL_MS = 60000;
function remember(map, key, value, limit) {
  map.delete(key);
  map.set(key, value);
  if (map.size > limit) map.delete(map.keys().next().value);
}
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
  // Spec 209 T043: shared team text never carries a credential. The text is not echoed.
  if ([e.title, e.summary, e.recommendation, ...e.technologies].some((t) => screenFreeText(t) !== null))
    fail('secret_in_text', 400);
  return Object.fromEntries(fields.map((key) => [key, e[key]]));
}
const statement = `CREATE TABLE IF NOT EXISTS nc_team_knowledge (
  ns TEXT NOT NULL, digest TEXT NOT NULL, document TEXT NOT NULL, embedding TEXT NOT NULL,
  PRIMARY KEY(ns,digest))`;

/** The cohort stores content. Only the named authority can make its digest visible. */
export function createTeamKnowledge(store, embed, { now = Date.now } = {}) {
  const placement = store.placementDigest;
  const ns = store.namespace;
  // Per-process caches (about 15 MB of vectors at 10,000 entries). Rows are immutable per
  // digest, so a cached value is only ever invalidated by a delete or a purge.
  const vectors = new Map();
  const documents = new Map();
  const purge = { after: 0, last: -Infinity, running: null };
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
  function checked(pointers) {
    if (pointers.length > MAX_ENTRIES || pointers.some((p) => !digestPattern.test(p?.digest) || !isId(p.id)))
      fail('knowledge_directory_invalid', 503);
    if (pointers.some((p) => p.id !== pointerId(p.digest))) fail('knowledge_revision_invalid', 503);
  }
  /** Vectors for the selected pointers. Content missing from the cohort is skipped and counted. */
  async function loadVectors(pointers) {
    checked(pointers);
    const missing = [...new Set(pointers.map((p) => p.digest).filter((d) => !vectors.has(d)))];
    for (let i = 0; i < missing.length; i += VECTOR_BATCH) {
      const keys = missing.slice(i, i + VECTOR_BATCH);
      for (const row of await store.query(
        `SELECT digest,embedding FROM nc_team_knowledge
        WHERE ns=? AND digest IN (SELECT value FROM json_each(?))`,
        [ns, JSON.stringify(keys)],
      )) {
        const vector = JSON.parse(row.embedding);
        if (!Array.isArray(vector) || vector.length !== 384 || !vector.every(Number.isFinite))
          fail('knowledge_revision_invalid', 503);
        remember(vectors, row.digest, vector, MAX_ENTRIES);
      }
    }
    const rows = pointers.filter((p) => vectors.has(p.digest)).map((p) => ({ p, vector: vectors.get(p.digest) }));
    return { rows, unavailable: pointers.length - rows.length };
  }
  /** Documents for at most a few rows (the top results), verified against their digest. */
  async function loadDocuments(rows) {
    const missing = [...new Set(rows.map((r) => r.p.digest).filter((d) => !documents.has(d)))];
    for (let i = 0; i < missing.length; i += TOP) {
      const keys = missing.slice(i, i + TOP);
      for (const row of await store.query(
        `SELECT digest,document FROM nc_team_knowledge
        WHERE ns=? AND digest IN (SELECT value FROM json_each(?))`,
        [ns, JSON.stringify(keys)],
      )) {
        const doc = JSON.parse(row.document);
        if (hash(doc) !== row.digest) fail('knowledge_revision_invalid', 503);
        remember(documents, row.digest, doc, DOCUMENT_CACHE);
      }
    }
    const found = rows.filter((r) => documents.has(r.p.digest)).map((r) => ({ ...r, doc: documents.get(r.p.digest) }));
    return { rows: found, unavailable: rows.length - found.length };
  }
  async function hydrate(pointers) {
    const loaded = await loadVectors(pointers);
    const full = await loadDocuments(loaded.rows);
    return { rows: full.rows, unavailable: loaded.unavailable + full.unavailable };
  }
  async function one(pointer) {
    const { rows } = await hydrate([pointer]);
    if (!rows.length) fail('knowledge_content_unavailable', 503);
    return rows[0];
  }
  function forget(digests) {
    for (const digest of digests) {
      vectors.delete(digest);
      documents.delete(digest);
    }
  }
  async function removeContent(digests) {
    if (!digests.length) return;
    for (let i = 0; i < digests.length; i += VECTOR_BATCH) {
      await store.execute([
        [
          'DELETE FROM nc_team_knowledge WHERE ns=? AND digest IN (SELECT value FROM json_each(?))',
          ns,
          JSON.stringify(digests.slice(i, i + VECTOR_BATCH)),
        ],
      ]);
    }
    forget(digests);
  }
  /** Spec 209 T039: remove cohort content the authority expired or deleted. At most once a
   * minute per process, single-flight; a failure never fails the caller's request. */
  function purgeLoop(rpc) {
    if (purge.running || now() - purge.last < PURGE_INTERVAL_MS) return purge.running ?? Promise.resolve();
    purge.last = now();
    purge.running = (async () => {
      try {
        const reply = await rpc('purged', { after: purge.after });
        if (!Array.isArray(reply?.purged) || reply.purged.length > 512 || !Number.isSafeInteger(reply.now) ||
            !reply.purged.every((e) => digestPattern.test(e?.digest) && Number.isSafeInteger(e.at)))
          return;
        await removeContent([...new Set(reply.purged.map((e) => e.digest))]);
        purge.after = reply.purged.length === 512 ? reply.purged.at(-1).at : reply.now;
        if (reply.purged.length === 512) purge.last = -Infinity;   // more remain: continue next request
      } catch {
        /* retried after the interval */
      } finally {
        purge.running = null;
      }
    })();
    return purge.running;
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
      // One directory() call per request; vectors come from the per-process cache.
      const loaded = await loadVectors(await directory(inbox));
      const searchVector = query && loaded.rows.length ? await embed(query) : null;
      const ranked = loaded.rows
        .map((row) => ({ ...row, score: searchVector ? dot(searchVector, row.vector) : null }))
        .filter((row) => row.score === null || row.score >= 0.35)
        .sort(
          (a, b) =>
            (b.score ?? 0) - (a.score ?? 0) || b.p.created - a.p.created || a.p.id.localeCompare(b.p.id),
        )
        .slice(0, TOP);
      let unavailable = loaded.unavailable;
      let results = ranked;
      let comparable = loaded.rows;
      if (inbox && results.length) {
        // Re-check the reviewed rows at the authority in one batched call.
        const reply = await rpc('inspect_many', { items: results.map((r) => ({ id: r.p.id, digest: r.p.digest })) });
        if (!Array.isArray(reply?.entries) || !Number.isSafeInteger(reply.unavailable))
          fail('knowledge_directory_invalid', 503);
        const current = new Map(reply.entries.map((e) => [e.id, e]));
        results = results.filter((r) => current.has(r.p.id));
        unavailable += ranked.length - results.length;
        for (const row of results) if (!same(row.p, current.get(row.p.id))) fail('knowledge_revision_changed', 409);
        results = results.map((r) => ({ ...r, p: current.get(r.p.id) }));
        comparable = [...comparable, ...(await loadVectors(await directory(false))).rows];
      }
      const withDocuments = await loadDocuments(results);
      unavailable += withDocuments.unavailable;
      return {
        entries: withDocuments.rows.map((r) => describe(r, inbox, comparable)),
        unavailable,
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
      const row = await one(pointer);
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
      await purgeLoop(rpc);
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
        // Spec 209 T039 (HUD-06): the authority first. A retried confirm is idempotent there,
        // and the cohort write below is idempotent too, so a retry completes a lost write.
        const confirmed = await rpc('confirm', {
          id,
          digest,
          profile: e.profile,
          baseline: doc.baseline,
          supersedes: e.supersedes,
        });
        await store.execute([
          [
            `INSERT OR IGNORE INTO nc_team_knowledge(ns,digest,document,embedding)
          SELECT ?,?,?,? WHERE (SELECT count(*) FROM nc_team_knowledge WHERE ns=?)<${MAX_ENTRIES}`,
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
        return confirmed;
      }
      if (body.action === 'knowledge_search') {
        if (body.query !== '' && !text(body.query, 1024)) fail('invalid_argument', 400);
        return search(body.query.trim());
      }
      if (body.action === 'knowledge_inbox') return search('', true);
      if (body.action === 'knowledge_verify') return verify(body.id, body.digest);
      if (body.action === 'knowledge_delete') {
        // Administrators only: the authority requires `administer` on the entry's scope.
        const reply = await rpc('delete', { id: body.id, digest: body.digest });
        if (reply?.deleted !== true || reply.id !== body.id) fail('knowledge_directory_invalid', 503);
        await removeContent([body.digest]);
        return { id: body.id, deleted: true };
      }
      if (body.action === 'knowledge_card') {
        const ref = { id: body.id, digest: body.digest };
        const ptr = await rpc('inspect', ref);
        if (ptr.state !== 'approved') fail('knowledge_revision_changed', 409);
        const { doc } = await one(ptr);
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
        await purgeLoop(rpc);
        const { entries } = await search(Buffer.from(query).subarray(0, 1024).toString('utf8'));
        const hit = entries.find((p) => p.state === 'approved') ?? entries[0];
        if (!hit) return null;
        const check = await verify(hit.id, hit.digest);
        const citation = `Team finding “${hit.title}” (${hit.id}), authored by ${hit.author}, reviewed by ${hit.reviewer}. ${hit.reason}. ${check.evidenceKind ?? 'Environment'} check for ${hit.devices.join(', ') || 'this reference'} at ${new Date(check.checkedAt).toISOString()}: ${check.reason}.`;
        return { check, citation, id: hit.id, digest: hit.digest, ...(typeof hit.author === 'string' ? { author: hit.author } : {}) };
      },
    };
  }
  return { bind, ready, cacheSize: () => vectors.size };
}
