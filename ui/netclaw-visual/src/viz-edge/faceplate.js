// (a) 3D switch faceplate: one tower pair (rx | tx) per port as ONE InstancedMesh. Height = measured rate (absolute log scale shared by all
// ports), colour = utilisation (sequential ramp), a red pulsing ring = errors / discards / CRC, link down = dim stub.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { View } from './view.js';
import { layoutPorts, rampColor, towerFrac, PALETTE } from './data.js';

const HMAX = 6, TW = 0.36;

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
    canvas.setAttribute('aria-label', '3D switch faceplate: towers show each port’s traffic; the table below has the same numbers');
    this.build([]);
  }
  build(names) {
    const { scene } = this.v;
    for (const o of [this.towers, this.halo, this.plate, this.groupLabels]) { if (o && o.isObject3D) { scene.remove(o); o.geometry && o.geometry.dispose(); o.material && o.material.dispose(); } }
    this.names = names; this.index = new Map(names.map((n, i) => [n, i]));
    const { placed, groups } = layoutPorts(names);
    this.pos = new Map(placed.map((p) => [p.name, p]));
    this.groups = groups;
    const n = Math.max(1, names.length);
    this.towers = new THREE.InstancedMesh(new THREE.BoxGeometry(TW, 1, TW), new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.1 }), n * 2);
    this.towers.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.towers.setColorAt(0, new THREE.Color(0x222222));
    this.halo = new THREE.InstancedMesh(new THREE.RingGeometry(0.42, 0.62, 32).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: PALETTE.critical, transparent: true, opacity: 0.95, side: THREE.DoubleSide }), n);
    let minx = 1e9, maxx = -1e9, minz = 1e9, maxz = -1e9;
    for (const p of placed) { minx = Math.min(minx, p.x); maxx = Math.max(maxx, p.x); minz = Math.min(minz, p.z); maxz = Math.max(maxz, p.z); }
    if (!placed.length) { minx = maxx = minz = maxz = 0; }
    this.box = { cx: (minx + maxx) / 2, cz: (minz + maxz) / 2, w: maxx - minx + 3, d: maxz - minz + 5 };
    this.plate = new THREE.Mesh(new THREE.BoxGeometry(this.box.w, 0.3, this.box.d), new THREE.MeshStandardMaterial({ color: 0x1b222b, roughness: 0.9 }));
    this.plate.position.set(this.box.cx, -0.2, this.box.cz);
    scene.add(this.plate, this.towers, this.halo);
    this.cur = names.map(() => ({ hr: 0.05, ht: 0.05, rc: [0.2, 0.2, 0.2], tc: [0.2, 0.2, 0.2], err: false, up: false, tgt: null }));
    const dist = Math.max(this.box.w * 0.62, this.box.d * 1.2, 12);
    this.v.camera.position.set(this.box.cx, dist * 0.95, this.box.cz + dist * 0.75);
    this.controls.target.set(this.box.cx, 0, this.box.cz); this.controls.update();
    this.v.onResize = () => {};
    this.apply(true);
  }
  groupAnchors() { // screen positions for the HTML group labels
    const out = [];
    for (const g of this.groups) {
      const p = new THREE.Vector3(g.x, 0, g.z).project(this.v.camera);
      out.push({ label: g.label, x: (p.x * 0.5 + 0.5) * this.v.w, y: (-p.y * 0.5 + 0.5) * this.v.h, behind: p.z > 1 });
    }
    return out;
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
    this.cur.forEach((c) => {
      const t = c.tgt; if (!t) return;
      const k = snap ? 1 : 0.25;
      c.hr += (t.hr - c.hr) * k; c.ht += (t.ht - c.ht) * k;
      if (Math.abs(t.hr - c.hr) > 0.002 || Math.abs(t.ht - c.ht) > 0.002) this.needsAnim = true;
      c.rc = !c.up ? [0.23, 0.25, 0.28] : t.nodata ? [0.3, 0.32, 0.36] : rampColor(t.ur);
      c.tc = !c.up ? [0.23, 0.25, 0.28] : t.nodata ? [0.3, 0.32, 0.36] : rampColor(t.ut);
    });
    this.write(0);
  }
  write(time) {
    const m = new THREE.Matrix4(), col = new THREE.Color(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
    this.names.forEach((nme, k) => {
      const pos = this.pos.get(nme), c = this.cur[k];
      for (const [j, h, rgb, dx] of [[0, c.hr, c.rc, -TW * 0.55], [1, c.ht, c.tc, TW * 0.55]]) {
        const H = Math.max(0.02, h * HMAX);
        m.compose(p.set(pos.x + dx, H / 2, pos.z), q, s.set(1, H, 1));
        this.towers.setMatrixAt(k * 2 + j, m); this.towers.setColorAt(k * 2 + j, col.setRGB(rgb[0], rgb[1], rgb[2]));
      }
      const pulse = c.err ? (this.reduced() ? 1 : 1 + 0.35 * Math.sin(time * 5)) : 0;
      m.compose(p.set(pos.x, 0.02, pos.z), q, s.set(pulse, pulse, pulse));
      this.halo.setMatrixAt(k, m);
    });
    this.towers.instanceMatrix.needsUpdate = true; if (this.towers.instanceColor) this.towers.instanceColor.needsUpdate = true;
    this.halo.instanceMatrix.needsUpdate = true;
    this.towers.count = this.names.length * 2; this.halo.count = this.names.length;
    this.towers.computeBoundingSphere && this.towers.computeBoundingSphere();
  }
  tick(time) {
    const anyErr = this.cur.some((c) => c.err);
    if (this.needsAnim) this.apply(false);
    else if (anyErr && !this.reduced()) this.write(time);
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
    if (this.v.dirty) { this.v.dirty = false; this.v.render(); }
    return this.v.dirty;
  }
  dispose() { this.controls.dispose(); this.v.dispose(); }
}
