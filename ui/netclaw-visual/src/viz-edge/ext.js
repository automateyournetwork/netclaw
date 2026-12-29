// Extra panels for /edge/viz, fed by GET /edge/viz/api/ext/<id> (read-only; same data as the /edge cards).
// Plain SVG + DOM (no WebGL), so they work everywhere. Every panel states "no data: <reason>" when its source is silent; nothing is invented.
// State is never colour alone: up = solid line + ● , down = dashed + ✕ , unknown = dotted + ? ; severity/level also carry a text label.
import { PALETTE } from './data.js';
import { buildGraph, layoutGraph, PROTO, STATE_LABEL, fmtDur, diskLevel, hwStatus, tempGauge, tokenView, fmtTok, fmtCost, timelineEvents, netflowView, qosView, fmtBytes } from './extdata.js';

const NS = 'http://www.w3.org/2000/svg';
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const sv = (tag, attrs = {}, text) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };

export const IDS = ['protocols', 'vrf', 'cdp', 'stp', 'hardware', 'tokens', 'monitors', 'netflow', 'qos', 'qosq', 'trends', 'time', 'l2stability', 'controlplane', 'physical', 'identity', 'ioxapp', 'stptree', 'portfacts', 'fhrp'];
const EVERY = { protocols: 20, vrf: 30, cdp: 30, stp: 30, hardware: 30, tokens: 60, monitors: 15, netflow: 15, qos: 20, qosq: 20, trends: 60, time: 20, l2stability: 45, controlplane: 45, physical: 45, identity: 90, ioxapp: 45, stptree: 30, portfacts: 30, fhrp: 20 };
export const STATE_COLOR = { up: '#3fb950', down: '#dc3c3d', unknown: '#8b949e' };
const STATE_GLYPH = { up: '●', down: '✕', unknown: '?' };
const SEV_COLOR = { high: '#dc3c3d', warn: '#d28e05', info: '#338ced', unknown: '#8b949e' };
const SEV_LABEL = { high: 'high', warn: 'warning', info: 'info', unknown: 'severity unknown' };
const LEVEL_COLOR = { ok: '#3fb950', warning: '#d28e05', critical: '#dc3c3d', unknown: '#8b949e' };
const LEVEL_GLYPH = { ok: '✓', warning: '!', critical: '✕', unknown: '?' };

export const ext = { data: {}, err: {}, at: {}, listeners: [], query: {} };   // query[id] = extra query string for a card that takes one (stptree: ?vlan=N, already validated)

