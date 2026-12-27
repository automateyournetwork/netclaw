// Pure helpers (no DOM, no three.js) for the /edge/viz visualisations: NetFlow river layout, rate tracking from cumulative counters,
// particle budgeting, donut / ring / series geometry. Everything here is unit-tested in node (vizdata.test.js).
// Honesty rule: a missing source is "no data" (null / empty), never zero and never invented.

// ------------------------------------------------------------------------------------------ services and colour classes
export const SERVICE = { 20: 'FTP data', 21: 'FTP', 22: 'SSH', 23: 'Telnet', 25: 'SMTP', 53: 'DNS', 67: 'DHCP', 68: 'DHCP', 69: 'TFTP', 80: 'HTTP', 110: 'POP3', 123: 'NTP', 143: 'IMAP',
  161: 'SNMP', 162: 'SNMP trap', 179: 'BGP', 389: 'LDAP', 443: 'HTTPS', 445: 'SMB', 514: 'Syslog', 830: 'NETCONF', 2055: 'NetFlow', 3389: 'RDP', 5222: 'XMPP', 5514: 'Syslog', 6514: 'Syslog TLS',
  8080: 'HTTP alt', 8443: 'HTTPS alt', 9339: 'gNMI', 9995: 'NetFlow', 57400: 'gNMI' };
export const serviceName = (port) => (port != null && SERVICE[port]) || null;

// Okabe-Ito palette (colour-blind safe). Colour is never the only channel: the legend and tooltips carry the class name.
export const GROUPS = [
  { id: 'web', label: 'Web (HTTP, HTTPS)', color: '#0072B2' },
  { id: 'dns', label: 'DNS', color: '#E69F00' },
  { id: 'mgmt', label: 'Management (SSH, NETCONF, gNMI, SNMP)', color: '#009E73' },
  { id: 'telemetry', label: 'Telemetry (NetFlow, syslog, traps)', color: '#CC79A7' },
  { id: 'time', label: 'Time (NTP)', color: '#F0E442' },
  { id: 'routing', label: 'Routing (BGP, OSPF, EIGRP)', color: '#56B4E9' },
  { id: 'icmp', label: 'ICMP', color: '#D55E00' },
  { id: 'other', label: 'Other', color: '#999999' },
];
const GROUP_BY_ID = Object.fromEntries(GROUPS.map((g) => [g.id, g]));
export const groupById = (id) => GROUP_BY_ID[id] || GROUP_BY_ID.other;
const PORT_GROUP = { 80: 'web', 443: 'web', 8080: 'web', 8443: 'web', 53: 'dns', 22: 'mgmt', 23: 'mgmt', 830: 'mgmt', 161: 'mgmt', 9339: 'mgmt', 57400: 'mgmt',
  162: 'telemetry', 514: 'telemetry', 5514: 'telemetry', 6514: 'telemetry', 2055: 'telemetry', 9995: 'telemetry', 123: 'time', 179: 'routing' };
export function groupOf(proto, port) {
  const p = String(proto || '').toUpperCase();
  if (p === 'ICMP' || p === 'ICMPV6') return 'icmp';
  if (p === 'OSPF' || p === 'EIGRP' || p === 'GRE') return p === 'GRE' ? 'other' : 'routing';
  if (port != null && PORT_GROUP[port]) return PORT_GROUP[port];
  return 'other';
}

/** 'DSCP' numbers to the class names an operator knows. */
const AF = { 10: 'AF11', 12: 'AF12', 14: 'AF13', 18: 'AF21', 20: 'AF22', 22: 'AF23', 26: 'AF31', 28: 'AF32', 30: 'AF33', 34: 'AF41', 36: 'AF42', 38: 'AF43' };
const CS = { 0: 'CS0', 8: 'CS1', 16: 'CS2', 24: 'CS3', 32: 'CS4', 40: 'CS5', 48: 'CS6', 56: 'CS7' };
export function dscpName(n) {
  const v = Number(n);
  if (!Number.isFinite(v)) return String(n);
  if (v === 46) return 'EF (46)';
  if (v === 0) return 'CS0 default (0)';
  return `${AF[v] || CS[v] || 'DSCP'} (${v})`;
}
export const DSCP_COLORS = ['#999999', '#56B4E9', '#0072B2', '#009E73', '#E69F00', '#D55E00', '#CC79A7', '#F0E442', '#7B6FD0', '#44AA99'];

