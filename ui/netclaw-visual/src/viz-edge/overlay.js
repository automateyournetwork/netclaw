// Faceplate overlays: spanning-tree role/state or CDP/LLDP neighbour names drawn as HTML chips over the 3D faceplate, plus a text list
// that carries the same facts (so nothing depends on WebGL or on reading a tiny chip). Chips are shape + letter + colour:
//   STP:  root = ■ R   designated = ● D   blocked/alternate/inconsistent = ◆ ✕ B     (ports with no known role are left UNMARKED)
//   NBR:  ▸ + neighbour name
import { stpByPort, neighboursByPort, portKey } from './extdata.js';

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const STP = { root: ['■ R', 'root port'], designated: ['● D', 'designated'], blocked: ['◆✕', 'blocked'], other: ['? ', 'role/state not classified'] };

export class FaceOverlay {
  constructor(stage, { getFace, list, note }) {
    this.mode = 'traffic'; this.getFace = getFace; this.listEl = list; this.noteEl = note; this.chips = new Map(); this.marks = new Map();
    this.layer = el('div', 'fpov'); this.layer.setAttribute('aria-hidden', 'true'); stage.appendChild(this.layer);
    this.ext = {}; this.names = [];
  }
  setMode(m) { this.mode = m; this.refresh(); }
  /** layers (portlayers.js) hand over ready chips: Map portKey -> {text, cls, title}; null goes back to the plain traffic view */
  setCustom(marks) { this.custom = marks; this.mode = marks ? 'custom' : 'traffic'; this.refresh(); }
  setData(ext) { this.ext = ext; this.refresh(); }
  setNames(names) { const k = names.join('|'); if (k === this.names.join('|')) return; this.names = names; this.refresh(); }
  refresh() {
    const { mode } = this, e = this.ext;
    this.marks = new Map(); const notes = []; const rows = [];
    if (mode === 'custom') { this.marks = this.custom || new Map(); this.legend = []; }
    else if (mode === 'stp') {
      const s = stpByPort(e.stp); notes.push(s.note);
      for (const [k, v] of s.byPort) { const [glyph, label] = STP[v.kind] || STP.other; this.marks.set(k, { text: glyph, cls: 'stp-' + v.kind, title: `${v.port}: ${label}` }); rows.push(`${v.port} — ${label}: ${v.detail.join('; ')}`); }
      this.legend = [['■ R', 'root port'], ['● D', 'designated'], ['◆✕', 'blocked / inconsistent'], ['(no chip)', 'role not reported — unknown, not assumed healthy']];
    } else if (mode === 'nbr') {
      const n = neighboursByPort(e.cdp, e.protocols); notes.push(...n.sources);
      for (const [k, v] of n.byPort) { const nm = v.names.join(', '); this.marks.set(k, { text: '▸ ' + (nm.length > 14 ? nm.slice(0, 13) + '…' : nm), cls: 'nbr', title: `${v.port}: ${v.items.join('; ')}` }); rows.push(`${v.port} — ${v.items.join('; ')}`); }
      if (!n.byPort.size && !n.sources.length) notes.push('no CDP or LLDP neighbours reported');
      this.legend = [['▸ name', 'CDP/LLDP neighbour on this port'], ['(no chip)', 'no neighbour learned (or the source was unreadable — see notes)']];
    } else this.legend = [];
    // the faceplate's own port names that no chip can be placed on are still listed in text
    const matched = new Set(this.names.map(portKey));
    for (const k of this.marks.keys()) if (this.names.length && !matched.has(k)) rows.push(`(port ${k} is in the data but not on the faceplate)`);
    if (this.noteEl) { this.noteEl.textContent = ''; for (const t of notes.filter(Boolean)) this.noteEl.appendChild(el('div', 'mut', t)); if (this.legend && this.legend.length) { const d = el('div', 'ovleg'); for (const [g, t] of this.legend) { const s = el('span'); s.append(el('b', '', g), ' ' + t); d.appendChild(s); } this.noteEl.appendChild(d); } this.noteEl.hidden = mode === 'traffic' || mode === 'custom'; }
    if (this.listEl) { this.listEl.textContent = ''; for (const r of rows) this.listEl.appendChild(el('li', '', r)); this.listEl.hidden = !rows.length || mode === 'traffic' || mode === 'custom'; }
    this.layer.hidden = mode === 'traffic';
    this.place();
  }
  /** called after every faceplate render: project each marked port to screen */
  place() {
    const face = this.getFace && this.getFace();
    for (const c of this.chips.values()) c.hidden = true;
    if (!face || this.mode === 'traffic' || !face.portScreen) return;
    for (const [k, m] of this.marks) {
      const name = this.names.find((n) => portKey(n) === k); if (!name) continue;
      const p = face.portScreen(name); if (!p || p.behind) continue;
      let c = this.chips.get(k); if (!c) { c = el('span', 'fchip'); this.layer.appendChild(c); this.chips.set(k, c); }
      c.hidden = false; c.className = 'fchip ' + m.cls; c.textContent = m.text; c.title = m.title;
      c.style.left = p.x + 'px'; c.style.top = p.y + 'px';
    }
  }
}
