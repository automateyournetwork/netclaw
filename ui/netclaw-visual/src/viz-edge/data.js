// Pure helpers for the Edge live-telemetry tab (no DOM, no three.js): formatting, colour ramp, port layout, client history.
// Everything shown comes from /edge/viz/api/* (real switch data). Nothing here invents or smooths a value: a null stays null.
// Palette: the dataviz skill's validated reference palette, dark-surface steps (blue/orange/aqua/magenta categorical; sequential = one hue,
// dark -> light; status red for errors). Colour is never the only channel: errors also get a pulsing ring, a table flag and text.

export const PALETTE = {
  surface: '#0d1117', blue: '#338ced', orange: '#e76624', aqua: '#00a888', magenta: '#e24d8b', yellow: '#d28e05', violet: '#9887ef',
  critical: '#dc3c3d', muted: '#8b949e', down: '#3a4048',
};
export const SEVERITY_COLORS = { crit: '#dc3c3d', err: '#e76624', warn: '#d28e05', notice: '#338ced', info: '#8b949e' };
export const SEVERITY_LABELS = { crit: 'critical', err: 'error', warn: 'warning', notice: 'notice', info: 'info' };

// sequential ramp (one hue, increasing lightness): utilisation 0..1
const STOPS = [[0, [23, 39, 62]], [0.25, [32, 84, 150]], [0.55, [51, 140, 237]], [0.8, [140, 200, 250]], [1, [235, 246, 255]]];
export function rampColor(u) {
  const x = Math.min(1, Math.max(0, Number.isFinite(u) ? u : 0)), s = Math.sqrt(x); // sqrt: low utilisation stays visible
  for (let i = 1; i < STOPS.length; i++) {
    if (s <= STOPS[i][0]) {
      const [a, ca] = STOPS[i - 1], [b, cb] = STOPS[i], f = (s - a) / (b - a);
      return ca.map((v, k) => (v + (cb[k] - v) * f) / 255);
    }
  }
  return STOPS[STOPS.length - 1][1].map((v) => v / 255);
}
export const rampCss = (u) => `rgb(${rampColor(u).map((v) => Math.round(v * 255)).join(',')})`;

// absolute log scale shared by every tower/lane: 0 -> 0, 10 Gbit/s -> 1 (so heights are comparable between ports)
export const towerFrac = (bps) => (bps == null || !(bps > 0) ? 0 : Math.min(1, Math.log10(1 + bps) / 10));

export function fmtRate(v, units = 'bps') {
  if (v == null || !Number.isFinite(v)) return 'no data';
  const val = units === 'Bps' ? v / 8 : v, u = units === 'Bps' ? 'B/s' : 'bit/s';
  const steps = [[1e12, 'T'], [1e9, 'G'], [1e6, 'M'], [1e3, 'k']];
  for (const [d, p] of steps) if (val >= d) return `${(val / d).toFixed(val / d >= 100 ? 0 : val / d >= 10 ? 1 : 2)} ${p}${u}`;
  return `${val.toFixed(val >= 10 ? 0 : 1)} ${u}`;
}
export function fmtPerSec(v, unit) {
  if (v == null || !Number.isFinite(v)) return 'no data';
  const s = v >= 1000 ? `${(v / 1000).toFixed(2)}k` : v >= 10 ? v.toFixed(0) : v.toFixed(2);
  return `${s} ${unit}/s`;
}
export const fmtPct = (v) => (v == null || !Number.isFinite(v) ? 'no data' : `${v.toFixed(v >= 10 ? 0 : 1)}%`);
export const fmtMB = (v) => (v == null || !Number.isFinite(v) ? 'no data' : `${v >= 100 ? v.toFixed(0) : v.toFixed(1)} MB`);
export const fmtInt = (v) => (v == null ? 'no data' : /^\d+$/.test(String(v)) ? String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ',') : String(v));
export const fmtSpeed = (bps) => (bps ? fmtRate(bps, 'bps').replace('bit/s', 'bit/s') : 'unknown');

