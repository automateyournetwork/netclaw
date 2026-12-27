// QoS visuals: live per-class bars, a 100% stacked area of class share over the last 5 minutes, drop-heat tiles, a DSCP donut, hardware-queue
// gauges on a small port faceplate, and the "uplinks without a policy" strip.
// The switch reports CUMULATIVE counters, so every rate here is computed in the browser from deltas between polls (vizdata.RateTracker,
// which survives counter resets). Nothing is simulated: with fewer than two polls the charts say so.
import { RateTracker, stackShares, bandPaths, heat, queueGauges, groupById, DSCP_COLORS } from './vizdata.js';
import { portKey } from './extdata.js';
import { renderDonut, dscpItems } from './nfviz.js';
import { el, sv, tipOn, fmtBits, fmtB, noData, C } from './vizkit.js';

export const CLASS_COLORS = ['#0072B2', '#E69F00', '#009E73', '#CC79A7', '#56B4E9', '#D55E00', '#F0E442', '#999999', '#7B6FD0', '#44AA99'];
const rates = new RateTracker(300);
const qprev = new Map();            // port -> last queue snapshot
export const qstate = { qos: null, qosq: null, netflow: null, polKey: null, port: null, hosts: null, tracker: rates, qgauge: new Map() };

const polKey = (p) => `${p.interface} ${p.direction} ${p.policy}`;
/** Feed a fresh qos card; returns nothing. Rates are recorded for every policy so switching the selector keeps its history. */
export function feedQos(d, t = Date.now() / 1000) {
  qstate.qos = d;
  if (!d || d.available !== true) return;
  for (const p of d.policies || []) for (const c of p.classes || []) {
    rates.push(`${polKey(p)}|${c.name}|bytes`, t, c.bytes); rates.push(`${polKey(p)}|${c.name}|packets`, t, c.packets);
  }
}
export function feedQosq(d, t = Date.now() / 1000) {
  qstate.qosq = d;
  if (!d || d.available !== true) return;
  for (const p of d.ports || []) { const g = queueGauges(p, qprev.get(p.port) || null, t); qprev.set(p.port, g.snapshot); qstate.qgauge.set(p.port, g); }
}
export const policies = () => ((qstate.qos && qstate.qos.available === true && qstate.qos.policies) || []);
export function currentPolicy() {
  const ps = policies(); if (!ps.length) return null;
  return ps.find((p) => polKey(p) === qstate.polKey) || ps.find((p) => p.direction === 'output') || ps[0];
}
export function currentPort() {
  const ps = (qstate.qosq && qstate.qosq.available === true && qstate.qosq.ports) || []; if (!ps.length) return null;
  return ps.find((p) => p.port === qstate.port) || ps[0];
}
/** Adopt the faceplate's selected port when it is one the queue card read. */
export function selectPortByName(name) {
  const ps = (qstate.qosq && qstate.qosq.available === true && qstate.qosq.ports) || [];
  const k = portKey(name); const hit = k && ps.find((p) => portKey(p.port) === k);
  if (hit && hit.port !== qstate.port) { qstate.port = hit.port; return true; }
  return false;
}

