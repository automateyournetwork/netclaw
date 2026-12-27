// Spanning-tree tree card (c-stp): VLAN picker, the one-sentence 'why', the 3D scene (stpscene.js), the legend, a detail panel for the clicked port, findings,
// and a flat table of every port (the accessible text version, and the fallback when WebGL is not available). All device text goes in through textContent.
import { ext, loadExt } from './ext.js';
import { el, $ } from './vizkit.js';
import { webglAvailable } from './view.js';
import { normalizeTree, portStyle, validVlan, vlanQuery, explainPort, countsText, COLORS, SCOPE } from './stptree.js';

const SEV_CLS = { critical: 'bad', warning: 'warn', info: '', ok: 'ok' };
const LEGEND = [['root', 'root port, forwarding: gold, flows toward the root'], ['designated', 'designated, forwarding: green, flows away from this switch'], ['blocked', 'alternate / blocked: red, dashed, barrier, no traffic'],
  ['learning', 'learning / listening: amber, pulsing'], ['disabled', 'disabled: grey'], ['broken', 'inconsistent: orange, barrier'], ['unseen', 'unseen: nothing heard on that port or beyond that hop']];
const NARROW = () => window.matchMedia('(max-width:600px)').matches;

export class StpView {
  constructor() {
    this.stage = $('stpstage'); this.msg = $('stp-msg'); this.sel = null; this.vm = null; this.scene = null; this.sig = ''; this.gl = webglAvailable(); this.vlan = null; this.narrow = NARROW();
    this.picker = $('stp-vlan');
    this.picker.addEventListener('change', () => this.setVlan(this.picker.value));
    $('stp-prev').addEventListener('click', () => this.step(-1)); $('stp-next').addEventListener('click', () => this.step(1)); $('stp-reset').addEventListener('click', () => { if (this.scene) this.scene.resetView(); });
    $('c-stp').addEventListener('keydown', (e) => {
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
      if (e.key === '[') this.step(-1); else if (e.key === ']') this.step(1);
    });
    this.buildLegend();
    window.matchMedia('(max-width:600px)').addEventListener('change', () => { this.narrow = NARROW(); this.recreate(); });
    ext.listeners.push((id) => { if (id === 'stptree') this.onData(); });
    this.onData();
  }
  buildLegend() {
    const box = $('stplegend'); box.textContent = '';
    for (const [k, t] of LEGEND) { const sp = el('span'); const sw = el('i', 'sq'); sw.style.background = COLORS[k] || COLORS.other; if (k === 'blocked' || k === 'unseen' || k === 'disabled' || k === 'broken') sw.style.opacity = '.7'; sp.append(sw, ' ', t); box.appendChild(sp); }
    box.appendChild(el('span', 'mut', 'crown = root bridge \u00b7 claw = this switch (you are here)'));
  }
  makeScene() {
    if (this.scene || !this.gl) return;
    import('./stpscene.js').then(({ StpScene, showTip, hideTip }) => {
      if (this.scene) return;
      try {
        this.scene = new StpScene(this.stage, { narrow: this.narrow, onPick: (s) => this.select(s), onHover: (s, x, y) => { if (!s) { hideTip(); return; } showTip(this.describe(s), x, y); } });
        this.scene.v.canvas.tabIndex = 0; this.scene.v.canvas.addEventListener('keydown', (e) => this.key(e));
        this.sig = ''; this.draw();
      } catch (e) { console.error(e); this.gl = false; this.scene = null; this.msg.textContent = '3D view could not start on this device; the table below has every port.'; this.msg.hidden = false; $('stpdet-tab').open = true; }
    }).catch((e) => { console.error(e); this.gl = false; this.msg.textContent = '3D view could not load; the table below has every port.'; this.msg.hidden = false; });
  }
  recreate() { if (this.scene) { this.scene.dispose(); this.scene = null; } this.sig = ''; this.makeScene(); }
  setVlan(v) {
    const n = validVlan(v); if (n == null) return;
    this.vlan = n; ext.query.stptree = vlanQuery(n); this.sel = null; $('stp-why').textContent = `Reading VLAN ${n}\u2026`; loadExt('stptree');
  }
  stpVlans() { return ((this.vm && this.vm.vlans) || []).filter((v) => v.stp).map((v) => v.id); }
  step(d) {
    const ids = this.stpVlans(); if (!ids.length) return;
    const cur = ids.indexOf(this.vm.vlan); const next = ids[(cur < 0 ? 0 : (cur + d + ids.length) % ids.length)]; this.setVlan(next);
  }
  onData() {
    const vm = this.vm = normalizeTree(ext.data.stptree);
    if (vm.vlan != null && this.vlan == null) this.vlan = vm.vlan;
    this.fillPicker(); this.text(); this.table(); this.findings();
    $('stpsrc').textContent = vm.state === 'ok' || vm.state === 'no-root' ? `${vm.mode || 'STP'} \u00b7 VLAN ${vm.vlan}` : vm.state === 'loading' ? 'loading' : vm.state === 'no-stp' ? `VLAN ${vm.vlan} \u00b7 no spanning tree` : vm.state === 'not-running' ? 'spanning tree not running' : 'no data';
    const sig = JSON.stringify([vm.state, vm.vlan, vm.ports.map((p) => [p.port, p.role, p.state, p.neighbours.map((n) => n.name + n.port)]), vm.root, vm.weAreRoot, vm.upstream]);
    this.makeScene(); if (sig !== this.sig) { this.sig = sig; this.draw(); }
    if (this.sel && this.sel.type === 'port' && !vm.ports.some((p) => p.port === this.sel.port)) this.sel = null;
    this.detail();
  }
  draw() {
    const vm = this.vm, ok = vm.state === 'ok' || vm.state === 'no-root';
    if (!ok) { this.msg.hidden = false; this.msg.textContent = vm.message; }
    else if (!this.gl) { this.msg.hidden = false; this.msg.textContent = '3D view needs WebGL, which is not available here. The table below has every port and neighbour.'; $('stpdet-tab').open = true; }
    else this.msg.hidden = true;
    if (this.scene) { this.scene.setModel(ok ? vm : null); this.scene.setSelected(this.sel); this.canvasLabel(); }
  }
  canvasLabel() { if (this.scene) this.scene.v.canvas.setAttribute('aria-label', `Spanning-tree tree for VLAN ${this.vm.vlan}. ${this.vm.sentence} Use the left and right arrow keys to step through ports; the table below lists every port.`); }
  fillPicker() {
    const vm = this.vm, p = this.picker; const want = vm.vlan; const sig = JSON.stringify(vm.vlans.map((v) => [v.id, v.stp, v.name]));
    if (p.dataset.sig !== sig) {
      p.dataset.sig = sig; p.textContent = '';
      for (const v of vm.vlans) { const o = el('option', '', `VLAN ${v.id}${v.name ? ' \u00b7 ' + v.name : ''}${v.stp ? '' : ' (no spanning tree)'}`); o.value = String(v.id); p.appendChild(o); }
      if (!vm.vlans.length) { const o = el('option', '', want ? `VLAN ${want}` : 'no VLANs read yet'); o.value = want ? String(want) : ''; p.appendChild(o); }
    }
    if (want != null) p.value = String(want);
    const ids = this.stpVlans(); $('stp-prev').disabled = $('stp-next').disabled = ids.length < 2;
    $('stp-mode').textContent = vm.mode ? `${vm.mode}${vm.protocol ? ' (' + vm.protocol + ')' : ''}` : '';
  }
  text() {
    const vm = this.vm, w = $('stp-why');
    w.textContent = vm.state === 'ok' || vm.state === 'no-root' ? (vm.sentence || vm.message) : vm.message;
    w.className = 'stpwhy' + (vm.state === 'unavailable' ? ' warn' : '');
    $('stp-scope').textContent = SCOPE; $('stp-counts').textContent = vm.state === 'ok' || vm.state === 'no-root' ? countsText(vm) + (vm.tc.count != null ? ` \u00b7 ${vm.tc.count} topology change(s)${vm.tc.age ? ', last ' + vm.tc.age + ' ago' : ''}` : '') : '';
  }
  findings() {
    const box = $('stp-findings'); box.textContent = '';
    for (const f of this.vm.findings) { const r = el('div', 'row'); r.append(el('span', 'chip ' + (SEV_CLS[f.severity] || ''), f.severity), ' ', f.text, ...(f.evidence ? [el('span', 'mut', ` (${f.evidence})`)] : [])); box.appendChild(r); }
  }
  table() {
    const t = $('stptab'); t.textContent = ''; const vm = this.vm;
    const th = el('thead'), hr = el('tr'); for (const h of ['Port', 'Role', 'State', 'Cost', 'Priority', 'Flags', 'Neighbour']) hr.appendChild(el('th', h === 'Cost' || h === 'Priority' ? 'r' : '', h)); th.appendChild(hr); t.appendChild(th);
    const tb = el('tbody');
    if (!vm.ports.length) { const r = el('tr'), c = el('td', 'mut', vm.state === 'ok' ? 'no ports run spanning tree in this VLAN' : (vm.message || 'no data')); c.colSpan = 7; r.appendChild(c); tb.appendChild(r); }
    for (const p of vm.ports) {
      const r = el('tr'), st = portStyle(p.role, p.state), b = el('button', 'tnode', p.short); b.type = 'button'; b.setAttribute('aria-label', `Show details for ${p.port}`);
      b.addEventListener('click', () => this.select({ type: 'port', port: p.port }));
      const c0 = el('td'); c0.appendChild(b);
      const flags = [p.edge ? 'edge (PortFast)' : '', p.p2p ? 'point-to-point' : '', p.shared ? 'shared' : '', p.bpduGuard ? 'BPDU guard' : '', p.rootGuard ? 'root guard' : '', p.loopGuard ? 'loop guard' : ''].filter(Boolean).join(', ');
      r.append(c0, el('td', '', p.role || 'unknown'), el('td', 'st ' + (st.kind === 'blocked' || st.kind === 'broken' ? 'down' : st.kind === 'learning' ? '' : 'up'), `${st.glyph} ${p.state || 'unknown'}`), el('td', 'r', p.cost == null ? '?' : p.cost), el('td', 'r', p.prio == null ? '?' : `${p.prio}${p.nbr != null ? '.' + p.nbr : ''}`), el('td', '', flags || 'none reported'),
        el('td', '', p.neighbours.length ? p.neighbours.map((n) => `${n.name}${n.port ? ' ' + n.port : ''}${n.via ? ' (' + n.via + ')' : ''}`).join('; ') : 'unseen'));
      if (this.sel && this.sel.type === 'port' && this.sel.port === p.port) r.className = 'sel';
      tb.appendChild(r);
    }
    t.appendChild(tb);
    const hid = this.scene && this.scene.layout ? this.scene.layout.hidden : 0;
    $('stp-more').textContent = hid > 0 ? `${hid} more port(s) are listed in the table but not drawn on this small screen.` : '';
  }
  describe(s) {
    const vm = this.vm;
    if (s.type === 'port') { const p = vm.ports.find((x) => x.port === s.port); if (!p) return ['port']; const st = portStyle(p.role, p.state); return [`${p.short} \u00b7 ${st.label}`, p.neighbours.length ? `neighbour ${p.neighbours[0].name} ${p.neighbours[0].port}` : 'no neighbour heard', 'click for details']; }
    if (s.type === 'switch') return ['This switch', 'you are here', vm.weAreRoot ? 'the root bridge for this VLAN' : `root port ${vm.root.port || 'unknown'}`];
    if (s.type === 'node') { if (s.id === 'root' || (s.id === 'upstream' && vm.upstream && vm.upstream.isRoot)) return ['Root bridge', vm.root.address || 'not seen', `priority ${vm.root.priority == null ? '?' : vm.root.priority}`]; if (s.id === 'hops') return ['Switches between here and the root', 'this switch cannot see them']; return ['Upstream bridge', vm.upstream ? vm.upstream.name || vm.upstream.address : 'unseen']; }
    return [''];
  }
  key(e) {
    const ports = this.vm ? this.vm.ports : []; if (!ports.length) return;
    const i = this.sel && this.sel.type === 'port' ? ports.findIndex((p) => p.port === this.sel.port) : -1;
    const to = (k) => { this.select({ type: 'port', port: ports[((k % ports.length) + ports.length) % ports.length].port }, true); e.preventDefault(); };
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') to(i + 1);
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') to(i < 0 ? ports.length - 1 : i - 1);
    else if (e.key === 'Home') to(0);
    else if (e.key === 'End') to(ports.length - 1);
    else if (e.key === 'Escape') { this.select(null); }
  }
  select(s, keepToggle) {
    const same = s && this.sel && !keepToggle && s.type === this.sel.type && (s.port || s.id) === (this.sel.port || this.sel.id);
    this.sel = same ? null : s; if (this.scene) this.scene.setSelected(this.sel); this.detail(); this.table();
  }
  detail() {
    const box = $('stpdetail'); box.textContent = ''; const vm = this.vm, s = this.sel;
    if (!s) { box.appendChild(el('p', 'mut', vm.state === 'ok' || vm.state === 'no-root' ? 'Click a port, a neighbour or this switch in the picture (or use the table, or the arrow keys on the picture) to see what it is doing and why.' : (vm.message || ''))); return; }
    if (s.type === 'port') {
      const p = vm.ports.find((x) => x.port === s.port); if (!p) return; const st = portStyle(p.role, p.state);
      box.appendChild(el('h3', '', `${p.port}`));
      const dl = el('dl'), row = (k, v) => dl.append(el('dt', '', k), el('dd', '', v));
      row('role', p.role || 'unknown'); row('state', `${st.glyph} ${p.state || 'unknown'}`); row('path cost', p.cost == null ? 'unknown' : String(p.cost)); row('port priority', p.prio == null ? 'unknown' : `${p.prio}${p.nbr != null ? ' (port id ' + p.prio + '.' + p.nbr + ')' : ''}`);
      row('link type', p.shared ? 'shared' : p.p2p ? 'point-to-point' : 'unknown'); row('edge / PortFast', p.edge ? 'yes' : 'no (or not reported)');
      row('BPDU guard', p.guardsKnown ? (p.bpduGuard ? 'on' : 'not reported') : 'unknown'); row('root guard', p.guardsKnown ? (p.rootGuard ? 'on' : 'not reported') : 'unknown'); row('loop guard', p.guardsKnown ? (p.loopGuard ? 'on' : 'not reported') : 'unknown');
      if (p.designatedPort) row('designated port id', p.designatedPort); if (p.designatedCost != null) row('designated path cost', String(p.designatedCost));
      if (p.bpduSent != null) row('BPDUs sent / received', `${p.bpduSent} / ${p.bpduReceived == null ? '?' : p.bpduReceived}`);
      if (p.broken) row('inconsistency', p.broken);
      box.appendChild(dl);
      box.appendChild(el('h3', '', p.neighbours.length ? 'Neighbour on this port' : 'Neighbour'));
      if (!p.neighbours.length) box.appendChild(el('p', 'mut', 'Unseen: no CDP or LLDP neighbour was heard on this port. Spanning tree still runs on it.'));
      for (const n of p.neighbours) box.appendChild(el('div', 'tlink', `${n.name}${n.port ? ' \u00b7 port ' + n.port : ''} (${n.via || 'unknown'})${n.platform ? ' \u00b7 ' + n.platform : ''}${n.mgmt ? ' \u00b7 ' + n.mgmt : ''}`));
      box.appendChild(el('h3', '', 'In plain words')); box.appendChild(el('p', '', explainPort(p, vm.vlan)));
    } else if (s.type === 'switch') {
      box.appendChild(el('h3', '', 'This switch \u00b7 you are here'));
      const dl = el('dl'), row = (k, v) => dl.append(el('dt', '', k), el('dd', '', v));
      row('bridge id', `${vm.bridge.priority == null ? '?' : vm.bridge.priority} ${vm.bridge.address || ''}`.trim()); row('root bridge', vm.weAreRoot ? 'this switch' : (vm.root.address || 'not seen'));
      if (!vm.weAreRoot) { row('root port', vm.root.port || 'none'); row('cost to root', vm.root.cost == null ? 'unknown' : String(vm.root.cost)); }
      if (vm.tc.count != null) row('topology changes', `${vm.tc.count}${vm.tc.age ? ', last ' + vm.tc.age + ' ago' : ''}${vm.tc.from ? ' from ' + vm.tc.from : ''}`);
      box.appendChild(dl); box.appendChild(el('p', '', vm.sentence));
    } else if (s.type === 'node') {
      const root = s.id === 'root' || (s.id === 'upstream' && vm.upstream && vm.upstream.isRoot);
      box.appendChild(el('h3', '', root ? 'Root bridge' : s.id === 'hops' ? 'Switches this switch cannot see' : 'Upstream bridge'));
      const dl = el('dl'), row = (k, v) => dl.append(el('dt', '', k), el('dd', '', v));
      if (root) { row('bridge address', vm.root.address || 'not seen'); row('priority', vm.root.priority == null ? 'unknown' : String(vm.root.priority)); row('default priority?', vm.root.basePriority === 32768 ? 'yes (32768): elected by lowest MAC' : vm.root.basePriority == null ? 'unknown' : `no (${vm.root.basePriority})`); }
      else if (s.id === 'upstream' && vm.upstream) { row('name', vm.upstream.name || 'not heard on CDP/LLDP'); row('bridge address', vm.upstream.address); row('its path cost to the root', vm.upstream.costToRoot == null ? 'unknown' : String(vm.upstream.costToRoot)); }
      box.appendChild(dl);
      box.appendChild(el('p', 'mut', s.id === 'hops' ? 'The root is more than one switch away. A switch only learns the root and the bridge next to its root port, so the switches in between are not drawn.' : root ? 'The root bridge is the one switch every other switch measures its path against.' : 'The bridge on the other end of this switch\u2019s root port.'));
    }
  }
}
let view = null;
export function initStpTree() {
  if (view || !$('c-stp')) return view;
  ext.query.stptree = ''; view = new StpView(); loadExt('stptree'); return view;
}
