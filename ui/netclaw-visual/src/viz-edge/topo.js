// Topology map on a 2D canvas: the switch in the centre; CDP / LLDP neighbours, routing neighbours (BGP, OSPF, IS-IS, EIGRP), FRR and the Border
// container on the app port around it. Link colour/style = state (solid green up, dashed red down, dotted grey unknown; the glyph at the middle
// repeats it), link thickness = measured traffic of the port it rides on, particles flow along links that carry traffic.
import { layoutGraph } from './extdata.js';
import { buildTopo, PROTO_LABEL } from './topodata.js';
import { allocParticles, fitText } from './vizdata.js';
import { el, fitCanvas, register, showTip, hideTip, fillTable, fmtBits, C } from './vizkit.js';

const STATE_COLOR = { up: '#3fb950', down: '#dc3c3d', unknown: '#8b949e' };
const GLYPH = { up: '\u25cf', down: '\u2715', unknown: '?' };
const KIND_LABEL = { switch: 'this switch', frr: 'FRR router', border: 'Border container', peer: 'neighbour', vrfpeer: 'neighbour (VRF)' };

export class Topo {
  constructor(host, { compact = false, detail = null, table = null, nodeList = null, getData, getSample, onPick = null } = {}) {
    this.host = host; this.compact = compact; this.detail = detail; this.table = table; this.nodeList = nodeList; this.getData = getData; this.getSample = getSample; this.onPick = onPick;
    this.canvas = el('canvas'); this.canvas.tabIndex = 0; this.canvas.setAttribute('role', 'img'); this.canvas.setAttribute('aria-label', 'Topology map: no data yet');
    host.appendChild(this.canvas); this.ctx = this.canvas.getContext('2d');
    this.size = fitCanvas(this.canvas, host, () => { this.relayout(); this.invalidate(); });
    this.topo = { nodes: [], edges: [], status: [], present: false }; this.pos = new Map(); this.sel = null; this.hover = null; this.parts = new Map(); this.phase = 0;
    this.wantsParticles = true;
    this.canvas.addEventListener('pointermove', (e) => this.onMove(e)); this.canvas.addEventListener('pointerleave', () => { this.hover = null; hideTip(); this.invalidate(); });
    this.canvas.addEventListener('click', (e) => { const n = this.nodeAt(e); if (n) this.pick(n.key); });
    register(this);
  }
  active() { return this.topo.edges.some((e) => e.state === 'up' && e.bps > 0); }
  update() {
    const next = buildTopo(this.getData(), this.getSample());
    const sig = JSON.stringify([next.present, next.nodes.map((n) => n.key), next.edges.map((e) => [e.id, e.state, e.detail]), next.status]);
    this.topo = next;
    if (this.sel && !next.nodes.some((n) => n.key === this.sel)) this.sel = null;
    if (sig !== this.sig) { this.sig = sig; this.relayout(); this.refreshText(); }
    else if (this.table) this.refreshTable();        // only the traffic numbers moved: leave the buttons and the detail panel alone
    this.invalidate();
  }
  relayout() {
    const { w, h } = this.size; this.pos = layoutGraph(this.topo.nodes, w, h);
    // keep the ring inside the canvas: layoutGraph spreads x by 1.35 of the radius
    const m = this.compact ? 46 : 70;
    for (const p of this.pos.values()) { p.x = Math.max(m, Math.min(w - m, p.x)); p.y = Math.max(m * 0.55, Math.min(h - m * 0.55, p.y)); }
  }
  refreshText() {
    const t = this.topo, up = t.edges.filter((e) => e.state === 'up').length;
    this.canvas.setAttribute('aria-label', t.present ? `Topology map: the switch with ${t.nodes.length - 1} neighbours and ${t.edges.length} links, ${up} up. The list below describes each one.` : 'Topology map: no neighbour data is available yet');
    if (this.nodeList) {
      this.nodeList.textContent = '';
      for (const n of t.nodes) {
        const b = el('button', 'tnode' + (n.key === this.sel ? ' sel' : ''), `${n.label}`); b.type = 'button'; b.setAttribute('aria-pressed', String(n.key === this.sel));
        b.title = `${KIND_LABEL[n.kind] || n.kind}${n.note ? ' \u00b7 ' + n.note : ''}`; b.addEventListener('click', () => this.pick(n.key)); this.nodeList.appendChild(b);
      }
    }
    this.refreshTable();
    this.renderDetail();
  }
  refreshTable() {
    if (!this.table) return;
    const t = this.topo, name = new Map(t.nodes.map((n) => [n.key, n.label]));
    fillTable(this.table, ['Neighbour', 'Via', 'State', 'Port', 'Traffic', 'Detail'], t.edges.map((e) => [name.get(e.b) || e.b, PROTO_LABEL[e.proto] || e.proto, e.state, e.iface || 'unknown', e.bps == null ? 'no data' : fmtBits(e.bps), e.detail]), t.present ? 'no links' : 'no neighbour data yet');
  }
  renderDetail() {
    const box = this.detail; if (!box) return;
    box.textContent = '';
    const n = this.topo.nodes.find((x) => x.key === this.sel);
    if (!n) { box.appendChild(el('p', 'mut', this.topo.present ? 'Click a node (or choose it in the list) to see its card data.' : 'No neighbour data yet. Status of each source:')); for (const s of this.topo.status) box.appendChild(el('div', 'mut sm', `${s.label}: ${s.text}`)); return; }
    box.appendChild(el('h3', '', n.label));
    const dl = el('dl'), row = (k, v) => { dl.append(el('dt', '', k), el('dd', '', v)); };
    row('kind', KIND_LABEL[n.kind] || n.kind); if (n.note) row('address / note', n.note); if (n.vrf) row('VRF', n.vrf);
    box.appendChild(dl);
    const es = this.topo.edges.filter((e) => e.b === n.key);
    if (n.key === 'switch') { box.appendChild(el('p', 'mut', `${this.topo.edges.length} links in total.`)); return; }
    for (const e of es) {
      const d = el('div', 'tlink'); d.append(el('b', '', `${PROTO_LABEL[e.proto] || e.proto} ${GLYPH[e.state]} ${e.state}`), el('span', '', e.detail), el('span', 'mut', `${e.timing || ''}${e.iface ? ` \u00b7 port ${e.iface}` : ''}${e.bps != null ? ` \u00b7 ${fmtBits(e.bps)}` : ''}`));
      box.appendChild(d);
    }
  }
  pick(key) { this.sel = key === this.sel ? null : key; this.refreshText(); this.invalidate(); if (this.onPick) this.onPick(this.sel); }
  nodeAt(e) {
    const r = this.canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    let best = null, bd = 1e9;
    for (const n of this.topo.nodes) { const p = this.pos.get(n.key); if (!p) continue; const d = Math.hypot(p.x - x, p.y - y), rad = this.radius(n) + 6; if (d < rad && d < bd) { best = n; bd = d; } }
    return best;
  }
  radius(n) { return (n.kind === 'switch' ? 26 : 17) * (this.compact ? 0.8 : 1); }
  edgeAt(e) {
    const r = this.canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null, bd = 8;
    for (const ed of this.topo.edges) { const [a, b] = this.ends(ed); if (!a || !b) continue; const d = distSeg(x, y, a, b); if (d < bd) { best = ed; bd = d; } }
    return best;
  }
  onMove(e) {
    const n = this.nodeAt(e), ed = n ? null : this.edgeAt(e), id = n ? 'n:' + n.key : ed ? 'e:' + ed.id : null;
    if (id !== this.hover) { this.hover = id; this.invalidate(); }
    this.canvas.style.cursor = n ? 'pointer' : '';
    if (n) showTip([n.label, KIND_LABEL[n.kind] || n.kind, n.note || '', `${this.topo.edges.filter((x) => x.a === n.key || x.b === n.key).length} link(s)`].filter(Boolean), e.clientX, e.clientY);
    else if (ed) showTip([`${PROTO_LABEL[ed.proto] || ed.proto} \u00b7 ${ed.state}`, ed.detail, ed.timing || '', ed.iface ? `port ${ed.iface}: ${ed.bps == null ? 'no traffic data' : fmtBits(ed.bps)}` : 'port unknown, drawn thin'].filter(Boolean), e.clientX, e.clientY);
    else hideTip();
  }
  ends(ed) {
    const a = this.pos.get(ed.a), b = this.pos.get(ed.b); if (!a || !b) return [null, null];
    if (ed.lanes < 2) return [a, b];
    const dx = b.x - a.x, dy = b.y - a.y, L = Math.hypot(dx, dy) || 1, off = (ed.lane - (ed.lanes - 1) / 2) * 10, nx = -dy / L * off, ny = dx / L * off;
    return [{ x: a.x + nx, y: a.y + ny }, { x: b.x + nx, y: b.y + ny }];
  }
  frame(dt, reduced, budget) {
    const live = this.topo.edges.filter((e) => e.state === 'up' && e.bps > 0), counts = reduced ? live.map(() => 0) : allocParticles(live.map((e) => e.bps), Math.min(budget, this.compact ? 40 : 90));
    const any = counts.some((c) => c > 0);
    if (!(this.dirty || any)) return false;
    this.dirty = false;
    live.forEach((e, i) => {
      let p = this.parts.get(e.id); if (!p) { p = []; this.parts.set(e.id, p); }
      while (p.length < counts[i]) p.push({ t: Math.random(), v: Math.random() > 0.5 ? 1 : -1 });
      if (p.length > counts[i]) p.length = counts[i];
      const sp = 0.12 + 0.2 * Math.min(1, Math.log10(1 + e.bps) / 10);
      for (const q of p) q.t = (q.t + (q.v > 0 ? 1 : -1) * dt * sp + 1) % 1;
    });
    for (const id of [...this.parts.keys()]) if (!live.some((e) => e.id === id)) this.parts.delete(id);
    this.paint();
    return any;
  }
  paint() {
    const { ctx, size } = this, W = size.w, H = size.h, t = this.topo, fs = this.compact ? 10 : 12;
    ctx.setTransform(size.dpr, 0, 0, size.dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    ctx.font = `${fs}px system-ui, sans-serif`; ctx.textBaseline = 'middle'; ctx.textAlign = 'center';
    if (!t.present) {
      ctx.fillStyle = C.mut; ctx.font = `600 ${fs + 3}px system-ui, sans-serif`; ctx.fillText('no neighbour data yet', W / 2, H / 2 - 10);
      ctx.font = `${fs}px system-ui, sans-serif`; ctx.fillText(fitText(t.status.map((s) => `${s.label}: ${s.text}`).join(' \u00b7 ') || 'waiting for the protocol, CDP and IOx reads', W - 30, (s) => ctx.measureText(s).width), W / 2, H / 2 + 12); return;
    }
    if (!t.edges.length) { ctx.fillStyle = C.mut; ctx.font = `${fs}px system-ui, sans-serif`; ctx.fillText(fitText('no neighbours learned: ' + (t.status.map((x) => `${x.label} ${x.text}`).join(' \u00b7 ') || 'every source answered with an empty list'), W - 24, (x) => ctx.measureText(x).width), W / 2, H - 16); }
    const hov = this.hover, hovNode = hov && hov.startsWith('n:') ? hov.slice(2) : null, active = hovNode || this.sel;
    // links
    for (const ed of t.edges) {
      const [a, b] = this.ends(ed); if (!a || !b) continue;
      const col = STATE_COLOR[ed.state], dim = active && ed.b !== active && ed.a !== active;
      ctx.globalAlpha = dim ? 0.18 : 0.95; ctx.strokeStyle = col; ctx.lineWidth = ed.width + (hov === 'e:' + ed.id ? 2 : 0); ctx.lineCap = 'round';
      ctx.setLineDash(ed.state === 'down' ? [8, 6] : ed.state === 'unknown' ? [2, 6] : []);
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); ctx.setLineDash([]);
      const gt = 0.5 + (ed.lane - (ed.lanes - 1) / 2) * 0.17, mx = a.x + (b.x - a.x) * gt, my = a.y + (b.y - a.y) * gt;
      ctx.fillStyle = '#010409'; ctx.beginPath(); ctx.arc(mx, my, this.compact ? 7 : 9, 0, 7); ctx.fill(); ctx.strokeStyle = col; ctx.lineWidth = 1.5; ctx.stroke();
      ctx.fillStyle = col; ctx.font = `700 ${fs - 1}px system-ui, sans-serif`; ctx.fillText(GLYPH[ed.state], mx, my + 0.5);
      if (!this.compact) { ctx.font = `${fs - 2}px system-ui, sans-serif`; const lb = PROTO_LABEL[ed.proto] || ed.proto, tw = ctx.measureText(lb).width; ctx.fillStyle = '#0d1117'; ctx.fillRect(mx - tw / 2 - 2, my + 11, tw + 4, 12); ctx.fillStyle = dim ? '#586069' : C.mut; ctx.fillText(lb, mx, my + 17); }
    }
    ctx.globalAlpha = 1;
    // particles
    ctx.fillStyle = '#fff';
    for (const ed of t.edges) { const p = this.parts.get(ed.id); if (!p) continue; const [a, b] = this.ends(ed); if (!a || !b) continue; for (const q of p) ctx.fillRect(a.x + (b.x - a.x) * q.t - 1.2, a.y + (b.y - a.y) * q.t - 1.2, 2.6, 2.6); }
    // nodes
    ctx.font = `600 ${fs}px system-ui, sans-serif`;
    for (const n of t.nodes) {
      const p = this.pos.get(n.key); if (!p) continue; const r = this.radius(n), dim = active && n.key !== active && !t.edges.some((e) => (e.b === n.key && e.a === active) || (e.a === n.key && e.b === active));
      ctx.globalAlpha = dim ? 0.3 : 1; ctx.fillStyle = n.kind === 'switch' ? '#1f6feb' : n.kind === 'border' ? '#0f3d2e' : n.kind === 'frr' ? '#3b2a63' : '#1b222b'; ctx.strokeStyle = n.key === this.sel || hovNode === n.key ? '#fff' : '#8b949e'; ctx.lineWidth = n.key === this.sel ? 3 : 1.5;
      ctx.beginPath(); shape(ctx, n.kind, p.x, p.y, r); ctx.fill(); ctx.stroke();
      ctx.fillStyle = C.tx; ctx.font = `700 ${fs}px system-ui, sans-serif`; ctx.fillText(n.kind === 'switch' ? 'SW' : n.kind === 'border' ? 'B' : n.kind === 'frr' ? 'FRR' : '\u25cb', p.x, p.y + 0.5);
      ctx.font = `600 ${fs}px system-ui, sans-serif`; ctx.fillStyle = C.tx; ctx.fillText(fitText(n.label, this.compact ? 86 : 130, (s) => ctx.measureText(s).width), p.x, p.y + r + 11);
    }
    ctx.globalAlpha = 1;
  }
}
function shape(ctx, kind, x, y, r) {
  if (kind === 'switch') { const w = r * 1.5, h = r; roundRect(ctx, x - w, y - h, w * 2, h * 2, 7); }
  else if (kind === 'border') { ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y); ctx.closePath(); }
  else if (kind === 'frr') { for (let i = 0; i < 6; i++) { const a = (Math.PI / 3) * i + Math.PI / 6; i ? ctx.lineTo(x + r * Math.cos(a), y + r * Math.sin(a)) : ctx.moveTo(x + r * Math.cos(a), y + r * Math.sin(a)); } ctx.closePath(); }
  else ctx.arc(x, y, r, 0, Math.PI * 2);
}
function roundRect(ctx, x, y, w, h, r) { ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); }
function distSeg(px, py, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy || 1, t = Math.max(0, Math.min(1, ((px - a.x) * dx + (py - a.y) * dy) / l2));
  return Math.hypot(px - (a.x + t * dx), py - (a.y + t * dy));
}
