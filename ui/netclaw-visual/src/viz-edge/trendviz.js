// Trends: small area charts of CPU, memory, temperature and the busiest interfaces over the last hour, from the `trends` card, with the
// card's own "usually" level as a dashed line and a tinted band on the side the card flags ("higher than usual" tints above the line).
// Honest: the card only carries the median ("usually") and a flag, not a spread, so no invented +/- band is drawn.
import { areaPaths, linePath } from './vizdata.js';
import { el, sv, tipOn, fmtBits, noData, C } from './vizkit.js';

const FLAG = { 'higher than usual': { glyph: '!', cls: 'warn', text: 'higher than usual' }, 'lower than usual': { glyph: '!', cls: 'warn', text: 'lower than usual' }, normal: { glyph: '\u2713', cls: 'ok', text: 'normal' }, learning: { glyph: '\u2026', cls: 'unknown', text: 'still learning what is normal' } };
const fmtVal = (unit) => (v) => (v == null ? 'no data' : unit === 'bps' ? fmtBits(v) : unit === '%' ? `${(Math.round(v * 10) / 10)}%` : `${Math.round(v * 10) / 10} ${unit}`);

export function chart(host, { title, unit, series, ymax = null }) {
  const W = 360, H = 130, L = unit === 'bps' ? 66 : 46, R = 8, T = 8, B = 18, iw = W - L - R, ih = H - T - B, f = fmtVal(unit);
  const card = el('figure', 'tchart'), cap = el('figcaption'); cap.appendChild(el('b', '', title));
  for (const s of series) { const fl = FLAG[s.flag] || { glyph: '?', cls: 'unknown', text: 'unknown' }, c = el('span', 'sc ' + (fl.cls === 'ok' ? 'up' : fl.cls === 'warn' ? 'down' : 'unknown'), `${fl.glyph} ${series.length > 1 ? s.label + ': ' : ''}${f(s.current)} \u00b7 ${fl.text}`); cap.appendChild(c); }
  card.appendChild(cap);
  const vals = series.flatMap((s) => [...(s.points || []), s.current, s.usual]).filter((v) => v != null && Number.isFinite(v));
  const known = series.some((s) => (s.points || []).length > 1);
  if (!known) { card.appendChild(el('div', 'nodata', 'no history yet: samples are taken once a minute')); host.appendChild(card); return; }
  const max = ymax || Math.max(...vals, 1) * 1.12;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'achart', role: 'img', 'aria-label': `${title}, last hour. ${series.map((s) => `${s.label}: now ${f(s.current)}, usually ${s.usual == null ? 'unknown' : f(s.usual)}, ${(FLAG[s.flag] || {}).text || 'unknown'}`).join('; ')}` });
  const Y = (v) => T + ih - (Math.max(0, v) / max) * ih;
  for (const t of [0, 0.5, 1]) { const y = T + ih - t * ih; svg.appendChild(sv('line', { x1: L, x2: W - R, y1: y, y2: y, stroke: C.line })); svg.appendChild(sv('text', { x: L - 4, y: y + 3, 'text-anchor': 'end', fill: C.mut, 'font-size': 11 }, f(max * t))); }
  series.forEach((s) => {
    const n = s.points.length, xy = s.points.map((v, i) => ({ x: L + (n > 1 ? (i / (n - 1)) * iw : 0), y: v == null ? null : Y(v) }));
    if (s.usual != null && (s.flag === 'higher than usual' || s.flag === 'lower than usual')) {
      const yu = Y(s.usual), up = s.flag === 'higher than usual';
      svg.appendChild(sv('rect', { x: L, y: up ? T : yu, width: iw, height: up ? Math.max(0, yu - T) : Math.max(0, T + ih - yu), fill: '#d29922', 'fill-opacity': 0.13 }));
    }
    for (const d of areaPaths(xy, T + ih)) svg.appendChild(sv('path', { d, fill: s.color, 'fill-opacity': 0.2 }));
    svg.appendChild(sv('path', { d: linePath(xy), fill: 'none', stroke: s.color, 'stroke-width': 1.7, 'stroke-linejoin': 'round' }));
    if (s.usual != null) { const y = Y(s.usual); svg.appendChild(sv('line', { x1: L, x2: W - R, y1: y, y2: y, stroke: s.color, 'stroke-dasharray': '5 4', 'stroke-width': 1.2, 'stroke-opacity': 0.9 })); }
  });
  svg.appendChild(sv('text', { x: L, y: H - 4, fill: C.mut, 'font-size': 11 }, '60 min ago')); svg.appendChild(sv('text', { x: W - R, y: H - 4, 'text-anchor': 'end', fill: C.mut, 'font-size': 11 }, 'now'));
  const hit = sv('rect', { x: L, y: T, width: iw, height: ih, fill: 'transparent' });
  tipOn(hit, [title, ...series.map((s) => `${s.label}: now ${f(s.current)}; usually ${s.usual == null ? 'not learned yet' : f(s.usual)} (dashed); ${(FLAG[s.flag] || {}).text || 'unknown'}`), series.some((s) => s.why) ? series.map((s) => s.why).filter(Boolean)[0] : '']);
  svg.appendChild(hit); card.appendChild(svg); host.appendChild(card);
}

/** Group the card's metrics into charts: cpu, memory, temperature, then one chart per busiest port with in and out together. */
export function trendCharts(d) {
  const ms = Array.isArray(d && d.metrics) ? d.metrics : [], out = [], ports = new Map();
  const mk = (m, color) => ({ label: m.label, color, points: Array.isArray(m.points) ? m.points : [], current: m.current, usual: m.usual, flag: m.flag, why: m.why });
  for (const m of ms) {
    if (m.metric === 'cpu') out.push({ title: 'CPU (1 min)', unit: '%', ymax: 100, series: [mk(m, '#56B4E9')] });
    else if (m.metric === 'memory') out.push({ title: 'Memory', unit: '%', ymax: 100, series: [mk(m, '#E69F00')] });
    else if (m.metric === 'temperature') out.push({ title: 'Inlet temperature', unit: '\u00b0C', series: [mk(m, '#CC79A7')] });
    else { const g = String(m.metric).match(/^if:(.+):(in|out)_bps$/); if (g) { const e = ports.get(g[1]) || { in: null, out: null, peak: 0 }; e[g[2]] = m; e.peak = Math.max(e.peak, m.current || 0); ports.set(g[1], e); } }
  }
  [...ports.entries()].sort((a, b) => b[1].peak - a[1].peak).slice(0, 4).forEach(([p, e]) => {
    const series = []; if (e.in) series.push({ ...mk(e.in, '#56B4E9'), label: 'in' }); if (e.out) series.push({ ...mk(e.out, '#E69F00'), label: 'out' });
    out.push({ title: `${p} traffic`, unit: 'bps', series });
  });
  return out;
}
export function renderTrends(host, d) {
  host.textContent = '';
  if (!d) { noData(host, 'waiting for the first read'); return; }
  if (d.available !== true) { noData(host, d.error || 'unavailable'); return; }
  const cs = trendCharts(d);
  if (!cs.length) { host.appendChild(el('div', 'nodata', 'no history has been collected yet (one sample per minute)')); return; }
  const grid = el('div', 'tgrid'); for (const c of cs) chart(grid, c); host.appendChild(grid);
  if (d.history_note) host.appendChild(el('div', 'mut sm', d.history_note));
}