// ---------------------------------------------------------------------------------------------------- class bars
export function renderClassBars(host, { compact = false } = {}) {
  host.textContent = '';
  const d = qstate.qos;
  if (!d) { noData(host, 'waiting for the first QoS read'); return; }
  if (d.available !== true) { noData(host, d.error || 'unavailable'); return; }
  const p = currentPolicy();
  if (!p) { host.appendChild(el('div', 'nodata', 'no policy attached: no service-policy is applied to any interface, so there are no classes to measure')); return; }
  host.appendChild(el('div', 'qh', `${p.interface} ${p.direction} \u00b7 ${p.policy}`));
  const cl = (p.classes || []).slice(0, compact ? 6 : 12);
  /* This switch reports packet counters per class and no byte counters (and an offered-rate of 0 on a short load interval). When no class reports bytes
     but packets are counted, measure by packets/s from the counter change between polls and say so, instead of "idle" and "0 B". */
  const pk = polKey(p), noBytes = cl.every((c) => !(Number(c.bytes) > 0)) && cl.some((c) => Number(c.packets) > 0);
  const pps = (c) => { const q = rates.series(`${pk}|${c.name}|packets`); return q.length ? Number(q[q.length - 1].rate) || 0 : 0; };
  const offOf = (c) => (noBytes ? pps(c) : (Number(c.offered_bps) || 0));
  const max = Math.max(1, ...cl.map(offOf));
  if (noBytes) host.appendChild(el('div', 'mut sm', 'This switch reports packets per class, not bytes: bars show packets per second from the counter change between polls.'));
  if (!cl.length) { host.appendChild(el('div', 'mut', 'no classes reported')); return; }
  cl.forEach((c, i) => {
    const off = offOf(c), drp = noBytes ? 0 : (Number(c.drop_bps) || 0), row = el('div', 'cbar');
    const name = el('span', 'cb-n mono', c.name + (c.priority ? ' \u2605' : '')), bar = el('span', 'cb-b'), fill = el('i'), dr = el('u');
    fill.style.width = (off > 0 ? Math.max(2, (off / max) * 100) : 0) + '%'; fill.style.background = CLASS_COLORS[i % CLASS_COLORS.length];
    dr.style.width = (off > 0 ? Math.min(100, (drp / max) * 100) : 0) + '%'; bar.append(fill, dr);
    bar.setAttribute('role', 'meter'); bar.setAttribute('aria-valuemin', '0'); bar.setAttribute('aria-valuemax', String(max)); bar.setAttribute('aria-valuenow', String(off));
    bar.setAttribute('aria-label', `${c.name}: ${fmtBits(off)} offered, ${fmtBits(drp)} dropped`);
    const txt = el('span', 'cb-v', off > 0 ? (noBytes ? `${off < 10 ? off.toFixed(1) : Math.round(off)} pkt/s` : `${fmtBits(off)} offered${drp > 0 ? ` \u00b7 ${fmtBits(drp)} dropped` : ''}`) : (noBytes ? 'no packets in the last interval' : 'idle'));
    row.append(name, bar, txt);
    tipOn(row, [c.name + (c.priority ? ' (priority class)' : ''), `offered ${fmtBits(off)} \u00b7 dropped ${fmtBits(drp)}`, `${c.packets} packets \u00b7 ${noBytes ? 'bytes not reported by this switch' : fmtB(c.bytes)} \u00b7 ${c.drops} drops since the policy was applied`, c.matches && c.matches.length ? `match ${c.matches.join(', ')}` : 'no match listed'], 'group');
    host.appendChild(row);
  });
  if (p.classes.length > cl.length) host.appendChild(el('div', 'mut', `${p.classes.length - cl.length} more classes in the table on the QoS panel`));
}