async function api(path, signal) {
  const r = await fetch(path, { signal, credentials: 'same-origin', headers: { Accept: 'application/json' } });
  if (r.status === 401) { location.href = '/'; throw new Error('signed out'); }
  if (r.status === 429) throw new Error('rate limited, will retry');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
const pending = new Map();
export async function loadExt(id) {
  const query = ext.query[id] || '', prev = pending.get(id);
  if (prev?.query === query) return prev.task;
  prev?.controller.abort();
  const controller = new AbortController();
  const request = { query, controller };
  pending.set(id, request);
  const timeout = setTimeout(() => controller.abort(), 45000);
  request.task = (async () => {
    try {
      let data;
      try { data = await api(`/edge/viz/api/ext/${id}${query}`, controller.signal); }
      catch (first) { if (controller.signal.aborted) throw first; await new Promise((r) => setTimeout(r, 1500)); data = await api(`/edge/viz/api/ext/${id}${query}`, controller.signal); }   // one quiet retry before showing 'could not load'
      if (pending.get(id) !== request) return;
      ext.data[id] = data; ext.err[id] = null; ext.at[id] = Date.now();
    } catch (e) {
      if (pending.get(id) !== request) return;
      ext.err[id] = e.message;
      ext.data[id] = { available: false, error: `could not load: ${e.message}` };
    } finally {
      clearTimeout(timeout);
      if (pending.get(id) === request) pending.delete(id);
    }
    for (const f of ext.listeners) { try { f(id); } catch (e) { console.error(e); } }
  })();
  return request.task;
}
/** One timer per card. Resume staggered, without leaving delayed work behind when hidden. */
export function startExtPolling() {
  const timers = new Map();
  function schedule() {
    timers.forEach(clearTimeout);
    timers.clear();
    if (document.hidden) return;
    IDS.forEach((id, i) => {
      const period = EVERY[id] * 1000;
      const due = (ext.at[id] || 0) + period - Date.now();
      const tick = () => {
        if (document.hidden) return;
        loadExt(id);
        timers.set(id, setTimeout(tick, period));
      };
      timers.set(id, setTimeout(tick, Math.max(due, 400 + i * 350)));
    });
  }
  document.addEventListener('visibilitychange', schedule);
  schedule();
  return () => { document.removeEventListener('visibilitychange', schedule); timers.forEach(clearTimeout); timers.clear(); };
}
const reason = (d) => (d && d.available === false ? (d.error || 'unavailable') : null);

// ------------------------------------------------------------------------------------------------ tooltip
let tip = null;
function showTip(lines, ev, host) {
  tip = tip || $('xtip'); if (!tip) return;
  tip.textContent = ''; lines.forEach((t, i) => tip.appendChild(i ? el('span', '', t) : el('b', '', t))); tip.hidden = false;
  const r = ev.target.getBoundingClientRect ? ev.target.getBoundingClientRect() : { left: ev.clientX, top: ev.clientY, width: 0, height: 0 };
  const x = ev.clientX != null && ev.clientX ? ev.clientX : r.left + r.width / 2, y = ev.clientY != null && ev.clientY ? ev.clientY : r.top;
  tip.style.left = Math.min(x + 14, window.innerWidth - tip.offsetWidth - 8) + 'px'; tip.style.top = Math.min(y + 14, window.innerHeight - tip.offsetHeight - 8) + 'px';
}
const hideTip = () => { if (tip) tip.hidden = true; };
function attachTip(node, lines) {
  node.setAttribute('tabindex', '0'); node.setAttribute('role', 'img'); node.setAttribute('aria-label', lines.join('. '));
  node.addEventListener('pointermove', (e) => showTip(lines, e)); node.addEventListener('pointerleave', hideTip);
  node.addEventListener('focus', (e) => showTip(lines, e)); node.addEventListener('blur', hideTip);
}
function noData(box, text) { box.textContent = ''; const d = el('div', 'nodata'); d.appendChild(el('b', '', 'No data')); d.append(' · ' + text); box.appendChild(d); }

// ------------------------------------------------------------------------------------------------ 1. protocol neighbour graph
const NODE_FILL = { switch: '#1f6feb', border: '#338ced', frr: '#00a888', peer: '#6e7681', vrfpeer: '#9887ef' };
function nodeShape(g, n, p) {
  const f = NODE_FILL[n.kind] || '#6e7681', a = { fill: f, 'fill-opacity': '.25', stroke: f, 'stroke-width': '2' };
  if (n.kind === 'switch') g.appendChild(sv('rect', { ...a, x: p.x - 34, y: p.y - 16, width: 68, height: 32, rx: 5 }));
  else if (n.kind === 'border') g.appendChild(sv('polygon', { ...a, points: `${p.x},${p.y - 22} ${p.x + 30},${p.y} ${p.x},${p.y + 22} ${p.x - 30},${p.y}` }));
  else if (n.kind === 'frr') { const pts = [0, 1, 2, 3, 4, 5].map((i) => `${p.x + Math.cos(Math.PI / 3 * i) * 24},${p.y + Math.sin(Math.PI / 3 * i) * 20}`).join(' '); g.appendChild(sv('polygon', { ...a, points: pts })); }
  else g.appendChild(sv('circle', { ...a, cx: p.x, cy: p.y, r: 15, ...(n.kind === 'vrfpeer' ? { 'stroke-dasharray': '4 2' } : {}) }));
}
export function renderProto() {
  const box = $('protograph'), leg = $('protolegend'), stat = $('protostatus'), tab = $('prototab').tBodies[0];
  const P = ext.data.protocols, C = ext.data.cdp, V = ext.data.vrf, F = ext.data.fhrp;
  box.textContent = ''; stat.textContent = ''; tab.textContent = '';
  if (!P && !C && !V && !F) { noData(box, 'waiting for the first read'); $('protosrc').textContent = 'loading'; return; }
  const g = buildGraph({ protocols: P, vrf: V, cdp: C, fhrp: F });
  const bad = [['protocols', P], ['vrf', V], ['cdp', C], ['fhrp', F]].filter(([, d]) => reason(d)).map(([k, d]) => `${k}: ${reason(d)}`);
  $('protosrc').textContent = g.present ? `${g.edges.length} adjacencies` : 'no data';
  for (const s of g.status) { const c = el('span', 'sc ' + s.state); c.append(el('b', '', `${STATE_GLYPH[s.state]} ${s.label}`), ' ' + s.text); stat.appendChild(c); }
  for (const b of bad) stat.appendChild(el('span', 'sc unknown', `? ${b}`));
  if (!g.present) { noData(box, bad.join(' · ') || 'no protocol source returned data'); return; }
  const W = 760, H = 330, pos = layoutGraph(g.nodes, W, H);
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'pgraph', role: 'group', 'aria-label': `Protocol neighbour graph: ${g.nodes.length} nodes, ${g.edges.length} adjacencies` });
  for (const e of g.edges) {
    const a = pos.get(e.a), b = pos.get(e.b); if (!a || !b) continue;
    const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1, off = (e.lane - (e.lanes - 1) / 2) * 16, nx = -dy / len * off, ny = dx / len * off;
    const x1 = a.x + nx, y1 = a.y + ny, x2 = b.x + nx, y2 = b.y + ny, tt = e.lanes > 1 ? 0.3 + 0.4 * (e.lane / (e.lanes - 1)) : 0.5, mx = x1 + (x2 - x1) * tt, my = y1 + (y2 - y1) * tt, col = STATE_COLOR[e.state];
    const grp = sv('g', { class: 'pedge ' + e.state });
    grp.appendChild(sv('line', { x1, y1, x2, y2, stroke: col, 'stroke-width': e.state === 'up' ? 2.4 : 2, 'stroke-dasharray': e.state === 'up' ? '' : e.state === 'down' ? '7 4' : '2 4', 'stroke-linecap': 'round' }));
    const label = `${PROTO[e.proto].short} ${STATE_GLYPH[e.state]}`;
    grp.appendChild(sv('rect', { x: mx - 17, y: my - 8, width: 34, height: 16, rx: 8, fill: '#0d1117', stroke: col }));
    grp.appendChild(sv('text', { x: mx, y: my + 4, 'text-anchor': 'middle', fill: '#e6edf3', 'font-size': 10 }, label));
    grp.appendChild(sv('line', { x1, y1, x2, y2, stroke: 'transparent', 'stroke-width': 14 }));
    attachTip(grp, [`${PROTO[e.proto].label}: ${STATE_LABEL[e.state]}`, e.detail, e.timing]);
    svg.appendChild(grp);
  }
  for (const n of g.nodes) {
    const p = pos.get(n.key), grp = sv('g', { class: 'pnode' });
    nodeShape(grp, n, p);
    grp.appendChild(sv('text', { x: p.x, y: p.y + (n.kind === 'switch' ? 4 : 4), 'text-anchor': 'middle', fill: '#e6edf3', 'font-size': 10, 'font-weight': 600 }, String(n.label).slice(0, 12)));
    if (n.note && n.note !== n.label) grp.appendChild(sv('text', { x: p.x, y: p.y + 34, 'text-anchor': 'middle', fill: PALETTE.muted, 'font-size': 9 }, String(n.note).slice(0, 18)));
    if (n.vrf) grp.appendChild(sv('text', { x: p.x, y: p.y - 21, 'text-anchor': 'middle', fill: '#9887ef', 'font-size': 9 }, `VRF ${n.vrf}`));
    svg.appendChild(grp);
  }
  box.appendChild(svg);
  if (!g.edges.length) box.appendChild(el('div', 'mut pad', 'No adjacencies were reported by any readable protocol (see the status chips above for what could not be read).'));
  // accessible table with the same facts
  for (const e of g.edges) {
    const tr = el('tr'), n = g.nodes.find((x) => x.key === e.b);
    tr.append(el('td', '', n.vrf ? `${n.label} (VRF ${n.vrf})` : n.label), el('td', '', PROTO[e.proto].label), el('td', 'st ' + e.state, `${STATE_GLYPH[e.state]} ${STATE_LABEL[e.state]}`), el('td', '', e.timing));
    tab.appendChild(tr);
  }
  leg.dataset.ready = '1';
}
export function buildProtoLegend() {
  const leg = $('protolegend'); leg.textContent = '';
  for (const s of ['up', 'down', 'unknown']) { const sp = el('span'); const sw = sv('svg', { width: 34, height: 10, 'aria-hidden': 'true' }); sw.appendChild(sv('line', { x1: 1, y1: 5, x2: 33, y2: 5, stroke: STATE_COLOR[s], 'stroke-width': 2.4, 'stroke-dasharray': s === 'up' ? '' : s === 'down' ? '7 4' : '2 4' })); sp.append(sw, ` ${STATE_GLYPH[s]} ${STATE_LABEL[s]}`); leg.appendChild(sp); }
  for (const [k, v] of Object.entries(PROTO)) leg.appendChild(el('span', 'mut', `${v.short} = ${v.label}`));
  leg.appendChild(el('span', 'mut', 'nodes: ▭ switch · ◇ Border · ⬡ FRR · ○ peer · ◌ VRF peer'));
}

