import test from 'node:test';
import assert from 'node:assert/strict';
import { validVlan, vlanQuery, portStyle, normalizeTree, treeLayout, dashSegments, particlePlan, countsText, explainPort, SCOPE, MAX_PORTS_NARROW } from './stptree.js';

// REAL shape: captured from the lab C9300-48T (VLAN 1: one root port to a CDP neighbour; VLAN 3999: this switch is the root, 3 LLDP neighbours on a shared port).
const real1 = { available: true, running: true, mode: 'rapid-pvst', vlan: 1, vlans: [{ id: 1, name: 'default', stp: true, ports: 1 }, { id: 100, name: 'sandboxtest', stp: false }], sentence: 'VLAN 1: the root bridge is 0000.5e00.0002.', findings: [{ severity: 'ok', text: 'looks normal' }],
  tree: { exists: true, vlan: 1, we_are_root: false, protocol: 'rstp', root: { priority: 4255, base_priority: 4096, address: '0000.5e00.0002', port: 'GigabitEthernet1/0/1', cost: 20003 }, upstream: { address: '0000.5e00.0003', is_root: false, name: 'usw1-leaf02-2', port: 'Ethernet1/45', path_cost_to_root: 3 },
    tc: { count: 2, age: '22:23:10', from: 'GigabitEthernet1/0/1' }, ports: [{ port: 'GigabitEthernet1/0/1', short: 'Gi1/0/1', role: 'root', state: 'forwarding', cost: 20000, prio: 128, nbr: 1, p2p: true, neighbours: [{ name: 'usw1-leaf02-2', port: 'Ethernet1/45', via: 'CDP' }], why: 'root port' }] } };
const real3999 = { available: true, running: true, vlan: 3999, vlans: [], tree: { exists: true, we_are_root: true, root: { priority: 36767, address: '0000.5e00.0001' }, ports: [{ port: 'AppGigabitEthernet1/0/1', short: 'Ap1/0/1', role: 'designated', state: 'forwarding', neighbours: [{ name: 'frr-isis', port: 'eth0', via: 'LLDP' }, { name: 'frr-ospf', port: 'eth0', via: 'LLDP' }, { name: 'netclaw-edge', port: 'eth1', via: 'LLDP' }] }] } };

// SYNTHETIC multi-switch shape (marked): a blocked alternate uplink, a learning port, an edge port with no neighbour, a 4-hop root.
const port = (i, role, state, nb) => ({ port: `GigabitEthernet1/0/${i}`, short: `Gi1/0/${i}`, role, state, neighbours: nb ? [{ name: nb, port: 'Te1/0/5', via: 'CDP' }] : [] });
const synth = (extra = []) => ({ available: true, running: true, vlan: 10, vlans: [], tree: { exists: true, we_are_root: false, root: { priority: 32778, address: '0000.5e00.00aa' }, upstream: { address: '0000.5e00.00cc', is_root: false, name: 'core-a' },
  ports: [port(1, 'root', 'forwarding', 'core-a'), port(2, 'alternate', 'blocking', 'core-b'), port(10, 'designated', 'forwarding', null), port(11, 'designated', 'learning', null), ...extra] } });

test('validVlan accepts plain 1..4094 only', () => {
  assert.equal(validVlan('1'), 1); assert.equal(validVlan(4094), 4094); assert.equal(validVlan('0100'), 100);
  for (const bad of ['0', '4095', '-1', '1;x', ' 5', '5 ', '0x10', '1.5', 3.5, '', null, undefined, true, [1], {}, '99999', 'abc', '１２']) assert.equal(validVlan(bad), null, String(bad));
  assert.equal(vlanQuery('7'), '?vlan=7'); assert.equal(vlanQuery('7;drop'), '');
});

