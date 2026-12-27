// The three.js scene for the spanning-tree tree card: root bridge on top (crown), the root-port path down to THIS SWITCH ("you are here" + the NetClaw
// claw), the switch as a faceplate-style block, every port a coloured link out to its CDP/LLDP neighbour. Pure drawing: the layout and the colours come
// from stptree.js; every word on a label is drawn on a canvas (never HTML), and nothing is fetched. One WebGL canvas, one Points object for all particles.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { View } from './view.js';
import { register, unregister, showTip, hideTip, reducedMotion } from './vizkit.js';
import { treeLayout, portStyle, dashSegments, particlePlan, COLORS } from './stptree.js';

const GOLD = 0xd9a520, TXT = '#e6edf3', MUT = '#8b949e';

function labelTexture(lines, { color = TXT, bg = 'rgba(1,4,9,.78)', border = null, font = 26 } = {}) {
  const pad = 10, c = document.createElement('canvas'), g = c.getContext('2d');
  const fonts = lines.map((_, i) => `${i ? 400 : 600} ${i ? font - 5 : font}px system-ui, sans-serif`);
  g.font = fonts[0]; let w = 0;
  lines.forEach((t, i) => { g.font = fonts[i]; w = Math.max(w, g.measureText(t).width); });
  const lh = font + 6; c.width = Math.ceil(w + pad * 2); c.height = Math.ceil(lh * lines.length + pad * 2 - 4);
  g.fillStyle = bg; g.beginPath(); g.roundRect ? g.roundRect(0, 0, c.width, c.height, 9) : g.rect(0, 0, c.width, c.height); g.fill();
  if (border) { g.strokeStyle = border; g.lineWidth = 2; g.stroke(); }
  g.textBaseline = 'top';
  lines.forEach((t, i) => { g.font = fonts[i]; g.fillStyle = i ? MUT : color; g.fillText(t, pad, pad - 2 + i * lh); });
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  return { tex, aspect: c.width / c.height };
}
function labelSprite(lines, height, opts) {
  const { tex, aspect } = labelTexture(lines.filter(Boolean), opts);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false }));
  sp.scale.set(height * aspect, height, 1); sp.renderOrder = 10; return sp;
}
function crownSprite(size = 2.2) {
  const c = document.createElement('canvas'); c.width = 160; c.height = 120; const g = c.getContext('2d');
  g.fillStyle = '#d9a520'; g.strokeStyle = '#fff3c4'; g.lineWidth = 4; g.lineJoin = 'round';
  g.beginPath(); g.moveTo(14, 98); g.lineTo(8, 34); g.lineTo(46, 62); g.lineTo(80, 12); g.lineTo(114, 62); g.lineTo(152, 34); g.lineTo(146, 98); g.closePath(); g.fill(); g.stroke();
  g.fillStyle = '#7a5a00'; for (const x of [40, 80, 120]) { g.beginPath(); g.arc(x, 82, 7, 0, 7); g.fill(); }
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false })); sp.scale.set(size * 1.33, size, 1); sp.renderOrder = 11; return sp;
}
function clawSprite(size = 2) {   // the NetClaw mark, drawn here (no image asset): three claw slashes on an orange disc
  const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
  g.fillStyle = '#e76624'; g.beginPath(); g.arc(64, 64, 60, 0, 7); g.fill();
  g.strokeStyle = '#fff'; g.lineWidth = 9; g.lineCap = 'round';
  for (const dx of [-22, 0, 22]) { g.beginPath(); g.moveTo(64 + dx + 14, 26); g.quadraticCurveTo(64 + dx + 2, 64, 64 + dx - 14, 102); g.stroke(); }
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false })); sp.scale.set(size, size, 1); sp.renderOrder = 11; return sp;
}

const V = (p) => new THREE.Vector3(p.x, p.y, p.z);
function segment(a, b, radius, material) {
  const d = new THREE.Vector3().subVectors(b, a), len = d.length() || 0.001;
  const m = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, len, 8, 1), material);
  m.position.copy(a).addScaledVector(d, 0.5); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize()); return m;
}