// ------------------------------------------------------------------------------------------ conversations
/** 'src>dst TCP/443' | 'src>dst ICMP' | '~other' -> {src,dst,proto,port,label}. Unparseable keys come back with src/dst null. */
export function parseConv(key) {
  const k = String(key == null ? '' : key);
  if (k === '~other') return { src: null, dst: null, proto: null, port: null, other: true, label: '(other)' };
  const m = k.match(/^(.+?)>(.+?)(?:\s+(\S+))?$/);
  if (!m) return { src: null, dst: null, proto: null, port: null, label: k };
  const pp = (m[3] || '').split('/'), proto = pp[0] || '?', port = pp[1] !== undefined && /^\d+$/.test(pp[1]) ? Number(pp[1]) : null;
  const svc = serviceName(port);
  return { src: m[1], dst: m[2], proto, port, label: m[3] ? `${svc ? svc + ' ' : ''}${m[3]}` : '' };
}

const num = (v) => (Number.isFinite(Number(v)) ? Number(v) : 0);
export const OTHER = '(other)';

/**
 * The river model from the netflow card's summary: sources on the left, destinations on the right, one ribbon per conversation.
 * Top-N sources and destinations by bytes keep their own node, every other endpoint folds into '(other)'. Ribbons beyond maxLinks
 * fold into one '(other)' ribbon per node pair. Bytes the top-N lists do not account for become a '(not in the top list)' ribbon, so
 * the totals stay exact. Returns {state:'empty'|'live', links[], left[], right[], total, windowS}.
 */
export function riverModel(summary, { topN = 6, maxLinks = 14 } = {}) {
  const s = summary || {};
  const convs = (Array.isArray(s.conversations) ? s.conversations : []).map((c) => ({ ...parseConv(c.key), bytes: num(c.bytes), packets: num(c.packets), flows: num(c.flows) })).filter((c) => c.bytes > 0 || c.packets > 0);
  const windowS = Math.max(1, num(s.window_min) * 60);
  if (!convs.length) return { state: 'empty', links: [], left: [], right: [], total: 0, windowS };
  const rank = (side) => {
    const t = new Map();
    for (const c of convs) { const k = c[side]; if (k) t.set(k, (t.get(k) || 0) + c.bytes); }
    return [...t.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0]))).slice(0, topN).map((e) => e[0]);
  };
  const keepL = new Set(rank('src')), keepR = new Set(rank('dst'));
  const merged = new Map();
  for (const c of convs) {
    const src = c.src && keepL.has(c.src) ? c.src : OTHER, dst = c.dst && keepR.has(c.dst) ? c.dst : OTHER;
    const grp = c.other ? 'other' : groupOf(c.proto, c.port);
    const id = `${src}\u2192${dst}\u2192${c.other ? '~' : (c.proto || '?') + '/' + (c.port == null ? '' : c.port)}`;
    const cur = merged.get(id) || { id, src, dst, proto: c.proto, port: c.port, group: grp, label: c.label, bytes: 0, packets: 0, flows: 0, ports: new Set(), folded: 0 };
    cur.bytes += c.bytes; cur.packets += c.packets; cur.flows += c.flows; if (c.port != null) cur.ports.add(c.port);
    merged.set(id, cur);
  }
  let links = [...merged.values()].sort((a, b) => b.bytes - a.bytes || a.id.localeCompare(b.id));
  if (links.length > maxLinks) {
    const head = links.slice(0, maxLinks - 1), tail = links.slice(maxLinks - 1), pair = new Map();
    for (const l of tail) {
      const id = `${l.src}\u2192${l.dst}\u2192rest`, cur = pair.get(id) || { id, src: l.src, dst: l.dst, proto: null, port: null, group: 'other', label: 'smaller conversations', bytes: 0, packets: 0, flows: 0, ports: new Set(), folded: 0 };
      cur.bytes += l.bytes; cur.packets += l.packets; cur.flows += l.flows; cur.folded += 1; l.ports.forEach((p) => cur.ports.add(p)); pair.set(id, cur);
    }
    links = [...head, ...pair.values()].sort((a, b) => b.bytes - a.bytes || a.id.localeCompare(b.id));
  }
  const listed = links.reduce((a, l) => a + l.bytes, 0), total = num(s.bytes);
  if (total > listed * 1.02 && total - listed > 0) {
    const pk = Math.max(0, num(s.packets) - links.reduce((a, l) => a + l.packets, 0)), fl = Math.max(0, num(s.flows) - links.reduce((a, l) => a + l.flows, 0));
    links.push({ id: 'rest', src: OTHER, dst: OTHER, proto: null, port: null, group: 'other', label: 'not in the top lists', bytes: total - listed, packets: pk, flows: fl, ports: new Set(), folded: 0, rest: true });
  }
  const sum = (side) => { const t = new Map(); for (const l of links) t.set(l[side], (t.get(l[side]) || 0) + l.bytes); return t; };
  const order = (t) => [...t.entries()].sort((a, b) => (a[0] === OTHER) - (b[0] === OTHER) || b[1] - a[1] || String(a[0]).localeCompare(String(b[0]))).map(([key, bytes]) => ({ key, bytes }));
  const left = order(sum('src')), right = order(sum('dst'));
  for (const l of links) { l.pps = l.packets / windowS; l.bps = (l.bytes * 8) / windowS; l.ports = [...l.ports].sort((a, b) => a - b); }
  return { state: 'live', links, left, right, total: links.reduce((a, l) => a + l.bytes, 0), windowS };
}

