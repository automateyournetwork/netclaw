// One WebGL canvas per 3D card. Rendering is skipped while the card is off screen or the tab is hidden; the app loop caps at 30 fps.
import * as THREE from 'three';

export function webglAvailable() {
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    gl?.getExtension('WEBGL_lose_context')?.loseContext();
    return !!gl;
  } catch { return false; }
}

export class View {
  constructor(host, { ortho = false, fov = 40, dprCap = 1.75 } = {}) {
    this.host = host; this.ortho = ortho; this.visible = true; this.dirty = true; this.lost = false;
    this.canvas = document.createElement('canvas');
    this.canvas.setAttribute('role', 'img');
    this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true, powerPreference: 'low-power' });
    host.appendChild(this.canvas);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, dprCap));
    this.renderer.setClearColor(0x000000, 0);
    this.scene = new THREE.Scene();
    this.camera = ortho ? new THREE.OrthographicCamera(-1, 1, 1, -1, -50, 50) : new THREE.PerspectiveCamera(fov, 1, 0.1, 400);
    this.disposables = [];
    this.canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); this.lost = true; this.onLost && this.onLost(); });
    this.canvas.addEventListener('webglcontextrestored', () => { this.lost = false; this.dirty = true; });
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.io = new IntersectionObserver((es) => { this.visible = es[es.length - 1].isIntersecting; if (this.visible) this.dirty = true; });
    this.io.observe(host);
    this.resize();
  }
  track(o) { this.disposables.push(o); return o; }
  resize() {
    const w = Math.max(1, this.host.clientWidth), h = Math.max(1, this.host.clientHeight);
    this.w = w; this.h = h;
    if (this.canvas.width !== Math.floor(w * this.renderer.getPixelRatio()) || this.canvas.height !== Math.floor(h * this.renderer.getPixelRatio())) this.renderer.setSize(w, h, false);
    this.canvas.style.width = '100%'; this.canvas.style.height = '100%';
    if (!this.ortho) { this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); }
    this.onResize && this.onResize(w, h);
    this.dirty = true;
  }
  render() { if (this.visible && !this.lost) this.renderer.render(this.scene, this.camera); }
  dispose() {
    this.ro.disconnect(); this.io.disconnect();
    this.scene.traverse((o) => { if (o.isInstancedMesh) o.dispose(); if (o.geometry) o.geometry.dispose(); if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => m.dispose()); });
    for (const d of this.disposables) d.dispose && d.dispose();
    this.renderer.dispose(); this.renderer.forceContextLoss(); this.canvas.remove();
  }
}
