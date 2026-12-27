// Dashboard-style layout for the HTML cards: resize (S/M/L), reorder (drag + keyboard), Lock / Dynamic mode, Reset.
// State lives only in this browser (localStorage, versioned key). Works without localStorage (memory only). No server state.
export const KEY = 'netclaw.edge.viz.layout.v1';
export const SIZES = ['s', 'm', 'l'];           // grid spans 4 / 6 / 12 of 12 columns
export const MODES = ['locked', 'dynamic', 'manual'];

export function loadState(storage, ids) {
  const st = { v: 1, mode: 'locked', order: ids.slice(), sizes: {} };
  let raw = null;
  try { raw = storage && storage.getItem(KEY); } catch { raw = null; }
  if (!raw) return st;
  try {
    const o = JSON.parse(raw);
    if (!o || o.v !== 1) return st;
    if (MODES.includes(o.mode)) st.mode = o.mode;
    if (Array.isArray(o.order)) { const seen = new Set(); const ord = []; for (const i of o.order) if (ids.includes(i) && !seen.has(i)) { seen.add(i); ord.push(i); } for (const i of ids) if (!seen.has(i)) ord.push(i); st.order = ord; }
    if (o.sizes && typeof o.sizes === 'object') for (const [k, v] of Object.entries(o.sizes)) if (ids.includes(k) && SIZES.includes(v)) st.sizes[k] = v;
  } catch { /* corrupt value: defaults */ }
  return st;
}
export function saveState(storage, st) {
  try { storage && storage.setItem(KEY, JSON.stringify({ v: 1, mode: st.mode, order: st.order, sizes: st.sizes })); return true; } catch { return false; }
}
export function moveTo(order, id, idx) {
  const o = order.filter((x) => x !== id); o.splice(Math.max(0, Math.min(idx, o.length)), 0, id); return o;
}