/**
 * Sankey geometry in a w x h box. Node columns at x=nodeW sides (labels are drawn outside by the renderer). Ribbon thickness is linear in bytes.
 * Returns {nodes:[{side,key,y,h,bytes,x,w}], links:[{id,sy,ty,th,x0,x1,...}]}; ribbons inside a node are ordered by the other side's rank so they do not cross needlessly.
 */
export function sankeyLayout(model, w, h, { gap = 8, nodeW = 10 } = {}) {
  if (!model || model.state !== 'live' || w <= 0 || h <= 0) return { nodes: [], links: [] };
  const nL = model.left.length, nR = model.right.length, tot = model.total || 1;
  const k = Math.max(0, Math.min((h - gap * (Math.max(nL, nR) - 1)) / tot, h));
  const place = (arr, side) => { let y = 0; return arr.map((n) => { const o = { side, key: n.key, bytes: n.bytes, y, h: n.bytes * k, x: side === 'L' ? 0 : w - nodeW, w: nodeW }; y += o.h + gap; return o; }); };
  const nodes = [...place(model.left, 'L'), ...place(model.right, 'R')];
  const find = (side, key) => nodes.find((n) => n.side === side && n.key === key);
  const rankL = new Map(model.left.map((n, i) => [n.key, i])), rankR = new Map(model.right.map((n, i) => [n.key, i]));
  const links = model.links.map((l) => ({ ...l, th: l.bytes * k, x0: nodeW, x1: w - nodeW }));
  const bySrc = new Map(), byDst = new Map();
  for (const l of links) { (bySrc.get(l.src) || bySrc.set(l.src, []).get(l.src)).push(l); (byDst.get(l.dst) || byDst.set(l.dst, []).get(l.dst)).push(l); }
  for (const [key, arr] of bySrc) { arr.sort((a, b) => rankR.get(a.dst) - rankR.get(b.dst) || b.bytes - a.bytes); let y = find('L', key).y; for (const l of arr) { l.sy = y; y += l.th; } }
  for (const [key, arr] of byDst) { arr.sort((a, b) => rankL.get(a.src) - rankL.get(b.src) || b.bytes - a.bytes); let y = find('R', key).y; for (const l of arr) { l.ty = y; y += l.th; } }
  return { nodes, links };
}

