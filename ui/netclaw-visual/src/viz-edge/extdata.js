// Pure helpers (no DOM, no three.js) for the extra /edge/viz panels fed by /edge/viz/api/ext/<id>:
// protocol neighbour graph, faceplate STP / neighbour overlays, hardware gauges, tokenomics, monitors timeline.
// Honesty rule everywhere: a source that is missing, unreadable or null is "unknown" / "no data", never zero, never healthy.

export const STATE_LABEL = { up: 'up', down: 'down', unknown: 'unknown' };
export const PROTO = {
  bgp: { label: 'BGP', short: 'B' }, ospf: { label: 'OSPF', short: 'O' }, eigrp: { label: 'EIGRP', short: 'E' },
  isis: { label: 'IS-IS', short: 'I' }, lldp: { label: 'LLDP', short: 'L' }, cdp: { label: 'CDP', short: 'C' },
  hsrp: { label: 'HSRP', short: 'H' }, vrrp: { label: 'VRRP', short: 'V' },
};
export const KNOWN_NODES = { '172.31.254.3': { key: 'frr', label: 'FRR', kind: 'frr', note: '172.31.254.3' }, '172.31.254.2': { key: 'border', label: 'Border', kind: 'border', note: '172.31.254.2' } };

export function fmtDur(s) {
  if (s == null || !Number.isFinite(s) || s < 0) return null;
  s = Math.round(s);
  if (s < 90) return `${s}s`;
  if (s < 5400) return `${Math.round(s / 60)}m`;
  if (s < 172800) return `${Math.floor(s / 3600)}h${String(Math.round((s % 3600) / 60)).padStart(2, '0')}m`;
  return `${Math.floor(s / 86400)}d${Math.floor((s % 86400) / 3600)}h`;
}

/** One line of "how long": uptime if the table gave one, else the hold timer, else say it was not reported. */
export function neighbourTiming(n) {
  const up = fmtDur(n.uptime_s), hold = fmtDur(n.hold_remaining_s ?? n.ttl_s ?? n.holdtime);
  if (up) return `up ${up}`;
  if (hold) return `uptime not reported · hold ${hold}`;
  return 'uptime not reported';
}

const blocksOf = (protocols) => {
  const out = [];
  for (const [k, b] of Object.entries(protocols || {})) for (const x of (b && b.multi) || [b]) out.push([k, x]);
  return out;
};

/**
 * Build the neighbour graph. Returns {nodes[], edges[], status[], present}.
 *  nodes: {key,label,kind(switch|frr|border|peer|vrfpeer),note,vrf?}   edges: {id,a,b,proto,state,detail,timing}
 *  status: one row per protocol saying whether it could be read at all (so an unreadable protocol is shown, not omitted).
 *  present: false when NO source returned data (the panel then says "no data").
 */
