import test from 'node:test';
import assert from 'node:assert/strict';
import { LAYERS, computeLayer, portFacts, matchPort, FILTERS, visiblePorts, parseDeepLink, buildDeepLink, factsText, UNKNOWN } from './portlayers.js';
import { History } from './data.js';

const names = ['GigabitEthernet1/0/1', 'GigabitEthernet1/0/2', 'GigabitEthernet1/0/5', 'TenGigabitEthernet1/1/1', 'AppGigabitEthernet1/0/1'];
const rates = (o = {}) => ({ rx_bps: 1e6, tx_bps: 1e6, util_pct: 0.2, err_ps: 0, disc_ps: 0, crc_ps: 0, ...o });
const mk = (name, up, speed, r) => ({ name, up, oper: up ? 'if-oper-state-ready' : 'if-oper-state-no-pass', admin: 'if-state-up', speed_bps: speed, rates: r || rates(), counters: {} });
const sample = () => ({ t: 1000, interfaces: [mk(names[0], true, 1e9), mk(names[1], false, 1e9), mk(names[2], true, 1e9, rates({ err_ps: 0.4 })), mk(names[3], true, 1e10), mk(names[4], true, 1e9)] });
const pf = { available: true, ports: [
  { port: 'Gi1/0/1', status: 'connected', vlan: 10, mode: 'access', native: null, duplex: 'a-full', speed: 'a-1000', type: '10/100/1000BaseTX', macs: 3, auth: { sessions: 1, method: 'dot1x', domain: 'DATA', status: 'auth' }, psec: null, ifindex: 9 },
  { port: 'Gi1/0/2', status: 'err-disabled', vlan: 20, mode: 'access', native: null, duplex: 'auto', speed: 'auto', type: '', macs: 0, auth: null, psec: { port: 'Gi1/0/2', max: 1, current: 1, violations: 2, action: 'Shutdown' }, ifindex: 10 },
  { port: 'Gi1/0/5', status: 'connected', vlan: 10, mode: 'access', native: null, duplex: 'half', speed: '100', type: '', macs: 1, auth: { sessions: 1, method: 'mab', domain: 'DATA', status: 'unauth' }, psec: null, ifindex: 13 },
  { port: 'Te1/1/1', status: 'connected', vlan: null, mode: 'trunk', native: 99, duplex: 'a-full', speed: 'a-10G', type: '', macs: 40, auth: null, psec: null, ifindex: 53 },
  { port: 'Ap1/0/1', status: 'connected', vlan: null, mode: 'trunk', native: null, duplex: 'a-full', speed: 'a-1000', type: '', macs: 0, auth: null, psec: null, ifindex: 99 }] };
const ctx = (ext = {}, more = {}) => ({ names, sample: sample(), ext: { portfacts: pf, ...ext }, hist: new History(), windowS: 300, timeline: [], flips: new Map(), now: 2000, ...more });
const get = (res, n) => res.ports.get(n);

test('every layer has id, label, group, a question and a card; compute never throws on EMPTY data and never invents', () => {
  for (const l of LAYERS) {
    assert.ok(l.id && l.label && l.group && l.question && l.card, l.id);
    if (!l.compute) continue;
    const r = l.compute({ names, sample: null, ext: {}, hist: new History(), windowS: 300 });
    for (const n of names) { const p = r.ports.get(n); assert.ok(!p || p.unknown || p.tip, `${l.id} ${n}`); if (p && !p.unknown) assert.ok(!/NaN|undefined/.test(JSON.stringify(p.tip)), `${l.id} text`); }
    assert.ok(Array.isArray(r.legend) && Array.isArray(r.notes) && r.coverage, l.id);
  }
});

test('status: up / down / err-disabled, err-disabled needs portfacts and says so when missing', () => {
  const r = computeLayer('status', ctx());
  assert.equal(get(r, names[2]).chip, null); assert.equal(get(r, names[1]).chip, '✕'); assert.ok(get(r, names[1]).flag);
  const r2 = computeLayer('status', ctx({ portfacts: { available: false, error: 'x' } }));
  assert.ok(r2.notes.join().includes('err-disabled detection')); assert.equal(get(r2, names[1]).chip, null);
});

test('speed: chip text, half duplex flagged, height rises with speed', () => {
  const r = computeLayer('speed', ctx());
  assert.equal(get(r, names[0]).chip, '1G'); assert.equal(get(r, names[2]).chip, '1G ½'); assert.ok(get(r, names[2]).flag);
  assert.ok(get(r, names[3]).h > get(r, names[0]).h);
});

test('errors: live rate beats since-boot; clean port is calm; since-boot only is amber', () => {
  const physical = { available: true, errors: [{ port: 'Gi1/0/1', crc: 0, input: 5, oversize: 0, out_discards: 0, xmit: 0, growing: false }] };
  const r = computeLayer('errors', ctx({ physical }));
  assert.ok(get(r, names[2]).flag && get(r, names[2]).chip === '!'); assert.equal(get(r, names[0]).chip, '·'); assert.equal(get(r, names[3]).chip, null);
  assert.ok(get(r, names[0]).tip.join().includes('input errors 5'));
});