export const smoothstep = (t) => t * t * (3 - 2 * t);
/** y of a ribbon's top edge at horizontal fraction t (0 left .. 1 right). */
export const ribbonTop = (l, t) => l.sy + (l.ty - l.sy) * smoothstep(t);
/** Is the point (px,py) inside the ribbon? Returns the ribbon, so hit-testing is one loop. */
export function ribbonAt(links, px, py) {
  for (let i = links.length - 1; i >= 0; i--) {
    const l = links[i]; if (px < l.x0 || px > l.x1) continue;
    const t = (px - l.x0) / (l.x1 - l.x0), top = ribbonTop(l, t), th = Math.max(l.th, 2);
    if (py >= top - 1 && py <= top + th + 1) return l;
  }
  return null;
}
/** Exponential approach, frame-rate independent. tau = seconds to cover ~63% of the gap. */
export const approach = (cur, target, dt, tau = 0.35) => (cur == null ? target : cur + (target - cur) * (1 - Math.exp(-Math.max(0, dt) / tau)));

/** Share a particle budget between ribbons in proportion to packets/s (the emission rate). Every moving ribbon gets at least minEach while the budget lasts. */
export function allocParticles(pps, budget, minEach = 1) {
  const out = new Array(pps.length).fill(0);
  const idx = pps.map((v, i) => [v, i]).filter((e) => e[0] > 0).sort((a, b) => b[0] - a[0]);
  if (!idx.length || budget <= 0) return out;
  if (budget <= idx.length * minEach) { for (const [, i] of idx.slice(0, Math.floor(budget / minEach))) out[i] = minEach; return out; }
  const tot = idx.reduce((a, e) => a + e[0], 0), spare = budget - idx.length * minEach;
  let used = 0;
  for (const [v, i] of idx) { const extra = Math.floor((spare * v) / tot); out[i] = minEach + extra; used += extra; }
  out[idx[0][1]] += spare - used;
  return out;
}

// ------------------------------------------------------------------------------------------ rates from cumulative counters
/**
 * Keeps the last `windowS` seconds of (t, counter) per key and turns them into rates. A counter that goes DOWN (device reset, policy re-applied)
 * yields no rate for that interval and restarts the baseline, never a negative or a huge number.
 */
export class RateTracker {
  constructor(windowS = 300) { this.windowS = windowS; this.last = new Map(); this.pts = new Map(); this.resets = new Map(); }
  /** Returns the rate in units/s for this sample (null on the first sample, a reset, or a non-increasing clock). */
  push(key, t, counter) {
    if (counter == null || !Number.isFinite(Number(counter))) return null;
    counter = Number(counter);
    const prev = this.last.get(key); this.last.set(key, { t, c: counter });
    let rate = null;
    if (prev && t > prev.t) {
      if (counter < prev.c) this.resets.set(key, (this.resets.get(key) || 0) + 1);
      else rate = (counter - prev.c) / (t - prev.t);
    }
    const arr = this.pts.get(key) || []; arr.push({ t, rate, counter }); this.pts.set(key, arr);
    while (arr.length && arr[0].t < t - this.windowS) arr.shift();
    return rate;
  }
  series(key) { return this.pts.get(key) || []; }
  keys() { return [...this.pts.keys()]; }
  resetCount(key) { return this.resets.get(key) || 0; }
  clear(prefix) { for (const k of [...this.pts.keys()]) if (!prefix || k.startsWith(prefix)) { this.pts.delete(k); this.last.delete(k); } }
}

