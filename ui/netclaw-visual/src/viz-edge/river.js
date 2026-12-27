// NetFlow flow river: a Sankey / alluvial diagram on a 2D canvas. Sources on the left, destinations on the right, ribbon width = bytes in the
// window, colour = service class (colour-blind-safe palette, legend below), particles flow along each ribbon at a rate proportional to its
// packets/s. Geometry comes from vizdata.js (tested); this file only animates and paints it. Reduced motion: static ribbons, no particles.
import { riverModel, filterRiver, sankeyLayout, ribbonTop, ribbonAt, approach, allocParticles, groupById, GROUPS, spreadLabels, fitText, serviceName } from './vizdata.js';
import { el, fitCanvas, register, showTip, hideTip, fmtB, fmtBits, fmtPps, fillTable, C } from './vizkit.js';

const TRAVEL_S = 7;     // seconds for a particle to cross a ribbon, whatever its rate: the NUMBER of particles carries the rate
const STEPS = 28;

export class River {
  constructor(host, { compact = false, legend = null, table = null, onModel = null } = {}) {
    this.host = host; this.compact = compact; this.legendBox = legend; this.table = table; this.onModel = onModel;
    this.canvas = el('canvas'); this.canvas.tabIndex = 0;
    this.canvas.setAttribute('role', 'img'); this.canvas.setAttribute('aria-label', 'NetFlow river: no data yet');
    host.appendChild(this.canvas); this.ctx = this.canvas.getContext('2d');
    this.size = fitCanvas(this.canvas, host, () => { this.relayout(); this.invalidate(); });
    this.model = { state: 'empty', links: [], left: [], right: [], total: 0 }; this.shown = this.model;
    this.emptyTitle = 'waiting for the first read'; this.emptyWhy = '';
    this.hidden = new Set(); this.cur = new Map(); this.curNodes = new Map(); this.parts = new Map(); this.hover = null; this.focusIdx = -1;
    this.wantsParticles = true; this.m = this.margins();
    this.canvas.addEventListener('pointermove', (e) => this.onMove(e)); this.canvas.addEventListener('pointerleave', () => { this.hover = null; hideTip(); this.invalidate(); });
    this.canvas.addEventListener('keydown', (e) => this.onKey(e)); this.canvas.addEventListener('blur', () => { this.focusIdx = -1; this.hover = null; hideTip(); this.invalidate(); });
    register(this);
  }
  narrow() { return this.compact || this.size.w < 560; }
  margins() { return this.compact ? { l: 74, r: 92, t: 18, b: 6 } : this.size.w < 560 ? { l: 70, r: 92, t: 18, b: 6 } : { l: Math.min(190, Math.max(96, this.size.w * 0.16)), r: Math.min(220, Math.max(112, this.size.w * 0.19)), t: 24, b: 8 }; }
  active() { return this.shown.state === 'live' && this.shown.links.length > 0; }