test('portStyle: role and state decide how a port is drawn', () => {
  assert.deepEqual([portStyle('root', 'forwarding').kind, portStyle('root', 'forwarding').flow], ['root', 'toward-root']);
  assert.deepEqual([portStyle('designated', 'forwarding').kind, portStyle('designated', 'forwarding').flow], ['designated', 'away']);
  for (const s of ['blocking', 'discarding']) { const p = portStyle('alternate', s); assert.equal(p.kind, 'blocked'); assert.equal(p.flow, 'none'); assert.ok(p.dashed && p.barrier); }
  assert.ok(portStyle('designated', 'learning').pulse); assert.equal(portStyle('designated', 'learning').flow, 'none');
  assert.equal(portStyle('disabled', '').kind, 'disabled'); assert.equal(portStyle('', 'broken').kind, 'broken');
  assert.equal(portStyle('weird', 'odd').kind, 'other'); assert.equal(portStyle(null, null).flow, 'none');
});

test('normalizeTree: honest states', () => {
  assert.equal(normalizeTree(null).state, 'loading');
  assert.match(normalizeTree({ available: false, error: 'ssh down' }).message, /no data: ssh down/);
  assert.equal(normalizeTree({ available: true, running: false }).state, 'not-running');
  const nostp = normalizeTree({ available: true, running: true, vlan: 100, vlans: [], sentence: 'Spanning tree is not running for VLAN 100', tree: { exists: false } });
  assert.equal(nostp.state, 'no-stp'); assert.match(nostp.message, /VLAN 100/);
  const noroot = normalizeTree({ available: true, running: true, vlan: 5, tree: { exists: true, we_are_root: false, root: {}, ports: [] } });
  assert.equal(noroot.state, 'no-root'); assert.match(noroot.message, /not seeing a root bridge/);
  const ok = normalizeTree(real1);
  assert.equal(ok.state, 'ok'); assert.equal(ok.ports[0].neighbours[0].name, 'usw1-leaf02-2'); assert.equal(ok.root.cost, 20003); assert.equal(ok.scope, SCOPE);
});

test('normalizeTree never trusts device strings: control characters are stripped, lengths clamped, bad VLAN ids dropped', () => {
  const evil = normalizeTree({ available: true, running: true, vlan: '1;x', vlans: [{ id: '99999' }, { id: 5, name: '<img src=x onerror=1>\n\u0000' }], tree: { exists: true, we_are_root: true, root: { address: 'a'.repeat(500) }, ports: [{ port: 'p'.repeat(500), role: 'ROOT', state: 'Forwarding', neighbours: [{ name: '<b>x</b>\r\n' }] }] } });
  assert.equal(evil.vlan, null); assert.deepEqual(evil.vlans.map((v) => v.id), [5]); assert.ok(!/[\u0000-\u001f]/.test(evil.vlans[0].name));
  assert.equal(evil.root.address.length, 20); assert.equal(evil.ports[0].port.length, 48); assert.equal(evil.ports[0].role, 'root');
  assert.ok(!/[\r\n]/.test(evil.ports[0].neighbours[0].name));
  assert.doesNotThrow(() => normalizeTree({ available: true, tree: { ports: 'nope', upstream: 5, root: null } }));
});

test('layout, real VLAN 1: root at the top via an unseen stub, upstream, this switch, root port on the top face', () => {
  const L = treeLayout(normalizeTree(real1));
  const by = Object.fromEntries(L.nodes.map((n) => [n.id, n]));
  assert.ok(by.root.y > by.hops.y && by.hops.y > by.upstream.y && by.upstream.y > by.switch.y, 'root above stub above upstream above this switch');
  assert.equal(by.upstream.label, 'usw1-leaf02-2'); assert.equal(by.upstream.kind, 'bridge');
  assert.equal(L.ports.length, 1); assert.equal(L.ports[0].face, 'top');
  assert.ok(L.links.some((l) => l.kind === 'root-path' && l.style.kind === 'root'));
  assert.equal(L.links.filter((l) => l.dashed).length, 2, 'the two unseen-hop links are dotted');
  assert.equal(L.hidden, 0);
});

