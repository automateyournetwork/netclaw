import https from 'node:https';
import tls from 'node:tls';
import { boundedFile } from './protected-assets.js';
import { strictJson } from './protected-client.js';

const token = (value) => typeof value === 'string' && /^[a-zA-Z0-9_.:@/-]{1,200}$/.test(value);
const uuid = (value) =>
  typeof value === 'string' && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value);
const kinds = new Set(['message', 'job', 'terminal']);
const exact = (o, fields) =>
  !!o &&
  typeof o === 'object' &&
  !Array.isArray(o) &&
  Object.keys(o).length === fields.length &&
  fields.every((key) => Object.hasOwn(o, key));
// Spec 209 T053 (FR-029): recalled notes and reviewed findings are untrusted references,
// rendered by the runtime as data, never as caller turns.
const referenceKinds = new Set(['memory', 'team_knowledge']);
const references = (rows) =>
  Array.isArray(rows) &&
  rows.length <= 16 &&
  new Set(rows.map((row) => row?.kind + ':' + row?.id)).size === rows.length &&
  rows.every(
    (row) =>
      (exact(row, ['kind', 'id', 'digest', 'text']) ||
        exact(row, ['kind', 'id', 'digest', 'author', 'text'])) &&
      referenceKinds.has(row.kind) &&
      uuid(row.id) &&
      typeof row.digest === 'string' &&
      /^[0-9a-f]{64}$/.test(row.digest) &&
      (!Object.hasOwn(row, 'author') || (typeof row.author === 'string' && Buffer.byteLength(row.author) <= 200)) &&
      typeof row.text === 'string' &&
      Buffer.byteLength(row.text) <= 32768
  ) &&
  Buffer.byteLength(JSON.stringify(rows)) <= 65536;
const secret = (file) => boundedFile(file, 32768, true);
function refused(code, status = 503) {
  const error = new Error(code);
  error.code = code;
  error.status = status;
  return error;
}

export function readWorkspaceRuntime(file, installation) {
  return createWorkspaceRuntime(strictJson(secret(file).toString('utf8')), installation);
}

