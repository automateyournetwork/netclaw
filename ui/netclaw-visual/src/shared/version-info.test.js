import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { versionInfo } from './version-info.js';

test('advertises the installed version and the matching major as the minimum client', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'nc-ver-'));
  fs.writeFileSync(path.join(dir, 'VERSION'), '2.3.1\n');
  assert.deepEqual(versionInfo(dir), { netclaw: { version: '2.3.1', minimumClient: '2.0.0' } });
  fs.writeFileSync(path.join(dir, 'VERSION'), 'garbage');
  assert.deepEqual(versionInfo(dir), {});
  fs.rmSync(path.join(dir, 'VERSION'));
  assert.deepEqual(versionInfo(dir), {});
});
test('the repository VERSION is advertised', () => {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..');
  const version = fs.readFileSync(path.join(root, 'VERSION'), 'utf8').trim();
  assert.equal(versionInfo(root).netclaw.version, version);
});
