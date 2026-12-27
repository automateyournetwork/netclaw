// Shared plumbing for the /edge/viz visualisations: DOM/SVG builders (text goes in through textContent only), one tooltip, and ONE animation
// scheduler for every canvas. The scheduler draws only canvases that are on screen, stops while the tab is hidden, never animates under
// reduced motion, and hands each visual a share of a global particle budget (600 in total).
export const NS = 'http://www.w3.org/2000/svg';
export const $ = (id) => document.getElementById(id);
export const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
export const sv = (tag, attrs = {}, text) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v)); if (text != null) e.textContent = text; return e; };
export const PARTICLE_BUDGET = 600;
export const C = { bg: '#0d1117', card: '#161b22', line: '#2a3139', tx: '#e6edf3', mut: '#8b949e', ok: '#3fb950', warn: '#d29922', bad: '#dc3c3d', acc: '#338ced' };
export const SEV = { critical: '#dc3c3d', warning: '#d29922', info: '#338ced', ok: '#3fb950', unknown: '#8b949e' };
export const SEV_GLYPH = { critical: '\u2715', warning: '!', info: 'i', ok: '\u2713', unknown: '?' };

export const fmtBits = (bps) => (bps == null || !Number.isFinite(bps) ? 'no data' : bps >= 1e9 ? `${(bps / 1e9).toFixed(2)} Gbit/s` : bps >= 1e6 ? `${(bps / 1e6).toFixed(1)} Mbit/s` : bps >= 1e3 ? `${(bps / 1e3).toFixed(1)} kbit/s` : `${Math.round(bps)} bit/s`);
export const fmtPps = (p) => (p == null || !Number.isFinite(p) ? 'no data' : p >= 1e6 ? `${(p / 1e6).toFixed(2)} Mpkt/s` : p >= 1e3 ? `${(p / 1e3).toFixed(1)} kpkt/s` : `${p < 10 ? p.toFixed(2) : Math.round(p)} pkt/s`);
export const fmtB = (n) => (n == null || !Number.isFinite(n) ? 'no data' : n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n >= 1e3 ? `${(n / 1e3).toFixed(1)} kB` : `${Math.round(n)} B`);
export const fmtClock = (ms) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

// ---------------------------------------------------------------------------------------------------- motion
export const reducedMotion = () => {
  const cb = $('reduced');
  return !!((cb && cb.checked) || (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches));
};

// ---------------------------------------------------------------------------------------------------- tooltip
let tip = null;
function tipEl() {
  if (tip) return tip;
  tip = $('vtip');
  if (!tip) { tip = el('div', 'tip'); tip.id = 'vtip'; tip.setAttribute('role', 'tooltip'); tip.hidden = true; document.body.appendChild(tip); }
  return tip;
}
export function showTip(lines, x, y) {
  const t = tipEl(); t.textContent = '';
  lines.forEach((l, i) => t.appendChild(i ? el('span', '', l) : el('b', '', l)));
  t.hidden = false;
  t.style.left = Math.max(4, Math.min(x + 14, window.innerWidth - t.offsetWidth - 8)) + 'px';
  t.style.top = Math.max(4, Math.min(y + 14, window.innerHeight - t.offsetHeight - 8)) + 'px';
}
export const hideTip = () => { if (tip) tip.hidden = true; };
/** Make an SVG/HTML node hoverable and focusable with a tooltip; the same words become its aria-label. */
export function tipOn(node, lines, role = 'img') {
  node.setAttribute('tabindex', '0'); node.setAttribute('role', role); node.setAttribute('aria-label', lines.join('. '));
  const at = (e) => { if (e.clientX || e.clientY) return [e.clientX, e.clientY]; const r = node.getBoundingClientRect(); return [r.left + r.width / 2, r.top]; };
  node.addEventListener('pointermove', (e) => showTip(lines, e.clientX, e.clientY));
  node.addEventListener('pointerleave', hideTip);
  node.addEventListener('focus', (e) => { const [x, y] = at(e); showTip(lines, x, y); });
  node.addEventListener('blur', hideTip);
  return node;
}

