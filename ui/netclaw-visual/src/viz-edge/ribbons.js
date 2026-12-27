// (b) rolling 3D ribbons: CPU / memory / temperature history. Each lane is a vertical ribbon (a wall whose height is the value) along a time axis;
// the x position is the REAL sample time, a null (no data) leaves a hole in the ribbon, nothing is interpolated across it.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { View } from './view.js';
import { PALETTE } from './data.js';

export const LANES = [
  { key: 'cpu_5s', label: 'CPU (5 s)', color: PALETTE.blue, max: 100, unit: '%' },
  { key: 'cpu_5m', label: 'CPU (5 min)', color: PALETTE.aqua, max: 100, unit: '%' },
  { key: 'mem_pct', label: 'Memory used', color: PALETTE.orange, max: 100, unit: '%' },
  { key: 'temp_max', label: 'Hottest sensor', color: PALETTE.magenta, max: 100, unit: '°C' },
];
const L = 26, HH = 2.6, MAXP = 780;

export class Ribbons {
  constructor(host, { reduced }) {
    this.v = new View(host, { fov: 35 }); this.reduced = reduced;
    const { scene, camera, canvas } = this.v;
    scene.add(new THREE.AmbientLight(0xffffff, 1));
    camera.position.set(L * 0.5, 9.5, 27);
    this.controls = new OrbitControls(camera, canvas);
    this.controls.target.set(L / 2, 0.8, 3.3); this.controls.enableDamping = !reduced(); this.controls.maxPolarAngle = Math.PI * 0.49;
    this.controls.minDistance = 8; this.controls.maxDistance = 60; this.controls.update();
    this.controls.addEventListener('change', () => { this.v.dirty = true; });
    canvas.setAttribute('aria-label', '3D ribbons of CPU, memory and temperature history; the numbers are in the legend above');
    const grid = new THREE.GridHelper(L, 13, 0x30363d, 0x21262d); grid.position.set(L / 2, 0, 3); grid.scale.z = 0.4; scene.add(grid);
    this.lanes = LANES.map((lane, i) => {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(MAXP * 2 * 3), 3));
      geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(MAXP * 2 * 3), 3));
      geo.setIndex(new THREE.BufferAttribute(new Uint32Array(MAXP * 6), 1));
      geo.setDrawRange(0, 0);
      const mesh = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, transparent: true, opacity: 0.92 }));
      mesh.position.z = i * 2.2; mesh.frustumCulled = false; scene.add(mesh);
      const line = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: lane.color }));
      line.geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(MAXP * 2 * 3), 3)); line.geometry.setDrawRange(0, 0);
      line.position.z = i * 2.2; line.frustumCulled = false; scene.add(line);
      return { lane, geo, mesh, line, c: new THREE.Color(lane.color) };
    });
  }
  update(hist, windowS) {
    const i0 = hist.from(windowS), n = hist.t.length - i0;
    if (n < 1) { this.lanes.forEach((l) => { l.geo.setDrawRange(0, 0); l.line.geometry.setDrawRange(0, 0); }); this.v.dirty = true; return; }
    const tEnd = hist.t[hist.t.length - 1], tStart = tEnd - windowS;
    for (const l of this.lanes) {
      const vals = hist.sys.get(l.lane.key) || [];
      const pos = l.geo.attributes.position.array, col = l.geo.attributes.color.array, idx = l.geo.index.array, lp = l.line.geometry.attributes.position.array;
      let ni = 0, nl = 0, prev = null;
      for (let k = 0; k < n && k < MAXP; k++) {
        const ix = i0 + k, v = vals[ix], x = Math.max(0, ((hist.t[ix] - tStart) / windowS)) * L;
        const h = v == null ? 0 : Math.min(1, Math.max(0, v / l.lane.max)) * HH;
        pos.set([x, 0, 0, x, h, 0], k * 6);
        col.set([l.c.r * 0.25, l.c.g * 0.25, l.c.b * 0.25, l.c.r, l.c.g, l.c.b], k * 6);
        if (prev != null && v != null && vals[prev.ix] != null) {
          const a = prev.k * 2, b = k * 2;
          idx.set([a, a + 1, b, b, a + 1, b + 1], ni); ni += 6;
          lp.set([prev.x, prev.h, 0, x, h, 0], nl); nl += 6;
        }
        prev = { k, ix, x, h };
      }
      l.geo.attributes.position.needsUpdate = true; l.geo.attributes.color.needsUpdate = true; l.geo.index.needsUpdate = true;
      l.geo.setDrawRange(0, ni);
      l.line.geometry.attributes.position.needsUpdate = true; l.line.geometry.setDrawRange(0, nl / 3);
    }
    this.v.dirty = true;
  }
  tick() {
    if (this.controls.enableDamping && this.controls.update()) this.v.dirty = true;
    if (this.v.dirty) { this.v.dirty = false; this.v.render(); }
  }
  dispose() { this.controls.dispose(); this.v.dispose(); }
}
