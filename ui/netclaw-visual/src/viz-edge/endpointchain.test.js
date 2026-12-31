import test from 'node:test';
import assert from 'node:assert/strict';
import { parseInput, chainModel } from './endpointchain.js';

test('input: only an IP or MAC (and a clean VRF) is ever sent', () => {
  assert.equal(parseInput('10.0.10.20', '').query, 'ip=10.0.10.20');
  assert.equal(parseInput('10.0.10.20', 'RED').query, 'ip=10.0.10.20&vrf=RED');
  assert.equal(parseInput('aaaa.0000.0010').query, 'mac=aaaa.0000.0010');
  assert.equal(parseInput('AA-AA-00-00-00-10').query, 'mac=AA-AA-00-00-00-10');
  assert.equal(parseInput('2001:db8::1').query, 'ip=2001%3Adb8%3A%3A1');
  for (const bad of ['', '10.0.10.256', 'x', '10.0.10.20; reload', '<script>', 'a'.repeat(200)]) assert.ok(parseInput(bad).error, bad);
  assert.ok(parseInput('10.0.10.20', 'a b').error);
  assert.ok(parseInput('aaaa.0000.0010', '../x').error);
});

test('model: unavailable, empty and failed are different statements', () => {
  assert.equal(chainModel(null).state, 'error');
  assert.equal(chainModel({ available: false, error: 'the switch tables could not be read' }).state, 'unavailable');
  const e = chainModel({ available: true, scope: 'IP 10.0.10.99', chains: [], limits: ['a'] });
  assert.equal(e.state, 'empty'); assert.match(e.message, /aged out/);
});

test('model: chains keep every candidate, tone comes from the verdict, ambiguity is said', () => {
  const m = chainModel({ available: true, scope: 'IP x', ambiguous: true, count: 2, sampled_at: 1, limits: ['one', 'two'],
    chains: [{ vrf: 'default', ip: '10.0.10.20', mac: 'aaaa.0000.0010', vlan: 10, kind: 'host', steps: [{ step: 'ARP/ND', detail: 'd', source: 's' }],
      attachment: { verdict: 'behind_trunk', text: 'Learned through trunk Gi1/0/4.', candidates: [{ port: 'Gi1/0/4', kind: 'trunk', facts: ['802.1q trunk'] }] } },
      { vrf: 'RED', ip: '10.0.10.20', mac: 'aaaa.0000.0010', vlan: 20, kind: 'host', steps: [], attachment: { verdict: 'ambiguous', text: 't', candidates: [] } }] });
  assert.equal(m.state, 'ok'); assert.equal(m.chains.length, 2); assert.equal(m.chains[0].tone, 'info'); assert.equal(m.chains[1].tone, 'warn');
  assert.match(m.message, /more than once/); assert.equal(m.chains[0].candidates[0].port, 'Gi1/0/4'); assert.equal(m.limits.length, 2);
});

test('model: hostile device text stays text and sizes are bounded', () => {
  const m = chainModel({ available: true, chains: Array.from({ length: 50 }, () => ({ ip: '<img src=x onerror=1>', steps: Array.from({ length: 40 }, () => ({ step: 's', detail: '<b>' })), attachment: { verdict: 'x', text: '<script>' } })) });
  assert.equal(m.chains.length, 20); assert.equal(m.chains[0].steps.length, 12); assert.equal(m.chains[0].title, '<img src=x onerror=1>');   // returned as a string: the renderer uses textContent only
});
