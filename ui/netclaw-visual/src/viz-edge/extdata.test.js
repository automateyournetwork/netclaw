import test from 'node:test';
import assert from 'node:assert/strict';
import { buildGraph, portKey, stpByPort, neighboursByPort, tempGauge, hwStatus, diskLevel, tokenView, timelineEvents, fmtDur, layoutGraph, netflowView, qosView, fmtBytes, dropLevel } from './extdata.js';

const nb = (id, up, extra = {}) => ({ id, address: id, state: up ? 'Established' : 'Idle', up, uptime_s: up ? 3600 : null, ...extra });

test('graph: FRR/Border map to fixed nodes; state per edge; unreadable protocol is a status row, not an edge', () => {
  const g = buildGraph({ protocols: { available: true, protocols: { bgp: { name: 'BGP', neighbours: [nb('172.31.254.3', true), nb('172.31.254.2', false)], up: 1, total: 2 },
    isis: { name: 'IS-IS', error: 'unrecognised output', neighbours: null } }, lldp: { enabled: true, neighbours: [{ local_if: 'Gi1/0/1', system: 'sw2', port_id: 'Gi0/1', ttl_s: 100 }] } } });
  assert.equal(g.present, true);
  const frr = g.edges.find((e) => e.b === 'frr'), bor = g.edges.find((e) => e.b === 'border');
  assert.equal(frr.state, 'up'); assert.equal(bor.state, 'down');
  assert.ok(!g.edges.some((e) => e.proto === 'isis'));
  assert.equal(g.status.find((s) => s.proto === 'isis').state, 'unknown');
  assert.equal(g.edges.find((e) => e.proto === 'lldp').state, 'up');
});

test('graph: no sources -> present=false (the panel must say no data); unavailable sources do not look healthy', () => {
  assert.equal(buildGraph({}).present, false);
  const g = buildGraph({ protocols: { available: false, error: 'x' }, vrf: { available: false, error: 'y' }, cdp: { available: false, error: 'z' } });
  assert.equal(g.present, false); assert.equal(g.edges.length, 0); assert.ok(g.status.some((s) => s.proto === 'cdp' && s.state === 'unknown'));
});

test('graph: parallel protocols to one peer get separate lanes; VRF peers are separate nodes', () => {
  const g = buildGraph({ protocols: { available: true, protocols: { bgp: { name: 'BGP', neighbours: [nb('172.31.254.3', true)], up: 1, total: 1 }, eigrp: { name: 'EIGRP', neighbours: [nb('172.31.254.3', true)], up: 1, total: 1 } } },
    vrf: { available: true, vrfs: [{ name: 'RED', ospf: [{ name: 'OSPF 11 vrf RED', up: 0, total: 1, neighbours: [{ id: '9.9.9.9', address: '10.0.0.9', state: 'INIT', up: false }] }] }] } });
  const e = g.edges.filter((x) => x.b === 'frr'); assert.deepEqual(e.map((x) => x.lane), [0, 1]); assert.equal(e[0].lanes, 2);
  const v = g.nodes.find((n) => n.kind === 'vrfpeer'); assert.equal(v.vrf, 'RED');
  assert.equal(g.edges.find((x) => x.b === v.key).state, 'down');
  const pos = layoutGraph(g.nodes, 700, 300); assert.equal(pos.size, g.nodes.length);
});

test('CDP not running / LLDP disabled are unknown, not "no neighbours"', () => {
  const g = buildGraph({ protocols: { available: true, protocols: {}, lldp: { enabled: false, neighbours: [] } }, cdp: { available: true, running: false, neighbors: [] } });
  assert.ok(g.status.every((s) => s.state === 'unknown'));
});

test('port names normalise between abbreviated and full forms', () => {
  assert.equal(portKey('GigabitEthernet1/0/1'), 'gi1/0/1'); assert.equal(portKey('Gi1/0/1'), 'gi1/0/1');
  assert.equal(portKey('TenGigabitEthernet1/1/2'), 'te1/1/2'); assert.equal(portKey('Te1/1/2'), 'te1/1/2');
  assert.equal(portKey('Twe1/1/1'), 'twe1/1/1'); assert.equal(portKey('TwentyFiveGigE1/1/1'), 'twe1/1/1'); assert.equal(portKey('Port-channel3'), 'po3'); assert.equal(portKey('nonsense'), null);
});