// ---------------------------------------------------------------------------------------------------- stacked share
export function renderStack(host) {
  host.textContent = '';
  const d = qstate.qos, p = currentPolicy();
  if (!d || d.available !== true) { noData(host, (d && d.error) || 'waiting for the first QoS read'); return; }
  if (!p) { host.appendChild(el('div', 'nodata', 'no policy attached, so there is no class share to chart')); return; }
  const keys = p.classes.map((c) => c.name), pk = polKey(p);
  const byBytes = p.classes.some((c) => c.bytes > 0), unit = byBytes ? 'bytes' : 'packets';
  const times = new Set(); for (const k of keys) for (const q of rates.series(`${pk}|${k}|${unit}`)) times.add(q.t);
  const ts = [...times].sort((a, b) => a - b);
  const rows = ts.map((t) => ({ t, v: Object.fromEntries(keys.map((k) => { const q = rates.series(`${pk}|${k}|${unit}`).find((x) => x.t === t); return [k, q ? q.rate : null]; })) }));
  const shares = stackShares(keys, rows), usable = shares.filter((s) => s.parts).length;
  host.appendChild(el('div', 'qh', `Share of ${unit} by class, last 5 minutes (from counter deltas between polls)`));
  if (ts.length < 2) { host.appendChild(el('div', 'nodata', 'collecting: two polls (about 20 s apart) are needed before a rate exists')); return; }
  const W = 560, H = 150, L = 34, R = 8, T = 8, B = 20, iw = W - L - R, now = ts[ts.length - 1], t0 = now - 300;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'achart', role: 'img', 'aria-label': `Stacked share of ${unit} by QoS class over the last 5 minutes, ${usable} usable samples` });
  for (const f of [0, 0.5, 1]) { const y = T + (H - T - B) * (1 - f); svg.appendChild(sv('line', { x1: L, x2: W - R, y1: y, y2: y, stroke: C.line })); svg.appendChild(sv('text', { x: L - 4, y: y + 3, 'text-anchor': 'end', fill: C.mut, 'font-size': 11 }, `${Math.round(f * 100)}%`)); }
  const xs = shares.map((s) => L + ((s.t - t0) / 300) * iw);
  keys.forEach((k, ki) => {
    const cols = shares.map((s, i) => (s.parts ? { x: xs[i], from: s.parts[ki].from, to: s.parts[ki].to } : null));
    for (const dpath of bandPaths(cols, T, H - B)) svg.appendChild(sv('path', { d: dpath, fill: CLASS_COLORS[ki % CLASS_COLORS.length], 'fill-opacity': 0.82, stroke: C.card, 'stroke-width': 0.5 }));
  });
  if (usable === 0) svg.appendChild(sv('text', { x: W / 2, y: H / 2, 'text-anchor': 'middle', fill: C.mut, 'font-size': 12 }, 'idle: no class carried traffic in these intervals'));
  svg.appendChild(sv('text', { x: L, y: H - 5, fill: C.mut, 'font-size': 11 }, '5 min ago')); svg.appendChild(sv('text', { x: W - R, y: H - 5, 'text-anchor': 'end', fill: C.mut, 'font-size': 11 }, 'now'));
  host.appendChild(svg);
  const resets = keys.reduce((a, k) => a + rates.resetCount(`${pk}|${k}|${unit}`), 0);
  const leg = el('ul', 'dleg inline'), last = shares[shares.length - 1];
  keys.forEach((k, i) => {
    const li = el('li'), sw = el('i'); sw.style.background = CLASS_COLORS[i % CLASS_COLORS.length];
    const share = last && last.parts ? `${((last.parts[i].to - last.parts[i].from) * 100).toFixed(0)}%` : 'idle';
    li.append(sw, el('span', 'dl-n', k), el('span', 'dl-v', share)); tipOn(li, [k, `latest share ${share}`], 'listitem'); leg.appendChild(li);
  });
  host.appendChild(leg);
  if (resets) host.appendChild(el('div', 'mut', `${resets} counter reset${resets === 1 ? '' : 's'} seen (policy re-applied or switch restarted); those intervals are left blank.`));
}

// ---------------------------------------------------------------------------------------------------- drop heat
export function renderHeat(host) {
  host.textContent = '';
  const d = qstate.qos, p = currentPolicy();
  if (!d || d.available !== true) { noData(host, (d && d.error) || 'waiting for the first QoS read'); return; }
  if (!p) { host.appendChild(el('div', 'nodata', 'no policy attached: nothing to score for drops')); return; }
  const wrap = el('div', 'heats');
  for (const c of p.classes) {
    const h = heat(c.drop_pct == null ? null : Number(c.drop_pct)), t = el('div', 'heat ' + h.level);
    t.style.background = h.color; t.append(el('b', '', c.name), el('span', '', h.level === 'unknown' ? 'drop rate unknown' : `${h.text} ${h.level === 'critical' ? '\u2715' : h.level === 'warning' ? '!' : '\u2713'}`), el('span', 'sm', `${c.drops} of ${c.packets} pkts`));
    tipOn(t, [c.name, h.level === 'unknown' ? 'drop rate unknown' : `${h.text} (${h.level})`, `${c.drops} drops of ${c.packets} packets since the policy was applied`], 'group');
    wrap.appendChild(t);
  }
  host.appendChild(wrap);
}

