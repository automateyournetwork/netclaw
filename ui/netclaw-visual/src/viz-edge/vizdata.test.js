import test from 'node:test';
import assert from 'node:assert/strict';
import * as V from './vizdata.js';

const summary = (convs, extra = {}) => ({ window_min: 15, bytes: convs.reduce((a, c) => a + c[1], 0), packets: convs.reduce((a, c) => a + c[2], 0), flows: 10,
  conversations: convs.map(([key, bytes, packets, flows]) => ({ key, bytes, packets, flows })), ...extra });

test('parseConv handles tcp/udp/icmp/other and garbage', () => {
  assert.deepEqual(V.parseConv('10.0.0.1>8.8.8.8 UDP/53'), { src: '10.0.0.1', dst: '8.8.8.8', proto: 'UDP', port: 53, label: 'DNS UDP/53' });
  assert.equal(V.parseConv('10.0.0.1>10.0.0.2 ICMP').port, null);
  assert.equal(V.parseConv('10.0.0.1>10.0.0.2 ICMP').proto, 'ICMP');
  assert.equal(V.parseConv('~other').other, true);
  assert.equal(V.parseConv('nonsense').src, null);
  assert.equal(V.parseConv(null).src, null);
});
test('service names and groups', () => {
  for (const [p, n] of [[53, 'DNS'], [80, 'HTTP'], [123, 'NTP'], [443, 'HTTPS'], [830, 'NETCONF'], [2055, 'NetFlow'], [5514, 'Syslog'], [8443, 'HTTPS alt'], [22, 'SSH']]) assert.equal(V.serviceName(p), n);
  assert.equal(V.serviceName(31337), null);
  assert.equal(V.groupOf('TCP', 443), 'web'); assert.equal(V.groupOf('UDP', 2055), 'telemetry'); assert.equal(V.groupOf('ICMP', null), 'icmp'); assert.equal(V.groupOf('TCP', 9), 'other');
  assert.ok(V.GROUPS.every((g) => /^#[0-9A-F]{6}$/i.test(g.color)));
});
test('dscpName', () => { assert.equal(V.dscpName(46), 'EF (46)'); assert.equal(V.dscpName(0), 'CS0 default (0)'); assert.equal(V.dscpName(34), 'AF41 (34)'); assert.equal(V.dscpName(48), 'CS6 (48)'); });

test('riverModel: empty, live, top-N + other, exact totals', () => {
  assert.equal(V.riverModel(null).state, 'empty');
  assert.equal(V.riverModel({ conversations: [] }).state, 'empty');
  const convs = [];
  for (let i = 1; i <= 10; i++) convs.push([`10.0.0.${i}>192.0.2.${i} TCP/443`, 1000 * (11 - i), 10 * i, 2]);
  const m = V.riverModel(summary(convs), { topN: 4, maxLinks: 20 });
  assert.equal(m.state, 'live');
  assert.equal(m.left.length, 5); assert.equal(m.left[4].key, V.OTHER);   // 4 named + (other), other always last
  assert.equal(m.total, convs.reduce((a, c) => a + c[1], 0));
  assert.equal(m.left.reduce((a, n) => a + n.bytes, 0), m.total); assert.equal(m.right.reduce((a, n) => a + n.bytes, 0), m.total);
  assert.equal(m.links.reduce((a, l) => a + l.bytes, 0), m.total);
});
test('riverModel: maxLinks folds the tail, residual bytes become one ribbon, pps derives from the window', () => {
  const convs = []; for (let i = 1; i <= 8; i++) convs.push([`a>b TCP/${1000 + i}`, 100 * i, 9, 1]);
  const m = V.riverModel(summary(convs, { bytes: 5000, packets: 900 }), { topN: 3, maxLinks: 4 });
  assert.ok(m.links.length <= 5);
  assert.ok(m.links.some((l) => l.label === 'smaller conversations' && l.folded > 0));
  const rest = m.links.find((l) => l.rest); assert.ok(rest); assert.equal(rest.bytes, 5000 - convs.reduce((a, c) => a + c[1], 0));
  assert.equal(m.total, 5000);
  const web = V.riverModel(summary([['x>y TCP/443', 900, 90, 1]]));
  assert.equal(web.links[0].pps, 90 / 900); assert.equal(web.links[0].bps, (900 * 8) / 900); assert.equal(web.links[0].group, 'web');
});
test('sankeyLayout: nodes fit, ribbons tile their node, thickness is linear in bytes', () => {
  const m = V.riverModel(summary([['a>x TCP/443', 600, 6, 1], ['a>y UDP/53', 200, 2, 1], ['b>x TCP/443', 200, 2, 1]]), { topN: 5 });
  const L = V.sankeyLayout(m, 400, 200, { gap: 10 });
  const k = L.links.find((l) => l.bytes === 600).th / 600;
  for (const l of L.links) assert.ok(Math.abs(l.th / l.bytes - k) < 1e-9);
  for (const n of L.nodes) { assert.ok(n.y >= -1e-9 && n.y + n.h <= 200 + 1e-6); }
  const a = L.nodes.find((n) => n.side === 'L' && n.key === 'a'), aLinks = L.links.filter((l) => l.src === 'a');
  assert.ok(Math.abs(aLinks.reduce((s, l) => s + l.th, 0) - a.h) < 1e-6);
  const ys = aLinks.map((l) => l.sy).sort((p, q) => p - q); assert.ok(ys[0] >= a.y - 1e-9);
  assert.deepEqual(V.sankeyLayout({ state: 'empty' }, 10, 10), { nodes: [], links: [] });
});
test('ribbonAt hits inside and misses outside', () => {
  const m = V.riverModel(summary([['a>x TCP/443', 600, 6, 1], ['a>y UDP/53', 200, 2, 1]]));
  const L = V.sankeyLayout(m, 400, 200);
  const l = L.links[0], t = 0.5, top = V.ribbonTop(l, t);
  assert.equal(V.ribbonAt(L.links, l.x0 + (l.x1 - l.x0) * t, top + l.th / 2).id, l.id);
  assert.equal(V.ribbonAt(L.links, 200, 9999), null); assert.equal(V.ribbonAt(L.links, -5, 10), null);
});
test('approach converges without overshoot and snaps on first use', () => {
  assert.equal(V.approach(null, 5, 0.016), 5);
  let v = 0; for (let i = 0; i < 600; i++) { v = V.approach(v, 10, 0.016, 0.3); assert.ok(v <= 10); } assert.ok(Math.abs(v - 10) < 1e-3);
  assert.equal(V.approach(3, 9, 0), 3);
});
test('allocParticles: cap, proportional to pps, min one, nothing for idle ribbons', () => {
  const a = V.allocParticles([100, 50, 0, 25], 70);
  assert.equal(a[2], 0); assert.equal(a.reduce((x, y) => x + y, 0), 70); assert.ok(a[0] > a[1] && a[1] > a[3] && a[3] >= 1);
  assert.ok(Math.abs(a[0] / a[1] - 2) < 0.2);
  assert.deepEqual(V.allocParticles([1, 1, 1, 1], 2), [1, 1, 0, 0]);
  assert.deepEqual(V.allocParticles([], 10), []); assert.deepEqual(V.allocParticles([0, 0], 10), [0, 0]); assert.deepEqual(V.allocParticles([5], 0), [0]);
  const big = V.allocParticles(Array.from({ length: 40 }, (_, i) => i + 1), 600); assert.equal(big.reduce((x, y) => x + y, 0), 600);
});
test('RateTracker: rates from deltas, first sample null, counter reset handled, 5 minute window', () => {
  const r = new V.RateTracker(300);
  assert.equal(r.push('c', 0, 1000), null);
  assert.equal(r.push('c', 10, 2000), 100);
  assert.equal(r.push('c', 20, 50), null);              // reset: no negative rate
  assert.equal(r.resetCount('c'), 1);
  assert.equal(r.push('c', 30, 550), 50);               // baseline restarted from the reset sample
  assert.equal(r.push('c', 30, 600), null);             // clock did not advance
  assert.equal(r.push('c', 40, null), null); assert.equal(r.push('c', 50, 'x'), null);
  for (let t = 60; t <= 1000; t += 20) r.push('c', t, 600 + t);
  const s = r.series('c'); assert.ok(s[0].t >= 1000 - 300 && s.length <= 16);
  r.clear('c'); assert.equal(r.series('c').length, 0);
});
test('stackShares: normalised, gaps when idle or unknown', () => {
  const rows = [{ t: 1, v: { a: 30, b: 10 } }, { t: 2, v: { a: 0, b: 0 } }, { t: 3, v: { a: null, b: null } }, { t: 4, v: { a: 5, b: null } }];
  const s = V.stackShares(['a', 'b'], rows);
  assert.equal(s[0].parts[0].to, 0.75); assert.equal(s[0].parts[1].to, 1);
  assert.equal(s[1].parts, null); assert.equal(s[2].parts, null); assert.equal(s[3].parts[0].to, 1);
});
test('linePath / areaPaths break at gaps; bandPaths closes polygons', () => {
  assert.equal(V.linePath([{ x: 0, y: 1 }, { x: 1, y: null }, { x: 2, y: 3 }, { x: 3, y: 4 }]), 'M0 1M2 3L3 4');
  assert.equal(V.areaPaths([{ x: 0, y: 1 }, { x: 1, y: null }, { x: 2, y: 3 }, { x: 3, y: 4 }], 10).length, 2);
  assert.equal(V.areaPaths([], 10).length, 0);
  const b = V.bandPaths([{ x: 0, from: 0, to: 0.5 }, { x: 10, from: 0, to: 0.5 }, null, { x: 20, from: 0, to: 1 }], 0, 100);
  assert.equal(b.length, 1); assert.ok(b[0].endsWith('Z'));
});
test('donutArcs: fractions sum to 1, zero/empty ignored, single item stays finite', () => {
  const a = V.donutArcs([{ key: 'x', value: 3 }, { key: 'y', value: 1 }, { key: 'z', value: 0 }], 50, 50, 20, 40);
  assert.equal(a.length, 2); assert.ok(Math.abs(a.reduce((s, x) => s + x.frac, 0) - 1) < 1e-9); assert.ok(a.every((x) => !/NaN/.test(x.d)));
  assert.equal(V.donutArcs([], 0, 0, 1, 2).length, 0);
  const one = V.donutArcs([{ key: 'x', value: 9 }], 50, 50, 20, 40); assert.equal(one.length, 1); assert.ok(!/NaN/.test(one[0].d));
});
test('health counts, rings and sentence', () => {
  const c = V.healthCounts([{ severity: 'critical' }, { severity: 'warning' }, { severity: 'warning' }, { severity: 'ok' }, { severity: 'weird' }]);
  assert.deepEqual(c, { critical: 1, warning: 2, info: 1, ok: 1 }); assert.equal(V.worstSeverity(c), 'critical'); assert.equal(V.worstSeverity(V.healthCounts([])), 'unknown');
  const seg = V.ringSegments(c, ['critical', 'warning', 'info', 'ok']); assert.equal(seg[seg.length - 1].end, 1); assert.equal(V.ringSegments({}, ['ok']).length, 0);
  assert.equal(V.healthSentence({ available: true, findings: [{ severity: 'ok', text: 'fine' }, { severity: 'warning', text: 'careful' }] }), 'careful');
  assert.match(V.healthSentence({ available: false, error: 'boom' }), /no data: boom/); assert.match(V.healthSentence(null), /no data/);
  assert.equal(V.healthSentence({ available: true, findings: [], explain: 'plain' }), 'plain');
});
test('clock: parse, hands, skew wording', () => {
  const ms = V.parseUtcClock('2026-12-25 15:00:00 UTC'); assert.equal(ms, Date.UTC(2026, 11, 25, 15, 0, 0)); assert.equal(V.parseUtcClock('nope'), null);
  const h = V.handAngles(Date.UTC(2026, 0, 1, 3, 0, 0)); assert.ok(Math.abs(h.hour - Math.PI / 2) < 1e-9); assert.equal(h.minute, 0); assert.equal(h.second, 0);
  const h2 = V.handAngles(Date.UTC(2026, 0, 1, 12, 30, 30)); assert.ok(Math.abs(h2.second - Math.PI) < 1e-9);
  assert.equal(V.skewWords(0.2), 'clocks agree'); assert.match(V.skewWords(3.14), /ahead of/); assert.match(V.skewWords(-3.14), /behind/); assert.equal(V.skewWords(null), 'skew unknown');
  assert.equal(V.skewLevel(2), 'ok'); assert.equal(V.skewLevel(30), 'warning'); assert.equal(V.skewLevel(-90), 'critical'); assert.equal(V.skewLevel(null), 'unknown');
});
test('queueGauges: first poll is a since-boot snapshot, second poll gives live rates, a reset gives no rate', () => {
  const port = { queues: [{ queue: 0, enqueued: 1000, dropped: 0, drop_pct: 0, share_pct: 80 }, { queue: 1, enqueued: 250, dropped: 5, drop_pct: 2, share_pct: 20 }] };
  const a = V.queueGauges(port, null, 100); assert.equal(a.live, false); assert.equal(a.rows[0].fill, 1); assert.equal(a.rows[1].fill, 0.25);
  const port2 = { queues: [{ queue: 0, enqueued: 3000, dropped: 0 }, { queue: 1, enqueued: 250, dropped: 25 }] };
  const b = V.queueGauges(port2, a.snapshot, 120); assert.equal(b.live, true); assert.equal(b.rows[0].rate, 100); assert.equal(b.rows[1].rate, 0); assert.equal(b.rows[1].dropRate, 1); assert.equal(b.rows[0].fill, 1);
  const c = V.queueGauges({ queues: [{ queue: 0, enqueued: 10, dropped: 0 }] }, b.snapshot, 140); assert.equal(c.rows[0].rate, null);
  assert.deepEqual(V.queueGauges(null, null, 1).rows, []);
});
test('heat ramps and labels', () => {
  assert.equal(V.heat(null).level, 'unknown'); assert.equal(V.heat(0).level, 'ok'); assert.equal(V.heat(2).level, 'warning'); assert.equal(V.heat(9).level, 'critical');
  assert.notEqual(V.heat(0).color, V.heat(5).color); assert.match(V.heat(2.5).text, /2.5% dropped/);
});
test('timeline beads', () => {
  const b = V.timelineBeads({ entries: [{ type: 'item', t: 100, severity: 'warning', item: { t: 100, severity: 'warning', title: 'x', detail: 'd', kind: 'verdict' } }, { type: 'episode', t: 200, severity: 'critical', summary: 'ep', items: [1, 2] }] });
  assert.equal(b.length, 2); assert.equal(b[1].episode, true); assert.deepEqual(V.timelineBeads(null), []);
  const p = V.placeBeads([{ t: 0 }, { t: 50 }, { t: 100 }, { t: 5000 }], 0, 100, 300, 10); assert.equal(p.length, 3); assert.equal(p[0].x, 10); assert.equal(p[2].x, 290);
});
test('filterRiver removes a group and keeps totals consistent', () => {
  const m = V.riverModel(summary([['a>x TCP/443', 600, 6, 1], ['a>y UDP/53', 200, 2, 1], ['b>x ICMP', 100, 1, 1]]));
  const f = V.filterRiver(m, new Set(['dns']));
  assert.equal(f.links.length, 2); assert.equal(f.total, 700); assert.equal(f.left.reduce((s, n) => s + n.bytes, 0), 700); assert.equal(f.right.some((n) => n.key === 'y'), false);
  assert.equal(V.filterRiver(m, new Set()), m);
  const none = V.filterRiver(m, new Set(['web', 'dns', 'icmp'])); assert.equal(none.links.length, 0); assert.equal(none.filteredAll, true);
});
test('spreadLabels keeps order and minimum gap inside the box', () => {
  const y = V.spreadLabels([10, 11, 12, 100], 14, 0, 120);
  for (let i = 1; i < y.length; i++) assert.ok(y[i] - y[i - 1] >= 14 - 1e-9);
  assert.ok(y[0] >= 0 && y[3] <= 120); assert.deepEqual(V.spreadLabels([], 10, 0, 1), []);
  const tight = V.spreadLabels([100, 100, 100], 20, 0, 110); assert.ok(tight[2] <= 110);
});
test('fitText truncates by measured width', () => {
  const m = (s) => s.length * 6;
  assert.equal(V.fitText('short', 100, m), 'short'); const t = V.fitText('a-very-long-hostname.example.net', 60, m); assert.ok(t.endsWith('\u2026') && m(t) <= 60); assert.equal(V.fitText('abc', 2, m), '\u2026');
});
import { buildTopo, edgeWidth, ifaceBps } from './topodata.js';
test('topology: edge widths are monotonic, thin when the port is unknown', () => {
  assert.equal(edgeWidth(null), 2); assert.ok(edgeWidth(1e3) < edgeWidth(1e6) && edgeWidth(1e6) < edgeWidth(1e9)); assert.ok(edgeWidth(1e12) <= 9.0001);
});
test('topology: CDP neighbour joined to its port traffic, Border from the IOx card, unknown without data', () => {
  const sample = { interfaces: [{ name: 'GigabitEthernet1/0/1', rates: { rx_bps: 1e6, tx_bps: 2e6 } }, { name: 'AppGigabitEthernet1/0/1', rates: { rx_bps: 10, tx_bps: 5 } }] };
  const data = { cdp: { available: true, running: true, neighbors: [{ device: 'sw2', local: 'Gi1/0/1', remote: 'Gi0/1', ip: '10.1.1.2' }] }, ioxapp: { available: true, app_id: 'netclaw_edge', status: 'green', line: 'netclaw_edge is running', own: { state: 'RUNNING' } } };
  const t = buildTopo(data, sample);
  assert.equal(t.present, true);
  const cdp = t.edges.find((e) => e.proto === 'cdp'); assert.equal(cdp.bps, 3e6); assert.equal(cdp.state, 'up');
  const app = t.edges.find((e) => e.proto === 'app'); assert.equal(app.iface, 'AppGigabitEthernet1/0/1'); assert.equal(app.bps, 15); assert.ok(t.nodes.some((n) => n.kind === 'border'));
  const bare = buildTopo({}, null); assert.equal(bare.present, false); assert.equal(bare.edges.length, 0);
  assert.equal(ifaceBps(sample, 'Gi9/9/9'), null); assert.equal(ifaceBps(null, 'Gi1/0/1'), null);
  const red = buildTopo({ ioxapp: { available: true, app_id: 'x', status: 'red', line: 'down' } }, null); assert.equal(red.edges[0].state, 'down'); assert.equal(red.edges[0].bps, null);
});
