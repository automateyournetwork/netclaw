// Spanning-tree tree: PURE helpers (no DOM, no three.js) so they are unit-tested in node.
// Input is GET /edge/viz/api/ext/stptree[?vlan=N] (mcp-servers/catalyst-edge-mcp/ext_stptree.py). It is ONE switch's view of the tree: the root bridge,
// the bridge upstream of the root port, this switch and every port it runs STP on, with the CDP/LLDP neighbour on each port. Other switches' ports are
// not visible from here, and nothing in this file invents them: what is not known is drawn as an 'unseen' stub.
export const SCOPE = "This is this switch's view of the tree; other switches' ports are not visible from here.";
export const MAX_PORTS = 96, MAX_PORTS_NARROW = 8, MAX_NEIGHBOURS_PER_PORT = 3;

/** int 1..4094 from an int or a plain decimal string, else null (mirrors ext_stptree.valid_vlan). */
export function validVlan(v) {
  if (typeof v === 'boolean') return null;
  let n;
  if (typeof v === 'number') n = Number.isInteger(v) ? v : NaN;
  else if (typeof v === 'string' && /^[0-9]{1,4}$/.test(v)) n = parseInt(v, 10);
  else return null;
  return n >= 1 && n <= 4094 ? n : null;
}
export const vlanQuery = (v) => { const n = validVlan(v); return n == null ? '' : `?vlan=${n}`; };

export const COLORS = { root: '#d9a520', designated: '#3fb950', blocked: '#dc3c3d', learning: '#e0a010', disabled: '#6e7681', broken: '#ff6a3d', other: '#8b949e', neighbour: '#338ced', unseen: '#6e7681', bridge: '#1f6feb' };

/** How one port is drawn. kind: root | designated | blocked | learning | disabled | broken | other. flow: 'toward-root' | 'away' | 'none'. */
export function portStyle(role, state) {
  const r = String(role || '').toLowerCase(), s = String(state || '').toLowerCase();
  if (s === 'broken') return { kind: 'broken', color: COLORS.broken, dashed: true, flow: 'none', pulse: true, barrier: true, glyph: '\u2715', label: 'inconsistent' };
  if (s === 'blocking' || s === 'discarding') return { kind: 'blocked', color: COLORS.blocked, dashed: true, flow: 'none', pulse: false, barrier: true, glyph: '\u2298', label: `${r || 'port'} ${s}` };
  if (s === 'learning' || s === 'listening') return { kind: 'learning', color: COLORS.learning, dashed: false, flow: 'none', pulse: true, barrier: false, glyph: '\u25d0', label: `${r || 'port'} ${s}` };
  if (s === 'disabled' || r === 'disabled') return { kind: 'disabled', color: COLORS.disabled, dashed: true, flow: 'none', pulse: false, barrier: false, glyph: '\u2013', label: 'disabled' };
  if (r === 'root' && s === 'forwarding') return { kind: 'root', color: COLORS.root, dashed: false, flow: 'toward-root', pulse: false, barrier: false, glyph: '\u2191', label: 'root port, forwarding' };
  if (r === 'designated' && s === 'forwarding') return { kind: 'designated', color: COLORS.designated, dashed: false, flow: 'away', pulse: false, barrier: false, glyph: '\u2193', label: 'designated, forwarding' };
  if (s === 'forwarding') return { kind: 'other', color: COLORS.other, dashed: false, flow: 'away', pulse: false, barrier: false, glyph: '\u25cf', label: `${r || 'port'} forwarding` };
  return { kind: 'other', color: COLORS.other, dashed: true, flow: 'none', pulse: false, barrier: false, glyph: '?', label: `${r || 'unknown role'} ${s || 'unknown state'}`.trim() };
}

const str = (v, n = 120) => (v == null ? '' : String(v).replace(/[\u0000-\u001f\u007f]/g, ' ').slice(0, n));
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** Fallback plain-words sentence when the server did not send one (it always does today). */
export function explainPort(p, vlan) {
  const st = portStyle(p.role, p.state);
  if (p.why) return p.why;
  if (st.kind === 'blocked') return `This port is ${p.state} for VLAN ${vlan}: spanning tree is holding it back so there is no loop.`;
  if (st.kind === 'root') return `This is the root port for VLAN ${vlan}: the best path from this switch toward the root bridge.`;
  if (st.kind === 'designated') return `This is a designated port for VLAN ${vlan}: this switch forwards traffic toward whatever is on the other end.`;
  return `Role ${p.role || 'unknown'}, state ${p.state || 'unknown'} in VLAN ${vlan}.`;
}

