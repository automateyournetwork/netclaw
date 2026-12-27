// (c) particle flow lanes: the busiest ports, one lane each, "in" particles flow left->right, "out" right->left.
// Density and speed follow the SAME absolute log scale as the faceplate towers (0 -> none, 10 Gbit/s -> full); they are not normalised to the busiest port.
import * as THREE from 'three';
import { View } from './view.js';
import { PALETTE, towerFrac } from './data.js';

export const ROW = 60, MAXP = 240;

export class Flow {
  constructor(host, { reduced }) {
    this.v = new View(host, { ortho: true }); this.reduced = reduced; this.rows = 0; this.tracks = [];
    this.v.canvas.setAttribute('aria-label', 'Particle lanes of inbound and outbound traffic for the busiest ports; exact rates are listed beside each lane');
    this.v.onResize = (w, h) => this.fit(w, h);
  }
  fit(w, h) { const c = this.v.camera; c.left = 0; c.right = w; c.top = 0; c.bottom = -h; c.updateProjectionMatrix(); this.w = w; this.h = h; }
  setRows(n) {
    if (n === this.rows) return;
    this.rows = n;
    for (const t of this.tracks) { this.v.scene.remove(t.pts); t.pts.geometry.dispose(); t.pts.material.dispose(); }
    this.tracks = [];
    for (let r = 0; r < n; r++) for (const dir of [1, -1]) {
      const geo = new THREE.BufferGeometry(), pos = new Float32Array(MAXP * 3), x = new Float32Array(MAXP), j = new Float32Array(MAXP);
      for (let k = 0; k < MAXP; k++) { x[k] = Math.random() * 1000; j[k] = (Math.random() - 0.5) * 12; }
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setDrawRange(0, 0);
      const pts = new THREE.Points(geo, new THREE.PointsMaterial({ color: dir > 0 ? PALETTE.blue : PALETTE.orange, size: 3.4 * this.v.renderer.getPixelRatio(), sizeAttenuation: false, transparent: true, opacity: 0.95 }));
      pts.frustumCulled = false; this.v.scene.add(pts);
      this.tracks.push({ pts, x, j, dir, row: r, f: 0, count: 0 });
    }
    this.v.dirty = true;
  }
  update(ports) { // ports: interfaces (rates)
    this.setRows(ports.length);
    for (const t of this.tracks) {
      const i = ports[t.row], rate = i ? (t.dir > 0 ? i.rates.rx_bps : i.rates.tx_bps) : null;
      t.f = towerFrac(rate); t.count = Math.round(MAXP * t.f);
      t.pts.geometry.setDrawRange(0, t.count);
    }
    this.v.dirty = true;
  }
  tick(dt) {
    if (this.reduced() && !this.v.dirty) return;
    const w = this.w || 1;
    let moving = false;
    for (const t of this.tracks) {
      if (!t.count) continue;
      const pos = t.pts.geometry.attributes.position.array, sp = (40 + 230 * t.f) * (this.reduced() ? 0 : 1), yc = -(t.row + 0.5) * ROW + t.dir * -11;
      for (let k = 0; k < t.count; k++) {
        t.x[k] = (t.x[k] + t.dir * sp * dt + w * 4) % w;
        pos[k * 3] = t.x[k]; pos[k * 3 + 1] = yc + t.j[k] * 0.6; pos[k * 3 + 2] = 0;
      }
      t.pts.geometry.attributes.position.needsUpdate = true; moving = moving || sp > 0;
    }
    if (moving) this.v.dirty = true;
    if (this.v.dirty) { this.v.dirty = false; this.v.render(); }
  }
  dispose() { this.v.dispose(); }
}