test('layout, real VLAN 3999: this switch is the root, three LLDP neighbours share one port', () => {
  const L = treeLayout(normalizeTree(real3999));
  assert.ok(!L.nodes.some((n) => n.id === 'root' || n.id === 'upstream'), 'no root node above: the crown sits on this switch');
  const nb = L.nodes.filter((n) => n.kind === 'neighbour'); assert.deepEqual(nb.map((n) => n.label), ['frr-isis', 'frr-ospf', 'netclaw-edge']);
  assert.equal(new Set(nb.map((n) => n.x)).size, 3, 'neighbours do not overlap');
  assert.ok(L.links.filter((l) => l.kind === 'port').every((l) => l.style.kind === 'designated' && l.shared));
});

test('layout, SYNTHETIC: direct root, blocked uplink gets a barrier link, unknown neighbour is an unseen stub', () => {
  const d = synth(); d.tree.upstream.is_root = true; d.tree.upstream.name = 'core-a';
  const L = treeLayout(normalizeTree(d));
  assert.ok(!L.nodes.some((n) => n.id === 'hops'), 'root is directly attached: no unseen-hops stub');
  assert.equal(L.nodes.find((n) => n.id === 'upstream').kind, 'root');
  const blocked = L.links.find((l) => l.port === 'GigabitEthernet1/0/2'); assert.ok(blocked.style.barrier && blocked.style.dashed && blocked.style.flow === 'none');
  const stub = L.nodes.find((n) => n.port === 'GigabitEthernet1/0/10'); assert.equal(stub.kind, 'unseen'); assert.match(stub.sub, /no CDP\/LLDP/);
  assert.ok(L.ports.filter((p) => p.face === 'bottom').every((p) => p.y < 0) && L.ports.filter((p) => p.face === 'top').length === 1);
});

test('layout, SYNTHETIC 48 ports: capped on a phone, flat, deterministic, still all counted', () => {
  const many = Array.from({ length: 48 }, (_, i) => port(i + 3, 'designated', 'forwarding', i % 3 ? null : 'host' + i));
  const vm = normalizeTree(synth(many));
  const wide = treeLayout(vm), phone = treeLayout(vm, { narrow: true });
  assert.equal(wide.hidden, 0); assert.equal(wide.shown, 52);
  assert.equal(phone.shown, MAX_PORTS_NARROW); assert.equal(phone.hidden, 52 - MAX_PORTS_NARROW);
  assert.ok(phone.nodes.every((n) => n.z === 0), 'phone layout is flat');
  assert.ok(wide.nodes.some((n) => n.z !== 0), 'desktop layout has depth');
  assert.deepEqual(treeLayout(vm).nodes.map((n) => [n.id, n.x, n.y, n.z]), wide.nodes.map((n) => [n.id, n.x, n.y, n.z]));
  assert.ok(wide.bounds.w > phone.bounds.w);
  const xs = wide.ports.filter((p) => p.face === 'bottom').map((p) => `${p.x}/${p.z}`); assert.equal(new Set(xs).size, xs.length, 'ports on the bottom face never overlap');
  assert.ok(wide.bounds.w < 40 && wide.bounds.w / wide.bounds.h < 3, 'a 52-port switch is laid out in rows, not one long strip');
});

test('particles: only flowing links, within the cap; blocked and learning links carry none', () => {
  const L = treeLayout(normalizeTree(synth()));
  const plan = particlePlan(L.links, { budget: 200 });
  const ids = new Set(plan.map((p) => p.link));
  for (const l of L.links) assert.equal(ids.has(l.id), !!(l.style && l.style.flow !== 'none'), l.id);
  assert.ok(particlePlan(L.links, { budget: 3 }).length <= 3); assert.deepEqual(particlePlan(L.links, { budget: 0 }), []);
  assert.ok(plan.length <= 200);
});

test('dashSegments and countsText', () => {
  const s = dashSegments([0, 0, 0], [9, 0, 0], 9); assert.equal(s.length, 9); assert.ok(s.every((x) => x[3] > x[0]));
  assert.match(countsText(normalizeTree(synth())), /2 forwarding · 1 blocked · 1 learning/);
});

test('explainPort prefers the server sentence and has a plain fallback', () => {
  assert.equal(explainPort({ role: 'root', state: 'forwarding', why: 'server words' }, 1), 'server words');
  assert.match(explainPort({ role: 'alternate', state: 'blocking' }, 10), /blocking for VLAN 10/);
});