  /** Feed the netflow card summary. Empty / unreadable states pass a title and the reason from the card data. */
  setSummary(summary, { title, why } = {}) {
    this.emptyTitle = title || 'no flows yet'; this.emptyWhy = why || '';
    this.model = riverModel(summary, this.compact ? { topN: 4, maxLinks: 8 } : { topN: 7, maxLinks: 16 });
    this.apply();
  }
  setEmpty(title, why) { this.emptyTitle = title; this.emptyWhy = why || ''; this.model = { state: 'empty', links: [], left: [], right: [], total: 0 }; this.apply(); }
  setHidden(set) { this.hidden = set; this.apply(); }
  apply() {
    this.shown = filterRiver(this.model, this.hidden);
    if (this.shown.filteredAll) { this.emptyTitle = 'every colour class is hidden'; this.emptyWhy = 'use the legend buttons to show one again'; }
    this.relayout(); this.refreshLegend(); this.refreshTable(); this.refreshAria();
    if (this.onModel) this.onModel(this.model);
    this.invalidate();
  }
  relayout() {
    this.m = this.margins();
    const w = this.size.w - this.m.l - this.m.r, h = this.size.h - this.m.t - this.m.b;
    this.target = sankeyLayout(this.shown, w, h, { gap: this.compact ? 6 : 9, nodeW: 10 });
    const seen = new Set();
    for (const l of this.target.links) {
      seen.add(l.id);
      let c = this.cur.get(l.id);
      if (!c) { c = { id: l.id, sy: l.sy, ty: l.ty, th: l.th, a: 0 }; this.cur.set(l.id, c); }
      Object.assign(c, { tsy: l.sy, tty: l.ty, tth: l.th, x0: l.x0, x1: l.x1, aT: 1, meta: l });
    }
    for (const [id, c] of this.cur) if (!seen.has(id)) c.aT = 0;
    const nseen = new Set();
    for (const n of this.target.nodes) { const k = n.side + n.key; nseen.add(k); const c = this.curNodes.get(k) || { ...n, a: 0, ty: n.y, th: n.h, y: n.y, h: n.h }; c.ty = n.y; c.th = n.h; c.bytes = n.bytes; c.side = n.side; c.key = n.key; c.x = n.x; c.w = n.w; c.aT = 1; this.curNodes.set(k, c); }
    for (const [k, c] of this.curNodes) if (!nseen.has(k)) c.aT = 0;
  }
  refreshLegend() {
    const box = this.legendBox; if (!box) return;
    const present = new Set(this.model.links.map((l) => l.group)), sig = [...present].sort().join();
    if (sig !== this.legSig) {                              // rebuild only when the set of classes changes: keyboard focus stays on a button while data refreshes or it is toggled
      this.legSig = sig; box.textContent = '';
      for (const g of GROUPS) {
        if (!present.has(g.id)) continue;
        const b = el('button', 'lgbtn'); b.type = 'button'; b.dataset.group = g.id;
        const sw = el('i'); sw.style.background = g.color; b.append(sw, g.label);
        b.title = `Show or hide ${g.label}`;
        b.addEventListener('click', () => { const s = new Set(this.hidden); if (s.has(g.id)) s.delete(g.id); else s.add(g.id); this.setHidden(s); });
        box.appendChild(b);
      }
    }
    for (const b of box.querySelectorAll('button')) b.setAttribute('aria-pressed', String(!this.hidden.has(b.dataset.group)));
    if (!box.childNodes.length) box.appendChild(el('span', 'mut', 'colour classes appear when flows arrive'));
  }
  refreshTable() {
    if (!this.table) return;
    const m = this.model;
    fillTable(this.table, ['Source', 'Destination', 'Service', 'Bytes', 'Share', 'Packets/s', 'Flows'],
      m.links.map((l) => [l.src, l.dst, l.label || (l.proto ? `${l.proto}` : 'mixed'), fmtB(l.bytes), `${m.total ? ((100 * l.bytes) / m.total).toFixed(1) : 0}%`, fmtPps(l.pps), String(l.flows)]),
      this.emptyTitle + (this.emptyWhy ? ` (${this.emptyWhy})` : ''));
  }
  refreshAria() {
    const m = this.shown;
    this.canvas.setAttribute('aria-label', m.state === 'live' && m.links.length
      ? `NetFlow river: ${m.links.length} ribbons from ${m.left.length} sources to ${m.right.length} destinations, ${fmtB(m.total)} in the window. Press the arrow keys to step through the ribbons; the table below lists them all.`
      : `NetFlow river: ${this.emptyTitle}${this.emptyWhy ? '. ' + this.emptyWhy : ''}`);
  }