// ------------------------------------------------------------------------------------------------ 3. hardware
function bar(frac, color, label) {
  const b = el('div', 'hbar'); b.setAttribute('role', 'meter'); b.setAttribute('aria-valuemin', '0'); b.setAttribute('aria-valuemax', '100'); b.setAttribute('aria-valuenow', String(Math.round(frac * 100))); b.setAttribute('aria-label', label);
  const i = el('i'); i.style.width = Math.round(frac * 100) + '%'; i.style.background = color; b.appendChild(i);
  for (const t of [0.85, 0.95]) { const m = el('u'); m.style.left = t * 100 + '%'; b.appendChild(m); }
  return b;
}
function tile(title, level, lines) {
  const t = el('div', 'tile ' + level), h = el('b', '', `${LEVEL_GLYPH[level]} ${title}`); t.appendChild(h);
  for (const l of lines) t.appendChild(el('span', '', l)); return t;
}
function tempSvg(t) {
  const G = tempGauge(t), W = 260, H = 26, svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'tgauge', role: 'img', 'aria-label': `${t.sensor}: ${G.known ? t.value + ' degrees Celsius' : 'no reading'}, ${G.level}${G.hasBands ? `, yellow at ${t.yellow}, red at ${t.red}` : ', thresholds not reported'}` });
  const y = 9, h = 8, X = (f) => f * W;
  if (G.hasBands) {
    svg.appendChild(sv('rect', { x: 0, y, width: X(G.yellowF), height: h, fill: '#3fb95066' }));
    svg.appendChild(sv('rect', { x: X(G.yellowF), y, width: X(G.redF - G.yellowF), height: h, fill: '#d28e0599' }));
    svg.appendChild(sv('rect', { x: X(G.redF), y, width: W - X(G.redF), height: h, fill: '#dc3c3d99' }));
    svg.appendChild(sv('text', { x: X(G.yellowF), y: 24, 'font-size': 8, fill: PALETTE.muted, 'text-anchor': 'middle' }, `${t.yellow}°`));
    svg.appendChild(sv('text', { x: X(G.redF), y: 24, 'font-size': 8, fill: PALETTE.muted, 'text-anchor': 'middle' }, `${t.red}°`));
  } else svg.appendChild(sv('rect', { x: 0, y, width: W, height: h, fill: '#2a3139' }));
  if (G.known) { const x = X(G.valueF); svg.appendChild(sv('polygon', { points: `${x - 5},2 ${x + 5},2 ${x},10`, fill: LEVEL_COLOR[G.level], stroke: '#e6edf3', 'stroke-width': 1 })); }
  else svg.appendChild(sv('rect', { x: 0, y, width: W, height: h, fill: 'none', stroke: '#8b949e', 'stroke-dasharray': '3 3' }));
  return svg;
}
export function renderHardware() {
  const d = ext.data.hardware, box = $('hwbody'); box.textContent = '';
  if (!d) { noData(box, 'waiting for the first read'); $('hwsrc').textContent = 'loading'; return; }
  if (reason(d)) { noData(box, reason(d)); $('hwsrc').textContent = 'no data'; return; }
  $('hwsrc').textContent = d.psu_redundancy ? `PSU redundancy: ${d.psu_redundancy}` : '';
  const sec = (title, node) => { const s = el('div', 'hwsec'); s.appendChild(el('h3', '', title)); s.appendChild(node); box.appendChild(s); };
  const part = (name, rows, build) => { const w = el('div'); if (rows == null) w.appendChild(el('div', 'nodata', `${name}: no data (${(d.errors || {})[name.toLowerCase()] || 'unreadable'})`)); else if (!rows.length) w.appendChild(el('div', 'mut', `${name}: none reported`)); else build(w, rows); return w; };
  sec('Flash and disks', part('Disks', d.disks, (w, rows) => rows.forEach((f) => {
    const lv = diskLevel(f.pct), r = el('div', 'hrow'); r.append(el('span', 'mono', f.name), bar(f.pct / 100, LEVEL_COLOR[lv], `${f.name} ${f.pct}% used`), el('span', 'lv ' + lv, `${LEVEL_GLYPH[lv]} ${f.pct}% · ${Math.round(f.free / 1048576)} MB free of ${Math.round(f.size / 1048576)} MB`)); w.appendChild(r);
  })));
  sec('Power supplies', part('PSUs', d.psus, (w, rows) => { const g = el('div', 'tiles'); rows.forEach((p) => {
    const st = !p.present ? 'absent' : hwStatus(p.status), lv = st === 'ok' ? 'ok' : st === 'fault' ? 'critical' : 'unknown';
    g.appendChild(!p.present ? tile(`PSU ${p.slot}`, 'unknown', ['empty slot (Not Present)']) : tile(`PSU ${p.slot}`, lv, [p.status, p.model || 'model not reported', p.watts != null ? `${p.watts} W` : 'watts not reported']));
  }); w.appendChild(g); }));
  sec('Fans', part('Fans', d.fans, (w, rows) => { const g = el('div', 'tiles'); rows.forEach((f) => {
    const st = hwStatus(f.status), lv = st === 'ok' ? 'ok' : st === 'fault' ? 'critical' : 'unknown'; g.appendChild(tile(f.name, st === 'absent' ? 'unknown' : lv, [f.status || 'status not reported']));
  }); w.appendChild(g); }));
  sec('Temperature', part('Temps', d.temps, (w, rows) => rows.forEach((t) => {
    const G = tempGauge(t), r = el('div', 'hrow'); r.append(el('span', 'mono', t.sensor), tempSvg(t), el('span', 'lv ' + G.level, `${LEVEL_GLYPH[G.level]} ${G.known ? t.value + ' °C' : 'no reading'} · ${t.state || 'state not reported'}${G.hasBands ? '' : ' · thresholds not reported'}`)); w.appendChild(r);
  })));
  if ((d.stack || []).length) sec('Stack', (() => { const g = el('div', 'tiles'); d.stack.forEach((s) => { const ok = String(s.state).toLowerCase() === 'ready'; g.appendChild(tile(`Switch ${s.num}`, ok ? 'ok' : 'critical', [`${s.role || ''} · ${s.state}`])); }); return g; })());
}