export function buildGraph({ protocols, vrf, cdp, fhrp } = {}) {
  const nodes = new Map(), edges = [], status = [];
  const sw = { key: 'switch', label: 'Switch', kind: 'switch', note: 'this Catalyst' };
  nodes.set('switch', sw);
  const addNode = (id, label, extra = {}) => {
    const known = KNOWN_NODES[id];
    const key = known ? known.key : (extra.vrf ? `${extra.vrf}:${id}` : id);
    if (!nodes.has(key)) nodes.set(key, known ? { ...known } : { key, label: label || id, kind: extra.vrf ? 'vrfpeer' : 'peer', note: id, ...extra });
    return key;
  };
  const addEdge = (key, proto, state, detail, timing, iface) => edges.push({ id: `${key}|${proto}|${edges.length}`, a: 'switch', b: key, proto, state, detail, timing, ...(iface ? { iface } : {}) });
  let present = false;

  if (protocols && protocols.available !== false) {
    present = true;
    for (const [k, b] of blocksOf(protocols.protocols)) {
      const p = PROTO[k] ? k : null; if (!p) continue;
      if (!b || b.error || !Array.isArray(b.neighbours)) { status.push({ proto: p, label: b && b.name || PROTO[p].label, state: 'unknown', text: `not readable: ${(b && b.error) || 'no data'}` }); continue; }
      status.push({ proto: p, label: b.name || PROTO[p].label, state: b.total && b.up === b.total ? 'up' : b.total ? 'down' : 'unknown', text: b.total ? `${b.up}/${b.total} neighbours up` : 'readable, no neighbours' });
      for (const n of b.neighbours) {
        const id = n.address || n.id, key = addNode(id, n.name || n.id);
        addEdge(key, p, n.up === true ? 'up' : n.up === false ? 'down' : 'unknown', `${b.name || PROTO[p].label} neighbour ${n.id}${n.address && n.address !== n.id ? ` (${n.address})` : ''}: ${n.state || 'state not reported'}${n.interface ? ` on ${n.interface}` : ''}`, neighbourTiming(n), n.interface);
      }
    }
    const l = protocols.lldp;
    if (l) {
      if (l.error || l.enabled == null) status.push({ proto: 'lldp', label: 'LLDP', state: 'unknown', text: `not readable: ${l.error || 'no data'}` });
      else if (!l.enabled) status.push({ proto: 'lldp', label: 'LLDP', state: 'unknown', text: 'LLDP is not enabled on the switch' });
      else {
        status.push({ proto: 'lldp', label: 'LLDP', state: (l.neighbours || []).length ? 'up' : 'unknown', text: `${(l.neighbours || []).length} neighbours learned` });
        for (const n of l.neighbours || []) {
          const key = addNode(n.mgmt || n.system || n.chassis || n.port_id, n.system || n.mgmt || n.chassis);
          addEdge(key, 'lldp', 'up', `LLDP neighbour ${n.system || n.chassis || '?'} on ${n.local_if}, remote port ${n.port_id || '?'}`, neighbourTiming(n), n.local_if);
        }
      }
    }
  }
  if (cdp) {
    if (cdp.available === false) status.push({ proto: 'cdp', label: 'CDP', state: 'unknown', text: `not readable: ${cdp.error || 'no data'}` });
    else if (cdp.running === false) status.push({ proto: 'cdp', label: 'CDP', state: 'unknown', text: 'CDP is not running on the switch' });
    else {
      present = true;
      status.push({ proto: 'cdp', label: 'CDP', state: (cdp.neighbors || []).length ? 'up' : 'unknown', text: `${(cdp.neighbors || []).length} neighbours learned` });
      for (const n of cdp.neighbors || []) {
        const key = addNode(n.ip || n.device, n.device);
        addEdge(key, 'cdp', 'up', `CDP neighbour ${n.device} on ${n.local || '?'}, remote port ${n.remote || '?'}${n.platform ? `, ${n.platform}` : ''}`, neighbourTiming(n), n.local);
      }
    }
  }
  if (fhrp && fhrp.available !== false) {
    present = true;
    const sw = fhrp.switch || [], bd = fhrp.border || [], lead = (p) => (p === 'hsrp' ? 'active' : 'master');
    const gid = (r) => (r.group != null ? r.group : r.vrid);
    if (fhrp.switch_error) status.push({ proto: 'hsrp', label: 'HSRP/VRRP', state: 'unknown', text: `switch not readable: ${fhrp.switch_error}` });
    if (fhrp.border_error) status.push({ proto: 'hsrp', label: 'Border', state: 'unknown', text: fhrp.border_error });
    const vip = r => r.virtual_ip || r.virtual_ips?.[0];
    const matches = (s, b) => s.protocol === b.protocol && gid(s) === gid(b) && (!vip(s) || !vip(b) || vip(s) === vip(b));
    const pairs = sw.map(s => [s, bd.find(b => matches(s, b))]);
    for (const b of bd) if (!sw.some(s => matches(s, b))) pairs.push([null, b]);
    for (const [s, b] of pairs) {
      const p = (s || b).protocol, n = gid(s || b);
      const leaders = [s, b].filter((x) => x && x.state === lead(p)).length;
      const third = leaders === 0 && (b?.active?.ip || b?.master?.ip);
      const state = !s || !b || third || fhrp.border_error ? 'unknown' : leaders === 1 ? 'up' : 'down';   // two leaders or none is a fault; one side missing is not knowable
      const text = `${s ? `switch ${s.state}` : 'switch: not in group'} · ${b ? `Border ${b.state}` : 'Border: not in group'}${leaders > 1 ? ' · TWO LEADERS' : third ? ' · external leader reported' : leaders === 0 && s && b ? ' · NO LEADER' : ''}`;
      status.push({ proto: p, label: `${PROTO[p].label} ${n}`, state, text });
      if (s && b) addEdge(addNode(fhrp.border_ip || '172.31.254.2', 'Border'), p, state, `${PROTO[p].label} group ${n} on ${s.interface || '?'}: ${text}`, `priority switch ${s.priority} / Border ${b.priority}`, s.interface);
    }
  }
  if (vrf && vrf.available !== false) {
    present = true;
    for (const v of vrf.vrfs || []) {
      for (const o of v.ospf || []) {
        if (o.error || !Array.isArray(o.neighbours)) { status.push({ proto: 'ospf', label: `${o.name} (VRF ${v.name})`, state: 'unknown', text: `not readable: ${o.error || 'no data'}` }); continue; }
        status.push({ proto: 'ospf', label: `${o.name}`, state: o.total && o.up === o.total ? 'up' : o.total ? 'down' : 'unknown', text: o.total ? `${o.up}/${o.total} neighbours up` : 'readable, no neighbours' });
        for (const n of o.neighbours) {
          const id = n.address || n.id, key = addNode(id, n.id, { vrf: v.name });
          addEdge(key, 'ospf', n.up === true ? 'up' : n.up === false ? 'down' : 'unknown', `VRF ${v.name} OSPF neighbour ${n.id}: ${n.state || 'state not reported'}${n.interface ? ` on ${n.interface}` : ''}`, neighbourTiming(n), n.interface);
        }
      }
    }
  }
  // a peer reached by several protocols stays ONE node; parallel edges get a lane index so they can be drawn side by side
  const lane = new Map();
  for (const e of edges) { const k = e.b; const i = lane.get(k) || 0; e.lane = i; lane.set(k, i + 1); }
  for (const e of edges) e.lanes = lane.get(e.b);
  return { nodes: [...nodes.values()], edges, status, present };
}

