import { createHash, randomUUID } from 'node:crypto';
import { ProtectedError } from './protected-client.js';
import { screenFreeText } from './secret-screen.js';

const day = 86_400_000;
const maxBytes = 2048;
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const collectionPattern = /^nc_memory_[a-f0-9]{64}$/;
const columns = 'id,revision,conversation,content,created,expires';
const fields = {
  memory_list: [],
  memory_export: [],
  memory_search: ['query'],
  memory_correct: ['id', 'revision', 'content'],
  memory_erase: ['id', 'revision'],
};
const stop = new Set(('a an and are as at be been by can did do does for from had has have how i in into is it its ' +
  'me my of on or our please should that the their there this to us was we were what when where which who will with would you your').split(' '));

export const memoryCatalog = `CREATE TABLE IF NOT EXISTS nc_memory_collection (
  ns TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY(ns,name))`;

function ownerCollection(ns, subject) {
  return 'nc_memory_' + createHash('sha256').update(JSON.stringify([ns, subject])).digest('hex');
}

function validText(text, max) {
  return typeof text === 'string' && Boolean(text.trim()) && Buffer.byteLength(text) <= max &&
    !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/u.test(text);
}

export function memoryAction(body) {
  if (typeof body?.action !== 'string' || !Object.hasOwn(fields, body.action)) return null;
  const keys = fields[body.action];
  if (Object.keys(body).length !== keys.length + 1 || !keys.every(key => Object.hasOwn(body, key)) ||
      (keys.includes('id') && (typeof body.id !== 'string' || typeof body.revision !== 'string' || !uuid.test(body.id) || !uuid.test(body.revision))) ||
      (keys.includes('query') && !validText(body.query, 1024)) ||
      (keys.includes('content') && !validText(body.content, maxBytes))) {
    throw new ProtectedError('invalid_argument', 400);
  }
  return body.action;
}

// Sparse word-frequency vectors stay in the same private row as their text.
function vector(text) {
  const counts = new Map();
  for (let word of text.toLowerCase().normalize('NFKC').match(/[\p{L}\p{N}]+/gu) || []) {
    if (stop.has(word)) continue;
    if (word.length > 4 && word.endsWith('s') && !word.endsWith('ss')) word = word.slice(0, -1);
    counts.set(word, (counts.get(word) || 0) + 1);
  }
  return [...counts.entries()];
}

