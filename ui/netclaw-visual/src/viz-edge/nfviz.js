// NetFlow companions to the river: ranked talkers heat strip, protocol/port donut, DSCP donut and the flows-per-minute / bytes-per-minute
// area charts. Plain SVG + DOM (text via textContent only). Every panel states "no data" with the reason when its source is silent.
import { donutArcs, groupOf, groupById, serviceName, dscpName, DSCP_COLORS, areaPaths, linePath } from './vizdata.js';
import { el, sv, tipOn, fmtB, fmtClock, noData, C } from './vizkit.js';

const nameKey = (k) => (k === '~other' ? '(other)' : String(k == null ? '?' : k));
const pct = (v, t) => (t > 0 ? `${((100 * v) / t).toFixed(1)}%` : '0%');

/** Ranked talkers: one row each, bar length = bytes relative to the busiest, bar opacity = share of all bytes (a heat strip that also reads in greyscale). */
export function renderTalkers(host, d, reason) {
  host.textContent = '';
  const s = d && d.summary, rows = s && Array.isArray(s.talkers) ? s.talkers.slice(0, 10) : [];
  if (!rows.length) { noData(host, reason || 'no talkers in the window'); return; }
  const max = Math.max(...rows.map((r) => r.bytes), 1), total = s.bytes || rows.reduce((a, r) => a + r.bytes, 0);
  const list = el('ol', 'talk'); list.setAttribute('aria-label', 'Top talkers by bytes');
  rows.forEach((r, i) => {
    const li = el('li'), share = total > 0 ? r.bytes / total : 0;
    const name = el('span', 'tk-name mono', nameKey(r.key)), bar = el('span', 'tk-bar'), fill = el('i');
    fill.style.width = Math.max(2, (r.bytes / max) * 100) + '%'; fill.style.opacity = String(0.35 + 0.65 * Math.min(1, share * 2.2));
    bar.appendChild(fill);
    li.append(el('span', 'tk-rank', String(i + 1)), name, bar, el('span', 'tk-val', `${fmtB(r.bytes)} \u00b7 ${pct(r.bytes, total)}`));
    tipOn(li, [nameKey(r.key), `${fmtB(r.bytes)} (${pct(r.bytes, total)} of the window)`, `${r.packets} packets \u00b7 ${r.flows} flows`], 'listitem');
    list.appendChild(li);
  });
  host.appendChild(list);
}

/** Generic donut with a focusable legend. items: [{key,label,value,color,detail[]}]. */
export function renderDonut(host, items, { title, centre, unit = fmtB, empty = 'no data' } = {}) {
  host.textContent = '';
  const arcs = donutArcs(items.map((i) => ({ ...i })), 60, 60, 34, 56);
  if (!arcs.length) { noData(host, empty); return; }
  const total = arcs.reduce((a, x) => a + x.value, 0);
  const svg = sv('svg', { viewBox: '0 0 120 120', class: 'donut', role: 'img', 'aria-label': `${title}: ${arcs.slice(0, 4).map((a) => `${a.label} ${(a.frac * 100).toFixed(0)}%`).join(', ')}` });
  for (const a of arcs) { const p = sv('path', { d: a.d, fill: a.color, stroke: C.card, 'stroke-width': 1 }); tipOn(p, [a.label, `${unit(a.value)} \u00b7 ${(a.frac * 100).toFixed(1)}%`, ...(a.detail || [])]); svg.appendChild(p); }
  svg.appendChild(sv('text', { x: 60, y: 57, 'text-anchor': 'middle', fill: C.tx, 'font-size': 11, 'font-weight': 600 }, centre || unit(total)));
  svg.appendChild(sv('text', { x: 60, y: 70, 'text-anchor': 'middle', fill: C.mut, 'font-size': 7 }, title));
  const leg = el('ul', 'dleg');
  for (const a of arcs.slice(0, 8)) {
    const li = el('li'), sw = el('i'); sw.style.background = a.color;
    li.append(sw, el('span', 'dl-n', a.label), el('span', 'dl-v', `${(a.frac * 100).toFixed(1)}%`));
    tipOn(li, [a.label, `${unit(a.value)} \u00b7 ${(a.frac * 100).toFixed(1)}%`, ...(a.detail || [])], 'listitem'); leg.appendChild(li);
  }
  const wrap = el('div', 'donutwrap'); wrap.append(svg, leg); host.appendChild(wrap);
}
export function portItems(d) {
  const ports = (d && d.summary && d.summary.ports) || [];
  return ports.slice(0, 10).map((p) => {
    const m = String(p.key).match(/^([A-Za-z0-9]+)\/(\d+)$/), proto = m ? m[1] : String(p.key), port = m ? Number(m[2]) : null, svc = serviceName(port);
    return { key: p.key, label: p.key === '~other' ? '(other)' : `${svc ? svc + ' ' : ''}${p.key}`, value: Number(p.bytes) || 0, color: p.key === '~other' ? '#5b6672' : groupById(groupOf(proto, port)).color,
      detail: [`${p.packets} packets \u00b7 ${p.flows} flows`] };
  });
}
export function dscpItems(d) {
  const ds = (d && d.summary && d.summary.dscp) || [];
  return ds.slice(0, 10).map((x, i) => ({ key: x.dscp, label: dscpName(x.dscp), value: Number(x.bytes) || 0, color: DSCP_COLORS[i % DSCP_COLORS.length], detail: [`${x.packets} packets \u00b7 ${x.flows} flows`] }));
}