/** Share of each class per sample time (100% stacked). rows: [{t, v:{class: rate|null}}] -> [{t, parts:[{key,from,to}]|null}]; null when the total is zero or unknown (a gap, not a guess). */
export function stackShares(keys, rows) {
  return rows.map((r) => {
    const vals = keys.map((k) => (r.v[k] == null ? null : Math.max(0, r.v[k])));
    if (vals.every((v) => v == null)) return { t: r.t, parts: null };
    const tot = vals.reduce((a, v) => a + (v || 0), 0);
    if (!(tot > 0)) return { t: r.t, parts: null };
    let acc = 0;
    return { t: r.t, parts: keys.map((key, i) => { const f = (vals[i] || 0) / tot; const p = { key, from: acc, to: acc + f }; acc += f; return p; }) };
  });
}

// ------------------------------------------------------------------------------------------ chart geometry
const f2 = (n) => (Math.round(n * 100) / 100);
/** Polyline path for [{x,y}] with gaps where y is null. */
export function linePath(pts) {
  let d = '', pen = false;
  for (const p of pts) { if (p.y == null || !Number.isFinite(p.y)) { pen = false; continue; } d += `${pen ? 'L' : 'M'}${f2(p.x)} ${f2(p.y)}`; pen = true; }
  return d;
}
/** Closed area paths (one per run without gaps) between baseline y0 and the points. */
export function areaPaths(pts, y0) {
  const out = []; let run = [];
  const flush = () => { if (run.length > 1) out.push(`M${f2(run[0].x)} ${f2(y0)}` + run.map((p) => `L${f2(p.x)} ${f2(p.y)}`).join('') + `L${f2(run[run.length - 1].x)} ${f2(y0)}Z`); else if (run.length === 1) { const p = run[0]; out.push(`M${f2(p.x - 1)} ${f2(y0)}L${f2(p.x - 1)} ${f2(p.y)}L${f2(p.x + 1)} ${f2(p.y)}L${f2(p.x + 1)} ${f2(y0)}Z`); } run = []; };
  for (const p of pts) { if (p.y == null || !Number.isFinite(p.y)) flush(); else run.push(p); }
  flush();
  return out;
}
/** Stacked band polygon for one class across time. cols: [{x, from, to}|null]. y scale: 0..1 -> bottom..top. */
export function bandPaths(cols, top, bottom) {
  const out = []; let run = [];
  const flush = () => { if (run.length > 1) { const up = run.map((c) => `${f2(c.x)} ${f2(bottom - c.to * (bottom - top))}`), dn = run.slice().reverse().map((c) => `${f2(c.x)} ${f2(bottom - c.from * (bottom - top))}`); out.push(`M${up.join('L')}L${dn.join('L')}Z`); } run = []; };
  for (const c of cols) { if (!c) flush(); else run.push(c); }
  flush();
  return out;
}
/** Donut segments. items [{key,value}] -> [{key,value,frac,d}] (arc paths between radii r0 and r1). A single 100% item is drawn as two halves so the arc is not degenerate. */
export function donutArcs(items, cx, cy, r0, r1) {
  const vals = items.filter((i) => i.value > 0), tot = vals.reduce((a, i) => a + i.value, 0);
  if (!tot) return [];
  let a = -Math.PI / 2;
  const pt = (r, ang) => `${f2(cx + r * Math.cos(ang))} ${f2(cy + r * Math.sin(ang))}`;
  return vals.map((it) => {
    const frac = it.value / tot, sweep = Math.min(frac, 0.99999) * Math.PI * 2, a1 = a + sweep, large = sweep > Math.PI ? 1 : 0;
    const d = `M${pt(r1, a)}A${r1} ${r1} 0 ${large} 1 ${pt(r1, a1)}L${pt(r0, a1)}A${r0} ${r0} 0 ${large} 0 ${pt(r0, a)}Z`;
    a += frac * Math.PI * 2; return { ...it, frac, d };
  });
}
/** Ring segments for severity counts: [{key,count,start,end}] as fractions of a circle (0..1); empty rings give []. */
export function ringSegments(counts, order) {
  const tot = order.reduce((a, k) => a + (counts[k] || 0), 0); if (!tot) return [];
  let acc = 0; const out = [];
  for (const k of order) { const c = counts[k] || 0; if (!c) continue; out.push({ key: k, count: c, start: acc / tot, end: (acc + c) / tot }); acc += c; }
  return out;
}
export function healthCounts(findings) {
  const c = { critical: 0, warning: 0, info: 0, ok: 0 };
  for (const f of Array.isArray(findings) ? findings : []) { const s = String(f && f.severity || '').toLowerCase(); if (s in c) c[s]++; else c.info++; }
  return c;
}
export const worstSeverity = (c) => (c.critical ? 'critical' : c.warning ? 'warning' : c.info ? 'info' : c.ok ? 'ok' : 'unknown');
/** Sentence under a health ring: the worst finding's own words, else the card's plain 'explain', else the honest 'no data'. */
export function healthSentence(d) {
  if (!d || d.available === false) return `no data: ${(d && d.error) || 'unavailable'}`;
  const fs = Array.isArray(d.findings) ? d.findings : [];
  for (const sev of ['critical', 'warning', 'info', 'ok']) { const f = fs.find((x) => String(x.severity).toLowerCase() === sev); if (f && f.text) return String(f.text); }
  return d.explain ? String(d.explain).slice(0, 160) : 'nothing reported';
}