export class StpScene {
  constructor(host, { onPick, onHover, narrow = false } = {}) {
    this.host = host; this.onPick = onPick || (() => {}); this.onHover = onHover || (() => {}); this.narrow = narrow;
    this.v = new View(host, { fov: 38, dprCap: narrow ? 1.5 : 1.75 });
    this.v.canvas.style.touchAction = narrow ? 'pan-y' : 'none';
    const { scene, camera, canvas } = this.v;
    scene.add(new THREE.AmbientLight(0xffffff, 0.85));
    const d = new THREE.DirectionalLight(0xffffff, 1.2); d.position.set(-6, 14, 12); scene.add(d);
    this.group = new THREE.Group(); scene.add(this.group);
    this.controls = new OrbitControls(camera, canvas);
    this.controls.enableDamping = !reducedMotion(); this.controls.minDistance = 8; this.controls.maxDistance = 140; this.controls.maxPolarAngle = Math.PI * 0.92;
    this.controls.enabled = !narrow;
    this.controls.addEventListener('change', () => { this.dirty = true; });
    this.pick = []; this.pulsers = []; this.paths = new Map(); this.plan = []; this.pts = null; this.t = 0; this.dirty = true; this.sel = null; this.layout = null; this.vm = null;
    this.ray = new THREE.Raycaster(); this.ptr = new THREE.Vector2();
    let down = null;
    canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
    canvas.addEventListener('pointerup', (e) => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 6) { const h = this.hit(e); if (h) this.onPick(h); } down = null; });
    canvas.addEventListener('pointermove', (e) => { const h = this.hit(e); canvas.style.cursor = h ? 'pointer' : (narrow ? 'default' : 'grab'); if (h) this.onHover(h, e.clientX, e.clientY); else this.onHover(null); });
    canvas.addEventListener('pointerleave', () => { this.onHover(null); });
    this.v.onResize = () => { if (this.layout) this.fit(false); };
    this.v.onLost = () => { this.lost = true; };
    this.loop = { host, wantsParticles: true, active: () => !!this.plan.length || this.pulsers.length > 0, frame: (dt, reduced, budget) => this.frame(dt, reduced, budget) };
    register(this.loop);
  }
  hit(e) {
    const r = this.v.canvas.getBoundingClientRect();
    this.ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    this.ray.setFromCamera(this.ptr, this.v.camera);
    const h = this.ray.intersectObjects(this.pick, false)[0];
    return h ? h.object.userData.sel : null;
  }
  clear() {
    for (const o of [...this.group.children]) {
      this.group.remove(o);
      o.traverse((x) => { if (x.geometry) x.geometry.dispose(); const ms = x.material ? (Array.isArray(x.material) ? x.material : [x.material]) : []; for (const m of ms) { if (m.map) m.map.dispose(); m.dispose(); } });
    }
    this.pick = []; this.pulsers = []; this.paths = new Map(); this.plan = []; this.pts = null; this.ring = null; this.sels = new Map();
  }
  /** Build the scene for a view model (stptree.normalizeTree output, state 'ok'). Pass null to clear. */
  setModel(vm) {
    this.clear(); this.vm = vm; this.layout = null;
    if (!vm || (vm.state !== 'ok' && vm.state !== 'no-root')) { this.dirty = true; return; }
    const L = this.layout = treeLayout(vm, { narrow: this.narrow }), g = this.group;
    const pos = new Map(); for (const n of L.nodes) pos.set(n.id, V(n)); for (const p of L.ports) pos.set(p.id, V(p));
    // the switch: a faceplate-style block
    const sw = L.switch, swMat = new THREE.MeshStandardMaterial({ color: 0x1b222b, roughness: 0.7, metalness: 0.2 });
    const block = new THREE.Mesh(new THREE.BoxGeometry(sw.w, sw.h, sw.d), swMat); block.userData.sel = { type: 'switch' }; this.pick.push(block); g.add(block);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(block.geometry), new THREE.LineBasicMaterial({ color: 0x338ced })); g.add(edges);
    const swLabel = labelSprite(['THIS SWITCH', 'you are here'], 1.25, { color: '#fff', border: '#e76624', font: 28 }); swLabel.position.set(0, 0, sw.d / 2 + 0.2); g.add(swLabel);
    const claw = clawSprite(2.2); claw.position.set(-sw.w / 2 - 1.3, 0.2, 0); g.add(claw);
    this.pulse = new THREE.Mesh(new THREE.RingGeometry(0.9, 1.05, 48).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0xe76624, transparent: true, opacity: 0.7, side: THREE.DoubleSide }));
    this.pulse.position.set(0, -sw.h / 2 - 0.05, 0); this.pulse.userData.base = Math.max(sw.w, 8) * 0.55; g.add(this.pulse);
    // nodes
    for (const n of L.nodes) {
      if (n.kind === 'switch') continue;
      const p = pos.get(n.id); let mesh;
      if (n.kind === 'root') {
        mesh = new THREE.Mesh(new THREE.SphereGeometry(0.85, 20, 14), new THREE.MeshStandardMaterial({ color: GOLD, emissive: 0x6a4a00, roughness: 0.4 }));
        if (n.unseen) { mesh.material.transparent = true; mesh.material.opacity = 0.45; }
        const c = crownSprite(2.2); c.position.copy(p).add(new THREE.Vector3(0, 1.9, 0)); g.add(c);
      } else if (n.kind === 'bridge') mesh = new THREE.Mesh(new THREE.BoxGeometry(2.4, 1.1, 1.1), new THREE.MeshStandardMaterial({ color: COLORS.bridge, roughness: 0.5 }));
      else if (n.kind === 'neighbour') mesh = new THREE.Mesh(new THREE.BoxGeometry(2.0, 0.9, 0.9), new THREE.MeshStandardMaterial({ color: 0x1b4f8f, emissive: 0x0b2a4d, roughness: 0.5 }));
      else mesh = new THREE.Mesh(new THREE.TorusGeometry(0.5, 0.07, 8, 24), new THREE.MeshBasicMaterial({ color: 0x8b949e }));
      mesh.position.copy(p);
      mesh.userData.sel = n.kind === 'neighbour' || (n.kind === 'unseen' && n.port) ? { type: 'port', port: n.port, node: n.id } : { type: 'node', id: n.id };
      this.pick.push(mesh); g.add(mesh);
      const lab = labelSprite([n.label, n.sub].filter(Boolean), 1.05, { color: n.kind === 'root' ? '#ffe9a6' : TXT }); lab.position.copy(p).add(n.side && !this.narrow ? new THREE.Vector3(lab.scale.x / 2 + 0.9, 0, 0) : new THREE.Vector3(0, n.kind === 'root' ? -1.9 : -1.25, 0)); g.add(lab);
      if (n.more) { const m = labelSprite([`+${n.more} more`], 0.8); m.position.copy(p).add(new THREE.Vector3(1.8, 0.1, 0)); g.add(m); }
      this.sels.set(n.id, mesh);
    }
    if (vm.weAreRoot) { const c = crownSprite(2.4); c.position.set(0, sw.h / 2 + 2.0, 0); g.add(c); const l = labelSprite(['ROOT BRIDGE', `priority ${vm.root.priority == null ? '?' : vm.root.priority}`], 1.0, { color: '#ffe9a6', border: '#d9a520' }); l.position.set(0, sw.h / 2 + 4.3, 0); g.add(l); }
    // ports
    const showNames = L.ports.length <= 12;
    for (const p of L.ports) {
      const st = portStyle(p.port.role, p.port.state), col = new THREE.Color(st.color);
      const m = new THREE.Mesh(new THREE.SphereGeometry(0.34, 14, 10), new THREE.MeshStandardMaterial({ color: col, emissive: col.clone().multiplyScalar(0.5), roughness: 0.4 }));
      m.position.copy(pos.get(p.id)); m.userData.sel = { type: 'port', port: p.port.port }; this.pick.push(m); g.add(m); this.sels.set(p.id, m);
      if (st.pulse) this.pulsers.push({ mesh: m, base: 1 });
      if (showNames) { const t = labelSprite([p.port.short], 0.75, { color: '#c9d1d9', bg: 'rgba(1,4,9,.55)' }); t.position.copy(pos.get(p.id)).add(new THREE.Vector3(0, p.face === 'top' ? 1.0 : -1.05, 0.2)); g.add(t); }
    }
    // links
    for (const l of L.links) {
      let a = pos.get(l.from), b = pos.get(l.to); if (!a || !b) continue;
      if (l.kind === 'root-path') a = pos.get(`p:${l.port}`) || a;
      else if (l.id === 'l-noroot') a = a.clone().add(new THREE.Vector3(0, sw.h / 2, 0));
      a = a.clone(); b = b.clone();
      const dir = new THREE.Vector3().subVectors(b, a).normalize();
      b.addScaledVector(dir, -0.75);
      const isPath = l.kind === 'path' || l.kind === 'root-path', col = isPath ? GOLD : new THREE.Color(l.style.color).getHex();
      const dashed = isPath ? !!l.dashed : l.style.dashed, r = l.kind === 'root-path' ? 0.2 : isPath ? 0.11 : (l.style.kind === 'blocked' || l.style.kind === 'broken' ? 0.09 : 0.14);
      const mat = new THREE.MeshStandardMaterial({ color: col, emissive: new THREE.Color(col).multiplyScalar(l.kind === 'root-path' ? 0.7 : 0.35), roughness: 0.5, transparent: dashed && isPath, opacity: dashed && isPath ? 0.6 : 1 });
      if (dashed) for (const s of dashSegments([a.x, a.y, a.z], [b.x, b.y, b.z], 9)) g.add(segment(new THREE.Vector3(s[0], s[1], s[2]), new THREE.Vector3(s[3], s[4], s[5]), r, mat));
      else g.add(segment(a, b, r, mat));
      if (l.style && l.style.barrier) {
        const mid = new THREE.Vector3().lerpVectors(a, b, 0.5), perp = new THREE.Vector3().crossVectors(dir, new THREE.Vector3(0, 0, 1));
        if (perp.lengthSq() < 1e-4) perp.set(1, 0, 0); perp.normalize();
        const bar = new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.22, 0.22), new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.6 }));
        bar.position.copy(mid); bar.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), perp); g.add(bar);
      }
      this.paths.set(l.id, { a, b });
    }
    // particles (one Points object; none under reduced motion, none on blocked / learning / disabled links)
    this.plan = particlePlan(L.links, { budget: this.narrow ? 24 : 200, narrow: this.narrow }).filter((q) => this.paths.has(q.link));
    if (this.plan.length) {
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.plan.length * 3), 3));
      const cols = new Float32Array(this.plan.length * 3); this.plan.forEach((q, i) => { const c = new THREE.Color(q.color); cols.set([c.r, c.g, c.b], i * 3); }); geo.setAttribute('color', new THREE.BufferAttribute(cols, 3));
      this.pts = new THREE.Points(geo, new THREE.PointsMaterial({ size: 0.34, vertexColors: true, transparent: true, depthWrite: false, sizeAttenuation: true })); this.pts.frustumCulled = false; g.add(this.pts);
      this.placeParticles(0, 0);
    }
    this.ring = new THREE.Mesh(new THREE.RingGeometry(0.55, 0.72, 32), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.95, depthTest: false })); this.ring.visible = false; this.ring.renderOrder = 12; g.add(this.ring);
    this.setSelected(this.sel);
    this.fit(true); this.dirty = true; this.loop.invalidate && this.loop.invalidate();
  }
  placeParticles(time, budget) {
    if (!this.pts) return;
    const arr = this.pts.geometry.attributes.position.array, n = this.plan.length;
    this.plan.forEach((q, i) => {
      const p = this.paths.get(q.link); const u = ((q.offset + time * 0.22) % 1 + 1) % 1, t = q.dir > 0 ? u : 1 - u;
      arr[i * 3] = p.a.x + (p.b.x - p.a.x) * t; arr[i * 3 + 1] = p.a.y + (p.b.y - p.a.y) * t; arr[i * 3 + 2] = p.a.z + (p.b.z - p.a.z) * t;
    });
    this.pts.geometry.attributes.position.needsUpdate = true;
    this.pts.geometry.setDrawRange(0, budget > 0 ? Math.min(n, budget) : n);
  }
  /** sel: {type:'port', port} | {type:'switch'} | {type:'node', id} | null */
  setSelected(sel) {
    this.sel = sel; if (!this.ring) return;
    let mesh = null;
    if (sel && sel.type === 'port') mesh = this.sels.get(`p:${sel.port}`);
    else if (sel && sel.type === 'node') mesh = this.sels.get(sel.id);
    this.ring.visible = !!mesh; if (mesh) this.ring.position.copy(mesh.position); this.ring.userData.mesh = mesh; this.dirty = true;
  }
  fit(reset) {
    if (!this.layout) return;
    const b = this.layout.bounds, cam = this.v.camera, fov = THREE.MathUtils.degToRad(cam.fov), aspect = this.v.w / Math.max(1, this.v.h);
    const dist = Math.max((b.h / 2) / Math.tan(fov / 2), (b.w / 2) / (Math.tan(fov / 2) * aspect)) * 1.04 + b.d / 2 + 1;
    this.controls.target.set(b.cx, b.cy, b.cz);
    if (reset) cam.position.set(b.cx + (this.narrow ? 0 : dist * 0.28), b.cy + (this.narrow ? 0 : dist * 0.16), b.cz + dist * (this.narrow ? 1 : 0.95));
    else { const dir = cam.position.clone().sub(this.controls.target).normalize(); cam.position.copy(this.controls.target).addScaledVector(dir, dist); }
    cam.near = 0.5; cam.far = dist * 6 + 200; cam.updateProjectionMatrix(); this.controls.update(); this.dirty = true;
  }
  resetView() { this.fit(true); }
  frame(dt, reduced, budget) {
    if (this.lost) return false;
    let anim = false;
    if (this.controls.enabled) { this.controls.enableDamping = !reduced; if (this.controls.update()) this.dirty = true; }
    if (!reduced) {
      this.t += dt;
      if (this.plan.length) { this.placeParticles(this.t, budget); anim = true; this.dirty = true; }
      if (this.pulsers.length) { const s = 1 + 0.35 * Math.sin(this.t * 5); for (const p of this.pulsers) p.mesh.scale.setScalar(s); anim = true; this.dirty = true; }
      if (this.pulse) { const k = (this.t * 0.5) % 1; this.pulse.scale.setScalar(0.5 + k * this.pulse.userData.base); this.pulse.material.opacity = 0.7 * (1 - k); anim = true; this.dirty = true; }
    } else {
      if (this.pulse) { this.pulse.scale.setScalar(this.pulse.userData.base * 0.6); this.pulse.material.opacity = 0.55; }
      for (const p of this.pulsers) p.mesh.scale.setScalar(1.15);
    }
    if (this.pts) { const show = !reduced; if (this.pts.visible !== show) { this.pts.visible = show; this.dirty = true; } }
    if (this.ring && this.ring.visible) this.ring.quaternion.copy(this.v.camera.quaternion);
    if (this.dirty) { this.dirty = false; this.v.render(); }
    return anim;
  }
  dispose() { unregister(this.loop); hideTip(); this.clear(); this.controls.dispose(); this.v.dispose(); }
}
export { showTip, hideTip };