/** The API answer -> a safe view model. state: loading | unavailable | not-running | no-stp | no-root | ok. Never throws. */
export function normalizeTree(data) {
  const base = { state: 'loading', message: 'waiting for the first read of the spanning tree', vlan: null, vlans: [], mode: '', sentence: '', findings: [], ports: [], scope: SCOPE };
  if (!data) return base;
  if (data.available === false) return { ...base, state: 'unavailable', message: `no data: ${str(data.error, 200) || 'unavailable'}` };
  const vlans = (Array.isArray(data.vlans) ? data.vlans : []).map((v) => ({ id: validVlan(v && v.id), name: str(v && v.name, 40), stp: !!(v && v.stp), ports: num(v && v.ports) || 0, blocking: num(v && v.blocking) || 0 })).filter((v) => v.id != null).slice(0, 400);
  const out = { ...base, vlans, vlan: validVlan(data.vlan), mode: str(data.mode, 24), findings: (Array.isArray(data.findings) ? data.findings : []).slice(0, 20).map((f) => ({ severity: ['critical', 'warning', 'info', 'ok'].includes(f && f.severity) ? f.severity : 'info', text: str(f && f.text, 240), evidence: str(f && f.evidence, 240) })) };
  if (data.running === false) return { ...out, state: 'not-running', message: 'Spanning tree is not running on this switch, so there is no tree to draw.', sentence: str(data.sentence, 300) };
  const t = data.tree;
  if (!t) return { ...out, state: 'unavailable', message: 'no data: the tree for this VLAN was not returned' };
  out.sentence = str(data.sentence || t.sentence, 600);
  if (t.exists === false) return { ...out, state: 'no-stp', message: out.sentence || `STP is disabled on VLAN ${out.vlan}.` };
  const ports = (Array.isArray(t.ports) ? t.ports : []).slice(0, 200).map((p) => ({
    port: str(p.port, 48), short: str(p.short || p.port, 24), role: str(p.role, 16).toLowerCase(), state: str(p.state, 16).toLowerCase(), cost: num(p.cost), prio: num(p.prio), nbr: num(p.nbr),
    type: str(p.type, 40), edge: !!p.edge, p2p: !!p.p2p, shared: !!p.shared, bpduGuard: p.bpdu_guard === true, rootGuard: p.root_guard === true, loopGuard: p.loop_guard === true,
    guardsKnown: p.bpdu_guard === true || p.bpdu_guard === false, designatedPort: str(p.designated_port, 16), designatedCost: num(p.designated_cost), bpduSent: num(p.bpdu_sent), bpduReceived: num(p.bpdu_received),
    broken: str(p.broken, 60), why: str(p.why, 400),
    neighbours: (Array.isArray(p.neighbours) ? p.neighbours : []).slice(0, 12).map((n) => ({ name: str(n.name, 60), port: str(n.port, 48), via: str(n.via, 8), platform: str(n.platform, 60), mgmt: str(n.mgmt, 40) })),
  }));
  const root = t.root || {}, up = t.upstream || null, tc = t.tc || {};
  const vm = {
    ...out, state: 'ok', message: '', weAreRoot: !!t.we_are_root, protocol: str(t.protocol, 12), instance: str(t.instance, 16),
    root: { priority: num(root.priority), basePriority: num(root.base_priority), address: str(root.address, 20), port: str(root.port, 48), cost: num(root.cost) },
    bridge: { priority: num(t.bridge && t.bridge.priority), address: str(t.bridge && t.bridge.address, 20) },
    upstream: up ? { address: str(up.address, 20), isRoot: !!up.is_root, name: str(up.name, 60), port: str(up.port, 48), costToRoot: num(up.path_cost_to_root), priority: num(up.priority) } : null,
    tc: { count: num(tc.count), age: str(tc.age, 20), from: str(tc.from, 40) }, counts: t.counts || null, ports, unread: (Array.isArray(t.unread) ? t.unread : []).map((x) => str(x, 40)),
  };
  if (!vm.weAreRoot && !vm.root.address) { vm.state = 'no-root'; vm.message = 'This switch is not seeing a root bridge yet; spanning tree may still be converging.'; }
  return vm;
}