/** Polar layout: switch in the middle, fixed spots for FRR/Border, the rest evenly round the ring. Returns Map key -> {x,y} in a w x h box. */
export function layoutGraph(nodes, w, h) {
  const pos = new Map(), cx = w / 2, cy = h / 2, r = Math.min(w, h) * 0.38;
  pos.set('switch', { x: cx, y: cy });
  const others = nodes.filter((n) => n.key !== 'switch').sort((a, b) => (a.kind === 'frr' ? -2 : a.kind === 'border' ? -1 : 0) - (b.kind === 'frr' ? -2 : b.kind === 'border' ? -1 : 0) || String(a.key).localeCompare(String(b.key)));
  const n = others.length;
  others.forEach((o, i) => { const a = -Math.PI / 2 + (i / Math.max(1, n)) * Math.PI * 2; pos.set(o.key, { x: cx + Math.cos(a) * r * 1.35, y: cy + Math.sin(a) * r }); });
  return pos;
}

// ------------------------------------------------------------------------------------------ port names
const ABBR = [['hundredgige', 'hu'], ['twentyfivegige', 'twe'], ['fortygigabitethernet', 'fo'], ['tengigabitethernet', 'te'], ['gigabitethernet', 'gi'],
  ['fastethernet', 'fa'], ['appgigabitethernet', 'ap'], ['port-channel', 'po'], ['ethernet', 'et'], ['management', 'mg']];
/** 'GigabitEthernet1/0/1' and 'Gi1/0/1' -> 'gi1/0/1' (null when it is not an interface name). */
export function portKey(name) {
  const s = String(name || '').trim().toLowerCase().replace(/\s+/g, '');
  const m = s.match(/^([a-z][a-z-]*?)(\d[\d/.:]*)$/);
  if (!m) return null;
  let pre = m[1];
  for (const [full, ab] of ABBR) if (pre === full) { pre = ab; break; }
  if (pre === 'tw') pre = 'twe';
  if (pre === 'ten') pre = 'te';
  return pre + m[2];
}