// ------------------------------------------------------------------------------------------------ 4. tokenomics
export function renderTokens() {
  const d = ext.data.tokens, box = $('tokbody'); box.textContent = '';
  if (!d) { noData(box, 'waiting for the first read'); $('toksrc').textContent = 'loading'; return; }
  const v = tokenView(d);
  if (!v.ok) { noData(box, v.reason); $('toksrc').textContent = 'no data'; return; }
  $('toksrc').textContent = `source: ${v.source || 'unknown'} · cost is an ${v.prices}`;
  const kp = el('div', 'kpis'); const k = (n, t) => { const s = el('div'); s.append(el('b', '', n), t); kp.appendChild(s); };
  k('Today', `${fmtTok((v.today.in || 0) + (v.today.out || 0))} tokens · ${v.today.turns || 0} turns · ${fmtCost(v.today.cost)}`);
  k('7 days', `${fmtTok((v.week.in || 0) + (v.week.out || 0))} tokens · ${v.week.turns || 0} turns · ${fmtCost(v.week.cost)}${v.week.cost_partial ? ' (partial)' : ''}`);
  if (!v.writable) k('Usage store', '⚠ not writable: new usage is not being recorded');
  box.appendChild(kp);
  if (v.empty) { box.appendChild(el('div', 'nodata', 'No LLM usage has been recorded yet (nothing is shown rather than a zero chart).')); return; }
  // stacked bars per hour
  const W = 720, H = 150, pl = 40, pb = 18, bw = (W - pl) / v.hours.length, svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'tokchart', role: 'img', 'aria-label': `Tokens in and out per hour, last 24 hours. Peak ${fmtTok(v.max)} tokens in one hour.` });
  const Y = (n) => (H - pb) - (v.max ? n / v.max : 0) * (H - pb - 6);
  for (const f of [0, 0.5, 1]) { const y = Y(v.max * f); svg.appendChild(sv('line', { x1: pl, x2: W, y1: y, y2: y, stroke: '#2a3139' })); svg.appendChild(sv('text', { x: pl - 4, y: y + 3, 'text-anchor': 'end', 'font-size': 9, fill: PALETTE.muted }, fmtTok(v.max * f))); }
  v.hours.forEach((h, i) => {
    const x = pl + i * bw + 1, w = Math.max(2, bw - 2), g = sv('g');
    const yi = Y(h.in), yo = Y(h.in + h.out);
    if (h.in) g.appendChild(sv('rect', { x, y: yi, width: w, height: (H - pb) - yi, fill: PALETTE.blue }));
    if (h.out) g.appendChild(sv('rect', { x, y: yo, width: w, height: yi - yo, fill: PALETTE.orange, stroke: '#0d1117', 'stroke-width': 0.5 }));
    g.appendChild(sv('rect', { x, y: 0, width: w, height: H - pb, fill: 'transparent' }));
    const dt = new Date(h.h * 1000);
    attachTip(g, [`${dt.getHours()}:00`, `in ${fmtTok(h.in)} · out ${fmtTok(h.out)} tokens`]);
    svg.appendChild(g);
    if (i % 4 === 0) svg.appendChild(sv('text', { x: x + w / 2, y: H - 5, 'text-anchor': 'middle', 'font-size': 9, fill: PALETTE.muted }, `${String(dt.getHours()).padStart(2, '0')}h`));
  });
  box.appendChild(svg);
  const lg = el('div', 'legend'); const sw = (c, t) => { const s = el('span'); const i = el('i', 'sq'); i.style.background = c; s.append(i, ' ' + t); lg.appendChild(s); };
  sw(PALETTE.blue, 'tokens in (bottom)'); sw(PALETTE.orange, 'tokens out (top)'); lg.appendChild(el('span', 'mut', 'hours with nothing recorded are empty')); box.appendChild(lg);
  // cost by role
  const h3 = el('h3', '', 'Estimated cost by role (7 days)'); box.appendChild(h3);
  if (!v.roles.length) box.appendChild(el('div', 'nodata', 'No per-role usage recorded.'));
  for (const r of v.roles) {
    const row = el('div', 'hrow'), b = el('div', 'hbar cost'); const i = el('i');
    if (r.cost == null) { i.style.width = '100%'; i.className = 'hatch'; } else { i.style.width = (v.costMax ? Math.max(2, r.cost / v.costMax * 100) : 2) + '%'; i.style.background = PALETTE.aqua; }
    b.appendChild(i); b.setAttribute('role', 'meter'); b.setAttribute('aria-label', `${r.name}: ${fmtCost(r.cost)}`);
    row.append(el('span', 'mono', r.name), b, el('span', 'lv', `${r.cost == null ? '? price unknown' : fmtCost(r.cost)} · ${fmtTok(r.in)} in / ${fmtTok(r.out)} out · ${r.turns} turns`)); box.appendChild(row);
  }
}