/**
 * Where everything goes, in scene units (x right, y up, z toward the viewer). Deterministic; no randomness.
 *   - the ROOT BRIDGE on top (unless this switch is the root: then the crown sits on this switch)
 *   - a dotted 'unseen' stub between the root and the upstream bridge when the neighbour on the root port is not the root itself
 *   - the upstream bridge (the neighbour on the root port), then THIS SWITCH as a block, root port on its top face
 *   - every other port on the bottom face, each link running down to its neighbour node(s); no neighbour known = an 'unseen' stub
 * narrow: flat (z = 0) and at most MAX_PORTS_NARROW ports; the rest are counted in `hidden` (the table lists them all).
 */
export function treeLayout(vm, { narrow = false } = {}) {
  const cap = narrow ? MAX_PORTS_NARROW : MAX_PORTS;
  const nodes = [], links = [];
  const sw = { id: 'switch', kind: 'switch', x: 0, y: 0, z: 0 };
  const rootPort = vm.ports.find((p) => portStyle(p.role, p.state).kind === 'root' || p.role === 'root');
  const others = vm.ports.filter((p) => p !== rootPort);
  const shownOthers = others.slice(0, Math.max(0, cap - (rootPort ? 1 : 0)));
  const hidden = others.length - shownOthers.length;
  const n = shownOthers.length, perRow = 16, rows = Math.max(1, Math.ceil(n / perRow)), cols = Math.min(n, perRow);
  const spacing = narrow ? 2.4 : cols > 8 ? 1.7 : Math.min(2.6, Math.max(1.5, 30 / Math.max(1, cols)));
  sw.w = Math.max(7, (cols - 1) * spacing + 5); sw.h = 1.6; sw.d = narrow ? 1.2 : Math.max(2.4, rows * 1.1 + 1.4);
  nodes.push(sw);
  let topY = 0;
  if (!vm.weAreRoot) {
    const up = vm.upstream;
    const upIsRoot = !!(up && up.isRoot);
    const upNode = { id: 'upstream', kind: upIsRoot ? 'root' : 'bridge', x: 0, y: 4.4, z: 0, label: (up && up.name) || (up ? `bridge ${up.address}` : 'unseen'), sub: up && up.port ? up.port : '', unseen: !up };
    if (upIsRoot) { upNode.label = (up.name || 'root bridge'); upNode.sub = `${vm.root.address} \u00b7 priority ${vm.root.priority == null ? '?' : vm.root.priority}`; }
    nodes.push(upNode); topY = 4.4;
    if (!upIsRoot) {
      const stub = { id: 'hops', kind: 'unseen', x: 0, y: 7.0, z: 0, label: 'switches not visible from here', sub: '', side: true };
      const root = { id: 'root', kind: 'root', x: 0, y: 9.8, z: 0, label: vm.root.address ? `root bridge ${vm.root.address}` : 'root bridge (not seen)', sub: `priority ${vm.root.priority == null ? '?' : vm.root.priority}`, unseen: !vm.root.address };
      nodes.push(stub, root); topY = 9.8;
      links.push({ id: 'l-up-hops', from: 'upstream', to: 'hops', kind: 'path', dashed: true }, { id: 'l-hops-root', from: 'hops', to: 'root', kind: 'path', dashed: true });
    }
    if (rootPort) links.push({ id: 'l-root-port', from: 'switch', to: 'upstream', kind: 'root-path', port: rootPort.port, style: portStyle(rootPort.role, rootPort.state) });
    else links.push({ id: 'l-noroot', from: 'switch', to: 'upstream', kind: 'path', dashed: true });
  }
  if (vm.weAreRoot) topY = 5.5;   // the crown and the ROOT BRIDGE label sit above this switch
  sw.topY = topY;
  const ports = [];
  if (rootPort) ports.push({ id: `p:${rootPort.port}`, port: rootPort, x: 0, y: sw.h / 2, z: 0, face: 'top' });
  const place = (i) => { const r = Math.floor(i / perRow), c = i % perRow, nc = Math.min(perRow, n - r * perRow); return { r, x: (c - (nc - 1) / 2) * spacing, t: nc > 1 ? (c - (nc - 1) / 2) / ((nc - 1) / 2) : 0, z: narrow ? 0 : (r - (rows - 1) / 2) * 1.1 }; };
  shownOthers.forEach((p, i) => { const q = place(i); ports.push({ id: `p:${p.port}`, port: p, x: q.x, y: -sw.h / 2, z: q.z, face: 'bottom' }); });
  const radius = narrow || rows > 1 ? 0 : Math.min(7, 2 + n * 0.25);
  shownOthers.forEach((p, i) => {
    const slot = ports.find((q) => q.port === p), q = place(i), t = q.t;
    const nb = p.neighbours.slice(0, MAX_NEIGHBOURS_PER_PORT), more = p.neighbours.length - nb.length;
    const ex = slot.x * 1.15 + t * 1.2, ez = narrow ? 0 : rows > 1 ? q.z * 2.4 + 1.5 : (1 - Math.abs(t)) * -radius + (i % 2 ? 1.2 : -1.2);
    const list = nb.length ? nb : [null];
    list.forEach((nbr, j) => {
      const off = (j - (list.length - 1) / 2) * 2.4;
      const id = `n:${p.port}:${j}`;
      nodes.push({ id, kind: nbr ? 'neighbour' : 'unseen', x: ex + off, y: -6.2 - q.r * 1.7 - (j % 2) * 0.9, z: ez, label: nbr ? nbr.name : 'unseen', sub: nbr ? `${nbr.port}${nbr.via ? ` (${nbr.via})` : ''}` : 'no CDP/LLDP neighbour heard', port: p.port, more: j === list.length - 1 ? more : 0 });
      links.push({ id: `l:${p.port}:${j}`, from: slot.id, to: id, kind: 'port', port: p.port, style: portStyle(p.role, p.state), shared: list.length > 1 });
    });
  });
  return { nodes, links, ports, switch: sw, hidden, shown: ports.length, bounds: bounds(nodes, sw, topY) };
}

