import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ProtectedError } from './protected-client.js';

const HELPER = fileURLToPath(new URL('../../../../scripts/team-knowledge-embed.py', import.meta.url));
export const QUEUE_LIMIT = 16;
export const TIMEOUT_MS = 15000;
const MAX_LINE = 65536;

/**
 * Spec 209 T039 (A-12): one persistent local encoder child speaking NDJSON
 * (`team-knowledge-embed.py --serve`). At most 16 requests wait at once (429
 * `embedding_busy` beyond that), each has a 15 s deadline, and a crashed or stuck
 * child is replaced on the next request.
 */
export function localEncoder(python, directory, { helper = HELPER, args = ['-I'], timeoutMs = TIMEOUT_MS } = {}) {
  if (![python, directory, helper].every((p) => typeof p === 'string' && path.isAbsolute(p) && path.normalize(p) === p))
    throw Error('invalid_knowledge_embedding');
  let child = null;
  let next = 0;
  const pending = new Map();
  const unavailable = () => new ProtectedError('knowledge_encoder_unavailable', 503);

  function stop(target) {
    if (!target) return;
    if (child === target) child = null;
    for (const [id, waiter] of pending) {
      if (waiter.child === target) {
        pending.delete(id);
        clearTimeout(waiter.timer);
        waiter.reject(unavailable());
      }
    }
    try { target.kill('SIGKILL'); } catch { /* already gone */ }
  }

  function start() {
    const proc = spawn(python, [...args, helper, '--serve', directory], {
      stdio: ['pipe', 'pipe', 'ignore'],
      env: { PATH: '/usr/bin:/bin', TOKENIZERS_PARALLELISM: 'false' },
    });
    let buffer = '';
    proc.stdout.setEncoding('utf8');
    proc.stdout.on('data', (chunk) => {
      buffer += chunk;
      if (buffer.length > MAX_LINE && !buffer.includes('\n')) return stop(proc);
      let index;
      while ((index = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, index);
        buffer = buffer.slice(index + 1);
        let reply;
        try { reply = JSON.parse(line); } catch { return stop(proc); }
        const waiter = pending.get(reply?.id);
        if (!waiter || waiter.child !== proc) continue;
        pending.delete(reply.id);
        clearTimeout(waiter.timer);
        const vector = reply.vector;
        if (Array.isArray(vector) && vector.length === 384 && vector.every(Number.isFinite)) waiter.resolve(vector);
        else waiter.reject(unavailable());
      }
    });
    proc.on('error', () => stop(proc));
    proc.on('exit', () => stop(proc));
    proc.stdin.on('error', () => stop(proc));
    return proc;
  }

  const encode = (text) => {
    if (pending.size >= QUEUE_LIMIT) return Promise.reject(new ProtectedError('embedding_busy', 429));
    child ??= start();
    const proc = child;
    const id = ++next;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        // A stuck child would delay everything queued behind it: replace it.
        pending.delete(id);
        reject(unavailable());
        stop(proc);
      }, timeoutMs);
      pending.set(id, { resolve, reject, timer, child: proc });
      proc.stdin.write(JSON.stringify({ id, text }) + '\n');
    });
  };
  encode.close = () => stop(child);
  encode.pending = () => pending.size;
  return encode;
}
