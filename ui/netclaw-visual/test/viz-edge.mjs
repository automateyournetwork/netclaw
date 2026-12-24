// Unit tests for the Edge live-telemetry helpers (src/viz-edge/data.js): node --test test/viz-edge.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { fmtRate, fmtPct, fmtInt, rampColor, towerFrac, layoutPorts, parsePort, History, sparkSegments, topTalkers, hasErrors } from '../src/viz-edge/data.js';

test('rates format in both units and say no data for null', () => {
  assert.equal(fmtRate(null), 'no data');
  assert.equal(fmtRate(8_000_000, 'bps'), '8.00 Mbit/s');
  assert.equal(fmtRate(8_000_000, 'Bps'), '1.00 MB/s');
  assert.equal(fmtRate(0), '0.0 bit/s');
  assert.equal(fmtPct(undefined), 'no data');
  assert.equal(fmtInt('12345678901234567890'), '12,345,678,901,234,567,890');
});

test('tower height is an absolute log scale: 0 -> 0, 10 Gbit/s -> 1, monotonic, clamped', () => {
  assert.equal(towerFrac(0), 0); assert.equal(towerFrac(null), 0); assert.equal(towerFrac(1e15), 1);
  assert.ok(towerFrac(1e6) < towerFrac(1e9) && towerFrac(1e9) < towerFrac(1e10));
});

test('colour ramp is bounded and lighter with utilisation', () => {
  const lum = (c) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  let prev = -1;
  for (const u of [0, 0.1, 0.3, 0.6, 0.9, 1, 5, -1, NaN]) { const c = rampColor(u); assert.ok(c.every((x) => x >= 0 && x <= 1)); }
  for (const u of [0, 0.1, 0.3, 0.6, 0.9, 1]) { const l = lum(rampColor(u)); assert.ok(l >= prev); prev = l; }
});

test('layout: 48 downlinks in 2 rows, uplinks beside, management in front; nothing overlaps', () => {
  const names = [];
  for (let i = 1; i <= 48; i++) names.push(`GigabitEthernet1/0/${i}`);
  for (let i = 1; i <= 8; i++) names.push(`TenGigabitEthernet1/1/${i}`);
  names.push('GigabitEthernet0/0');
  const { placed, groups } = layoutPorts(names);
  assert.equal(placed.length, 57);
  const seen = new Set(placed.map((p) => `${p.x.toFixed(2)},${p.z.toFixed(2)}`));
  assert.equal(seen.size, placed.length);
  const p1 = placed.find((p) => p.name.endsWith('/0/1')), p2 = placed.find((p) => p.name.endsWith('/0/2')), p3 = placed.find((p) => p.name.endsWith('/0/3'));
  assert.equal(p1.x, p2.x); assert.ok(p2.z > p1.z); assert.ok(p3.x > p1.x);
  const upMin = Math.min(...placed.filter((p) => p.group.includes('uplinks')).map((p) => p.x)), downMax = Math.max(...placed.filter((p) => p.group.includes('downlinks')).map((p) => p.x));
  assert.ok(upMin > downMax);
  assert.ok(groups.length >= 3);
  assert.deepEqual(parsePort('Vlan1'), null);
});

test('layout copes with an empty list and a stack', () => {
  assert.deepEqual(layoutPorts([]).placed, []);
  const { placed } = layoutPorts(['GigabitEthernet1/0/1', 'GigabitEthernet2/0/1']);
  assert.notEqual(placed[0].z, placed[1].z);
});

const sample = (t, rx, extra = {}) => ({ t, interfaces: [{ name: 'Gi1/0/1', rates: { rx_bps: rx, tx_bps: 5 } }], vitals: { cpu: { 'five-seconds': 3 }, memory: { used_pct: 40 }, temperature: { max: 33 } },
  events: { rate: { crit: 0, err: 1, warn: 0, notice: 0, info: 0 } }, box: { used_mb: 300 }, ...extra });

test('history appends, aligns, keeps nulls as nulls, ignores replays and stays bounded', () => {
  const h = new History(5);
  for (let i = 0; i < 8; i++) h.push(sample(100 + i, i === 3 ? null : i));
  assert.equal(h.t.length, 5); assert.equal(h.push(sample(107, 1)), false);
  assert.deepEqual(h.rx.get('Gi1/0/1'), [3, 4, 5, 6, 7].map((x) => (x === 3 ? null : x)));
  assert.equal(h.sys.get('cpu_5s').length, 5); assert.equal(h.sys.get('ev_err')[4], 1);
  h.push(sample(120, 1, { interfaces: [] }));        // interface vanished: a null, not a repeat of the last value
  assert.equal(h.rx.get('Gi1/0/1').at(-1), null);
});

test('history.load pads short series so every array matches the time axis', () => {
  const h = new History(10);
  h.load([1, 2, 3], { a: [5] }, { a: [6, 7, 8] }, { cpu_5s: [1, 2, 3] });
  assert.deepEqual(h.rx.get('a'), [null, null, 5]); assert.deepEqual(h.total('a'), [6, 7, 13]);
});

test('sparkline breaks at gaps and never bridges them', () => {
  const t = [0, 10, 20, 30, 40], v = [1, 2, null, 4, 5];
  const segs = sparkSegments(t, v, 0, 100, 20, 5);
  assert.equal(segs.length, 2); assert.ok(segs[0].startsWith('M0.0,') && segs[1].includes('L'));
  assert.deepEqual(sparkSegments([0], [1], 0, 100, 20, 5), []);
});

test('top talkers ignore interfaces with no rate and flag errors', () => {
  const s = { interfaces: [{ name: 'a', rates: { rx_bps: null, tx_bps: null } }, { name: 'b', rates: { rx_bps: 10, tx_bps: 0, err_ps: 0 } }, { name: 'c', rates: { rx_bps: 100, tx_bps: 5, err_ps: 0.2 } }] };
  assert.deepEqual(topTalkers(s, 5).map((i) => i.name), ['c', 'b']);
  assert.equal(hasErrors(s.interfaces[2]), true); assert.equal(hasErrors(s.interfaces[1]), false); assert.equal(hasErrors(s.interfaces[0]), false);
});