  // ---- interaction
  pos(e) { const r = this.canvas.getBoundingClientRect(); return [e.clientX - r.left - this.m.l, e.clientY - r.top - this.m.t, e.clientX, e.clientY]; }
  linksNow() { return [...this.cur.values()].filter((c) => c.a > 0.15 && c.aT > 0).map((c) => ({ ...c.meta, sy: c.sy, ty: c.ty, th: c.th, x0: c.x0, x1: c.x1 })); }
  onMove(e) {
    const [x, y, cx, cy] = this.pos(e), links = this.linksNow();
    let hit = ribbonAt(links, x, y), node = null;
    if (!hit) { node = [...this.curNodes.values()].find((n) => n.aT > 0 && x >= n.x - 4 && x <= n.x + n.w + 4 && y >= n.y && y <= n.y + n.h) || null; }
    const id = hit ? hit.id : node ? 'n:' + node.side + node.key : null;
    if (id !== this.hover) { this.hover = id; this.invalidate(); }
    if (hit) showTip(this.tipLines(hit), cx, cy);
    else if (node) showTip(this.nodeLines(node), cx, cy);
    else hideTip();
  }
  tipLines(l) {
    const m = this.model, port = l.ports && l.ports.length ? l.ports.map((p) => `${p}${serviceName(p) ? ' ' + serviceName(p) : ''}`).join(', ') : 'n/a';
    const lines = [`${l.src} \u2192 ${l.dst}`, `${l.label || l.proto || 'mixed'} \u00b7 ${groupById(l.group).label}`, `${fmtB(l.bytes)} \u00b7 ${m.total ? ((100 * l.bytes) / m.total).toFixed(1) : 0}% of the window`,
      `${fmtPps(l.pps)} \u00b7 ${fmtBits(l.bps)} average`, `${l.packets} packets \u00b7 ${l.flows} flows`, `ports: ${port}`];
    if (l.folded) lines.push(`${l.folded} smaller conversations folded in`);
    if (l.rest) lines.push('flows the collector does not list individually (top-N cut)');
    return lines;
  }
  nodeLines(n) {
    const rel = this.model.links.filter((l) => (n.side === 'L' ? l.src : l.dst) === n.key);
    return [`${n.key} (${n.side === 'L' ? 'source' : 'destination'})`, `${fmtB(n.bytes)} \u00b7 ${rel.length} ribbon${rel.length === 1 ? '' : 's'}`, ...rel.slice(0, 4).map((l) => `${n.side === 'L' ? l.dst : l.src}: ${l.label || l.proto || 'mixed'} ${fmtB(l.bytes)}`)];
  }
  onKey(e) {
    const ls = this.model.links; if (!ls.length) return;
    if (!['ArrowDown', 'ArrowUp', 'ArrowRight', 'ArrowLeft', 'Escape'].includes(e.key)) return;
    e.preventDefault();
    if (e.key === 'Escape') { this.focusIdx = -1; this.hover = null; hideTip(); this.invalidate(); return; }
    const d = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : -1;
    this.focusIdx = (this.focusIdx + d + ls.length) % ls.length; const l = ls[this.focusIdx]; this.hover = l.id; this.invalidate();
    const r = this.canvas.getBoundingClientRect(); showTip(this.tipLines(l), r.left + r.width / 2, r.top + r.height / 3);
  }

