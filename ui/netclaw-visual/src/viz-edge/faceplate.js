// (a) 3D switch faceplate: one tower pair (rx | tx) per port as ONE InstancedMesh. Height = measured rate (absolute log scale shared by all
// ports), colour = utilisation (sequential ramp), a red pulsing ring = errors / discards / CRC, link down = dim stub.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { View } from './view.js';
import { layoutPorts, rampColor, towerFrac, PALETTE } from './data.js';

const HMAX = 6, TW = 0.36, DIM = [0.1, 0.12, 0.15];

export class Faceplate {
  constructor(host, { onHover, onPick, reduced }) {
    this.v = new View(host, { fov: 38 });
    this.onHover = onHover; this.onPick = onPick; this.reduced = reduced; this.names = []; this.index = new Map(); this.target = null;
    const { scene, camera, canvas } = this.v;
    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const d = new THREE.DirectionalLight(0xffffff, 1.4); d.position.set(-8, 20, 14); scene.add(d);
    this.controls = new OrbitControls(camera, canvas);
    this.controls.enableDamping = !reduced(); this.controls.maxPolarAngle = Math.PI * 0.49; this.controls.minDistance = 6; this.controls.maxDistance = 90;
    this.controls.addEventListener('change', () => { this.v.dirty = true; });
    this.pointer = new THREE.Vector2(); this.ray = new THREE.Raycaster(); this.moved = true; this.hoverId = -1;
    canvas.addEventListener('pointermove', (e) => { const r = canvas.getBoundingClientRect(); this.pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); this.px = [e.clientX, e.clientY]; this.moved = true; });
    canvas.addEventListener('pointerleave', () => { this.pointer.set(9, 9); this.moved = true; });
    let down = null;
    canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
    canvas.addEventListener('pointerup', (e) => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5 && this.hoverId >= 0) this.onPick(this.names[this.hoverId]); down = null; });
    this.layer = null; this.selName = null;
    this.sel = new THREE.Mesh(new THREE.RingGeometry(0.72, 0.9, 40).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide, transparent: true, opacity: 0.95 })); this.sel.visible = false; scene.add(this.sel);
    canvas.setAttribute('aria-label', '3D switch faceplate: towers show each port’s traffic; the table below has the same numbers');
    this.matrix = new THREE.Matrix4();
    this.colour = new THREE.Color();
    this.build([]);
  }
  build(names) {
    const { scene } = this.v;
    for (const o of [this.towers, this.halo, this.plate, this.groupLabels]) { if (o && o.isObject3D) { scene.remove(o); if (o.isInstancedMesh) o.dispose(); o.geometry && o.geometry.dispose(); o.material && o.material.dispose(); } }
    this.names = names; this.index = new Map(names.map((n, i) => [n, i]));
    const { placed, groups } = layoutPorts(names);
    this.pos = new Map(placed.map((p) => [p.name, p]));
    this.groups = groups;
    const n = Math.max(1, names.length);
    this.towers = new THREE.InstancedMesh(new THREE.BoxGeometry(TW, 1, TW), new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.1 }), n * 2);
    this.towers.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.towers.setColorAt(0, new THREE.Color(0x222222));
    this.halo = new THREE.InstancedMesh(new THREE.RingGeometry(0.42, 0.62, 32).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: PALETTE.critical, transparent: true, opacity: 0.95, side: THREE.DoubleSide }), n);
    this.halo.frustumCulled = false;
    let minx = 1e9, maxx = -1e9, minz = 1e9, maxz = -1e9;
    for (const p of placed) { minx = Math.min(minx, p.x); maxx = Math.max(maxx, p.x); minz = Math.min(minz, p.z); maxz = Math.max(maxz, p.z); }
    if (!placed.length) { minx = maxx = minz = maxz = 0; }
    this.box = { cx: (minx + maxx) / 2, cz: (minz + maxz) / 2, w: maxx - minx + 3, d: maxz - minz + 5 };
    this.plate = new THREE.Mesh(new THREE.BoxGeometry(this.box.w, 0.3, this.box.d), new THREE.MeshStandardMaterial({ color: 0x1b222b, roughness: 0.9 }));
    this.plate.position.set(this.box.cx, -0.2, this.box.cz);
    scene.add(this.plate, this.towers, this.halo);
    this.cur = names.map(() => ({ hr: 0.05, ht: 0.05, rc: [0.2, 0.2, 0.2], tc: [0.2, 0.2, 0.2], err: false, up: false, tgt: null }));
    this.resetView();
    this.v.onResize = () => {};
    this.apply(true);
  }
  /** a layer = Map port name -> {rgb:[r,g,b] 0..1, h: 0..1 tower height, dim?}; null = the plain traffic view */
  setLayer(map) { this.layer = map || null; this.needsAnim = true; this.v.dirty = true; if (this.cur) this.apply(this.reduced()); this.v.dirty = true; }
  /** ports hidden by a filter / search: drawn as dark stubs (Set of names, or null) */
  setDim(set) { this.dim = set && set.size ? set : null; this.needsAnim = true; this.v.dirty = true; if (this.cur) this.apply(this.reduced()); this.v.dirty = true; }
  setSelected(name) {
    this.selName = name || null; const p = name && this.pos && this.pos.get(name);
    this.sel.visible = !!p; if (p) this.sel.position.set(p.x, 0.04, p.z); this.v.dirty = true;
  }
  neighbourOf(name, dx, dz) { // keyboard: nearest port in a direction on the layout
    const p = this.pos && this.pos.get(name); if (!p) return null; let best = null, bd = 1e9;
    for (const [n, q] of this.pos) { if (n === name) continue; const ax = (q.x - p.x) * dx + (q.z - p.z) * dz; if (ax <= 0.2) continue; const side = Math.abs((q.x - p.x) * dz) + Math.abs((q.z - p.z) * dx); const d = ax + side * 2.2; if (d < bd) { bd = d; best = n; } }
    return best;
  }
  resetView() { const aspect = this.v.w && this.v.h ? this.v.w / this.v.h : 1.6, dist = Math.max((this.box.w / 2 + 1.2) / (0.417 * Math.min(2.2, aspect)), this.box.d * 1.2, 12); this.v.camera.position.set(this.box.cx, dist * 0.95, this.box.cz + dist * 0.75); this.controls.target.set(this.box.cx, 0, this.box.cz); this.controls.update(); this.v.dirty = true; }
  toPNG(cb) { this.v.render(); this.v.canvas.toBlob(cb, 'image/png'); }
  groupAnchors() { // screen positions for the HTML group labels
    const out = [];
    for (const g of this.groups) {
      const p = new THREE.Vector3(g.x, 0, g.z).project(this.v.camera);
      out.push({ label: g.label, x: (p.x * 0.5 + 0.5) * this.v.w, y: (-p.y * 0.5 + 0.5) * this.v.h, behind: p.z > 1 });
    }
    return out;
  }
  portScreen(name) { // screen position (px, relative to the canvas) of a port, for the HTML overlay chips
    const p = this.pos && this.pos.get(name); if (!p) return null;
    const v = new THREE.Vector3(p.x, 0.6, p.z).project(this.v.camera);
    return { x: (v.x * 0.5 + 0.5) * this.v.w, y: (-v.y * 0.5 + 0.5) * this.v.h, behind: v.z > 1 };
  }
  update(sample, units) {
    if (!sample) return;
    const names = sample.interfaces.map((i) => i.name);
    if (names.join('|') !== this.names.join('|')) this.build(names);
    sample.interfaces.forEach((i, k) => {
      const c = this.cur[k], r = i.rates;
      c.up = i.up;
      const util = r.util_pct == null ? null : r.util_pct / 100;
      const sp = i.speed_bps;
      const ur = r.rx_bps != null && sp ? r.rx_bps / sp : util, ut = r.tx_bps != null && sp ? r.tx_bps / sp : util;
      c.tgt = { hr: i.up ? Math.max(0.04, towerFrac(r.rx_bps)) : 0.04, ht: i.up ? Math.max(0.04, towerFrac(r.tx_bps)) : 0.04, ur, ut,
        nodata: r.rx_bps == null && r.tx_bps == null };
      c.err = [r.err_ps, r.disc_ps, r.crc_ps].some((x) => x != null && x > 0);
    });
    this.apply(this.reduced());
    this.v.dirty = true;
  }
  apply(snap) {
    this.needsAnim = false;
    this.cur.forEach((c, k) => {
      const t0 = c.tgt; if (!t0) return;
      const name = this.names[k], L = this.layer && this.layer.get(name), dm = !!(this.dim && this.dim.has(name));
      const t = dm ? { ...t0, hr: 0.03, ht: 0.03 } : L ? { ...t0, hr: L.h * 0.7, ht: L.h * 0.7 } : t0;
      const k2 = snap ? 1 : 0.25;
      c.hr += (t.hr - c.hr) * k2; c.ht += (t.ht - c.ht) * k2;
      if (Math.abs(t.hr - c.hr) > 0.002 || Math.abs(t.ht - c.ht) > 0.002) this.needsAnim = true;
      c.ring = dm ? false : L ? !!L.flag : c.err;
      if (dm) { c.rc = c.tc = DIM; return; }
      if (L) { c.rc = c.tc = L.rgb; return; }
      c.rc = !c.up ? [0.23, 0.25, 0.28] : t.nodata ? [0.3, 0.32, 0.36] : rampColor(t.ur);
      c.tc = !c.up ? [0.23, 0.25, 0.28] : t.nodata ? [0.3, 0.32, 0.36] : rampColor(t.ut);
    });
    this.write(0);
  }
  write(time) {
    const m = this.matrix, col = this.colour;
    this.names.forEach((name, k) => {
      const pos = this.pos.get(name), c = this.cur[k];
      for (let j = 0; j < 2; j++) {
        const H = Math.max(0.02, (j ? c.ht : c.hr) * HMAX);
        const rgb = j ? c.tc : c.rc;
        m.makeScale(1, H, 1).setPosition(pos.x + (j ? TW : -TW) * 0.55, H / 2, pos.z);
        this.towers.setMatrixAt(k * 2 + j, m);
        this.towers.setColorAt(k * 2 + j, col.setRGB(rgb[0], rgb[1], rgb[2]));
      }
    });
    this.writeHalo(time);
    this.towers.instanceMatrix.needsUpdate = true; if (this.towers.instanceColor) this.towers.instanceColor.needsUpdate = true;
    this.towers.count = this.names.length * 2; this.halo.count = this.names.length;
    this.towers.computeBoundingSphere && this.towers.computeBoundingSphere();
  }
  writeHalo(time) {
    const pulse = this.reduced() ? 1 : 1 + 0.35 * Math.sin(time * 5);
    this.names.forEach((name, k) => {
      const pos = this.pos.get(name), size = this.cur[k].ring ? pulse : 0;
      this.halo.setMatrixAt(k, this.matrix.makeScale(size, size, size).setPosition(pos.x, 0.02, pos.z));
    });
    this.halo.instanceMatrix.needsUpdate = true;
  }
  tick(time) {
    const anyErr = this.cur.some((c) => c.ring);
    if (this.needsAnim) { this.apply(this.reduced()); this.v.dirty = true; }
    else if (anyErr && !this.reduced()) this.writeHalo(time);
    if (this.needsAnim || (anyErr && !this.reduced())) this.v.dirty = true;
    if (this.controls.enableDamping) { if (this.controls.update()) this.v.dirty = true; }
    if (this.moved) {
      this.moved = false;
      this.ray.setFromCamera(this.pointer, this.v.camera);
      const hit = this.names.length ? this.ray.intersectObject(this.towers)[0] : null;
      const id = hit ? Math.floor(hit.instanceId / 2) : -1;
      this.hoverId = id;
      this.v.canvas.style.cursor = id >= 0 ? 'pointer' : 'grab';
      this.onHover(id >= 0 ? this.names[id] : null, this.px);
    }
    if (this.v.dirty) { this.v.dirty = false; this.v.render(); this.onRendered && this.onRendered(); }
    return this.v.dirty;
  }
  dispose() { this.controls.dispose(); this.v.dispose(); }
}