test('vlan: access colour by VLAN, same VLAN same colour, trunk chip carries the native VLAN', () => {
  const r = computeLayer('vlan', ctx());
  assert.equal(get(r, names[0]).chip, '10'); assert.deepEqual(get(r, names[0]).rgb, get(r, names[2]).rgb); assert.notDeepEqual(get(r, names[0]).rgb, get(r, names[1]).rgb);
  assert.equal(get(r, names[3]).chip, 'T 99');
  assert.equal(computeLayer('vlan', ctx({ portfacts: { available: false, error: 'boom' } })).ports.size, 0);
});

test('macs / auth / security', () => {
  const m = computeLayer('macs', ctx()); assert.equal(get(m, names[3]).chip, '40'); assert.equal(get(m, names[1]).chip, null);
  const a = computeLayer('auth', ctx()); assert.equal(get(a, names[0]).chip, '.1X'); assert.ok(get(a, names[2]).flag); assert.ok(get(a, names[1]).flag && get(a, names[1]).chip === '🔒!');
  const none = computeLayer('auth', ctx({ portfacts: { available: true, ports: pf.ports.map((p) => ({ ...p, auth: null, psec: null })) } }));
  assert.ok(none.notes.join().includes('no 802.1X'));
});

test('unread MAC table stays unknown, never 0', () => {
  const r = computeLayer('macs', ctx({ portfacts: { available: true, ports: pf.ports.map((p) => ({ ...p, macs: null })) } }));
  assert.ok(get(r, names[0]).unknown);
});

test('qos: only ports the card read are coloured; others unknown with an honest note', () => {
  const qosq = { available: true, ports: [{ port: 'AppGigabitEthernet1/0/1', total_enqueued: 1000, total_dropped: 90, drops_growing: true, queues: [{ queue: 7, enqueued: 100, dropped: 90, drop_pct: 47.4 }, { queue: 0, enqueued: 900, dropped: 0, drop_pct: 0 }] }] };
  const r = computeLayer('qos', ctx({ qosq }));
  assert.equal(get(r, names[4]).chip, 'Q7 47.4%'); assert.ok(get(r, names[0]).unknown); assert.ok(r.notes.join().includes('up to 4 connected ports'));
});

test('poe / optics: unsupported and not installed are explained, not painted healthy', () => {
  const none = { available: true, poe: { supported: false, ports: [] }, optics: { present: false, readings: [] }, errors: [] };
  const p = computeLayer('poe', ctx({ physical: none })), o = computeLayer('optics', ctx({ physical: none }));
  assert.ok(get(p, names[0]).unknown && /no PoE/.test(p.notes.join())); assert.ok(get(o, names[3]).unknown && /no optics/.test(o.notes.join()));
  const live = { available: true, poe: { supported: true, used_w: 30, available_w: 370, ports: [{ port: 'Gi1/0/1', admin: 'auto', oper: 'on', watts: 15.4, cls: '3', max_w: 30 }, { port: 'Gi1/0/5', admin: 'auto', oper: 'faulty', watts: 0, cls: '0', max_w: 30 }] },
    optics: { present: true, readings: [{ port: 'Te1/1/1', metric: 'Receive light', value: -9.1, unit: 'dBm', lo_alarm: -14, hi_alarm: 0, level: 'ok' }, { port: 'Te1/1/1', metric: 'Temperature', value: 70, unit: 'C', lo_alarm: 0, hi_alarm: 75, level: 'warning' }] }, errors: [] };
  const p2 = computeLayer('poe', ctx({ physical: live })); assert.equal(get(p2, names[0]).chip, '15.4W'); assert.ok(get(p2, names[2]).flag); assert.equal(get(p2, names[1]).tip[0], 'not a PoE port');
  const o2 = computeLayer('optics', ctx({ physical: live })); assert.equal(get(o2, names[3]).chip, '-9.1'); assert.ok(get(o2, names[3]).flag);
});

test('uplink: AppGig is the Border path; routing neighbours by interface; trunks are uplinks', () => {
  const protocols = { available: true, protocols: { bgp: { name: 'BGP', neighbours: [{ id: '172.31.254.2', address: '172.31.254.2', state: 'Established', up: true, uptime_s: 3600, interface: 'AppGigabitEthernet1/0/1' }, { id: '203.0.113.1', address: '203.0.113.1', state: 'Active', up: false, interface: 'TenGigabitEthernet1/1/1' }] } } };
  const r = computeLayer('uplink', ctx({ protocols }));
  assert.equal(get(r, names[4]).chip, '→ B'); assert.equal(get(r, names[3]).chip, '↗ rtr'); assert.ok(get(r, names[3]).flag); assert.equal(get(r, names[0]).chip, null);
});