// ------------------------------------------------------------------------------------------------ 5. monitors / traps timeline
export function renderMonitors() {
  const d = ext.data.monitors, box = $('monbody'), lst = $('montab').tBodies[0], subs = $('monsubs'); box.textContent = ''; lst.textContent = ''; subs.textContent = '';
  if (!d) { noData(box, 'waiting for the first read'); $('monsrc').textContent = 'loading'; return; }
  if (reason(d)) { noData(box, reason(d)); $('monsrc').textContent = 'no data'; return; }
  const now = d.now || Date.now() / 1000, T = timelineEvents(d, now);
  $('monsrc').textContent = `${(d.traps || []).length} recent traps · ${(d.monitors || []).filter((m) => m.last_hit).length}/${(d.monitors || []).length} monitors have hit${d.monitors_running === false ? ' · monitor engine not running' : ''}`;
  if (!T.events.length) box.appendChild(el('div', 'nodata', 'No traps decoded and no monitor hits recorded yet. (That is the absence of events seen, not proof that nothing happened: check the subscription states below.)'));
  else {
    const W = 760, H = 96, pl = 10, pr = 14, span = Math.max(60, T.t1 - T.t0), X = (t) => pl + ((t - T.t0) / span) * (W - pl - pr);
    const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'tline', role: 'group', 'aria-label': `Timeline of ${T.events.length} recent events` });
    svg.appendChild(sv('line', { x1: pl, x2: W - pr, y1: 66, y2: 66, stroke: '#2a3139', 'stroke-width': 2 }));
    for (let i = 0; i <= 4; i++) { const t = T.t0 + (span * i) / 4, x = X(t); svg.appendChild(sv('line', { x1: x, x2: x, y1: 62, y2: 70, stroke: '#2a3139' })); svg.appendChild(sv('text', { x, y: 86, 'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle', 'font-size': 9, fill: PALETTE.muted }, i === 4 ? 'now' : `${fmtDur(now - t)} ago`)); }
    T.events.forEach((e, i) => {
      const x = X(e.at), y = e.kind === 'trap' ? 50 - (i % 3) * 13 : 66, col = SEV_COLOR[e.sev], g = sv('g');
      g.appendChild(sv('line', { x1: x, x2: x, y1: y, y2: 66, stroke: col, 'stroke-opacity': 0.5 }));
      if (e.kind === 'trap') g.appendChild(sv('circle', { cx: x, cy: y, r: 5, fill: e.decoded ? col : 'none', stroke: col, 'stroke-width': 2, 'stroke-dasharray': e.decoded ? '' : '2 2' }));
      else g.appendChild(sv('polygon', { points: `${x},${y - 7} ${x + 7},${y} ${x},${y + 7} ${x - 7},${y}`, fill: col, stroke: '#0d1117' }));
      attachTip(g, [`${e.kind === 'trap' ? 'Trap' : 'Monitor hit'}: ${e.label}`, `${fmtDur(now - e.at) || '?'} ago · ${SEV_LABEL[e.sev]}`, e.detail]);
      svg.appendChild(g);
    });
    box.appendChild(svg);
    const lg = el('div', 'legend'); lg.append(el('span', '', '● trap (decoded: filled; undecoded: hollow dashed)'), el('span', '', '◆ monitor hit (last hit only)'), el('span', 'mut', 'colour = severity, also in the table'));
    box.appendChild(lg);
    for (const e of [...T.events].reverse()) {
      const tr = el('tr'); tr.append(el('td', '', `${fmtDur(now - e.at) || '?'} ago`), el('td', '', e.kind === 'trap' ? '● trap' : '◆ monitor'), el('td', 'sev ' + e.sev, SEV_LABEL[e.sev]), el('td', '', e.label), el('td', 'mut', e.detail)); lst.appendChild(tr);
    }
  }
  for (const s of d.subscriptions || []) {
    const lv = s.state === 'active' ? 'ok' : s.state === 'disabled' ? 'unknown' : s.never_data ? 'critical' : 'warning';
    subs.appendChild(tile(`${s.id}`, lv, [`${s.kind} · ${s.state}${s.never_data ? ' (never produced data)' : ''}`, s.last_age_s != null ? `last sample ${fmtDur(s.last_age_s)} ago` : 'no sample yet', s.error ? `error: ${String(s.error).slice(0, 80)}` : '']));
  }
  if (!(d.subscriptions || []).length) subs.appendChild(el('div', 'nodata', 'No subscriptions are defined.'));
}