const ROLE_RANK = { blocked: 4, alternate: 3, backup: 3, root: 2, designated: 1 };
/**
 * STP per port. Input: the stp card dict. Output {byPort: Map key -> {port,role,state,kind,vlans[],detail}, complete, note}.
 * kind: root | designated | blocked | other.  If the card carries every port (`ports`) the map is complete; today it carries only blocked and
 * inconsistent ports, so `complete` is false and the panel says so rather than painting the rest as healthy.
 */
export function stpByPort(stp) {
  const out = { byPort: new Map(), complete: false, note: null, available: false, running: null };
  if (!stp || stp.available === false) { out.note = `no data: ${(stp && stp.error) || 'spanning-tree card unavailable'}`; return out; }
  out.available = true; out.running = stp.running !== false;
  if (stp.running === false) { out.note = 'spanning tree is not running on this switch'; return out; }
  const rows = Array.isArray(stp.ports) ? stp.ports : null;
  out.complete = !!rows;
  const src = rows || [...(stp.blocked || []), ...(stp.inconsistent || []).map((p) => ({ vlan: p.vlan, port: p.port, role: '', state: 'inconsistent', broken: p.type }))];
  for (const p of src) {
    const k = portKey(p.port); if (!k) continue;
    const st = String(p.state || '').toLowerCase(), role = String(p.role || '').toLowerCase();
    const kind = (st === 'blocking' || st === 'discarding' || st === 'broken' || st === 'inconsistent' || role === 'alternate' || role === 'backup') ? 'blocked' : role === 'root' ? 'root' : role === 'designated' ? 'designated' : 'other';
    const cur = out.byPort.get(k) || { port: p.port, role, state: st, kind, vlans: [], detail: [] };
    cur.vlans.push(p.vlan);
    cur.detail.push(`${p.vlan}: ${role || 'role ?'} ${st || 'state ?'}${p.broken ? ` (${p.broken})` : ''}`);
    if ((ROLE_RANK[kind] || 0) > (ROLE_RANK[cur.kind] || 0)) { cur.kind = kind; cur.role = role; cur.state = st; }
    out.byPort.set(k, cur);
  }
  out.note = out.complete ? `${out.byPort.size} ports with a spanning-tree role` : `the card reports only blocked/inconsistent ports (${out.byPort.size}); root and designated roles of other ports are not available, so they are left unmarked, not assumed healthy`;
  return out;
}

/** CDP + LLDP names per local port. -> {byPort: Map key -> {port, names[], items[]}, sources[]} ; sources say what could not be read. */
export function neighboursByPort(cdp, protocols) {
  const byPort = new Map(), sources = [];
  const add = (local, name, via, extra) => {
    const k = portKey(local); if (!k || !name) return;
    const cur = byPort.get(k) || { port: local, names: [], items: [] };
    if (!cur.names.includes(name)) cur.names.push(name);
    cur.items.push(`${via}: ${name}${extra ? ` (${extra})` : ''}`);
    byPort.set(k, cur);
  };
  if (!cdp || cdp.available === false) sources.push(`CDP: no data${cdp && cdp.error ? ` (${cdp.error})` : ''}`);
  else if (cdp.running === false) sources.push('CDP: not running');
  else for (const n of cdp.neighbors || []) add(n.local, n.device, 'CDP', `remote port ${n.remote || '?'}`);
  const l = protocols && protocols.available !== false ? protocols.lldp : null;
  if (!l) sources.push(`LLDP: no data${protocols && protocols.error ? ` (${protocols.error})` : ''}`);
  else if (l.error || l.enabled == null) sources.push(`LLDP: unreadable (${l.error || 'no data'})`);
  else if (!l.enabled) sources.push('LLDP: not enabled');
  else for (const n of l.neighbours || []) add(n.local_if, n.system || n.chassis || n.port_id, 'LLDP', `remote port ${n.port_id || '?'}`);
  return { byPort, sources };
}

