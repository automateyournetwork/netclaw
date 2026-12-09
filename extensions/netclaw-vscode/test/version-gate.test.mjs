import test from 'node:test';
import assert from 'node:assert/strict';
import { load } from './load.mjs';
const { borderVersionGate, ClientOutdatedError, compareVersions, parseVersion } = await load('src/client/version.ts');

test('a client older than the Border minimum stops with an update message', () => {
  assert.throws(() => borderVersionGate({ netclaw: { version: '3.1.0', minimumClient: '3.0.0' } }, '2.0.0'), e =>
    e instanceof ClientOutdatedError && e.code === 'client_outdated' && /needs the NetClaw extension 3\.0\.0 or later/.test(e.message) && /You have 2\.0\.0/.test(e.message));
});
test('a current client connects to a matching Border without a notice', () => {
  assert.deepEqual(borderVersionGate({ netclaw: { version: '2.0.0', minimumClient: '2.0.0' } }, '2.0.0'), { border: '2.0.0', minimumClient: '2.0.0' });
  assert.equal(borderVersionGate({ netclaw: { version: '2.4.1', minimumClient: '2.0.0' } }, '2.1.0').notice, undefined);
});
test('a 1.x Border without a version still connects but warns', () => {
  const r = borderVersionGate({ kind: 'openclaw' }, '2.0.0');
  assert.match(r.notice, /does not report a NetClaw version \(1\.x\)/);
  assert.match(borderVersionGate({ netclaw: { version: '1.27.1', minimumClient: '1.0.0' } }, '2.0.0').notice, /runs NetClaw 1\.27\.1/);
});
test('malformed version fields never block', () => {
  for (const netclaw of [null, 'x', { version: 'two', minimumClient: '9.0.0' }, { version: '2.0.0', minimumClient: '9.0' }])
    assert.doesNotThrow(() => borderVersionGate({ netclaw }, '2.0.0'));
});
test('version comparison is numeric', () => {
  assert.equal(compareVersions(parseVersion('2.10.0'), parseVersion('2.9.9')), 1);
  assert.equal(parseVersion('2.0.0-rc1'), undefined);
});
test('an unknown client version never blocks or warns', () => {
  assert.deepEqual(borderVersionGate({ netclaw: { version: '9.0.0', minimumClient: '9.0.0' } }, ''), { border: '9.0.0', minimumClient: '9.0.0' });
  assert.equal(borderVersionGate({ kind: 'openclaw' }).notice, undefined);
});