test('stp: only blocked ports reported -> incomplete, and says so; worst role wins across VLANs', () => {
  const s = stpByPort({ available: true, running: true, blocked: [{ vlan: 'VLAN0001', port: 'Gi1/0/2', role: 'alternate', state: 'blocking' }], inconsistent: [{ vlan: 'VLAN0010', port: 'Gi1/0/3', type: 'Root Inconsistent' }] });
  assert.equal(s.complete, false); assert.match(s.note, /not available/);
  assert.equal(s.byPort.get('gi1/0/2').kind, 'blocked'); assert.equal(s.byPort.get('gi1/0/3').kind, 'blocked');
  const f = stpByPort({ available: true, running: true, ports: [{ vlan: 'VLAN0001', port: 'Gi1/0/1', role: 'root', state: 'forwarding' }, { vlan: 'VLAN0002', port: 'Gi1/0/1', role: 'designated', state: 'forwarding' }] });
  assert.equal(f.complete, true); assert.equal(f.byPort.get('gi1/0/1').kind, 'root');
  assert.equal(stpByPort({ available: false, error: 'boom' }).available, false);
  assert.equal(stpByPort({ available: true, running: false }).byPort.size, 0);
});

test('neighbours by port merge CDP and LLDP and report unreadable sources', () => {
  const n = neighboursByPort({ available: true, running: true, neighbors: [{ device: 'core1', local: 'GigabitEthernet1/0/1', remote: 'Te1/1/1' }] },
    { available: true, lldp: { enabled: true, neighbours: [{ local_if: 'Gi1/0/1', system: 'core1', port_id: 'x' }, { local_if: 'Gi1/0/5', system: 'ap', port_id: 'y' }] } });
  assert.equal(n.byPort.get('gi1/0/1').items.length, 2); assert.equal(n.byPort.get('gi1/0/1').names.length, 1); assert.equal(n.byPort.get('gi1/0/5').names[0], 'ap');
  const u = neighboursByPort({ available: false, error: 'e' }, { available: false, error: 'f' }); assert.equal(u.byPort.size, 0); assert.equal(u.sources.length, 2);
});

test('hardware: levels, unknown statuses and thermal gauge bands', () => {
  assert.equal(diskLevel(50), 'ok'); assert.equal(diskLevel(85), 'warning'); assert.equal(diskLevel(95), 'critical'); assert.equal(diskLevel(null), 'unknown');
  assert.equal(hwStatus('OK'), 'ok'); assert.equal(hwStatus('Not Present'), 'absent'); assert.equal(hwStatus(''), 'unknown'); assert.equal(hwStatus('Failed'), 'fault');
  const g = tempGauge({ value: 70, yellow: 66, red: 76, state: 'YELLOW' });
  assert.equal(g.hasBands, true); assert.equal(g.level, 'warning'); assert.ok(g.yellowF < g.redF && g.valueF > g.yellowF);
  const u = tempGauge({ value: null, state: '' }); assert.equal(u.known, false); assert.equal(u.level, 'unknown'); assert.equal(u.hasBands, false);
  assert.equal(tempGauge({ value: 80, yellow: 66, red: 76, state: 'OK' }).level, 'critical');   // a reading over the red line beats a stale OK label
});

test('tokens: unavailable -> not ok; empty store -> empty; unknown price stays null', () => {
  assert.equal(tokenView({ available: false, error: 'x' }).ok, false);
  assert.equal(tokenView({ available: true, empty: true, hours: [], week_roles: [] }).empty, true);
  const v = tokenView({ available: true, hours: [{ h: 0, in: 5, out: 5 }], week_roles: [{ name: 'a', in: 1, out: 1, turns: 1, cost: null }, { name: 'b', in: 1, out: 1, turns: 1, cost: 0.5 }] });
  assert.equal(v.roles[0].cost, null); assert.equal(v.costMax, 0.5); assert.equal(v.max, 10);
});

test('timeline: traps and monitor hits sorted; undecoded traps flagged; empty stays empty', () => {
  const t = timelineEvents({ traps: [{ at: 900, oid: '1.2', name: null, severity: null }, { at: 800, oid: '1.3', name: 'linkDown', severity: 3, source: '10.0.0.1' }], monitors: [{ title: 'Flap', last_hit: 850, hits_24h: 3, enabled: true }, { title: 'idle', last_hit: null }] }, 1000);
  assert.deepEqual(t.events.map((e) => e.at), [800, 850, 900]); assert.equal(t.events[2].decoded, false); assert.equal(t.events[2].sev, 'unknown'); assert.equal(t.events[0].sev, 'high');
  assert.equal(timelineEvents({}, 1000).events.length, 0);
  assert.equal(fmtDur(null), null); assert.equal(fmtDur(3700), '62m'); assert.equal(fmtDur(7500), '2h05m');
});

