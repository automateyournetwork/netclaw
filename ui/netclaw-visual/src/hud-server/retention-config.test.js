// Spec 209 T026/T027 / FR-016, FR-017, A-15: the HUD reads the Border's retention policy with the same rules.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { readRetention, retentionCutoffs, purgeRetention, STORES, DEFAULT_DAYS } from './retention-config.js';

function home(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-retention-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.mkdirSync(path.join(dir, 'netclaw-federation'), { mode: 0o700 });
  return dir;
}
const file = dir => path.join(dir, 'netclaw-federation', 'retention.json');
const policy = (days = {}, audit = { export: 'directory' }) => ({ schemaVersion: 1, days: Object.fromEntries(STORES.map(s => [s, days[s] ?? 90])), audit });
function put(dir, value, mode = 0o600) {
  fs.writeFileSync(file(dir), typeof value === 'string' ? value : JSON.stringify(value));
  fs.chmodSync(file(dir), mode);
}

test('a missing file means 90 days for every store and a private audit archive', t => {
  const dir = home(t);
  const r = readRetention(dir);
  assert.equal(r.purge, true);
  assert.deepEqual(r.alarms, []);
  assert.deepEqual(r.policy.days, Object.fromEntries(STORES.map(s => [s, DEFAULT_DAYS])));
  assert.equal(r.policy.directory, path.join(dir, 'netclaw-federation', 'audit-archive'));
  assert.equal(r.captureDays.memory, 90);
});

test('a valid file sets each store; export none is valid and only turns off audit pruning', t => {
  const dir = home(t);
  put(dir, policy({ conversations: 30, memory: 14, audit: 365, knowledge: 180 }));
  assert.deepEqual(readRetention(dir).policy.days, { conversations: 30, memory: 14, audit: 365, knowledge: 180 });
  put(dir, policy({ audit: 7 }, { export: 'none' }));
  const r = readRetention(dir);
  assert.equal(r.policy.export, 'none');
  assert.deepEqual(r.alarms, ['audit_export_disabled']);
  const cut = retentionCutoffs(r.policy, 1_900_000_000_000);
  assert.equal(cut.audit, null);
  assert.equal(cut.memory, 1_900_000_000_000 - 90 * 86_400_000);
});

for (const [name, bad] of Object.entries({
  zero: policy({ memory: 0 }), tooLong: policy({ memory: 3651 }), auditFloor: policy({ audit: 6 }),
  fraction: policy({ memory: 30.5 }), string: policy({ memory: '30' }), version: { ...policy(), schemaVersion: 2 },
  extra: { ...policy(), extra: 1 }, missingStore: { schemaVersion: 1, days: { memory: 90 }, audit: { export: 'directory' } },
  noneWithDirectory: policy({}, { export: 'none', directory: '/tmp' }), unknownExport: policy({}, { export: 'siem' }),
  relative: policy({}, { export: 'directory', directory: 'relative' }),
  duplicate: '{"schemaVersion":1,"schemaVersion":1,"days":{},"audit":{}}', text: 'not json',
})) {
  test(`an invalid file (${name}) purges nothing and raises retention_config_invalid`, t => {
    const dir = home(t);
    put(dir, bad);
    const r = readRetention(dir, { alias: 21 });
    assert.equal(r.purge, false);
    assert.equal(r.policy, null);
    assert.deepEqual(r.alarms, ['retention_config_invalid']);
    assert.equal(r.captureDays.memory, 21);
  });
}

test('an unsafe file or export directory is invalid', t => {
  const dir = home(t);
  put(dir, policy(), 0o644);
  assert.equal(readRetention(dir).purge, false);
  fs.rmSync(file(dir));
  const real = path.join(dir, 'real.json');
  fs.writeFileSync(real, JSON.stringify(policy()), { mode: 0o600 });
  fs.symlinkSync(real, file(dir));
  assert.equal(readRetention(dir).purge, false);
  fs.rmSync(file(dir));
  const shared = path.join(dir, 'shared');
  fs.mkdirSync(shared, { mode: 0o755 }); fs.chmodSync(shared, 0o755);
  put(dir, policy({}, { export: 'directory', directory: shared }));
  assert.equal(readRetention(dir).reason.includes('0700'), true);
  const privateDir = path.join(dir, 'private');
  fs.mkdirSync(privateDir, { mode: 0o700 });
  put(dir, policy({}, { export: 'directory', directory: privateDir }));
  assert.equal(readRetention(dir).policy.directory, privateDir);
});

test('memoryRetentionDays is a deprecated alias: it applies without a file, and the shorter value wins a conflict', t => {
  const dir = home(t);
  let r = readRetention(dir, { alias: 30 });
  assert.equal(r.policy.days.memory, 30);
  assert.equal(r.policy.source, 'alias');
  assert.deepEqual(r.alarms, []);
  put(dir, policy({ memory: 60 }));
  r = readRetention(dir, { alias: 30 });
  assert.equal(r.policy.days.memory, 30);
  assert.deepEqual(r.alarms, ['retention_conflict']);
  r = readRetention(dir, { alias: 120 });
  assert.equal(r.policy.days.memory, 60);
  assert.deepEqual(r.alarms, ['retention_conflict']);
  assert.deepEqual(readRetention(dir, { alias: 60 }).alarms, []);
});

test('purgeRetention is single-flight, survives failures and does nothing when disabled', async () => {
  let calls = 0, release;
  const gate = new Promise(resolve => { release = resolve; });
  const purge = purgeRetention(async () => { calls++; await gate; });
  const first = purge.tick();
  assert.equal(await purge.tick(), false);
  release();
  assert.equal(await first, true);
  assert.equal(calls, 1);
  const failing = purgeRetention(async () => { throw Error('down'); });
  assert.equal(await failing.tick(), false);
  assert.equal(await failing.tick(), false);
  let disabledCalls = 0;
  const disabled = purgeRetention(async () => { disabledCalls++; }, { enabled: false });
  assert.equal(await disabled.tick(), false);
  assert.equal(disabledCalls, 0);
});
