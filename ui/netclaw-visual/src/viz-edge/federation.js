// Federation panel: this Border and its peers. Data panel first (HTML), plus one light three.js scene (Border node + one node per peer).
import * as THREE from 'three';
import { View } from './view.js';

const COL = { up: 0x3fb950, down: 0xdc3c3d, unknown: 0x6e7681 };
import { peerClass } from './data.js';

export class Fed {
  constructor(host, { reduced }) {
    this.v = new View(host, { fov: 45 }); this.reduced = reduced; this.group = new THREE.Group();
    const s = this.v.scene; s.add(new THREE.AmbientLight(0xffffff, 0.8)); const dl = new THREE.DirectionalLight(0xffffff, 0.7); dl.position.set(3, 5, 4); s.add(dl); s.add(this.group);
    this.v.camera.position.set(0, 3.2, 7); this.v.camera.lookAt(0, 0, 0); this.t = 0; this.setPeers([]);
  }
  clear() { while (this.group.children.length) { const o = this.group.children.pop(); if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); } }
  setPeers(peers) {
    this.clear(); this.peers = peers;
    const core = new THREE.Mesh(new THREE.SphereGeometry(0.5, 20, 16), new THREE.MeshStandardMaterial({ color: 0x338ced })); this.group.add(core);
    const n = Math.min(peers.length, 12);
    peers.slice(0, n).forEach((p, i) => {
      const a = (i / Math.max(1, n)) * Math.PI * 2, x = Math.cos(a) * 2.6, z = Math.sin(a) * 2.6, k = peerClass(p);
      const m = new THREE.Mesh(new THREE.SphereGeometry(0.3, 16, 12), new THREE.MeshStandardMaterial({ color: COL[k], emissive: COL[k], emissiveIntensity: k === 'up' ? 0.35 : 0.1 })); m.position.set(x, 0, z); this.group.add(m);
      const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), new THREE.Vector3(x, 0, z)]);
      this.group.add(new THREE.Line(g, new THREE.LineBasicMaterial({ color: COL[k], transparent: true, opacity: k === 'up' ? 0.9 : 0.4 })));
    });
    this.v.dirty = true;
  }
  update(snap) { const peers = (snap && snap.available && snap.peers) || []; const key = peers.map((p) => `${p.identity}:${peerClass(p)}`).join('|'); if (key !== this.key) { this.key = key; this.setPeers(peers); } }
  tick(dt) { if (!this.reduced()) { this.group.rotation.y += dt * 0.25; this.v.dirty = true; } if (this.v.dirty) { this.v.render(); this.v.dirty = false; } }
  dispose() { this.clear(); this.v.dispose(); }
}