// ------------------------------------------------------------------------------------------------ 6. NetFlow
function share(frac, color, label) {   // a plain proportional bar (a meter without the threshold ticks)
  const b = el('div', 'hbar'); b.setAttribute('role', 'meter'); b.setAttribute('aria-valuemin', '0'); b.setAttribute('aria-valuemax', '100'); b.setAttribute('aria-valuenow', String(Math.round(frac * 100))); b.setAttribute('aria-label', label);
  const i = el('i'); i.style.width = Math.max(frac > 0 ? 2 : 0, Math.round(frac * 100)) + '%'; i.style.background = color; b.appendChild(i); return b;
}
export function renderNetflow() {
  const d = ext.data.netflow, box = $('nfbody'); box.textContent = '';
  if (!d) { noData(box, 'waiting for the first read'); $('nfsrc').textContent = 'loading'; return; }
  const v = netflowView(d);
  if (v.state === 'unreadable') { noData(box, v.note); $('nfsrc').textContent = 'no data'; return; }
  const chips = el('div', 'chips');
  const chip = (cls, t) => chips.appendChild(el('span', 'sc ' + cls, t));
  if (v.state === 'off') { $('nfsrc').textContent = 'collector off'; box.appendChild(el('div', 'nodata', v.note)); return; }
  const hcls = v.state === 'live' ? v.health : v.exporters.length ? 'ok' : 'unknown';
  chip(hcls === 'ok' ? 'up' : hcls === 'warning' ? 'down' : 'unknown', `${hcls === 'ok' ? '●' : hcls === 'warning' ? '!' : '?'} ${v.exporters.length} exporter${v.exporters.length === 1 ? '' : 's'} · ${v.templates} template${v.templates === 1 ? '' : 's'}${v.decodeErrors || v.unknownDrops ? ` · ${v.decodeErrors} bad, ${v.unknownDrops} unknown-template drops` : ''}`);
  if (v.exporters.length) chips.appendChild(el('span', 'mut', v.exporters.slice(0, 4).join(', ')));
  box.appendChild(chips);
  if (v.state === 'empty') { $('nfsrc').textContent = 'no flows yet'; box.appendChild(el('div', 'nodata', v.note)); return; }
  $('nfsrc').textContent = `last ${v.window || '?'} min`;
  const kp = el('div', 'kpis'), k = (n, t) => { const s = el('div'); s.append(el('b', '', n), t); kp.appendChild(s); };
  k('Flows/min', v.perMin.toFixed(1)); k('Flows', String(v.flows)); k('Bytes', fmtBytes(v.bytes));
  if (v.lastAge != null) k('Last record', `${fmtDur(v.lastAge) || '0s'} ago`);
  box.appendChild(kp);
  if (v.note) box.appendChild(el('div', 'mut', v.note));
  const rows = (title, arr, color, right) => {
    const s = el('div', 'hwsec'); s.appendChild(el('h3', '', title));
    if (!arr.length) s.appendChild(el('div', 'mut', 'none in this window'));
    for (const x of arr) { const r = el('div', 'hrow'); r.append(el('span', 'mono', x.key), share(x.frac, color, `${x.key}: ${Math.round(x.frac * 100)}% of bytes`), el('span', 'lv', right(x))); s.appendChild(r); }
    box.appendChild(s);
  };
  const pct = (x) => `${fmtBytes(x.bytes)} · ${(x.frac * 100).toFixed(1)}%`;
  rows('Top talkers', v.talkers, PALETTE.blue, pct);
  rows('Top conversations', v.conversations, PALETTE.aqua, (x) => `${pct(x)}${x.flows != null ? ` · ${x.flows} flows` : ''}`);
  rows('DSCP mix', v.dscp, PALETTE.orange, pct);
}