// ------------------------------------------------------------------------------------------ hardware
export const diskLevel = (pct) => (pct == null ? 'unknown' : pct >= 95 ? 'critical' : pct >= 85 ? 'warning' : 'ok');
const OK_WORDS = ['ok', 'good', 'normal', 'green', 'present', 'on', 'ready', 'active', 'standby', 'member'];
export function hwStatus(s) {
  const t = String(s == null ? '' : s).trim().toLowerCase();
  if (!t) return 'unknown';
  if (t === 'not present') return 'absent';
  return OK_WORDS.includes(t) ? 'ok' : (t === 'unknown' ? 'unknown' : 'fault');
}
export function tempLevel(t) {
  const s = String(t.state == null ? '' : t.state).trim().toUpperCase();
  if (['RED', 'CRITICAL', 'SHUTDOWN'].includes(s) || (t.red != null && t.value != null && t.value >= t.red)) return 'critical';
  if (['YELLOW', 'WARNING', 'MAJOR', 'MINOR'].includes(s) || (t.yellow != null && t.value != null && t.value >= t.yellow)) return 'warning';
  if (['OK', 'GREEN', 'NORMAL'].includes(s)) return 'ok';
  return 'unknown';
}
/** Gauge geometry for one sensor: scale 0..max, bands only when the thresholds are reported. */
export function tempGauge(t) {
  const known = t.value != null && Number.isFinite(t.value);
  const hasBands = t.yellow != null && t.red != null && t.red > t.yellow;
  const max = Math.max(hasBands ? t.red * 1.2 : 100, known ? t.value * 1.1 : 0, 1);
  const f = (v) => Math.max(0, Math.min(1, v / max));
  return { known, hasBands, max, valueF: known ? f(t.value) : null, yellowF: hasBands ? f(t.yellow) : null, redF: hasBands ? f(t.red) : null, level: tempLevel(t) };
}

// ------------------------------------------------------------------------------------------ tokens
export const fmtTok = (n) => (n == null ? 'no data' : n >= 1e6 ? `${(n / 1e6).toFixed(2)}M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)}k` : String(Math.round(n)));
export const fmtCost = (c) => (c == null ? 'price unknown' : `$${c < 1 ? c.toFixed(3) : c.toFixed(2)}`);
/** Normalised tokenomics view. hours: 24 {h,in,out}; roles: {name,in,out,cost|null,turns}. empty when nothing was recorded. */
export function tokenView(d) {
  if (!d || d.available === false) return { ok: false, reason: (d && d.error) || 'no data' };
  const hours = (d.hours || []).map((x) => ({ h: x.h, in: x.in || 0, out: x.out || 0 }));
  const max = hours.reduce((m, x) => Math.max(m, x.in + x.out), 0);
  const roles = (d.week_roles || []).map((r) => ({ name: r.name, in: r.in, out: r.out, turns: r.turns, cost: r.cost == null ? null : r.cost }));
  const cmax = roles.reduce((m, r) => Math.max(m, r.cost || 0), 0);
  return { ok: true, empty: !!d.empty || (!max && !roles.length), hours, max, roles, costMax: cmax, today: d.today || {}, week: d.week || {}, source: d.token_source, prices: d.prices_status || 'ESTIMATE', writable: d.store_writable !== false };
}

// ------------------------------------------------------------------------------------------ monitors / traps
const SEV = (s) => { const n = typeof s === 'number' ? s : parseInt(s, 10); return s == null || Number.isNaN(n) ? 'unknown' : n <= 3 ? 'high' : n <= 4 ? 'warn' : 'info'; };
export const trapSeverity = SEV;
/** Timeline events from traps (circle) and monitor hits (diamond; the card only keeps each monitor's LAST hit and a 24 h count). */
export function timelineEvents(d, now) {
  const ev = [];
  for (const t of d.traps || []) ev.push({ kind: 'trap', at: t.at, label: t.name || `undecoded trap ${t.oid || '?'}`, sev: SEV(t.severity), decoded: !!t.name, detail: `${t.name || 'undecoded'}${t.mib ? ` · ${t.mib}` : ''}${t.source ? ` · from ${t.source}` : ''}` });
  for (const m of d.monitors || []) if (m.last_hit) ev.push({ kind: 'monitor', at: m.last_hit, label: m.title, sev: 'warn', decoded: true, detail: `monitor “${m.title}” last hit · ${m.hits_24h} hit${m.hits_24h === 1 ? '' : 's'} in 24 h${m.enabled ? '' : ' · monitor disabled'}` });
  ev.sort((a, b) => a.at - b.at);
  const t0 = ev.length ? Math.min(ev[0].at, now - 600) : now - 600;
  return { events: ev, t0, t1: now };
}

