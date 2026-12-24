// (d) syslog/trap event-rate pulses by severity on a real time axis, and (e) memory tanks against the container budget.
import * as THREE from 'three';
import { View } from './view.js';
import { SEVERITY_COLORS, PALETTE } from './data.js';

export const SEV = ['crit', 'err', 'warn', 'notice', 'info'];
export const PROW = 34;

export class Pulses {
  constructor(host, { reduced }) {
    this.v = new View(host, { ortho: true }); this.reduced = reduced; this.age = null; this.cap = SEV.length * 760;
    this.v.canvas.setAttribute('aria-label', 'Event-rate pulses by severity over time; each ring is one sample with events, bigger means a higher rate');
    this.mesh = new THREE.InstancedMesh(new THREE.RingGeometry(0.62, 1, 28), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.9, side: THREE.DoubleSide }), this.cap);
    this.mesh.frustumCulled = false; this.mesh.count = 0; this.v.scene.add(this.mesh);
    this.v.onResize = (w, h) => { const c = this.v.camera; c.left = 0; c.right = w; c.top = 0; c.bottom = -h; c.updateProjectionMatrix(); this.w = w; this.h = h; this.layout(); };
    this.last = null;
  }
  update(hist, windowS) { this.last = { hist, windowS }; this.layout(); this.newest = performance.now(); }
  layout() {
    if (!this.last || !this.w) return;
    const { hist, windowS } = this.last, i0 = hist.from(windowS);
    const tEnd = hist.t[hist.t.length - 1], tStart = tEnd - windowS, m = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
    let n = 0;
    this.items = [];
    SEV.forEach((b, r) => {
      const vals = hist.sys.get(`ev_${b}`) || [];
      for (let k = i0; k < hist.t.length && n < this.cap; k++) {
        const v = vals[k];
        if (v == null || !(v > 0)) continue;
        const sz = 3 + 7 * Math.min(1, Math.log10(1 + v * 60) / 2), x = Math.max(sz, ((hist.t[k] - tStart) / windowS) * (this.w - 8)), y = -(r + 0.5) * PROW;
        this.items.push({ n, x, y, sz, last: k === hist.t.length - 1 });
        m.compose(new THREE.Vector3(x, y, 0), q, new THREE.Vector3(sz, sz, 1));
        this.mesh.setMatrixAt(n, m); this.mesh.setColorAt(n, c.set(SEVERITY_COLORS[b])); n++;
      }
    });
    this.mesh.count = n; this.mesh.instanceMatrix.needsUpdate = true; if (this.mesh.instanceColor) this.mesh.instanceColor.needsUpdate = true;
    this.v.dirty = true;
  }
  tick() {
    if (!this.reduced() && this.items && this.items.some((i) => i.last) && performance.now() - this.newest < 2500) {
      const ph = (performance.now() - this.newest) / 2500, m = new THREE.Matrix4(), q = new THREE.Quaternion();
      for (const i of this.items) if (i.last) { const s = i.sz * (1 + 1.8 * (1 - ph) * Math.abs(Math.sin(ph * 9))); m.compose(new THREE.Vector3(i.x, i.y, 0), q, new THREE.Vector3(s, s, 1)); this.mesh.setMatrixAt(i.n, m); }
      this.mesh.instanceMatrix.needsUpdate = true; this.v.dirty = true;
    }
    if (this.v.dirty) { this.v.dirty = false; this.v.render(); }
  }
  dispose() { this.v.dispose(); }
}

export class Tanks {
  constructor(host, { reduced }) {
    this.v = new View(host, { ortho: true }); this.reduced = reduced; this.n = 0; this.items = [];
    this.v.canvas.setAttribute('aria-label', 'Memory tanks: container, Edge app and each member against the container budget; exact numbers are listed below the tanks');
    this.v.scene.add(new THREE.AmbientLight(0xffffff, 0.9)); const d = new THREE.DirectionalLight(0xffffff, 1.2); d.position.set(-200, 100, 300); this.v.scene.add(d);
    this.v.onResize = (w, h) => { const c = this.v.camera; c.left = 0; c.right = w; c.top = 0; c.bottom = -h; c.updateProjectionMatrix(); this.w = w; this.h = h; this.layout(); };
  }
  setItems(items) { // [{frac|null, color, over}]
    if (items.length !== this.n) { this.n = items.length; this.rebuild(); }
    this.items = items; this.layout();
  }
  rebuild() {
    for (const o of this.objs || []) { this.v.scene.remove(o); o.geometry.dispose(); o.material.dispose(); }
    this.objs = []; this.tanks = [];
    for (let i = 0; i < this.n; i++) {
      const shell = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 24, 1, true), new THREE.MeshStandardMaterial({ color: 0x30363d, transparent: true, opacity: 0.45, side: THREE.DoubleSide }));
      const fill = new THREE.Mesh(new THREE.CylinderGeometry(0.9, 0.9, 1, 24), new THREE.MeshStandardMaterial({ color: PALETTE.blue, roughness: 0.4 }));
      shell.frustumCulled = fill.frustumCulled = false; this.v.scene.add(shell, fill); this.objs.push(shell, fill); this.tanks.push({ shell, fill });
    }
  }
  layout() {
    if (!this.w || !this.tanks) return;
    const cw = this.w / Math.max(1, this.n), H = this.h - 16, R = Math.min(cw * 0.32, 30);
    this.tanks.forEach((t, i) => {
      const it = this.items[i] || { frac: null }, x = (i + 0.5) * cw, yb = -(this.h - 8);
      t.shell.scale.set(R, H, R); t.shell.position.set(x, yb + H / 2, 0);
      const f = it.frac == null ? 0 : Math.min(1, Math.max(0, it.frac)), fh = Math.max(0.5, f * H);
      t.fill.visible = it.frac != null;
      t.fill.scale.set(R, fh, R); t.fill.position.set(x, yb + fh / 2, 0); t.fill.material.color.set(it.color || PALETTE.blue);
    });
    this.v.dirty = true;
  }
  tick() { if (this.v.dirty) { this.v.dirty = false; this.v.render(); } }
  dispose() { this.v.dispose(); }
}