// ------------------------------------------------------------------------------------------------ 7. QoS
export function renderQos() {
  const d = ext.data.qos, box = $('qosbody'); box.textContent = '';
  if (!d) { noData(box, 'waiting for the first read'); $('qossrc').textContent = 'loading'; return; }
  const v = qosView(d);
  if (v.state === 'unreadable') { noData(box, v.note); $('qossrc').textContent = 'no data'; return; }
  $('qossrc').textContent = v.state === 'none' ? 'no policy attached' : `${v.policies.length} attachment${v.policies.length === 1 ? '' : 's'}${v.mls == null ? '' : ` · mls qos ${v.mls ? 'on' : 'off'}`}`;
  if (v.state === 'none') box.appendChild(el('div', 'nodata', v.note));
  else for (const p of v.policies) {
    const s = el('div', 'hwsec'); s.appendChild(el('h3', '', `${p.iface} ${p.dir} · ${p.name}`));
    if (!p.classes.length) s.appendChild(el('div', 'mut', 'no classes reported'));
    for (const c of p.classes) {
      const r = el('div', 'hrow'), pc = c.pct == null ? 0 : Math.min(100, c.pct);
      const b = share(pc / 100, LEVEL_COLOR[c.level], `${c.name}: ${c.pct == null ? 'drop rate unknown' : c.pct + '% dropped'}`);
      r.append(el('span', 'mono', c.name + (c.priority ? ' (priority)' : '')), b, el('span', 'lv ' + c.level, `${LEVEL_GLYPH[c.level]} ${c.packets} pkts · ${fmtBytes(c.bytes)} · ${c.drops} drops${c.pct == null ? ' (rate unknown)' : ` (${c.pct}%)`}${c.match ? ' · match ' + c.match : ''}${c.sets ? ' · set ' + c.sets : ''}`));
      s.appendChild(r);
    }
    box.appendChild(s);
  }
  const up = el('div', 'hwsec'); up.appendChild(el('h3', '', 'Uplinks without a policy'));
  if (v.uplinks.length) { const g = el('div', 'tiles'); v.uplinks.forEach((u) => g.appendChild(tile(u, 'warning', ['no service-policy']))); up.appendChild(g); } else up.appendChild(el('div', 'mut', 'none: every uplink has a policy (or none could be identified)'));
  box.appendChild(up);
  if (v.errors.length) box.appendChild(el('div', 'mut', `Not readable: ${v.errors.join('; ')}`));
}

export function renderExt(id) {
  if (id === 'netflow') return renderNetflow();
  if (id === 'qos') return renderQos();
  if (id === 'protocols' || id === 'vrf' || id === 'cdp' || id === 'fhrp') renderProto();
  else if (id === 'hardware') renderHardware();
  else if (id === 'tokens') renderTokens();
  else if (id === 'monitors') renderMonitors();
  // 'stptree' is drawn by stpview.js (it listens on ext.listeners)
}