function bounds(nodes, sw, topY) {
  let minx = -sw.w / 2, maxx = sw.w / 2, miny = -2.2, maxy = Math.max(3, topY + 3), minz = -2, maxz = 2;
  for (const n of nodes) { minx = Math.min(minx, n.x - 2); maxx = Math.max(maxx, n.x + 2); miny = Math.min(miny, n.y - 2); maxy = Math.max(maxy, n.y + 2); minz = Math.min(minz, n.z); maxz = Math.max(maxz, n.z); }
  return { minx, maxx, miny, maxy, minz, maxz, w: maxx - minx, h: maxy - miny, d: maxz - minz, cx: (minx + maxx) / 2, cy: (miny + maxy) / 2, cz: (minz + maxz) / 2 };
}

/** n short dash segments along a->b as [[ax,ay,az,bx,by,bz],..] (pure; the scene builds boxes from them). */
export function dashSegments(a, b, n = 9) {
  const out = [];
  for (let i = 0; i < n; i++) { const t0 = i / n, t1 = (i + 0.55) / n; out.push([a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0, a[2] + (b[2] - a[2]) * t0, a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1, a[2] + (b[2] - a[2]) * t1]); }
  return out;
}

/** Particle plan: how many dots per flowing link, within a total cap. direction +1 = from -> to, -1 = to -> from. */
export function particlePlan(links, { budget = 200, narrow = false } = {}) {
  const flowing = links.filter((l) => l.style && l.style.flow !== 'none');
  if (!flowing.length || budget <= 0) return [];
  const per = Math.max(1, Math.min(narrow ? 2 : 5, Math.floor(budget / flowing.length)));
  const plan = [];
  for (const l of flowing) {
    // the root-port link is drawn from the root port up to the upstream bridge ('toward-root' = from -> to) and a designated link is drawn
    // from the port out to its neighbour ('away' from the switch = from -> to), so every flowing link runs from -> to.
    const dir = 1;
    for (let k = 0; k < per; k++) plan.push({ link: l.id, dir, offset: k / per, color: l.style.color });
  }
  return plan.slice(0, budget);
}

export function countsText(vm) {
  const c = { forwarding: 0, blocking: 0, learning: 0, other: 0 };
  for (const p of vm.ports) { const k = portStyle(p.role, p.state).kind; if (p.state === 'forwarding') c.forwarding++; else if (k === 'blocked') c.blocking++; else if (k === 'learning') c.learning++; else c.other++; }
  return `${c.forwarding} forwarding \u00b7 ${c.blocking} blocked \u00b7 ${c.learning} learning${c.other ? ` \u00b7 ${c.other} other` : ''}`;
}