export function createWorkspaceRuntime(config, installation) {
  if (
    !exact(config, ['schema', 'installationId', 'authority', 'bindings']) ||
    config.schema !== 1 ||
    config.installationId !== installation.installationId ||
    config.authority !== installation.authority ||
    !token(config.authority) ||
    !Array.isArray(installation.approvedLocations) ||
    !installation.approvedLocations.length ||
    !Array.isArray(config.bindings) ||
    config.bindings.length > 256
  ) {
    throw refused('workspace_runtime_config');
  }
  const bindings = new Map(),
    subjects = new Map(),
    origins = new Set();
  for (const binding of config.bindings) {
    if (
      !exact(binding, [
        'subject',
        'kind',
        'location',
        'url',
        'caFile',
        'certFile',
        'keyFile',
        'serverFingerprint',
      ]) ||
      !token(binding.subject) ||
      !token(binding.location) ||
      !installation.approvedLocations.includes(binding.location) ||
      !['openclaw', 'hermes'].includes(binding.kind) ||
      !/^[0-9a-f]{64}$/.test(binding.serverFingerprint)
    )
      throw refused('workspace_runtime_binding');
    const url = new URL(binding.url);
    if (
      url.protocol !== 'https:' ||
      url.origin !== binding.url ||
      bindings.has(binding.serverFingerprint) ||
      origins.has(url.origin) ||
      subjects
        .get(binding.subject)
        ?.some((entry) => entry.location === binding.location || entry.kind !== binding.kind)
    )
      throw refused('workspace_runtime_binding');
    const options = {
      ca: secret(binding.caFile),
      cert: secret(binding.certFile),
      key: secret(binding.keyFile),
      rejectUnauthorized: true,
      agent: false,
      minVersion: 'TLSv1.2',
      checkServerIdentity(name, certificate) {
        return (
          tls.checkServerIdentity(name, certificate) ||
          (certificate.fingerprint256.replaceAll(':', '').toLowerCase() !== binding.serverFingerprint
            ? refused('workspace_runtime_identity')
            : undefined)
        );
      },
    };
    const entry = {
      url,
      options,
      kind: binding.kind,
      subject: binding.subject,
      location: binding.location,
      route: binding.serverFingerprint,
    };
    bindings.set(entry.route, entry);
    subjects.set(entry.subject, [...(subjects.get(entry.subject) || []), entry]);
    origins.add(url.origin);
  }

  async function call(subject, route, action, data) {
    const entry = bindings.get(route);
    if (!entry || entry.subject !== subject) throw refused('workspace_runtime_unprovisioned', 409);
    const body = Buffer.from(
      JSON.stringify({
        schema: 1,
        authority: config.authority,
        subject,
        kind: entry.kind,
        location: entry.location,
        action,
        data,
      })
    );
    if (body.length > 128 * 1024) throw refused('workspace_runtime_input', 400);
    return new Promise((resolve, reject) => {
      const req = https.request(
        new URL('/runtime', entry.url),
        {
          ...entry.options,
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'Content-Length': body.length },
          signal: AbortSignal.timeout(8000),
        },
        (res) => {
          let size = 0;
          const chunks = [];
          res.on('error', () => reject(refused('workspace_runtime_unavailable')));
          res.on('data', (chunk) => {
            size += chunk.length;
            if (size > 96 * 1024) res.destroy();
            else chunks.push(chunk);
          });
          res.on('end', () => {
            if (res.statusCode === 404) return reject(refused('workspace_runtime_missing', 404));
            if (res.statusCode === 409) return reject(refused('workspace_runtime_conflict', 409));
            try {
              const reply = strictJson(Buffer.concat(chunks).toString('utf8'));
              if (
                res.statusCode !== 200 ||
                !exact(reply, [
                  'schema',
                  'subject',
                  'authority',
                  'kind',
                  'location',
                  'action',
                  'id',
                  'nonce',
                  'result',
                ]) ||
                reply.schema !== 1 ||
                reply.subject !== subject ||
                reply.authority !== config.authority ||
                reply.kind !== entry.kind ||
                reply.location !== entry.location ||
                reply.action !== action ||
                reply.id !== (data.id ?? null) ||
                reply.nonce !== (data.nonce ?? null)
              )
                throw refused('workspace_runtime_unavailable');
              if (action === 'verify') {
                if (
                  !exact(reply.result, ['ready', 'operation']) ||
                  reply.result.ready !== true ||
                  reply.result.operation !== data.operation
                )
                  throw refused('workspace_runtime_unavailable');
              } else if (
                !exact(reply.result, ['state', 'content']) ||
                !['running', 'completed', 'failed', 'unknown', 'cancelled'].includes(reply.result.state) ||
                typeof reply.result.content !== 'string' ||
                Buffer.byteLength(reply.result.content) > 16384
              ) {
                throw refused('workspace_runtime_unavailable');
              }
              resolve(reply.result);
            } catch {
              reject(refused('workspace_runtime_unavailable'));
            }
          });
        }
      );
      req.on('error', () => reject(refused('workspace_runtime_unavailable')));
      req.end(body);
    });
  }

  const original = (subject, route, id, nonce, action) => {
    if (!uuid(id) || !uuid(nonce)) throw refused('workspace_runtime_input', 400);
    return call(subject, route, action, { id, nonce });
  };
  return {
    async verifySubject(subject, operation) {
      if (!kinds.has(operation)) throw refused('workspace_runtime_input', 400);
      const candidates = subjects.get(subject);
      if (!candidates) throw refused('workspace_runtime_unprovisioned', 409);
      for (const entry of candidates) {
        try {
          const result = await call(subject, entry.route, 'verify', { operation });
          return { ...result, route: entry.route, location: entry.location };
        } catch {
          /* Before reservation, another approved location may serve fresh work. */
        }
      }
      throw refused('workspace_runtime_unavailable');
    },
    dispatch({ subject, route, id, nonce, kind, parent, content, history = [], files = [], references: refs = [] }) {
      if (
        !uuid(id) ||
        !uuid(nonce) ||
        !uuid(parent) ||
        !kinds.has(kind) ||
        typeof content !== 'string' ||
        Buffer.byteLength(content) > 16384 ||
        !Array.isArray(history) ||
        history.length > 24 ||
        !history.every(
          (row) =>
            exact(row, ['role', 'content']) &&
            ['user', 'assistant'].includes(row.role) &&
            typeof row.content === 'string'
        ) ||
        Buffer.byteLength(JSON.stringify(history)) > 65536 ||
        !Array.isArray(files) ||
        files.length > 16 ||
        !files.every(
          (row) =>
            exact(row, ['name', 'content']) &&
            /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/.test(row.name) &&
            typeof row.content === 'string'
        ) ||
        Buffer.byteLength(JSON.stringify(files)) > 32768 ||
        !references(refs) ||
        (refs.length && kind !== 'message')
      )
        throw refused('workspace_runtime_input', 400);
      // An empty list is omitted so a worker from before T053 still accepts ordinary work.
      return call(subject, route, 'dispatch', {
        id, nonce, kind, parent, content, history, files, ...(refs.length ? { references: refs } : {}),
      });
    },
    status({ subject, route, id, nonce }) {
      return original(subject, route, id, nonce, 'status');
    },
    cancel({ subject, route, id, nonce }) {
      return original(subject, route, id, nonce, 'cancel');
    },
  };
}
