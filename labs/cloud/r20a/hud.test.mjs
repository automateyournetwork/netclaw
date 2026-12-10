import assert from 'node:assert/strict';
import test from 'node:test';
import { hudConfig } from './hud.mjs';

const files = { node: '/n', manifest: '/n/assets.json', manifestSha256: 'a'.repeat(64), sso: '/n/sso.json' };
const site = { installationId: 'i', origin: 'https://x.test', ports: { hud: 1 }, dist: '/d', mode: 'group', base: '/b' };

test('a group site without team knowledge has no teamKnowledge config', () => {
  assert.equal(hudConfig(site, files).teamKnowledge, undefined);
});

test('a group site passes exactly the three team-knowledge paths through', () => {
  const teamKnowledge = { cohortFile: '/b/secrets/cohort.json', embeddingPython: '/v/bin/python', modelDirectory: '/m/onnx', extra: 1 };
  assert.deepEqual(hudConfig({ ...site, teamKnowledge }, files).teamKnowledge,
    { cohortFile: '/b/secrets/cohort.json', embeddingPython: '/v/bin/python', modelDirectory: '/m/onnx' });
});

test('a standalone site never gets team knowledge (it needs the private workspace)', () => {
  assert.equal(hudConfig({ ...site, mode: 'standalone', teamKnowledge: { cohortFile: '/c' } }, files).teamKnowledge, undefined);
});