// ------------------------------------------------------------------------------------------ clock dial
/** Hand angles (radians clockwise from 12) for a Date's UTC time: hour, minute, second. */
export function handAngles(ms) {
  const d = new Date(ms), s = d.getUTCSeconds() + d.getUTCMilliseconds() / 1000, m = d.getUTCMinutes() + s / 60, h = (d.getUTCHours() % 12) + m / 60;
  return { hour: (h / 12) * Math.PI * 2, minute: (m / 60) * Math.PI * 2, second: (s / 60) * Math.PI * 2 };
}
/** '2026-12-25 10:22:31 UTC' -> epoch ms (null when it does not parse). */
export function parseUtcClock(t) {
  const m = String(t || '').match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})/);
  return m ? Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : null;
}
export function skewWords(s) {
  if (s == null || !Number.isFinite(s)) return 'skew unknown';
  const a = Math.abs(s);
  if (a < 0.5) return 'clocks agree';
  return `Border is ${a.toFixed(1)} s ${s > 0 ? 'ahead of' : 'behind'} the switch`;
}
export const skewLevel = (s) => (s == null ? 'unknown' : Math.abs(s) > 60 ? 'critical' : Math.abs(s) > 5 ? 'warning' : 'ok');

// ------------------------------------------------------------------------------------------ queues
/** Per-queue view for one port from two polls of cumulative byte counters. prev: {t, q:{n:{enq,drop}}} | null. */
export function queueGauges(port, prev, t) {
  const qs = (port && port.queues) || [];
  const dt = prev && t > prev.t ? t - prev.t : null;
  const rows = qs.map((q) => {
    const p = prev && prev.q && prev.q[q.queue];
    let rate = null, dropRate = null;
    if (dt && p && q.enqueued >= p.enq) rate = (q.enqueued - p.enq) / dt;
    if (dt && p && q.dropped >= p.drop) dropRate = (q.dropped - p.drop) / dt;
    return { queue: q.queue, enqueued: q.enqueued, dropped: q.dropped, dropPct: q.drop_pct, share: q.share_pct, rate, dropRate };
  });
  const live = rows.some((r) => r.rate != null);
  const max = Math.max(1e-9, ...rows.map((r) => (live ? r.rate || 0 : r.enqueued)));
  for (const r of rows) r.fill = Math.min(1, (live ? r.rate || 0 : r.enqueued) / max);
  return { rows, live, snapshot: { t, q: Object.fromEntries(qs.map((q) => [q.queue, { enq: q.enqueued, drop: q.dropped }])) } };
}