// ---- ports ---------------------------------------------------------------------------------------------------------------
export function parsePort(name) {
  const nx = /^Eth(?:ernet)?(\d+)\/(\d+)$/i.exec(name);
  if (nx) return {member: +nx[1], slot: 0, port: +nx[2]};
  const m = /^[A-Za-z-]+(\d+)\/(\d+)\/(\d+)$/.exec(name);
  return m ? { member: +m[1], slot: +m[2], port: +m[3] } : null;
}
export const shortName = (n) => n.replace('TwentyFiveGigE', 'Twe').replace('TenGigabitEthernet', 'Te').replace('FortyGigabitEthernet', 'Fo')
  .replace('HundredGigE', 'Hu').replace('GigabitEthernet', 'Gi').replace('AppGigabitEthernet', 'Ap').replace('Port-channel', 'Po');

// Layout from what the switch actually lists (never hard-coded to 48): downlinks of each stack member as 2 rows x N columns (odd ports on
// top, even below, as on the faceplate), that member's uplink module(s) to the right, everything else (management, port-channels) in front.
export function layoutPorts(names) {
  const placed = [], groups = [], pitch = 1;
  const by = new Map();
  const other = [];
  for (const n of names) {
    const p = parsePort(n);
    if (!p) { other.push(n); continue; }
    const k = `${p.member}:${p.slot === 0 ? 'down' : 'up' + p.slot}`;
    if (!by.has(k)) by.set(k, { member: p.member, slot: p.slot, items: [] });
    by.get(k).items.push({ n, p });
  }
  const members = [...new Set([...by.values()].map((g) => g.member))].sort((a, b) => a - b);
  let z = 0;
  for (const m of members) {
    let x = 0;
    const down = by.get(`${m}:down`);
    if (down) {
      const cols = Math.ceil(Math.max(...down.items.map((i) => i.p.port)) / 2);
      for (const { n, p } of down.items) {
        const c = Math.floor((p.port - 1) / 2), r = (p.port - 1) % 2;
        placed.push({ name: n, x: (c + Math.floor(c / 12) * 0.6) * pitch, z: z + r * pitch, group: `Switch ${m} downlinks` });
      }
      groups.push({ label: `Switch ${m} · downlinks`, x: 0, z: z - 1.2 });
      x = (cols + Math.floor((cols - 1) / 12) * 0.6) * pitch + 1.6;
    }
    for (const g of [...by.values()].filter((v) => v.member === m && v.slot > 0).sort((a, b) => a.slot - b.slot)) {
      const cols = Math.ceil(g.items.length / 2);
      g.items.sort((a, b) => a.p.port - b.p.port).forEach(({ n }, i) => placed.push({ name: n, x: x + Math.floor(i / 2) * pitch, z: z + (i % 2) * pitch, group: `Switch ${m} uplinks` }));
      groups.push({ label: `Switch ${m} · uplinks`, x, z: z - 1.2 });
      x += cols * pitch + 1.6;
    }
    z += 4.2;
  }
  other.sort();
  other.forEach((n, i) => placed.push({ name: n, x: i * pitch, z: z + 0.4, group: 'management / other' }));
  if (other.length) groups.push({ label: 'management / other', x: 0, z: z - 0.8 });
  return { placed, groups };
}