// Capture declarative, user-authored observations. Never mine old transcripts or worker output.
function capturedText(text) {
  // Spec 209 T043: automatic capture silently skips text the shared secret screen refuses.
  if (typeof text !== 'string' || screenFreeText(text) !== null || /\b(?:do not|don['’]t|never) (?:remember|save|store)\b/i.test(text) || /(?:```|-----BEGIN |\b(?:password|passphrase|access[_ -]?token|api[_ -]?key|client[_ -]?secret)\s*[:=]|\bBearer\s+\S+)/i.test(text)) return '';
  const parts = text.split(/\n+|(?<=[.!?])\s+/u);
  const saved = [];
  for (const raw of parts) {
    const part = raw.trim();
    if (!validText(part, maxBytes) || part.endsWith('?') || part.split(/\s+/u).length < 4 ||
        /^(?:please|can you|could you|what|which|how|when|where|why|tell me|show me|find|search)\b/i.test(part)) continue;
    if (Buffer.byteLength([...saved, part].join(' ')) <= maxBytes) saved.push(part);
  }
  return saved.join(' ');
}

export function createPersonalMemory(store, now, retentionDays) {
  if (!Number.isInteger(retentionDays) || retentionDays < 1 || retentionDays > 3650)
    throw new Error('invalid_memory_retention');
  const ns = store.namespace;

  async function exists(name) {
    return (await store.query('SELECT name FROM nc_memory_collection WHERE ns=? AND name=?', [ns, name])).length > 0;
  }

  function capture(subject, id, conversation, text, at) {
    const content = capturedText(text);
    if (!content) return [];
    const name = ownerCollection(ns, subject);
    const source = "EXISTS(SELECT 1 FROM nc_workspace_item WHERE ns=? AND subject=? AND id=? AND kind='message')";
    return [
      [`CREATE TABLE IF NOT EXISTS ${name} (id TEXT PRIMARY KEY, revision TEXT NOT NULL, conversation TEXT NOT NULL,
        content TEXT NOT NULL, vector TEXT NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL)`],
      [`INSERT OR IGNORE INTO nc_memory_collection(ns,name) SELECT ?,? WHERE ${source}`, ns, name, ns, subject, id],
      [`INSERT INTO ${name}(id,revision,conversation,content,vector,created,expires)
        SELECT ?,?,?,?,?,?,? WHERE ${source}`, id, randomUUID(), conversation, content, JSON.stringify(vector(content)),
        at, at + retentionDays * day, ns, subject, id],
      [`INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at)
        SELECT ?,?,?,'memory_capture',?,'saved',? WHERE ${source}`, randomUUID(), ns, subject, id, at, ns, subject, id],
    ];
  }

  async function records(subject, query, excludeConversation, limit) {
    const name = ownerCollection(ns, subject);
    if (!await exists(name)) return [];
    const args = [now()];
    let condition = 'expires>?';
    if (excludeConversation) {
      condition += ' AND conversation<>?';
      args.push(excludeConversation);
    }
    if (!query) {
      return store.query(`SELECT ${columns} FROM ${name} WHERE ${condition} ORDER BY created DESC,id`, args);
    }
    const terms = vector(query).map(([term]) => term);
    if (!terms.length) return [];
    // Rank at the authority in one snapshot. Only the bounded result crosses the cohort transport.
    // Rare overlapping terms carry more weight; cap the contribution of repeated words.
    return store.query(`WITH wanted AS (SELECT value AS term FROM json_each(?)),
      active AS (SELECT id,vector FROM ${name} WHERE ${condition}),
      matches AS (
        SELECT active.id, json_array_length(active.vector) AS length,
          json_extract(w.value,'$[1]') AS frequency,
          COUNT(*) OVER (PARTITION BY json_extract(w.value,'$[0]')) AS documents
        FROM active, json_each(active.vector) AS w WHERE json_extract(w.value,'$[0]') IN (SELECT term FROM wanted)
      ),
      ranked AS (
        SELECT id,SUM((1.0*frequency)/(1+frequency)/documents)/(1+0.01*length) AS score
        FROM matches GROUP BY id,length
      )
      SELECT ${columns} FROM ${name} JOIN ranked USING(id)
      ORDER BY score DESC,created DESC,id LIMIT ?`, [JSON.stringify(terms), ...args, limit]);
  }

  async function request(subject, body, authorize) {
    const action = body.action;
    if (action === 'memory_list' || action === 'memory_search' || action === 'memory_export') {
      const memories = await records(subject, body.query, null, 32);
      return action === 'memory_export' ? {schemaVersion: 1, memories} : {memories};
    }
    // Spec 209 T043: a user-supplied correction is refused outright; the text is never echoed.
    if (action === 'memory_correct' && screenFreeText(body.content) !== null) throw new ProtectedError('secret_in_text', 400);
    const name = ownerCollection(ns, subject);
    if (!await exists(name)) throw new ProtectedError('workspace_not_found', 404);
    await authorize();
    const at = now();
    const match = 'id=? AND revision=? AND expires>?';
    const args = [body.id, body.revision, at];
    const write = action === 'memory_erase' ? [`DELETE FROM ${name} WHERE ${match}`, ...args] :
      [`UPDATE ${name} SET content=?,vector=?,revision=? WHERE ${match}`,
        body.content, JSON.stringify(vector(body.content)), randomUUID(), ...args];
    const statements = [write,
      [`INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at)
        SELECT ?,?,?,?,?,?,? WHERE changes()=1`, randomUUID(), ns, subject, action, body.id, 'committed', at]];
    if (action === 'memory_erase') {
      // Spec 209 D-6 / FR-022: the source message, and the replies to it, leave model history in
      // the same transaction. Each statement runs only when the previous one changed a row.
      statements.push(
        [`INSERT OR IGNORE INTO nc_workspace_redaction(ns,subject,item,at) SELECT ?,?,?,? WHERE changes()=1`,
          ns, subject, body.id, at],
        [`INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at)
          SELECT ?,?,?,'memory_source_redacted',?,'redacted',? WHERE changes()=1`, randomUUID(), ns, subject, body.id, at]);
    }
    const [result] = await store.execute(statements);
    if (result.rows_affected !== 1) {
      const active = await store.query(`SELECT id FROM ${name} WHERE id=? AND expires>?`, [body.id, now()]);
      if (!active.length) throw new ProtectedError('workspace_not_found', 404);
      throw new ProtectedError('workspace_revision_changed', 409);
    }
    return {id: body.id};
  }

  /**
   * Spec 209 D-5: existing memories keep the expiry they were captured with, except that a
   * shorter configured retention is applied to them (the privacy direction). A longer one
   * only affects new captures. Expired rows then go in one batched DELETE per collection,
   * with no per-collection read first: at most 4 statements x 32 collections = 128 per execute.
   */
  async function purge() {
    let cursor = '';
    const limit = retentionDays * day;
    for (;;) {
      const batch = await store.query('SELECT name FROM nc_memory_collection WHERE ns=? AND name>? ORDER BY name LIMIT 32', [ns, cursor]);
      if (!batch.length) return;
      const at = now();
      const statements = [];
      for (const {name} of batch) {
        if (!collectionPattern.test(name)) throw new Error('invalid_memory_collection');
        statements.push(
          [`UPDATE ${name} SET expires=created+? WHERE expires>created+?`, limit, limit],
          [`INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at)
            SELECT ?,?,'system-retention','memory_retention_changed',NULL,'shortened',? WHERE changes()>0`, randomUUID(), ns, at],
          [`DELETE FROM ${name} WHERE expires<=?`, at],
          [`INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at)
            SELECT ?,?,'system-retention','memory_expire',NULL,'purged',? WHERE changes()>0`, randomUUID(), ns, at]);
      }
      await store.execute(statements);
      cursor = batch.at(-1).name;
      if (batch.length < 32) return;
    }
  }

  async function source(subject, id, revision) {
    const name = ownerCollection(ns, subject);
    if (!await exists(name)) return null;
    return (await store.query(`SELECT ${columns} FROM ${name} WHERE id=? AND revision=? AND expires>?`, [id, revision, now()]))[0] || null;
  }

  return {capture, request, purge, source, recall: (subject, query, conversation) => records(subject, query, conversation, 3)};
}
