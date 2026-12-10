import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { daemonKeyPath, readDaemonKey, daemonKeySource, daemonFetcher, DAEMON_KEY_HEADER } from './daemon-key.js';

const KEY = 'k'.repeat(43);
function home() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'daemon-key-'));
  fs.mkdirSync(path.join(root, 'netclaw-federation'), { mode: 0o700 });
  const file = path.join(root, 'netclaw-federation', 'daemon-api.env');
  fs.writeFileSync(file, `NETCLAW_DAEMON_API_KEY=${KEY}\n`, { mode: 0o600 });
  return { root, file };
}

test('key path follows the selected runtime home or the explicit file', () => {
  assert.equal(daemonKeyPath({ home: '/h', env: {} }), '/h/netclaw-federation/daemon-api.env');
  assert.equal(daemonKeyPath({ env: { HERMES_HOME: '/hh' } }), '/hh/netclaw-federation/daemon-api.env');
  assert.equal(daemonKeyPath({ home: '/h', env: { NETCLAW_DAEMON_API_KEY_FILE: '/x' } }), '/x');
});

test('only an owner-private single-line key file is read', () => {
  const { file } = home();
  assert.equal(readDaemonKey(file).key, KEY);
  fs.chmodSync(file, 0o644);
  assert.throws(() => readDaemonKey(file), /daemon_key_unsafe/);
  fs.chmodSync(file, 0o600);
  fs.writeFileSync(file, `NETCLAW_DAEMON_API_KEY=${KEY}\nEXTRA=1\n`);
  assert.throws(() => readDaemonKey(file), /daemon_key_unsafe/);
  const link = file + '.link'; fs.writeFileSync(file, `NETCLAW_DAEMON_API_KEY=${KEY}\n`); fs.symlinkSync(file, link);
  assert.throws(() => readDaemonKey(link));
  const hard = file + '.hard'; fs.linkSync(file, hard);
  assert.throws(() => readDaemonKey(file), /daemon_key_unsafe/);
});

test('fetcher adds the key, follows rotation and fails closed without a key', async () => {
  const { root, file } = home();
  const seen = [];
  const fetcher = daemonFetcher(daemonKeySource({ home: root, env: {} }), async (url, init) => { seen.push(init.headers); return { ok: true }; });
  await fetcher('http://127.0.0.1:8179/status');
  assert.equal(seen[0].get(DAEMON_KEY_HEADER), KEY);
  await fetcher('http://127.0.0.1:8179/n2n/chat/send', { method: 'POST', body: '{}' });
  assert.equal(seen[1].get('content-type'), 'application/json');
  const rotated = 'r'.repeat(43);
  fs.writeFileSync(file + '.new', `NETCLAW_DAEMON_API_KEY=${rotated}\n`, { mode: 0o600 });
  fs.renameSync(file + '.new', file);
  await fetcher('http://127.0.0.1:8179/status');
  assert.equal(seen[2].get(DAEMON_KEY_HEADER), rotated);
  fs.rmSync(file);
  await assert.rejects(fetcher('http://127.0.0.1:8179/status'), /daemon_key_unavailable/);
  assert.equal(seen.length, 3);
});