// ---------------------------------------------------------------------------------------------------- scheduler
const items = new Set();
let raf = 0, last = 0, io = null;
function ensureIO() {
  if (io || typeof IntersectionObserver === 'undefined') return;
  io = new IntersectionObserver((es) => { for (const e of es) { const v = e.target.__viz; if (v) { v.visible = e.isIntersecting; if (v.visible) v.dirty = true; } } kick(); }, { rootMargin: '80px' });
}
/** v: {host, dirty, visible, wantsParticles, frame(dt, reduced, budget) -> still animating?} */
export function register(v) {
  ensureIO(); v.visible = true; v.dirty = true; items.add(v);
  v.invalidate = () => { v.dirty = true; kick(); };      // ask for one more paint (the loop sleeps when nothing moves)
  if (io) { v.host.__viz = v; io.observe(v.host); }
  kick(); return v;
}
export function unregister(v) { items.delete(v); if (io && v.host) io.unobserve(v.host); }
export function kick() { if (!raf && !document.hidden) { last = performance.now(); raf = requestAnimationFrame(loop); } }
function loop(now) {
  raf = 0;
  if (document.hidden) return;
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  const reduced = reducedMotion(), vis = [...items].filter((v) => v.visible), movers = vis.filter((v) => v.wantsParticles && v.active && v.active());
  const budget = reduced ? 0 : Math.floor(PARTICLE_BUDGET / Math.max(1, movers.length));
  let again = false;
  for (const v of vis) { try { if (v.frame(dt, reduced, budget)) again = true; } catch (e) { console.error(e); } }
  if (again && !raf) raf = requestAnimationFrame(loop);
}
if (typeof document !== 'undefined') {
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { for (const v of items) v.dirty = true; kick(); } });
  window.addEventListener('resize', () => { for (const v of items) v.dirty = true; kick(); });
  document.addEventListener('change', (e) => { if (e.target && e.target.id === 'reduced') { for (const v of items) v.dirty = true; kick(); } });
}

/** Size a canvas to its host at device pixel ratio; returns a redraw-friendly {w,h,dpr} and keeps itself updated. */
export function fitCanvas(canvas, host, onSize) {
  const size = { w: 1, h: 1, dpr: 1 };
  let first = true;
  const apply = () => {
    const r = host.getBoundingClientRect(), dpr = Math.min(2, window.devicePixelRatio || 1);
    size.w = Math.max(1, Math.round(r.width)); size.h = Math.max(1, Math.round(r.height)); size.dpr = dpr;
    canvas.width = Math.round(size.w * dpr); canvas.height = Math.round(size.h * dpr);
    canvas.style.width = size.w + 'px'; canvas.style.height = size.h + 'px';
    if (onSize && !first) onSize(size);     // the caller finishes its own set-up after the first fit
    first = false;
  };
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(apply).observe(host);
  apply();
  return size;
}

/** A labelled text table for a canvas: the accessible fallback that carries every number. head: ['A','B'], rows: [[..]] (cells are strings). */
export function fillTable(table, head, rows, emptyText) {
  table.textContent = '';
  const th = el('thead'), tr = el('tr'); head.forEach((h) => tr.appendChild(el('th', '', h))); th.appendChild(tr); table.appendChild(th);
  const tb = el('tbody');
  if (!rows.length) { const r = el('tr'), c = el('td', 'mut', emptyText || 'no data'); c.colSpan = head.length; r.appendChild(c); tb.appendChild(r); }
  for (const row of rows) { const r = el('tr'); row.forEach((c, i) => r.appendChild(el('td', i > 0 && /^[\d.,\s]+[A-Za-z/%]*$/.test(String(c)) ? 'r' : '', c))); r.tabIndex = -1; tb.appendChild(r); }
  table.appendChild(tb);
}
export function noData(box, why) { box.textContent = ''; const d = el('div', 'nodata'); d.append(el('b', '', 'no data: '), why); box.appendChild(d); }
