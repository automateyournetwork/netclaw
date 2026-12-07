import { createHash, randomUUID } from 'node:crypto';
import { createPersonalMemory, memoryAction, memoryCatalog } from './personal-memory.js';
import { ProtectedError } from './protected-client.js';

const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const KINDS = ['conversation', 'message', 'file', 'canvas', 'terminal', 'job'];
const EXECUTABLE = ['message', 'terminal', 'terminal_input', 'job'];
const SUMMARY = 'id, kind, title, parent, state';
const LIMITS = Object.freeze({ items: 256, bytes: 2 * 1024 * 1024, active: 4, dailyRuns: 64 });
const exact = (value, keys) =>
  value &&
  typeof value === 'object' &&
  !Array.isArray(value) &&
  Object.keys(value).length === keys.length &&
  keys.every((key) => Object.hasOwn(value, key));
const uuid = (id) => typeof id === 'string' && UUID.test(id);
const fail = (code, status, admission) => {
  const error = new ProtectedError(code, status);
  if (admission) error.admission = admission;
  throw error;
};
const digest = (value) => createHash('sha256').update(JSON.stringify(value)).digest('hex');
const ddl = [
  memoryCatalog,
  `CREATE TABLE IF NOT EXISTS nc_workspace_knowledge_use (
    ns TEXT NOT NULL, subject TEXT NOT NULL, job TEXT NOT NULL, entry TEXT NOT NULL, digest TEXT NOT NULL,
    citation TEXT NOT NULL, PRIMARY KEY(ns,subject,job))`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_revision (
    ns TEXT NOT NULL, subject TEXT NOT NULL, id TEXT NOT NULL, revision TEXT NOT NULL, PRIMARY KEY(ns,subject,id))`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_import (
    ns TEXT NOT NULL, source TEXT NOT NULL, subject TEXT NOT NULL, digest TEXT NOT NULL,
    root TEXT NOT NULL, admitted INTEGER NOT NULL CHECK(admitted=1), PRIMARY KEY(ns,source))`,
  `CREATE INDEX IF NOT EXISTS nc_workspace_import_owner ON nc_workspace_import(ns,subject)`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_audit_delivery (
    destination TEXT NOT NULL, event TEXT NOT NULL, receipt TEXT NOT NULL, PRIMARY KEY(destination,event))`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_item (
    ns TEXT NOT NULL, subject TEXT NOT NULL, id TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL,
    parent TEXT, state TEXT NOT NULL, content TEXT NOT NULL, bytes INTEGER NOT NULL,
    created INTEGER NOT NULL, route TEXT, encoding TEXT, reserved INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(ns,subject,id))`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_command (
    ns TEXT NOT NULL, subject TEXT NOT NULL, nonce TEXT NOT NULL, intent TEXT NOT NULL, id TEXT NOT NULL, is_create INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(ns,subject,nonce))`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_audit (
    event TEXT PRIMARY KEY, ns TEXT NOT NULL, subject TEXT NOT NULL, action TEXT NOT NULL,
    resource TEXT, outcome TEXT NOT NULL, at INTEGER NOT NULL)`,
  // Spec 209 T041: purge indexes, the audit delivery cursor and D-6 redactions.
  `CREATE INDEX IF NOT EXISTS nc_workspace_item_created ON nc_workspace_item(ns,created)`,
  `CREATE INDEX IF NOT EXISTS nc_workspace_audit_at ON nc_workspace_audit(ns,at)`,
  `CREATE INDEX IF NOT EXISTS nc_workspace_item_parent ON nc_workspace_item(ns,subject,parent)`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_audit_cursor (
    ns TEXT NOT NULL, destination TEXT NOT NULL, seq INTEGER NOT NULL, PRIMARY KEY(ns,destination))`,
  `CREATE TABLE IF NOT EXISTS nc_workspace_redaction (
    ns TEXT NOT NULL, subject TEXT NOT NULL, item TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(ns,subject,item))`,
];
const DAY_MS = 86_400_000;
const PURGE_BATCH = 500;
const IN_FLIGHT = ['admitted', 'running'];
// Every item of a conversation tree, with the tree's last activity and whether work is in flight.
// CROSS JOIN keeps the recursive row outside so each step probes nc_workspace_item_parent; with the
// item table outside, SQLite scanned the whole namespace once per tree row (spec 209 T046).
const TREES = `WITH RECURSIVE tree(root,subject,id) AS (
    SELECT id,subject,id FROM nc_workspace_item WHERE ns=?1 AND kind='conversation' AND parent IS NULL
    UNION ALL SELECT tree.root,tree.subject,i.id FROM tree
      CROSS JOIN nc_workspace_item i ON i.ns=?1 AND i.subject=tree.subject AND i.parent=tree.id)`;

function validate(body) {
  if (exact(body, ['action', 'id']) && body.action === 'read' && uuid(body.id)) return ['read', body.id];
  if (exact(body, ['action', 'nonce']) && body.action === 'lookup' && uuid(body.nonce))
    return ['lookup', body.nonce];
  if (exact(body, ['action', 'nonce', 'id']) && body.action === 'cancel' && uuid(body.id) && uuid(body.nonce))
    return ['cancel', body.nonce, body.id];
  if (
    exact(body, ['action', 'id', 'nonce', 'content']) &&
    body.action === 'input' &&
    uuid(body.id) &&
    uuid(body.nonce) &&
    typeof body.content === 'string' &&
    body.content.length > 0 &&
    Buffer.byteLength(body.content) <= 16384
  )
    return ['input', body.nonce, body.id, body.content];
  const fields = ['action', 'nonce', 'kind', 'title', 'parent', 'content'];
  const binary = Object.hasOwn(body || {}, 'encoding');
  if (binary) fields.push('encoding');
  if (
    body?.action === 'revise' &&
    exact(body, ['action', 'id', 'nonce', 'revision', 'content', ...(binary ? ['encoding'] : [])]) &&
    [body.id, body.nonce, body.revision].every(uuid) &&
    typeof body.content === 'string' &&
    Buffer.byteLength(body.content) <= 32768 &&
    (!binary ||
      (body.encoding === 'base64' && Buffer.from(body.content, 'base64').toString('base64') === body.content))
  )
    return ['revise', body.nonce, body.id, body.revision, body.content, binary ? 'base64' : null];

  if (
    exact(body, fields) &&
    (!binary ||
      (body.kind === 'file' &&
        body.encoding === 'base64' &&
        typeof body.content === 'string' &&
        Buffer.byteLength(body.content) <= 32768 &&
        Buffer.from(body.content, 'base64').toString('base64') === body.content)) &&
    body.action === 'create' &&
    uuid(body.nonce) &&
    KINDS.includes(body.kind) &&
    typeof body.title === 'string' &&
    body.title.trim() &&
    [...body.title].length <= 160 &&
    !/[\u0000-\u001f\u007f]/.test(body.title) &&
    (body.kind === 'conversation' ? body.parent === null : uuid(body.parent)) &&
    typeof body.content === 'string' &&
    Buffer.byteLength(body.content) <= (EXECUTABLE.includes(body.kind) ? 16384 : 32768)
  ) {
    return [
      'create',
      body.nonce,
      body.kind,
      body.title,
      body.parent,
      body.content,
      ...(binary ? ['base64'] : []),
    ];
  }
  const invalid = new ProtectedError('invalid_argument', 400);
  invalid.admission = 'not_submitted';
  throw invalid;
}

export function createPrivateWorkspace(store, runtime, { limits = LIMITS, now = Date.now, retentionDays = 90, conversationDays = null, teamKnowledge } = {}) {
  if (conversationDays !== null && (!Number.isInteger(conversationDays) || conversationDays < 1 || conversationDays > 3650))
    throw new Error('invalid_conversation_retention');
  const ns = store.namespace;
  const memory = createPersonalMemory(store, now, retentionDays);
  let setup;
  async function ready() {
    // Membership can change after startup. Check the approved cohort on each admission.
    await store.verify();
    setup ??= store.execute(ddl.map((sql) => [sql])).catch((error) => {
      setup = undefined;
      throw error;
    });
    await setup;
  }
  const lookup = async (subject, nonce) =>
    (
      await store.query('SELECT id,intent FROM nc_workspace_command WHERE ns=? AND subject=? AND nonce=?', [
        ns,
        subject,
        nonce,
      ])
    )[0];
  const owns = async (subject, id) =>
    (
      await store.query(
        `SELECT ${SUMMARY},content,encoding,CASE WHEN kind IN ('file','canvas') THEN COALESCE(
            (SELECT revision FROM nc_workspace_revision r WHERE r.ns=i.ns AND r.subject=i.subject AND r.id=i.id),i.id) END AS revision
            FROM nc_workspace_item i WHERE ns=? AND subject=? AND id=?`,
        [ns, subject, id]
      )
    )[0];
  function audit(subject, action, id, outcome) {
    return [
      'INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at) VALUES(?,?,?,?,?,?,?)',
      randomUUID(),
      ns,
      subject,
      action,
      id,
      outcome,
      now(),
    ];
  }
  async function record(subject, action, id, outcome) {
    await store.execute([audit(subject, action, id, outcome)]);
  }
  function replay(row, fingerprint) {
    if (row.intent !== fingerprint) fail('workspace_nonce_conflict', 409);
    return { id: row.id };
  }
  async function create(subject, intent, fingerprint, authorize, terminal = null) {
    const [, nonce, kind, title, parent, content, encoding = null] = intent;
    const executable = EXECUTABLE.includes(kind);
    let route = null;
    if (terminal) {
      route = terminal.route;
    } else if (executable) {
      try {
        const binding = await runtime.verifySubject(subject, kind);
        if (binding?.operation !== kind || !/^[a-f0-9]{64}$/.test(binding?.route))
          throw Error('runtime_unavailable');
        route = binding.route;
      } catch (error) {
        const refusal = new ProtectedError(
          error.code === 'workspace_runtime_unprovisioned'
            ? 'workspace_runtime_unprovisioned'
            : 'workspace_runtime_unavailable',
          error.status === 409 ? 409 : 503
        );
        refusal.admission = 'not_submitted';
        throw refusal;
      }
    }
    const parentKind = terminal ? 'terminal' : 'conversation';
    if (parent && (await owns(subject, parent))?.kind !== parentKind) fail('workspace_not_found', 404);
    const id = randomUUID(),
      bytes = Buffer.byteLength(content),
      at = now();
    const reserve = executable ? 32768 : 0;
    await authorize();
    await store.execute([
      [
        `INSERT INTO nc_workspace_item(ns,subject,id,kind,title,parent,state,content,bytes,created,reserved,route,encoding)
        SELECT ?,?,?,?,?,?,?,?,?,?,?,?,?
        WHERE NOT EXISTS (SELECT 1 FROM nc_workspace_command WHERE ns=? AND subject=? AND nonce=?)
        AND (? IS NULL OR EXISTS (SELECT 1 FROM nc_workspace_item WHERE ns=? AND subject=? AND id=? AND kind=?))
        AND (SELECT COUNT(*) + COALESCE(SUM(reserved>0),0) FROM nc_workspace_item WHERE ns=? AND subject=?) + ? <= ?
        AND (SELECT COALESCE(SUM(bytes+reserved),0) FROM nc_workspace_item WHERE ns=? AND subject=?) + ? <= ?
        AND (?=0 OR (SELECT COUNT(*) FROM nc_workspace_item WHERE ns=? AND subject=? AND state IN
          ('admitted','running','cancel_requested','unknown')) < ?)
        AND (?=0 OR (SELECT COUNT(*) FROM nc_workspace_item WHERE ns=? AND subject=? AND kind IN ('message','job')
          AND route IS NOT NULL AND created>=?) < ?)`,
        ns,
        subject,
        id,
        kind,
        title,
        parent,
        executable ? 'admitted' : 'saved',
        content,
        bytes,
        at,
        reserve,
        route,
        encoding,
        ns,
        subject,
        nonce,
        parent,
        ns,
        subject,
        parent,
        parentKind,
        ns,
        subject,
        executable ? 2 : 1,
        limits.items,
        ns,
        subject,
        bytes + reserve,
        limits.bytes,
        Number(executable),
        ns,
        subject,
        limits.active,
        Number(kind === 'message' || kind === 'job'),
        ns,
        subject,
        Math.floor(at / 86400000) * 86400000,
        limits.dailyRuns ?? LIMITS.dailyRuns,
      ],
      [
        `INSERT INTO nc_workspace_command(ns,subject,nonce,intent,id,is_create) SELECT ?,?,?,?,?,1
        WHERE EXISTS(SELECT 1 FROM nc_workspace_item WHERE ns=? AND subject=? AND id=?)`,
        ns,
        subject,
        nonce,
        fingerprint,
        id,
        ns,
        subject,
        id,
      ],
      [
        `INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at)
        SELECT ?,?,?,'create',?,'admitted',? WHERE EXISTS(
          SELECT 1 FROM nc_workspace_item WHERE ns=? AND subject=? AND id=?)`,
        randomUUID(),
        ns,
        subject,
        id,
        at,
        ns,
        subject,
        id,
      ],
      ...(kind === 'message' ? memory.capture(subject, id, parent, content, at) : []),
    ]);
    const committed = await lookup(subject, nonce);
    if (!committed) fail('workspace_capacity', 429, 'not_submitted');
    const result = replay(committed, fingerprint);
    // The winning resource ID is server-random. Concurrent retries never dispatch a second worker.
    if (executable && result.id === id)
      await run(
        subject,
        {
          subject,
          id,
          nonce,
          kind: terminal ? 'terminal' : kind,
          parent: terminal ? terminal.parent : parent,
          content,
          route,
        },
        authorize
      );
    return result;
  }
  async function history(subject, parent, id) {
    const recent = await store.query(
      `SELECT i.content AS content, i.kind AS kind
      FROM nc_workspace_item i LEFT JOIN nc_workspace_item source
        ON source.ns=i.ns AND source.subject=i.subject AND source.id=i.parent
      WHERE i.ns=? AND i.subject=? AND i.id<>?
      AND NOT EXISTS (SELECT 1 FROM nc_workspace_knowledge_use k WHERE k.ns=i.ns AND k.subject=i.subject
        AND i.kind='result' AND k.job=i.parent)
      AND NOT EXISTS (SELECT 1 FROM nc_workspace_redaction r WHERE r.ns=i.ns AND r.subject=i.subject
        AND (r.item=i.id OR (i.kind='result' AND r.item=i.parent))) AND
        ((i.kind='message' AND i.parent=?) OR (i.kind='result' AND (i.parent=? OR source.kind='message' AND source.parent=?)))
      ORDER BY i.created DESC,i.rowid DESC LIMIT 24`,
      [ns, subject, id, parent, parent, parent]
    );
    const messages = [];
    for (const row of recent) {
      const value = { role: row.kind === 'result' ? 'assistant' : 'user', content: row.content };
      if (Buffer.byteLength(JSON.stringify([...messages, value])) > 65536) break;
      messages.push(value);
    }
    return messages.reverse();
  }
  async function finish(subject, id, result) {
    const states = ['running', 'unknown', 'failed', 'completed', 'cancelled'];
    const state = states.includes(result?.state) ? result.state : 'unknown';
    const content =
      typeof result?.content === 'string' && Buffer.byteLength(result.content) <= 32768
        ? result.content
        : null;
    const next = state === 'completed' && content === null ? 'unknown' : state;
    const final = ['completed', 'cancelled', 'failed'].includes(next);
    const writes = [];
    if (next === 'completed') {
      writes.push([
        `INSERT INTO nc_workspace_item(ns,subject,id,kind,title,parent,state,content,bytes,created)
        SELECT ns,subject,?,'result',title,id,'saved',?,?,? FROM nc_workspace_item
        WHERE ns=? AND subject=? AND id=? AND reserved>0 AND state IN ('running','cancel_requested','unknown')`,
        randomUUID(),
        content,
        Buffer.byteLength(content),
        now(),
        ns,
        subject,
        id,
      ]);
    }
    writes.push([
      `UPDATE nc_workspace_item SET state=CASE WHEN state='cancel_requested' AND ?='running' THEN state ELSE ? END,
      reserved=CASE WHEN ? THEN 0 ELSE reserved END WHERE ns=? AND subject=? AND id=?
      AND state IN ('running','cancel_requested','unknown')`,
      next,
      next,
      Number(final),
      ns,
      subject,
      id,
    ]);
    writes.push(audit(subject, 'dispatch', id, next));
    await store.execute(writes);
  }
  async function finishChecked(subject, id, result, authorize) {
    if (result?.state === 'completed') {
      const [use] = await store.query(
        'SELECT entry,digest,citation FROM nc_workspace_knowledge_use WHERE ns=? AND subject=? AND job=?',
        [ns,subject,id]);
      if (use) {
        let checked;
        try {
          await authorize();
          checked = await teamKnowledge?.bind(authorize.team,subject,memory,authorize).request(
            {action:'knowledge_verify',id:use.entry,digest:use.digest});
        } catch { /* An unconfirmed check withholds this model result, including during status recovery. */ }
        if (checked?.verified && typeof result.content === 'string') {
          const capacity = Math.max(0,32760-Buffer.byteLength(use.citation));
          result = {...result,content:use.citation + '\n' + Buffer.from(result.content).subarray(0,capacity).toString('utf8')};
        } else {
          result = {state:'completed',content:'Current evidence could not confirm this finding. The team recommendation has been withheld.'};
        }
      }
    }
    await finish(subject,id,result);
  }
  async function terminalFiles(subject, parent) {
    const rows = await store.query(
      `SELECT title,content FROM nc_workspace_item WHERE ns=? AND subject=?
      AND parent=? AND kind='file' AND encoding IS NULL ORDER BY created DESC,rowid DESC LIMIT 256`,
      [ns, subject, parent]
    );
    const files = [],
      names = new Set();
    for (const row of rows) {
      if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/.test(row.title) || names.has(row.title)) continue;
      const entry = { name: row.title, content: row.content };
      if (files.length >= 16) break;
      if (Buffer.byteLength(JSON.stringify([...files, entry])) > 32768) continue;
      files.push(entry);
      names.add(row.title);
    }
    return files;
  }
  function reference(kind, id, digest, text, author) {
    // One reference never exceeds the runtime's 32 KiB per-item bound.
    const bounded = Buffer.from(text).subarray(0, 32768).toString('utf8').replace(/\uFFFD+$/, '');
    return { kind, id, digest, ...(typeof author === 'string' ? { author: author.slice(0, 200) } : {}), text: bounded };
  }
  function boundReferences(rows) {
    // At most 16 references and 64 KiB; the reviewed finding is first, so recalled notes yield first.
    const kept = [];
    for (const row of rows) {
      if (kept.length >= 16 || kept.some(other => other.kind === row.kind && other.id === row.id)) continue;
      if (Buffer.byteLength(JSON.stringify([...kept, row])) > 65536) continue;
      kept.push(row);
    }
    return kept;
  }
  async function run(subject, job, authorize) {
    let messages, files;
    try {
      messages = job.kind === 'message' ? await history(subject, job.parent, job.id) : [];
      files = job.kind === 'terminal' ? await terminalFiles(subject, job.parent) : [];
      await authorize();
    } catch (error) {
      await store.execute([
        [
          "UPDATE nc_workspace_item SET state='cancelled',reserved=0 WHERE ns=? AND subject=? AND id=? AND state='admitted'",
          ns,
          subject,
          job.id,
        ],
      ]);
      throw error;
    }
    const [claim] = await store.execute([
      [
        "UPDATE nc_workspace_item SET state='running' WHERE ns=? AND subject=? AND id=? AND state='admitted'",
        ns,
        subject,
        job.id,
      ],
    ]);
    if (claim.rows_affected !== 1) return;
    let result;
    try {
      const found = job.kind === 'message' ? await memory.recall(subject, job.content, job.parent) : [];
      await authorize();
      // Spec 209 T053 (FR-029, HUD-08, BDR-15): recalled notes and reviewed findings travel as
      // untrusted references, which the runtime renders as data, never as caller turns.
      const notes = found.filter(row => row.expires > now()).map(row => reference('memory', row.id,
        createHash('sha256').update(row.content).digest('hex'), row.content));
      let matched;
      if (job.kind === 'message' && teamKnowledge && authorize.team) {
        try {
          matched = await teamKnowledge.bind(authorize.team,subject,memory,authorize).match(job.content);
        } catch {
          // An indeterminate lookup cannot validate a remedy from earlier conversation history.
          matched = {check:{verified:false},citation:'Team knowledge could not be verified against current evidence.'};
        }
      }
      await authorize();
      if (matched && !matched.check.verified) {
        result = {state:'completed',content:matched.citation + ' No team recommendation is available for this incident.'};
      } else {
        const references = boundReferences(matched ? [reference('team_knowledge', matched.id, matched.digest,
          matched.citation + '\nRecommendation: ' + String(matched.check.recommendation ?? ''), matched.author),
        ...notes] : notes);
        // History yields to references so both fit one 64 KiB context budget.
        while (messages.length && (messages.length > 24 ||
            Buffer.byteLength(JSON.stringify(references)) + Buffer.byteLength(JSON.stringify(messages)) > 65536))
          messages.shift();
        const writes = references.map(row => audit(subject, 'dispatch', row.id, 'reference_' + row.kind));
        if (matched) writes.push(['INSERT INTO nc_workspace_knowledge_use(ns,subject,job,entry,digest,citation) VALUES(?,?,?,?,?,?)',
          ns,subject,job.id,matched.id,matched.digest,matched.citation]);
        if (writes.length) {
          await store.execute(writes);
          await authorize();
        }
        result = await runtime.dispatch({ ...job, history: messages, files, references });

      }
    } catch {
      result = { state: 'unknown' };
    }
    await finishChecked(subject, job.id, result, authorize);
  }
  async function reconcile(subject, item, authorize, cancelling = false) {
    if (!['running', 'unknown', 'cancel_requested'].includes(item.state)) return item;
    const [original] = await store.query(
      `SELECT c.nonce,i.route FROM nc_workspace_command c JOIN nc_workspace_item i
      ON i.ns=c.ns AND i.subject=c.subject AND i.id=c.id WHERE c.ns=? AND c.subject=? AND c.id=? AND c.is_create=1`,
      [ns, subject, item.id]
    );
    if (!original) fail('workspace_unavailable', 503);
    await authorize();
    const params = { subject, id: item.id, nonce: original.nonce, route: original.route };
    let response;
    try {
      response = cancelling ? await runtime.cancel(params) : await runtime.status(params);
    } catch {
      if (item.state === 'running') {
        await finish(subject, item.id, { state: 'unknown' });
        return owns(subject, item.id);
      }
      return item;
    }
    await finishChecked(subject, item.id, response, authorize);
    return owns(subject, item.id);
  }
  async function revise(subject, intent, fingerprint, authorize) {
    const [, nonce, id, revision, content, encoding] = intent;
    const item = await owns(subject, id);
    if (!item) fail('workspace_not_found', 404);
    if (!['file', 'canvas'].includes(item.kind) || (encoding && item.kind !== 'file'))
      fail('invalid_argument', 400);
    const bytes = Buffer.byteLength(content),
      next = randomUUID();
    await authorize();
    const commandExists =
      'EXISTS(SELECT 1 FROM nc_workspace_command WHERE ns=? AND subject=? AND nonce=? AND intent=?)';
    const sameRevision =
      'COALESCE((SELECT revision FROM nc_workspace_revision WHERE ns=? AND subject=? AND id=?),?)=?';
    await store.execute([
      [
        `INSERT INTO nc_workspace_command(ns,subject,nonce,intent,id) SELECT ?,?,?,?,?
        WHERE ${sameRevision} AND (SELECT COALESCE(SUM(bytes+reserved),0) FROM nc_workspace_item WHERE ns=? AND subject=?) +
        ? - (SELECT bytes FROM nc_workspace_item WHERE ns=? AND subject=? AND id=?) <= ? ON CONFLICT(ns,subject,nonce) DO NOTHING`,
        ns,
        subject,
        nonce,
        fingerprint,
        id,
        ns,
        subject,
        id,
        id,
        revision,
        ns,
        subject,
        bytes,
        ns,
        subject,
        id,
        limits.bytes,
      ],
      [
        `UPDATE nc_workspace_item SET content=?,bytes=?,encoding=? WHERE ns=? AND subject=? AND id=?
        AND ${commandExists} AND ${sameRevision}`,
        content,
        bytes,
        encoding,
        ns,
        subject,
        id,
        ns,
        subject,
        nonce,
        fingerprint,
        ns,
        subject,
        id,
        id,
        revision,
      ],
      [
        `INSERT INTO nc_workspace_revision(ns,subject,id,revision) SELECT ?,?,?,? WHERE ${commandExists} AND ${sameRevision}
        ON CONFLICT(ns,subject,id) DO UPDATE SET revision=excluded.revision`,
        ns,
        subject,
        id,
        next,
        ns,
        subject,
        nonce,
        fingerprint,
        ns,
        subject,
        id,
        id,
        revision,
      ],
    ]);
    const row = await lookup(subject, nonce);
    if (!row) {
      const current = await owns(subject, id);
      fail(
        current.revision !== revision ? 'workspace_revision_changed' : 'workspace_capacity',
        current.revision !== revision ? 409 : 429,
        'not_submitted'
      );
    }
    return replay(row, fingerprint);
  }
  async function cancel(subject, nonce, id, fingerprint, authorize) {
    const item = await owns(subject, id);
    if (!item) fail('workspace_not_found', 404);
    await authorize();
    await store.execute([
      [
        `INSERT INTO nc_workspace_command(ns,subject,nonce,intent,id) SELECT ?,?,?,?,? WHERE
        EXISTS(SELECT 1 FROM nc_workspace_item WHERE ns=? AND subject=? AND id=? AND state IN ('admitted','running','cancel_requested'))
        ON CONFLICT(ns,subject,nonce) DO NOTHING`,
        ns,
        subject,
        nonce,
        fingerprint,
        id,
        ns,
        subject,
        id,
      ],
      [
        `UPDATE nc_workspace_item SET reserved=CASE WHEN state='admitted' THEN 0 ELSE reserved END, state=CASE WHEN state='admitted' THEN 'cancelled' ELSE 'cancel_requested' END
        WHERE ns=? AND subject=? AND id=? AND state IN ('admitted','running') AND EXISTS(
          SELECT 1 FROM nc_workspace_command WHERE ns=? AND subject=? AND nonce=? AND intent=?)`,
        ns,
        subject,
        id,
        ns,
        subject,
        nonce,
        fingerprint,
      ],
    ]);
    const row = await lookup(subject, nonce);
    if (!row) fail('workspace_not_cancellable', 409);
    const result = replay(row, fingerprint);
    await reconcile(subject, await owns(subject, id), authorize, true);
    return result;
  }
  async function request(subject, body, authorize) {
    if (
      typeof subject !== 'string' ||
      !/^[a-zA-Z0-9_.:-]{1,200}$/.test(subject) ||
      typeof authorize !== 'function'
    )
      fail('workspace_identity_required', 403);
    await ready();
    let action = 'invalid',
      ref = null;
    try {
      await authorize();
      const personal = memoryAction(body);
      const teamAction = typeof body?.action === 'string' && body.action.startsWith('knowledge_');
      if (teamAction && (!teamKnowledge || !authorize.team)) fail('knowledge_unavailable',404);
      const intent = teamAction ? ['team_knowledge'] : personal ? [personal] : body === undefined ? ['list'] : validate(body);
      action = intent[0];
      ref = action === 'read' ? intent[1] : ['cancel', 'input', 'revise'].includes(action) ? intent[2] : null;
      let result;
      if (teamAction) {
        // Record the attempt before the final permission and revision checks at the authority.
        await record(subject, action, uuid(body.id) ? body.id : null, 'requested');
        await authorize();
        const team = teamKnowledge.bind(authorize.team,subject,memory,authorize);
        return await team.request(body);
      } else if (personal) {
        ref = body.id || null;
        result = await memory.request(subject, body, authorize);
      } else if (action === 'list') {
        const suggestions = teamKnowledge && authorize.team
          ? await teamKnowledge.bind(authorize.team,subject,memory,authorize).suggestions() : null;
        result = {
          personalMemory: {schema: 1},
          ...(suggestions ? {teamKnowledge:{schema:1,suggestionCount:suggestions.length}} : {}),
          items: await store.query(
            `SELECT ${SUMMARY} FROM nc_workspace_item WHERE ns=? AND subject=? ORDER BY created,rowid`,
            [ns, subject]
          ),
        };
      } else if (action === 'read') {
        const item = await owns(subject, ref);
        if (!item) fail('workspace_not_found', 404);
        if (await expiredTree(subject, ref)) fail('workspace_expired', 410);
        const current = await reconcile(subject, item, authorize);
        if (item.kind === 'message' && (await store.query(
          'SELECT 1 FROM nc_workspace_redaction WHERE ns=? AND subject=? AND item=?', [ns, subject, ref])).length)
          current.erasedFromMemory = true;   // D-6: the user still sees their own text
        if (!current.encoding) delete current.encoding;
        if (!current.revision) delete current.revision;
        result = { item: current };
      } else {
        const row = await lookup(subject, intent[1]);
        if (action === 'lookup') {
          if (!row) fail('workspace_not_found', 404);
          result = { id: row.id };
        } else {
          const fingerprint = digest(intent);
          if (row) {
            result = replay(row, fingerprint);
            if (action === 'create' || action === 'input') {
              // An admitted item has never crossed the durable running claim.
              // Only an explicit retry of the identical intent may acquire that claim.
              const [pending] = await store.query(
                `SELECT id,kind,parent,content,route FROM nc_workspace_item
                WHERE ns=? AND subject=? AND id=? AND state='admitted'`,
                [ns, subject, result.id]
              );
              if (pending) {
                if (pending.kind === 'terminal_input') {
                  const terminal = await owns(subject, pending.parent);
                  pending.parent = terminal.parent;
                  pending.kind = 'terminal';
                }
                await run(subject, { ...pending, subject, nonce: intent[1] }, authorize);
              }
            }
          } else if (action === 'revise') result = await revise(subject, intent, fingerprint, authorize);
          else if (action === 'create') result = await create(subject, intent, fingerprint, authorize);
          else if (action === 'input') {
            const [terminal] = await store.query(
              "SELECT parent,route FROM nc_workspace_item WHERE ns=? AND subject=? AND id=? AND kind='terminal'",
              [ns, subject, ref]
            );
            if (!terminal) fail('workspace_not_found', 404);
            result = await create(
              subject,
              ['create', intent[1], 'terminal_input', 'Terminal command', ref, intent[3]],
              fingerprint,
              authorize,
              terminal
            );
          } else result = await cancel(subject, intent[1], ref, fingerprint, authorize);
        }
      }
      await record(subject, action, ref || result.id || null, 'allowed');
      await authorize(); // Last asynchronous step before protected ingress sends the result.
      if (result.memories) result.memories = result.memories.filter(row => row.expires > now());
      return result;
    } catch (error) {
      await record(
        subject,
        action,
        ref,
        error instanceof ProtectedError ? error.code : 'workspace_unavailable'
      );
      throw error;
    }
  }
  // Trusted upgrade entry point. This is deliberately absent from the HTTP action table.
  async function importHistory(subject, source, title, messages, authorize, files = []) {
    await ready();
    await authorize();
    if (
      !/^[0-9a-f]{64}$/.test(source) ||
      typeof title !== 'string' ||
      !Array.isArray(messages) ||
      !Array.isArray(files) ||
      messages.length + files.length + 1 > limits.items ||
      files.some(
        (f) =>
          !exact(f, ['title', 'content']) ||
          !/^attachment-[1-9][0-9]*\.(png|jpeg|gif|webp)$/.test(f.title) ||
          typeof f.content !== 'string' ||
          !f.content.length ||
          f.content.length > 32768 ||
          Buffer.from(f.content, 'base64').toString('base64') !== f.content
      ) ||
      messages.some(
        (m) =>
          !exact(m, ['role', 'content']) ||
          !['user', 'assistant'].includes(m.role) ||
          typeof m.content !== 'string' ||
          Buffer.byteLength(m.content) > 32768
      )
    ) {
      fail('workspace_import_capacity', 409);
    }
    const fingerprint = digest(files.length ? [title, messages, files] : [title, messages]);
    const receipt = async () =>
      (
        await store.query('SELECT subject,digest,root FROM nc_workspace_import WHERE ns=? AND source=?', [
          ns,
          source,
        ])
      )[0];
    const existing = await receipt();
    const accepted = (row) => {
      if (row?.subject !== subject || row.digest !== fingerprint) fail('workspace_import_conflict', 409);
      return { id: row.root, messages: messages.length };
    };
    if (existing) {
      await authorize();
      return accepted(existing);
    }
    const root = randomUUID(),
      created = now(),
      bytes = [...messages, ...files].reduce((n, m) => n + Buffer.byteLength(m.content), 0);
    const writes = [
      [
        `INSERT INTO nc_workspace_import(ns,source,subject,digest,root,admitted)
      SELECT ?,?,?,?,?, CASE WHEN
        (SELECT COUNT(*)+COALESCE(SUM(reserved>0),0) FROM nc_workspace_item WHERE ns=? AND subject=?) + ? <= ?
        AND (SELECT COALESCE(SUM(bytes+reserved),0) FROM nc_workspace_item WHERE ns=? AND subject=?) + ? <= ?
        THEN 1 ELSE 0 END ON CONFLICT(ns,source) DO NOTHING`,
        ns,
        source,
        subject,
        fingerprint,
        root,
        ns,
        subject,
        messages.length + files.length + 1,
        limits.items,
        ns,
        subject,
        bytes,
        limits.bytes,
      ],
    ];
    // One bounded set insertion is atomic even for transcripts exceeding the store's statement-count limit.
    const items = [[root, 'conversation', title, null, '', 0]];
    for (const message of messages) {
      const user = message.role === 'user';
      items.push([
        randomUUID(),
        user ? 'message' : 'result',
        user ? 'User' : 'Assistant',
        root,
        message.content,
        Buffer.byteLength(message.content),
      ]);
    }
    for (const file of files) {
      items.push([
        randomUUID(),
        'file',
        file.title,
        root,
        file.content,
        Buffer.byteLength(file.content),
        'base64',
      ]);
    }
    writes.push([
      `INSERT INTO nc_workspace_item(ns,subject,id,kind,title,parent,state,content,bytes,created,encoding)
      SELECT ?,?,json_extract(value,'$[0]'),json_extract(value,'$[1]'),json_extract(value,'$[2]'),
        json_extract(value,'$[3]'),'saved',json_extract(value,'$[4]'),json_extract(value,'$[5]'),?,json_extract(value,'$[6]')
      FROM json_each(?) WHERE EXISTS(SELECT 1 FROM nc_workspace_import WHERE ns=? AND source=? AND root=? AND digest=?)
      ORDER BY CAST(key AS INTEGER)`,
      ns,
      subject,
      created,
      JSON.stringify(items),
      ns,
      source,
      root,
      fingerprint,
    ]);
    writes.push([
      `INSERT INTO nc_workspace_audit(event,ns,subject,action,resource,outcome,at)
      SELECT ?,ns,subject,'import',root,'accepted',? FROM nc_workspace_import WHERE ns=? AND source=? AND root=?`,
      randomUUID(),
      now(),
      ns,
      source,
      root,
    ]);
    await authorize();
    await store.execute(writes);
    await authorize();
    return accepted(await receipt());
  }
  let flushing;
  // Spec 209 T041: delivery advances a per-destination cursor (rowid) instead of an anti-join
  // against every delivered event. Rows are never deleted at the highest rowid, so a rowid is
  // never reused below the cursor.
  async function cursor(destination) {
    const [row] = await store.query('SELECT seq FROM nc_workspace_audit_cursor WHERE ns=? AND destination=?', [ns, destination]);
    if (row) return row.seq;
    // First run after an upgrade: start just before the oldest row the legacy table never delivered.
    const [first] = await store.query(
      `SELECT COALESCE(MIN(a.rowid)-1,(SELECT COALESCE(MAX(rowid),0) FROM nc_workspace_audit WHERE ns=?)) AS seq
       FROM nc_workspace_audit a LEFT JOIN nc_workspace_audit_delivery d ON d.event=a.event AND d.destination=?
       WHERE a.ns=? AND d.event IS NULL`, [ns, destination, ns]);
    const seq = first?.seq ?? 0;
    await store.execute([['INSERT OR IGNORE INTO nc_workspace_audit_cursor(ns,destination,seq) VALUES(?,?,?)', ns, destination, seq]]);
    return seq;
  }
  function flushAudit(destination, project) {
    if (flushing) return flushing;
    flushing = (async () => {
      await ready();
      const after = await cursor(destination);
      const rows = await store.query(
        `SELECT rowid AS seq,event,ns,subject,action,resource,outcome,at FROM nc_workspace_audit
         WHERE ns=? AND rowid>? ORDER BY rowid LIMIT 16`, [ns, after]);
      if (rows.length === 0) return 0;
      const receipts = await project(rows.map(({ seq, ...row }) => row));
      const confirmed = new Set(receipts.map(r => r.event));
      let through = after;
      for (const row of rows) { if (!confirmed.has(row.event)) break; through = row.seq; }
      if (through > after)
        await store.execute([['UPDATE nc_workspace_audit_cursor SET seq=max(seq,?) WHERE ns=? AND destination=?', through, ns, destination]]);
      return receipts.length;
    })().finally(() => {
      flushing = undefined;
    });
    return flushing;
  }
  async function expiredTree(subject, id) {
    if (conversationDays === null) return false;
    const cutoff = now() - conversationDays * DAY_MS;
    // Spec 209 T046 (SC-005): walk only this item's own tree, within its subject. Building every
    // conversation tree in the namespace here made each request cost O(all workspace items).
    // `up` uses UNION so a corrupted parent cycle ends instead of recursing forever.
    const [row] = await store.query(`WITH RECURSIVE up(id,parent) AS (
        SELECT id,parent FROM nc_workspace_item WHERE ns=?1 AND subject=?2 AND id=?3
        UNION SELECT i.id,i.parent FROM up CROSS JOIN nc_workspace_item i ON i.ns=?1 AND i.subject=?2 AND i.id=up.parent),
      root(id) AS (SELECT id FROM up WHERE parent IS NULL),
      down(id) AS (SELECT id FROM root
        UNION ALL SELECT i.id FROM down CROSS JOIN nc_workspace_item i ON i.ns=?1 AND i.subject=?2 AND i.parent=down.id)
      SELECT 1 AS expired FROM (
        SELECT COUNT(*) AS n, MAX(i.created) AS last, SUM(i.state IN ('admitted','running')) AS busy
        FROM down d CROSS JOIN nc_workspace_item i ON i.ns=?1 AND i.subject=?2 AND i.id=d.id
        WHERE EXISTS (SELECT 1 FROM nc_workspace_item r WHERE r.ns=?1 AND r.subject=?2 AND r.id=(SELECT id FROM root)
                      AND r.kind='conversation'))
      WHERE n>0 AND last<?4 AND busy=0`, [ns, subject, id, cutoff]);
    return Boolean(row);
  }
  async function purgeMemories() {
    await ready();
    await memory.purge();
  }
  /**
   * Spec 209 T041 (A-15, FR-022): delete whole conversation trees whose last activity is older
   * than the cutoff and that have no work in flight, with their command, revision, knowledge-use,
   * import and redaction rows. A tree fits one transaction (limits.items per subject), so a reader
   * never sees a partial tree. Then delete workspace audit rows that were delivered, are past the
   * audit cutoff and at or below the verified export watermark, and are not the highest rowid.
   * Batches of up to 500 items, one `retention_purge` audit row per batch.
   */
  async function purgeRetention({ conversationCutoff = null, auditCutoff = null, watermarkMs = null, destination = null } = {}) {
    await ready();
    const removed = { trees: 0, items: 0, audit: 0 };
    if (conversationCutoff !== null) {
      for (let pass = 0; pass < 64; pass++) {
        const trees = await store.query(`${TREES}
          SELECT t.root AS root, t.subject AS subject, json_group_array(t.id) AS ids, COUNT(*) AS n
          FROM tree t JOIN nc_workspace_item i ON i.ns=?1 AND i.subject=t.subject AND i.id=t.id
          GROUP BY t.subject,t.root HAVING MAX(i.created)<?2 AND SUM(i.state IN (${IN_FLIGHT.map(s => `'${s}'`).join(',')}))=0
          ORDER BY MAX(i.created) LIMIT 64`, [ns, conversationCutoff]);
        if (!trees.length) break;
        const batch = [];
        let size = 0;
        for (const tree of trees) {
          if (batch.length && size + tree.n > PURGE_BATCH) break;
          batch.push(tree); size += tree.n;
        }
        const statements = [];
        for (const { subject, root, ids } of batch) {
          const each = 'IN (SELECT value FROM json_each(?))';
          statements.push(
            [`DELETE FROM nc_workspace_item WHERE ns=? AND subject=? AND id ${each}`, ns, subject, ids],
            [`DELETE FROM nc_workspace_command WHERE ns=? AND subject=? AND id ${each}`, ns, subject, ids],
            [`DELETE FROM nc_workspace_revision WHERE ns=? AND subject=? AND id ${each}`, ns, subject, ids],
            [`DELETE FROM nc_workspace_knowledge_use WHERE ns=? AND subject=? AND job ${each}`, ns, subject, ids],
            [`DELETE FROM nc_workspace_redaction WHERE ns=? AND subject=? AND item ${each}`, ns, subject, ids],
            ['DELETE FROM nc_workspace_import WHERE ns=? AND subject=? AND root=?', ns, subject, root]);
        }
        statements.push(audit('system-retention', 'retention_purge', null, 'conversations'));
        for (let i = 0; i < statements.length; i += 128) await store.execute(statements.slice(i, i + 128));
        removed.trees += batch.length; removed.items += size;
        if (trees.length < 64 && batch.length === trees.length) break;
      }
    }
    if (auditCutoff !== null && watermarkMs !== null && destination !== null) {
      const delivered = await cursor(destination);
      for (let pass = 0; pass < 64; pass++) {
        const [result] = await store.execute([
          [`DELETE FROM nc_workspace_audit WHERE rowid IN (SELECT rowid FROM nc_workspace_audit
            WHERE ns=? AND rowid<=? AND at<? AND at<=? AND rowid<(SELECT MAX(rowid) FROM nc_workspace_audit)
            ORDER BY rowid LIMIT ?)`, ns, delivered, auditCutoff, watermarkMs, PURGE_BATCH],
          [`DELETE FROM nc_workspace_audit_delivery WHERE destination=? AND event NOT IN
            (SELECT event FROM nc_workspace_audit)`, destination],
        ]);
        removed.audit += result.rows_affected;
        if (result.rows_affected) await store.execute([audit('system-retention', 'retention_purge', null, 'audit')]);
        if (result.rows_affected < PURGE_BATCH) break;
      }
    }
    return removed;
  }
  return { request, ready, flushAudit, importHistory, purgeMemories, purgeRetention, placementDigest: store.placementDigest };
}