test('flows: maps ifIndex via portfacts; no flows / no mapping are notes, never colours', () => {
  const nf = { available: true, enabled: true, summary: { flows: 10, window_min: 15, in_if: [{ key: 9, bytes: 5e6 }, { key: 53, bytes: 9e8 }], out_if: [{ key: 9, bytes: 1e6 }] } };
  const r = computeLayer('flows', ctx({ netflow: nf })); assert.ok(/MB|GB|kB/.test(get(r, names[0]).chip)); assert.ok(get(r, names[3]).h > get(r, names[0]).h); assert.equal(get(r, names[1]).tip[0].startsWith('not among'), true);
  const e = computeLayer('flows', ctx({ netflow: { available: true, summary: { flows: 0 } } })); assert.ok(get(e, names[0]).unknown && /no flows/.test(e.notes.join()));
  const nm = computeLayer('flows', ctx({ netflow: nf, portfacts: { available: true, ports: pf.ports.map((p) => ({ ...p, ifindex: null })) } })); assert.ok(get(nm, names[0]).unknown);
});

test('changed: timeline entries and live flips name ports; old entries are ignored', () => {
  const timeline = [{ type: 'item', t: 1900, item: { title: 'Interface GigabitEthernet1/0/5 changed state to down', detail: 'syslog' } }, { type: 'item', t: -5000, item: { title: 'Gi1/0/1 old' } }, { type: 'episode', t: 1000, summary: 'Link flap episode on Te1/1/1' }];
  const r = computeLayer('changed', ctx({}, { timeline, flips: new Map([['gi1/0/2', [{ t: 1990, up: false }]]]) }));
  assert.equal(get(r, names[2]).chip, '↻'); assert.ok(get(r, names[2]).flag); assert.equal(get(r, names[0]).chip, null); assert.equal(get(r, names[3]).flag, false); assert.ok(get(r, names[1]).tip[0].includes('went down'));
});

test('trend: peak over the window from the real history, sparkline text, higher-than-usual flag', () => {
  const h = new History(); for (let k = 0; k < 6; k++) h.push({ t: 1000 + k * 5, interfaces: names.map((n, i) => ({ name: n, rates: { rx_bps: (k + 1) * 1e7 * (i + 1), tx_bps: 0 } })) });
  const trends = { available: true, metrics: [{ metric: 'if:GigabitEthernet1/0/1:in_bps', flag: 'higher than usual', usual: 2e7 }] };
  const r = computeLayer('trend', ctx({ trends }, { hist: h })); assert.equal(get(r, names[0]).chip, '▲'); assert.ok(/shape: [▁-█·]+/.test(get(r, names[2]).tip[1]));
  assert.ok(computeLayer('trend', ctx({}, { hist: new History() })).coverage.have === 0);
});

test('filters + search: AND semantics; name, vlan, neighbour and short spellings match', () => {
  const c = ctx({ cdp: { available: true, running: true, neighbors: [{ device: 'dist-sw1', local: 'TenGigabitEthernet1/1/1', remote: 'Hu1/0/1' }] } });
  const f = (n) => portFacts(c, n);
  assert.equal(f(names[3]).neighbour, 'dist-sw1'); assert.equal(f(names[2]).errors, true); assert.equal(f(names[3]).uplink, true); assert.equal(f(names[1]).errdisabled, true);
  const only = (ids, q = '') => [...visiblePorts(c, new Set(ids), q)];
  assert.deepEqual(only(['up', 'errors']), [names[2]]); assert.deepEqual(only(['trunk']).sort(), [names[3], names[4]].sort());
  assert.deepEqual(only([], 'gi1/0/5'), [names[2]]); assert.deepEqual(only([], 'v10').sort(), [names[0], names[2]]); assert.deepEqual(only([], 'dist'), [names[3]]);
  assert.equal(only([], 'GigabitEthernet1/0/5').includes(names[2]), true); assert.equal(only([]).length, 5);
  assert.equal(FILTERS.length, 8);
});

test('deep link: only a real port and a real layer are accepted, nothing else from the hash', () => {
  assert.deepEqual(parseDeepLink('#port=Gi1/0/5&layer=errors', names), { port: names[2], layer: 'errors', wanted: 'Gi1/0/5' });
  assert.equal(parseDeepLink('#port=Gi9/9/9&layer=<script>', names).layer, null); assert.equal(parseDeepLink('#port=Gi9/9/9', names).port, null);
  assert.equal(parseDeepLink('#c-face', names).port, null); assert.equal(parseDeepLink('#port=' + 'x'.repeat(80), names).port, null);
  assert.equal(buildDeepLink('/edge/viz', names[2], 'errors'), '/edge/viz#port=Gi1/0/5&layer=errors'); assert.equal(buildDeepLink('/edge/viz', null, 'traffic'), '/edge/viz');
});

test('factsText lists only known layers per port', () => {
  const t = factsText(ctx(), names[2]); assert.match(t, /^GigabitEthernet1\/0\/5 \(up\)/); assert.match(t, /Speed \/ duplex: .*half/); assert.ok(!/undefined|NaN/.test(t));
  assert.ok(UNKNOWN.unknown);
});