// ---- client-side history (mirrors the server's ring; bounded) ------------------------------------------------------------
export const SYSTEM_SERIES = ['cpu_5s', 'cpu_1m', 'cpu_5m', 'mem_pct', 'temp_max', 'box_mem_mb', 'ev_crit', 'ev_err', 'ev_warn', 'ev_notice', 'ev_info'];
export class History {
  constructor(cap = 760) { this.cap = cap; this.clear(); }
  clear() { this.lastPort = new Map(); this.pushes = 0; this.t = []; this.rx = new Map(); this.tx = new Map(); this.sys = new Map(); }
  load(t, rx, tx, sys) { // rx/tx: {iface: values[]}, sys: {metric: values[]}; all aligned to t
    this.clear();
    this.t = t.slice(-this.cap);
    const cut = (a) => (a || []).slice(-this.cap);
    for (const [k, v] of Object.entries(rx || {})) this.rx.set(k, cut(v));
    for (const [k, v] of Object.entries(tx || {})) this.tx.set(k, cut(v));
    for (const [k, v] of Object.entries(sys || {})) this.sys.set(k, cut(v));
    this._align();
  }
  _align() { for (const m of [this.rx, this.tx, this.sys]) for (const [k, v] of m) { while (v.length < this.t.length) v.unshift(null); if (v.length > this.t.length) m.set(k, v.slice(-this.t.length)); } }
  push(s) {
    if (this.t.length && s.t <= this.t[this.t.length - 1]) return false; // duplicate / replay after a reconnect
    this.t.push(s.t);
    this.pushes++;
    const names = new Set(s.interfaces.map((i) => i.name));
    for (const name of names) this.lastPort.set(name, this.pushes);
    for (const i of s.interfaces) {
      for (const [m, key] of [[this.rx, 'rx_bps'], [this.tx, 'tx_bps']]) {
        if (!m.has(i.name)) m.set(i.name, new Array(this.t.length - 1).fill(null));
        m.get(i.name).push(i.rates[key]);
      }
    }
    for (const m of [this.rx, this.tx]) for (const [k, v] of m) if (!names.has(k)) {
      if (this.pushes - (this.lastPort.get(k) || 0) >= this.cap) {
        m.delete(k);
        this.lastPort.delete(k);
      } else v.push(null);
    }
    const vit = s.vitals || {}, ev = (s.events && s.events.rate) || null;
    const sysVals = { cpu_5s: (vit.cpu || {})['five-seconds'], cpu_1m: (vit.cpu || {})['one-minute'], cpu_5m: (vit.cpu || {})['five-minutes'],
      mem_pct: (vit.memory || {}).used_pct, temp_max: (vit.temperature || {}).max, box_mem_mb: (s.box || {}).used_mb };
    for (const b of ['crit', 'err', 'warn', 'notice', 'info']) sysVals[`ev_${b}`] = ev ? ev[b] : null;
    for (const k of SYSTEM_SERIES) {
      if (!this.sys.has(k)) this.sys.set(k, new Array(this.t.length - 1).fill(null));
      this.sys.get(k).push(sysVals[k] == null ? null : sysVals[k]);
    }
    if (this.t.length > this.cap) {
      this.t.shift();
      for (const m of [this.rx, this.tx, this.sys]) for (const v of m.values()) v.shift();
    }
    return true;
  }
  // index range of the last `windowS` seconds
  from(windowS) {
    if (!this.t.length) return 0;
    const lo = this.t[this.t.length - 1] - windowS;
    let i = 0;
    while (i < this.t.length && this.t[i] < lo) i++;
    return i;
  }
  total(name) { // rx+tx per sample; null only when both are null
    const a = this.rx.get(name) || [], b = this.tx.get(name) || [];
    return a.map((x, i) => (x == null && b[i] == null ? null : (x || 0) + (b[i] || 0)));
  }
}

// polyline segments for a sparkline; nulls BREAK the line (a gap is a gap, never bridged)
export function sparkSegments(t, v, i0, w, h, vmax) {
  const segs = []; let cur = [];
  const n = t.length - i0;
  if (n < 2) return segs;
  const t0 = t[i0], span = Math.max(1e-9, t[t.length - 1] - t0), top = vmax > 0 ? vmax : 1;
  for (let i = i0; i < t.length; i++) {
    if (v[i] == null) { if (cur.length) segs.push(cur); cur = []; continue; }
    cur.push([((t[i] - t0) / span) * w, h - 1 - Math.min(1, v[i] / top) * (h - 2)]);
  }
  if (cur.length) segs.push(cur);
  return segs.map((s) => (s.length === 1 ? `M${s[0][0].toFixed(1)},${s[0][1].toFixed(1)}h0.01` : 'M' + s.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('L')));
}

export function topTalkers(sample, n = 8) {
  return (sample.interfaces || []).filter((i) => i.rates.rx_bps != null || i.rates.tx_bps != null)
    .map((i) => ({ i, total: (i.rates.rx_bps || 0) + (i.rates.tx_bps || 0) })).sort((a, b) => b.total - a.total).slice(0, n).map((x) => x.i);
}
export const hasErrors = (i) => [i.rates.err_ps, i.rates.disc_ps, i.rates.crc_ps].some((x) => x != null && x > 0);

// 'no data' reason shown wherever a value is missing
export function reasonFor(sample, status) {
  if (!sample) return status || 'waiting for the first sample';
  if (sample.status && !sample.status.ok) return sample.status.error;
  return null;
}

export function peerClass(p) { const c = (p.channel_state || '').toLowerCase(); return c === 'up' || c === 'connected' || c === 'open' ? 'up' : c ? 'down' : 'unknown'; }
