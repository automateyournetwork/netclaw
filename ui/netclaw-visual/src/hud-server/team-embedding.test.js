import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { localEncoder, QUEUE_LIMIT } from './team-embedding.js';

// A stand-in for `team-knowledge-embed.py --serve`: same NDJSON protocol, run by Node.
const FAKE = `
import readline from 'node:readline';
const lines = readline.createInterface({ input: process.stdin });
lines.on('line', (line) => {
  const { id, text } = JSON.parse(line);
  if (text === 'crash') process.exit(3);
  if (text === 'hang') return;
  const vector = Array(384).fill(0);
  vector[0] = process.pid;
  process.stdout.write(JSON.stringify({ id, vector }) + '\\n');
});
`;

function encoder(t, options = {}) {
  const dir = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'embed-')));
  const helper = path.join(dir, 'fake-embed.mjs');
  fs.writeFileSync(helper, FAKE);
  const encode = localEncoder(process.execPath, dir, { helper, args: [], ...options });
  t.after(() => {
    encode.close();
    fs.rmSync(dir, { recursive: true, force: true });
  });
  return encode;
}

test('spec 209 T039: one persistent child answers every request', async (t) => {
  const encode = encoder(t);
  const pids = new Set();
  for (let i = 0; i < 5; i++) pids.add((await encode('query ' + i))[0]);
  const parallel = await Promise.all(Array.from({ length: 8 }, (_, i) => encode('parallel ' + i)));
  for (const vector of parallel) pids.add(vector[0]);
  assert.equal(pids.size, 1);
});

test('spec 209 T039: a crashed child is replaced on the next request', async (t) => {
  const encode = encoder(t);
  const first = (await encode('before'))[0];
  await assert.rejects(encode('crash'), { code: 'knowledge_encoder_unavailable' });
  const second = (await encode('after'))[0];
  assert.notEqual(first, second);
});

test('spec 209 T039: a full queue answers 429 embedding_busy and a stuck request times out', async (t) => {
  const encode = encoder(t, { timeoutMs: 300 });
  const stuck = Array.from({ length: QUEUE_LIMIT }, () => encode('hang'));
  await assert.rejects(encode('one too many'), { code: 'embedding_busy', status: 429 });
  for (const request of stuck) await assert.rejects(request, { code: 'knowledge_encoder_unavailable' });
  assert.equal(encode.pending(), 0);
  assert.equal((await encode('recovered')).length, 384);
});

test('spec 209 T039: helper paths must be absolute and normalized', () => {
  assert.throws(() => localEncoder('python3', '/models'), /invalid_knowledge_embedding/);
  assert.throws(() => localEncoder('/usr/bin/python3', '/models/../etc'), /invalid_knowledge_embedding/);
});