/** One area chart of a per-minute series. pts: [{t, v|null}] (null = unknown minute: a gap, not zero). */
export function areaChart(host, pts, { title, fmt, color }) {
  const W = 560, H = 120, L = 62, R = 8, T = 8, B = 20, iw = W - L - R, ih = H - T - B;
  const known = pts.filter((p) => p.v != null);
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'achart', role: 'img' });
  const box = el('div', 'achartbox'); box.appendChild(el('h3', '', title)); host.appendChild(box);
  if (!known.length) { box.appendChild(el('div', 'nodata', 'no history yet: the collector has not received any record in the last hour')); return; }
  const max = Math.max(...known.map((p) => p.v), 1), n = pts.length;
  const xy = pts.map((p, i) => ({ x: L + (n > 1 ? (i / (n - 1)) * iw : 0), y: p.v == null ? null : T + ih - (p.v / max) * ih }));
  svg.setAttribute('aria-label', `${title} for the last hour: peak ${fmt(max)}, latest ${pts[n - 1].v == null ? 'no data' : fmt(pts[n - 1].v)}`);
  for (const f of [0, 0.5, 1]) { const y = T + ih - f * ih; svg.appendChild(sv('line', { x1: L, x2: W - R, y1: y, y2: y, stroke: C.line, 'stroke-width': 1 })); svg.appendChild(sv('text', { x: L - 4, y: y + 3, 'text-anchor': 'end', fill: C.mut, 'font-size': 11 }, fmt(max * f))); }
  for (const d of areaPaths(xy, T + ih)) svg.appendChild(sv('path', { d, fill: color, 'fill-opacity': 0.28 }));
  svg.appendChild(sv('path', { d: linePath(xy), fill: 'none', stroke: color, 'stroke-width': 1.6, 'stroke-linejoin': 'round' }));
  svg.appendChild(sv('text', { x: L, y: H - 5, fill: C.mut, 'font-size': 11 }, '60 min ago'));
  svg.appendChild(sv('text', { x: W - R, y: H - 5, 'text-anchor': 'end', fill: C.mut, 'font-size': 11 }, 'now'));
  const cw = iw / Math.max(1, n - 1);
  pts.forEach((p, i) => {
    const r = sv('rect', { x: xy[i].x - cw / 2, y: T, width: cw, height: ih, fill: 'transparent' });
    tipOn(r, [fmtClock(p.t * 1000), p.v == null ? 'no data (before the first record)' : fmt(p.v)]); svg.appendChild(r);
  });
  box.appendChild(svg);
}
export function renderSeries(host, d, reason) {
  host.textContent = '';
  const s = d && Array.isArray(d.series) ? d.series : null;
  if (!s || !s.length) { noData(host, reason || 'this build of the collector reports no per-minute history'); return; }
  areaChart(host, s.map((x) => ({ t: x.t, v: x.flows })), { title: 'Flows per minute', fmt: (v) => String(Math.round(v)), color: '#56B4E9' });
  areaChart(host, s.map((x) => ({ t: x.t, v: x.bytes })), { title: 'Bytes per minute', fmt: fmtB, color: '#E69F00' });
}