// ------------------------------------------------------------------------------------------------ NetFlow and QoS (read-only, same dicts as /edge/api/ext/netflow|qos)
export function fmtBytes(n) {
  if (!Number.isFinite(n)) return 'no data';
  return n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n >= 1e3 ? `${(n / 1e3).toFixed(1)} kB` : `${Math.round(n)} B`;
}
const list = (a) => (Array.isArray(a) ? a : []);
const top = (a, total, n) => list(a).slice(0, n).map((x) => ({ key: x.key === '~other' ? '(other)' : String(x.key == null ? '?' : x.key), bytes: Number(x.bytes) || 0, flows: x.flows,
  frac: total > 0 ? Math.min(1, (Number(x.bytes) || 0) / total) : 0 }));
/** state: 'unreadable' | 'off' (collector disabled/not listening) | 'empty' (listening, nothing decoded) | 'live'. `note` is the honest sentence for the first three. */
export function netflowView(d) {
  if (!d || d.available !== true) return { state: 'unreadable', note: (d && d.error) || 'unavailable' };
  const s = d.summary || {}, h = d.health || {}, exporters = Object.keys(h.exporters || {});
  const base = { exporters, templates: h.templates || 0, decodeErrors: h.decode_errors || 0, unknownDrops: h.unknown_template_drops || 0, lastAge: h.last_record_age_s == null ? null : h.last_record_age_s };
  if (d.enabled === false) return { ...base, state: 'off', note: 'collector off (NETCLAW_EDGE_FLOW_PORT=0): no flows are being received' };
  if (d.disabled) return { ...base, state: 'off', note: `collector not listening: ${String(d.disabled).slice(0, 120)}` };
  const flows = Number(s.flows) || 0, bytes = Number(s.bytes) || 0;
  if (!flows && !bytes && !(h.records_total > 0)) {
    return { ...base, state: 'empty', note: exporters.length ? 'exporter configured, no flows yet (template or records have not arrived)' : 'collector listening, but no exporter has sent anything yet' };
  }
  const health = base.decodeErrors || base.unknownDrops ? 'warning' : exporters.length ? 'ok' : 'unknown';
  return { ...base, state: 'live', health, window: s.window_min, flows, bytes, packets: Number(s.packets) || 0, perMin: Number(s.flows_per_min) || 0,
    talkers: top(s.talkers, bytes, 8), conversations: top(s.conversations, bytes, 6), dscp: list(s.dscp).slice(0, 8).map((x) => ({ key: `DSCP ${x.dscp}`, bytes: Number(x.bytes) || 0, frac: bytes > 0 ? Math.min(1, (Number(x.bytes) || 0) / bytes) : 0 })),
    note: flows === 0 ? 'no flows in the current window (older records exist)' : '' };
}
export const dropLevel = (pct) => (pct == null || !Number.isFinite(pct) ? 'unknown' : pct >= 5 ? 'critical' : pct >= 1 ? 'warning' : 'ok');
/** state: 'unreadable' | 'none' (no policy attached) | 'live'. */
export function qosView(d) {
  if (!d || d.available !== true) return { state: 'unreadable', note: (d && d.error) || 'unavailable' };
  const uplinks = list(d.uplinks_without_policy).map(String), errors = list(d.errors).map(String);
  const policies = list(d.policies).map((p) => ({ iface: String(p.interface || '?'), dir: String(p.direction || ''), name: String(p.policy || '?'),
    classes: list(p.classes).map((c) => ({ name: String(c.name), packets: Number(c.packets) || 0, bytes: Number(c.bytes) || 0, drops: Number(c.drops) || 0, pct: c.drop_pct == null ? null : Number(c.drop_pct),
      level: dropLevel(c.drop_pct == null ? null : Number(c.drop_pct)), priority: !!c.priority, match: list(c.matches).map(String).join(', '), sets: list(c.sets).map(String).join(', ') })) }));
  const base = { uplinks, errors, mls: d.mls_qos ? !!d.mls_qos.enabled : null, classMaps: d.class_maps };
  if (!policies.length) return { ...base, state: 'none', note: 'no policy attached: no service-policy is applied to any interface' };
  return { ...base, state: 'live', policies };
}