  // ---- paint
  frame(dt, reduced, budget) {
    let moving = false;
    const snap = reduced || dt === 0;
    for (const [id, c] of this.cur) {
      const k = (cur, t) => (snap ? t : approach(cur, t, dt, 0.4));
      c.sy = k(c.sy, c.tsy); c.ty = k(c.ty, c.tty); c.th = k(c.th, c.tth); c.a = k(c.a, c.aT);
      if (Math.abs(c.sy - c.tsy) > 0.3 || Math.abs(c.ty - c.tty) > 0.3 || Math.abs(c.th - c.tth) > 0.3 || Math.abs(c.a - c.aT) > 0.02) moving = true;
      if (c.aT === 0 && c.a < 0.02) { this.cur.delete(id); this.parts.delete(id); this.invalidate(); }
    }
    for (const [key, c] of this.curNodes) {
      const k = (cur, t) => (snap ? t : approach(cur, t, dt, 0.4));
      c.y = k(c.y, c.ty); c.h = k(c.h, c.th); c.a = k(c.a, c.aT);
      if (Math.abs(c.y - c.ty) > 0.3 || Math.abs(c.h - c.th) > 0.3 || Math.abs(c.a - c.aT) > 0.02) moving = true;
      if (c.aT === 0 && c.a < 0.02) this.curNodes.delete(key);
    }
    const live = [...this.cur.values()].filter((c) => c.meta);
    const counts = reduced ? live.map(() => 0) : allocParticles(live.map((c) => (c.aT ? c.meta.pps : 0)), budget);
    const anyParticles = counts.some((n) => n > 0);
    if (!(this.dirty || moving || anyParticles)) return false;
    this.dirty = false;
    live.forEach((c, i) => {
      let p = this.parts.get(c.id); if (!p) { p = []; this.parts.set(c.id, p); }
      while (p.length < counts[i]) p.push({ t: Math.random(), v: Math.random() });
      if (p.length > counts[i]) p.length = counts[i];
      for (const q of p) q.t = (q.t + dt / TRAVEL_S) % 1;
    });
    this.paint(live);
    return moving || anyParticles || this.dirty;
  }
  paint(live) {
    const { ctx, size } = this, W = size.w, H = size.h, m = this.m;
    ctx.setTransform(size.dpr, 0, 0, size.dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    const fs = this.narrow() ? 10 : 12;
    ctx.font = `${fs}px system-ui, sans-serif`; ctx.textBaseline = 'middle';
    if (this.shown.state !== 'live' || !this.shown.links.length) {
      ctx.fillStyle = C.mut; ctx.textAlign = 'center';
      ctx.font = `600 ${fs + 3}px system-ui, sans-serif`; ctx.fillText(this.emptyTitle, W / 2, H / 2 - 10);
      ctx.font = `${fs}px system-ui, sans-serif`; ctx.fillText(fitText(this.emptyWhy, W - 30, (s) => ctx.measureText(s).width), W / 2, H / 2 + 12);
      return;
    }
    ctx.save(); ctx.translate(m.l, m.t);
    const hov = this.hover, hovNode = hov && hov.startsWith('n:') ? hov : null;
    const related = (l) => !hov || hov === l.id || (hovNode && (hovNode === 'n:L' + l.src || hovNode === 'n:R' + l.dst));
    // ribbons
    for (const c of live) {
      const l = { sy: c.sy, ty: c.ty, th: Math.max(c.th, 1.5) }, col = groupById(c.meta.group).color;
      const hot = related(c.meta);
      ctx.globalAlpha = c.a * (hov ? (hot ? 0.9 : 0.12) : 0.68);
      ctx.fillStyle = col; ctx.beginPath();
      for (let i = 0; i <= STEPS; i++) { const t = i / STEPS, x = c.x0 + (c.x1 - c.x0) * t, y = ribbonTop(l, t); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }
      for (let i = STEPS; i >= 0; i--) { const t = i / STEPS, x = c.x0 + (c.x1 - c.x0) * t, y = ribbonTop(l, t) + l.th; ctx.lineTo(x, y); }
      ctx.closePath(); ctx.fill();
      if (hov === c.id) { ctx.globalAlpha = 1; ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.stroke(); }
    }
    // particles
    for (const c of live) {
      const p = this.parts.get(c.id); if (!p || !p.length) continue;
      const l = { sy: c.sy, ty: c.ty }, th = Math.max(c.th, 1.5);
      ctx.globalAlpha = c.a * (hov && !related(c.meta) ? 0.15 : 0.95); ctx.fillStyle = '#ffffff';
      for (const q of p) { const x = c.x0 + (c.x1 - c.x0) * q.t, y = ribbonTop(l, q.t) + th * (0.12 + 0.76 * q.v); ctx.fillRect(x - 1, y - 1, 2.2, 2.2); }
    }
    ctx.globalAlpha = 1;
    // node bars + labels
    const nodes = [...this.curNodes.values()].filter((n) => n.a > 0.05);
    for (const side of ['L', 'R']) {
      const ns = nodes.filter((n) => n.side === side).sort((a, b) => a.y - b.y);
      const ys = spreadLabels(ns.map((n) => n.y + n.h / 2), this.narrow() ? 12 : 30, 8, H - m.t - m.b - 8);
      ctx.textAlign = side === 'L' ? 'right' : 'left';
      ns.forEach((n, i) => {
        ctx.globalAlpha = n.a; ctx.fillStyle = hovNode === 'n:' + n.side + n.key ? '#fff' : '#9aa7b4'; ctx.fillRect(n.x, n.y, n.w, Math.max(n.h, 2));
        const lx = side === 'L' ? -6 : (this.size.w - m.l - m.r) + 6, maxW = (side === 'L' ? m.l : m.r) - 10;
        ctx.fillStyle = C.tx; ctx.font = `600 ${fs}px system-ui, sans-serif`;
        ctx.fillText(fitText(n.key, maxW, (s) => ctx.measureText(s).width), lx, ys[i] - (this.narrow() ? 0 : 7));
        if (!this.narrow()) {
          ctx.fillStyle = C.mut; ctx.font = `${fs - 1}px system-ui, sans-serif`;
          const sub = side === 'L' ? fmtB(n.bytes) : `${fmtB(n.bytes)} \u00b7 ${this.servicesOf(n.key)}`;
          ctx.fillText(fitText(sub, maxW, (s) => ctx.measureText(s).width), lx, ys[i] + 8);
        }
      });
    }
    ctx.globalAlpha = 1;
    ctx.restore();
    ctx.fillStyle = C.mut; ctx.font = `${fs - 1}px system-ui, sans-serif`;
    ctx.textAlign = 'left'; ctx.fillText('sources', 6, 10); ctx.textAlign = 'right';
    ctx.fillText(this.narrow() ? 'destinations' : `destinations \u00b7 ribbon width = bytes \u00b7 ${fmtB(this.shown.total)} in the last ${Math.round(this.shown.windowS / 60)} min`, W - 6, 10);
  }
  servicesOf(dst) {
    const s = [...new Set(this.model.links.filter((l) => l.dst === dst && l.label).map((l) => l.label.replace(/ (TCP|UDP)\/\d+$/, '')))];
    return s.slice(0, 2).join(', ') || 'mixed';
  }
}