// ---------------------------------------------------------------------------------------------------- DSCP donut
export function renderDscp(host) {
  const nf = qstate.netflow, items = dscpItems(nf);
  if (items.length) { renderDonut(host, items, { title: 'by DSCP', empty: 'no DSCP data' }); return; }
  const p = currentPolicy(), derived = [];
  if (p) p.classes.forEach((c, i) => { const m = (c.matches || []).join(' ').match(/dscp\s+([\w ]+)/i); if (m && c.packets > 0) derived.push({ key: c.name, label: `${c.name}: DSCP ${m[1].trim()}`, value: c.packets, color: DSCP_COLORS[i % DSCP_COLORS.length] }); });
  if (derived.length) renderDonut(host, derived, { title: 'classes matching DSCP (packets)', unit: (v) => `${v} pkts`, centre: '' });
  else noData(host, nf && nf.available === true ? 'no DSCP in the flow window, and no class matches on DSCP' : 'no NetFlow DSCP data, and no class matches on DSCP');
}

// ---------------------------------------------------------------------------------------------------- queue gauges on a port faceplate
export function renderQueues(host, { compact = false, select = null } = {}) {
  host.textContent = '';
  const d = qstate.qosq;
  if (!d) { noData(host, 'waiting for the first queue read'); if (select) { select.hidden = true; if (select.parentElement) select.parentElement.hidden = true; } return; }
  if (d.available !== true) { noData(host, d.error || 'unavailable'); if (select) { select.hidden = true; select.parentElement.hidden = true; } return; }
  const ports = d.ports || [], port = currentPort();
  if (!port) { host.appendChild(el('div', 'nodata', d.skipped || 'no connected port to read hardware queues from')); if (select) { select.hidden = true; if (select.parentElement) select.parentElement.hidden = true; } return; }
  if (select) {
    select.hidden = ports.length < 2; if (select.parentElement) select.parentElement.hidden = ports.length < 2; select.textContent = '';
    for (const p of ports) { const o = el('option', '', p.port); o.value = p.port; if (p.port === port.port) o.selected = true; select.appendChild(o); }
  }
  const g = qstate.qgauge.get(port.port) || queueGauges(port, null, Date.now() / 1000);
  const W = 372, H = 200, gx = 18, gw = 30, gap = 14, top = 26, gh = 112;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'qsvg' + (compact ? ' compact' : ''), role: 'group', 'aria-label': `Hardware queue meters for ${port.port}: ${g.rows.map((r) => `queue ${r.queue} ${g.live ? fmtB(r.rate || 0) + '/s' : 'share ' + r.share + '%'}${r.dropped ? `, ${r.dropped} bytes dropped` : ''}`).join('; ')}` });
  svg.appendChild(sv('rect', { x: 2, y: 2, width: W - 4, height: H - 4, rx: 8, fill: '#0f141a', stroke: C.line }));
  g.rows.forEach((r, i) => {
    const x = gx + i * (gw + gap), y0 = top + gh;
    const grp = sv('g');
    grp.appendChild(sv('rect', { x, y: top, width: gw, height: gh, rx: 4, fill: '#0d1117', stroke: '#3a434d' }));
    const fh = Math.max(r.fill > 0 ? 2 : 0, r.fill * gh);
    grp.appendChild(sv('rect', { x: x + 2, y: y0 - fh - 1, width: gw - 4, height: fh, rx: 2, fill: g.live ? '#56B4E9' : '#7a8a99', 'fill-opacity': g.live ? 0.95 : 0.7 }));
    if (!g.live && r.enqueued > 0) grp.appendChild(sv('rect', { x: x + 2, y: y0 - fh - 1, width: gw - 4, height: fh, rx: 2, fill: 'url(#hatch)' }));
    const dp = Number(r.dropPct) || 0;
    if (r.dropped > 0) { const dh = Math.max(5, Math.min(gh, (dp / 5) * gh * 0.5)); grp.appendChild(sv('rect', { x: x + 1, y: top + 1, width: gw - 2, height: dh, rx: 2, fill: dp >= 5 ? '#dc3c3d' : '#d29922' })); grp.appendChild(sv('text', { x: x + gw / 2, y: top + 12, 'text-anchor': 'middle', fill: '#0d1117', 'font-size': 10, 'font-weight': 700 }, '\u2715')); }
    grp.appendChild(sv('text', { x: x + gw / 2, y: y0 + 14, 'text-anchor': 'middle', fill: C.tx, 'font-size': 10 }, `Q${r.queue}`));
    grp.appendChild(sv('text', { x: x + gw / 2, y: top - 6, 'text-anchor': 'middle', fill: C.mut, 'font-size': 8.5 }, g.live ? (r.rate == null ? '\u2014' : fmtBytesShort(r.rate)) : `${r.share}%`));
    tipOn(grp, [`${port.port} queue ${r.queue}`, g.live ? `${fmtB(r.rate || 0)}/s sent in the last interval` : `${r.share}% of all bytes since boot (first read, no rate yet)`, `${fmtB(r.enqueued)} sent \u00b7 ${fmtB(r.dropped)} dropped since boot (${dp}% )`, r.dropRate ? `dropping ${fmtB(r.dropRate)}/s now` : 'no drop in the last interval']);
    svg.appendChild(grp);
  });
  const defs = sv('defs'), pat = sv('pattern', { id: 'hatch', width: 5, height: 5, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' });
  pat.appendChild(sv('rect', { width: 2, height: 5, fill: '#0d1117', 'fill-opacity': 0.5 })); defs.appendChild(pat); svg.prepend(defs);
  // the port itself: a small jack below the gauges
  const jx = W / 2 - 14, jy = H - 30;
  svg.appendChild(sv('rect', { x: jx, y: jy, width: 28, height: 18, rx: 3, fill: '#1b222b', stroke: '#8b949e' })); svg.appendChild(sv('rect', { x: jx + 6, y: jy + 4, width: 16, height: 10, fill: '#0d1117' }));
  svg.appendChild(sv('text', { x: W / 2, y: H - 36 + 0, 'text-anchor': 'middle', fill: C.mut, 'font-size': 8 }, ''));
  svg.appendChild(sv('text', { x: W - 10, y: jy + 13, 'text-anchor': 'end', fill: C.tx, 'font-size': 10 }, port.port.length > 26 ? port.port.slice(0, 25) + '\u2026' : port.port));
  host.appendChild(svg);
  host.appendChild(el('div', 'mut sm', g.live ? 'Bar height = bytes/s sent in the last poll interval, relative to the busiest queue. Red cap = bytes dropped (since boot).' : 'First read: bars show each queue\u2019s share of all bytes since boot (hatched). Live rates appear after the second poll.'));
}
const fmtBytesShort = (n) => (n >= 1e9 ? `${(n / 1e9).toFixed(1)}G` : n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${(n / 1e3).toFixed(0)}k` : `${Math.round(n)}`);

// ---------------------------------------------------------------------------------------------------- uplink strip
export function renderUplinks(host) {
  host.textContent = '';
  const d = qstate.qos;
  if (!d || d.available !== true) { host.className = 'upstrip unknown'; host.appendChild(el('span', '', `uplink policy check: no data${d && d.error ? ` (${d.error})` : ''}`)); return; }
  const up = d.uplinks_without_policy || [];
  host.className = 'upstrip ' + (up.length ? 'warn' : 'ok');
  host.setAttribute('role', 'status');
  if (up.length) { host.appendChild(el('b', '', '! Uplinks without a QoS policy: ')); host.appendChild(el('span', 'mono', up.join(', '))); host.appendChild(el('span', 'mut', ' \u2014 traffic on them is best effort')); }
  else host.appendChild(el('span', '', '\u2713 Every identified uplink has a QoS policy (or none could be identified)'));
}

export function groupColor(id) { return groupById(id).color; }