/** Colour for a drop percentage: sequential, with a text label always shown next to it. */
export function heat(pct) {
  if (pct == null || !Number.isFinite(pct)) return { color: '#2a3139', level: 'unknown', text: 'unknown' };
  const t = Math.max(0, Math.min(1, pct / 5));      // 0..5 % dropped covers the whole ramp (>=5 is the card's 'high')
  const lerp = (a, b, f) => Math.round(a + (b - a) * f);
  const g = [42, 157, 110], y = [214, 160, 20], r = [213, 70, 40];
  const [a, b, f] = t < 0.5 ? [g, y, t * 2] : [y, r, (t - 0.5) * 2];
  return { color: `rgb(${lerp(a[0], b[0], f)},${lerp(a[1], b[1], f)},${lerp(a[2], b[2], f)})`, level: pct >= 5 ? 'critical' : pct >= 1 ? 'warning' : 'ok', text: `${pct}% dropped` };
}

/** Tiny helper used by the timeline strip: place events on a time axis. Returns [{x,...}] clamped inside [0,w]. */
export function placeBeads(events, t0, t1, w, pad = 8) {
  const span = Math.max(1, t1 - t0);
  return events.filter((e) => e.t >= t0 && e.t <= t1 + 60).map((e) => ({ ...e, x: Math.max(pad, Math.min(w - pad, pad + ((e.t - t0) / span) * (w - 2 * pad))) })).sort((a, b) => a.x - b.x);
}
/** Flatten the /edge/api/timeline entries (items and episodes) into beads. */
export function timelineBeads(tl) {
  const out = [];
  for (const e of (tl && tl.entries) || []) {
    if (e.type === 'episode') out.push({ t: e.t, severity: e.severity, title: e.summary || 'episode', detail: `${(e.items || []).length} related changes`, episode: true });
    else if (e.item) out.push({ t: e.item.t, severity: e.item.severity, title: e.item.title, detail: e.item.detail || '', kind: e.item.kind });
  }
  return out.filter((b) => Number.isFinite(b.t));
}

/** Drop the ribbons of hidden colour groups and recompute node totals (the legend filter). */
export function filterRiver(model, hidden) {
  if (!model || model.state !== 'live' || !hidden || !hidden.size) return model;
  const links = model.links.filter((l) => !hidden.has(l.group));
  if (!links.length) return { ...model, state: 'live', links: [], left: [], right: [], total: 0, filteredAll: true };
  const sum = (side) => { const t = new Map(); for (const l of links) t.set(l[side], (t.get(l[side]) || 0) + l.bytes); return t; };
  const order = (t) => [...t.entries()].sort((a, b) => (a[0] === OTHER) - (b[0] === OTHER) || b[1] - a[1] || String(a[0]).localeCompare(String(b[0]))).map(([key, bytes]) => ({ key, bytes }));
  return { ...model, links, left: order(sum('src')), right: order(sum('dst')), total: links.reduce((a, l) => a + l.bytes, 0) };
}

/** Vertical label positions: each wants to sit at centres[i]; keep them at least `minGap` apart inside [lo, hi], preserving order. */
export function spreadLabels(centres, minGap, lo, hi) {
  const n = centres.length, y = centres.slice();
  if (!n) return y;
  for (let i = 0; i < n; i++) y[i] = Math.max(i ? y[i - 1] + minGap : lo, y[i]);
  for (let i = n - 1; i >= 0; i--) y[i] = Math.min(i < n - 1 ? y[i + 1] - minGap : hi, y[i]);
  for (let i = 0; i < n; i++) y[i] = Math.max(i ? y[i - 1] + minGap : lo, y[i]);   // if the box is too small, the top wins and overflow is clipped by the caller
  return y;
}
/** Truncate text with an ellipsis to a pixel width using a measure function (canvas measureText). */
export function fitText(text, maxW, measure) {
  const t = String(text == null ? '' : text);
  if (measure(t) <= maxW) return t;
  let lo = 0, hi = t.length;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (measure(t.slice(0, mid) + '\u2026') <= maxW) lo = mid; else hi = mid - 1; }
  return lo ? t.slice(0, lo) + '\u2026' : '\u2026';
}