export class Layout {
  constructor(grid, defs, { storage, onResize } = {}) {
    this.grid = grid; this.defs = defs; this.ids = defs.map((d) => d.id); this.onResize = onResize || (() => {});
    try { this.storage = storage === undefined ? window.localStorage : storage; this.storage && this.storage.getItem(KEY); } catch { this.storage = null; }
    this.st = loadState(this.storage, this.ids);
    this.cards = {}; this.sig = {}; this.lastMove = 0; this.drag = null;
    for (const d of defs) { const c = document.getElementById(d.card); if (c) { this.cards[d.id] = c; this.decorate(c, d); } }
    this.live = document.getElementById('layout-live');
    this.bar();
    this.apply();
  }
  persist() { saveState(this.storage, this.st); }
  defSize(id) { return this.defs.find((d) => d.id === id).size; }
  sizeOf(id) { return this.st.sizes[id] || this.defSize(id); }
  say(t) { if (this.live) this.live.textContent = t; }
  decorate(card, d) {
    card.dataset.panel = d.id;
    const tools = document.createElement('div'); tools.className = 'ptools';
    const mk = (txt, label, fn, cls) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = txt; b.title = label; b.setAttribute('aria-label', `${label}: ${d.title}`); if (cls) b.className = cls; b.addEventListener('click', fn); tools.appendChild(b); return b; };
    mk('S', 'Small', () => this.setSize(d.id, 's')); mk('M', 'Medium', () => this.setSize(d.id, 'm')); mk('L', 'Large', () => this.setSize(d.id, 'l'));
    mk('◀', 'Move earlier', () => this.step(d.id, -1), 'mv'); mk('▶', 'Move later', () => this.step(d.id, 1), 'mv');
    const grip = mk('⠿', 'Drag to reorder', () => {}, 'grip'); grip.draggable = true;
    grip.addEventListener('dragstart', (e) => { if (this.st.mode !== 'manual') { e.preventDefault(); return; } this.drag = d.id; card.classList.add('dragging'); try { e.dataTransfer.setData('text/plain', d.id); e.dataTransfer.effectAllowed = 'move'; } catch { /* ignore */ } });
    grip.addEventListener('dragend', () => { this.drag = null; card.classList.remove('dragging'); this.grid.querySelectorAll('.dropt').forEach((x) => x.classList.remove('dropt')); });
    card.addEventListener('dragover', (e) => { if (this.drag && this.drag !== d.id) { e.preventDefault(); card.classList.add('dropt'); } });
    card.addEventListener('dragleave', () => card.classList.remove('dropt'));
    card.addEventListener('drop', (e) => { e.preventDefault(); card.classList.remove('dropt'); if (this.drag && this.drag !== d.id) { this.reorder(this.drag, this.st.order.indexOf(d.id)); } this.drag = null; });
    const h = card.querySelector('h2'); if (h) h.after(tools); else card.prepend(tools);
  }
  bar() {
    const m = document.getElementById('layout-mode'), r = document.getElementById('layout-reset');
    if (m) { m.value = this.st.mode === 'dynamic' ? 'dynamic' : this.st.mode === 'manual' ? 'manual' : 'locked'; m.addEventListener('change', () => this.setMode(m.value)); }
    if (r) r.addEventListener('click', () => this.reset());
    const w = document.getElementById('layout-warn'); if (w && !this.storage) { w.hidden = false; w.textContent = 'Layout cannot be saved in this browser (storage unavailable); changes last until you reload.'; }
  }
  setMode(m) { if (!MODES.includes(m)) return; this.st.mode = m; this.persist(); this.apply(); this.say(`Layout mode: ${m}`); }
  setSize(id, s) { if (this.st.mode === 'locked') { this.say('Layout is locked. Choose Manual or Dynamic mode to change it.'); return; } this.st.sizes[id] = s; this.persist(); this.apply(); this.say(`${id} size ${s}`); }
  step(id, dir) { if (this.st.mode !== 'manual') { this.say(this.st.mode === 'locked' ? 'Layout is locked.' : 'Dynamic mode orders the panels itself; switch to Manual to move them.'); return; } this.reorder(id, this.st.order.indexOf(id) + dir); }
  reorder(id, idx) { this.st.order = moveTo(this.st.order, id, idx); this.persist(); this.apply(); this.say(`${id} is now panel ${this.st.order.indexOf(id) + 1} of ${this.ids.length}`); }
  reset() { this.st = { v: 1, mode: 'locked', order: this.ids.slice(), sizes: {} }; this.persist(); const m = document.getElementById('layout-mode'); if (m) m.value = 'locked'; this.apply(); this.say('Layout reset to default'); }
  apply() {
    const m = document.getElementById('layout-mode'); if (m) m.value = this.st.mode;
    this.grid.dataset.layout = this.st.mode;
    for (const id of this.st.order) {
      const c = this.cards[id]; if (!c) continue;
      this.grid.appendChild(c);
      c.classList.remove('w4', 'w6', 'w12'); c.classList.add({ s: 'w4', m: 'w6', l: 'w12' }[this.sizeOf(id)]);
      c.querySelectorAll('.ptools button').forEach((b) => { b.disabled = this.st.mode === 'locked'; if (b.classList.contains('mv') || b.classList.contains('grip')) b.disabled = this.st.mode !== 'manual'; });
    }
    requestAnimationFrame(() => this.onResize());   // ResizeObservers also fire; this covers moved nodes
  }
  // Dynamic mode: signatures per panel; the changed panel (highest priority first) goes to the first slot, at most once per 4 s.
  note(sigs, now = Date.now()) {
    const changed = [];
    for (const d of this.defs) { if (!(d.id in sigs)) continue; const s = sigs[d.id]; if (this.sig[d.id] !== undefined && this.sig[d.id] !== s) changed.push(d.id); this.sig[d.id] = s; }
    if (this.st.mode !== 'dynamic' || !changed.length || now - this.lastMove < 4000) return null;
    const id = changed[0];
    if (this.st.order[0] === id) { this.flash(id); this.lastMove = now; return id; }
    this.st.order = moveTo(this.st.order, id, 0); this.lastMove = now; this.persist(); this.apply(); this.flash(id); return id;
  }
  flash(id) { const c = this.cards[id]; if (!c) return; c.classList.remove('flash'); void c.offsetWidth; c.classList.add('flash'); setTimeout(() => c.classList.remove('flash'), 1600); }
}