test('netflow: unavailable / collector off / exporter-but-no-flows / live are four distinct honest states', () => {
  assert.equal(netflowView(null).state, 'unreadable');
  assert.equal(netflowView({ available: false, error: 'boom' }).note, 'boom');
  assert.equal(netflowView({ available: true, enabled: false, summary: {}, health: {} }).state, 'off');
  assert.equal(netflowView({ available: true, enabled: true, disabled: 'port in use', summary: {}, health: {} }).state, 'off');
  const none = netflowView({ available: true, enabled: true, summary: { flows: 0, bytes: 0 }, health: { exporters: {} } });
  assert.equal(none.state, 'empty'); assert.match(none.note, /no exporter/);
  const wait = netflowView({ available: true, enabled: true, summary: { flows: 0, bytes: 0 }, health: { exporters: { '10.0.0.1': {} }, records_total: 0 } });
  assert.equal(wait.state, 'empty'); assert.match(wait.note, /exporter configured, no flows yet/);
});

test('netflow: live view ranks talkers with fractions, labels ~other, flags decode errors', () => {
  const v = netflowView({ available: true, enabled: true, summary: { window_min: 15, flows: 10, bytes: 1000, packets: 9, flows_per_min: 2.5,
    talkers: [{ key: '10.0.0.1', bytes: 600 }, { key: '~other', bytes: 400 }], conversations: [{ key: 'a>b tcp/443', bytes: 500, flows: 3 }], dscp: [{ dscp: 46, bytes: 250 }] },
    health: { exporters: { x: {} }, templates: 2, decode_errors: 1, records_total: 10 } });
  assert.equal(v.state, 'live'); assert.equal(v.talkers[0].frac, 0.6); assert.equal(v.talkers[1].key, '(other)'); assert.equal(v.dscp[0].key, 'DSCP 46'); assert.equal(v.health, 'warning'); assert.equal(v.perMin, 2.5);
});

test('qos: unreadable, none attached, and live with drop levels; missing drop_pct is unknown not ok', () => {
  assert.equal(qosView({ available: false, error: 'x' }).state, 'unreadable');
  const n = qosView({ available: true, policies: [], uplinks_without_policy: ['Te1/1/1'] });
  assert.equal(n.state, 'none'); assert.deepEqual(n.uplinks, ['Te1/1/1']);
  const v = qosView({ available: true, policies: [{ interface: 'Te1/1/1', direction: 'output', policy: 'P', classes: [{ name: 'voice', packets: 5, drops: 1, drop_pct: 6, priority: true, matches: ['dscp ef'] }, { name: 'x', packets: 1 }] }] });
  assert.equal(v.state, 'live'); assert.equal(v.policies[0].classes[0].level, 'critical'); assert.equal(v.policies[0].classes[1].level, 'unknown');
  assert.equal(dropLevel(0.2), 'ok'); assert.equal(fmtBytes(1500), '1.5 kB'); assert.equal(fmtBytes(undefined), 'no data');
});

test('fhrp: one leader is up; two leaders and no leader are down; a side missing is unknown, never healthy', () => {
  const sw = (state) => ({ protocol: 'hsrp', group: 1, interface: 'Vl3999', state, priority: 110 }), bd = (state) => ({ protocol: 'hsrp', group: 1, state, priority: 50 });
  const run = (s, b) => buildGraph({ fhrp: { available: true, switch: s, border: b } });
  assert.equal(run([sw('active')], [bd('standby')]).status[0].state, 'up');
  const split = run([sw('active')], [bd('active')]);
  assert.equal(split.status[0].state, 'down'); assert.match(split.status[0].text, /TWO LEADERS/);
  assert.match(run([sw('standby')], [bd('listen')]).status[0].text, /NO LEADER/);
  assert.equal(run([sw('active')], []).status[0].state, 'unknown');
  const vr = buildGraph({ fhrp: { available: true, switch: [{ protocol: 'vrrp', group: 2, state: 'master', priority: 100, interface: 'Vl3999' }], border: [{ protocol: 'vrrp', vrid: 2, state: 'backup', priority: 50 }] } });
  assert.equal(vr.status[0].state, 'up'); assert.equal(vr.edges[0].proto, 'vrrp'); assert.equal(vr.edges[0].b, 'border');
  assert.equal(buildGraph({ fhrp: { available: false } }).present, false);
});

test('FHRP keeps groups reused on different VLANs apart', () => {
  const r = {protocol:'hsrp',group:3,state:'active'};
  const g = buildGraph({fhrp: {switch:[{...r,virtual_ip:'192.0.2.1'},{...r,virtual_ip:'192.0.2.2'}],
    border:[{...r,virtual_ip:'192.0.2.2',state:'standby'}]}});
  assert.deepEqual(g.status.map(v=>v.state), ['unknown','up']);
});
