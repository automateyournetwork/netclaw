// Faceplate controls (DOM): layer switcher, filter chips + search, legend/notes, per-port side panel (facts, Why?, Ask, Copy), toolbar
// (reset, fullscreen, PNG/SVG export, copy link), rear view, keyboard and deep link. READ-ONLY: nothing here changes the switch.
// Every string that came from the switch is inserted with textContent / setAttribute, never as HTML.
import { LAYERS, LAYER_BY_ID, GROUPS, FILTERS, computeLayer, portFacts, visiblePorts, parseDeepLink, buildDeepLink, factsText, UNKNOWN, css } from './portlayers.js';
import { portKey } from './extdata.js';
import { shortName } from './data.js';

const NS = 'http://www.w3.org/2000/svg';
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const KEY = 'netclaw.edge.viz.face.v1';

export function initFaceControls({ $, getFace, overlay, getCtx, onSelect, getSelected, reduced }) {
  const st = { layer: 'traffic', filters: new Set(), q: '', side: 'front', res: null, vis: null, busy: false, wantPort: null };
  try { const o = JSON.parse(localStorage.getItem(KEY) || 'null'); if (o && LAYER_BY_ID.has(o.layer)) st.layer = o.layer; } catch { /* default layer */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify({ v: 1, layer: st.layer })); } catch { /* memory only */ } };
  const ctxOf = () => getCtx();
  const live = $('facelive');

  // ------------------------------------------------------------------ switcher
  const sw = $('layersw'); sw.textContent = '';
  for (const g of GROUPS) {
    const fs = el('fieldset', 'lgrp'); fs.appendChild(el('legend', '', g));
    for (const l of LAYERS.filter((x) => x.group === g)) {
      const lab = el('label', 'lopt'), r = el('input'); r.type = 'radio'; r.name = 'layer'; r.value = l.id; r.checked = l.id === st.layer;
      r.addEventListener('change', () => { if (r.checked) setLayer(l.id); });
      lab.append(r, el('span', '', l.label)); fs.appendChild(lab);
    }
    sw.appendChild(fs);
  }
  const fl = $('facefilters'); fl.textContent = '';
  for (const [id, label] of FILTERS) {
    const b = el('button', 'fchipbtn', label); b.type = 'button'; b.setAttribute('aria-pressed', 'false'); b.dataset.f = id;
    b.addEventListener('click', () => { const on = !st.filters.has(id); on ? st.filters.add(id) : st.filters.delete(id); b.setAttribute('aria-pressed', String(on)); refresh(); });
    fl.appendChild(b);
  }
  const search = $('facesearch'); search.addEventListener('input', () => { st.q = search.value.slice(0, 40); refresh(); });
  const clear = $('faceclear'); clear.addEventListener('click', () => { st.filters.clear(); st.q = ''; search.value = ''; fl.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', 'false')); refresh(); });

  function setLayer(id) {
    if (!LAYER_BY_ID.has(id)) return; st.layer = id; save();
    sw.querySelectorAll('input').forEach((r) => { r.checked = r.value === id; });
    refresh(); writeHash();
  }

  // ------------------------------------------------------------------ refresh (called after every sample / card update)
  function refresh() {
    const face = getFace(), ctx = ctxOf(); if (!ctx || !ctx.names.length) { renderLegend(null); return; }
    const L = LAYER_BY_ID.get(st.layer);
    st.res = L.compute ? L.compute(ctx) : null;
    st.vis = st.filters.size || st.q ? visiblePorts(ctx, st.filters, st.q) : null;
    if (face) {
      const map = st.res ? new Map(ctx.names.map((n) => { const r = st.res.ports.get(n) || UNKNOWN; return [n, { rgb: r.rgb, h: r.h, flag: r.flag }]; })) : null;
      face.setLayer(map); face.setDim(st.vis ? new Set(ctx.names.filter((n) => !st.vis.has(n))) : null);
    }
    if (overlay) {
      const marks = new Map();
      if (st.res) for (const n of ctx.names) { const r = st.res.ports.get(n); if (r && r.chip && (!st.vis || st.vis.has(n))) marks.set(portKey(n), { text: r.chip, cls: 'lay' + (r.flag ? ' flag' : ''), title: `${n}: ${(r.tip || []).join('; ')}` }); }
      overlay.setNames(ctx.names); overlay.setCustom(st.res ? marks : null);
    }
    renderLegend(L);
    const sel = getSelected(); if (sel) decorate(sel);
    $('facecount').textContent = st.vis ? `${st.vis.size} of ${ctx.names.length} ports match` : '';
    clear.hidden = !st.vis;
  }
  function renderLegend(L) {
    const box = $('laylegend'); box.textContent = '';
    if (!L) return;
    const q = el('p', 'lq'); q.appendChild(el('b', '', L.label + ': ')); q.append(L.question); box.appendChild(q);
    if (!L.compute) { box.appendChild(el('p', 'mut', 'tower height = measured rate (log scale, shared by all ports) · colour = utilisation · red ring = errors/discards/CRC · grey stub = link down · left bar = in, right bar = out')); return; }
    const res = st.res; if (!res) return;
    const lg = el('div', 'laykeys'); lg.setAttribute('role', 'list');
    for (const k of res.legend) { const s = el('span', 'lk'); s.setAttribute('role', 'listitem'); const sq = el('i', 'sq'); sq.style.background = css(k.rgb || UNKNOWN.rgb); s.append(sq); if (k.glyph) s.appendChild(el('b', '', k.glyph)); s.append(' ' + k.label); lg.appendChild(s); }
    const unk = el('span', 'lk'); unk.setAttribute('role', 'listitem'); const u = el('i', 'sq unk'); u.style.background = css(UNKNOWN.rgb); unk.append(u, ' no data for this port'); lg.appendChild(unk);
    box.appendChild(lg);
    box.appendChild(el('p', 'mut', `${res.coverage.have} of ${res.coverage.total} ports described by this source${res.coverage.have === 0 ? ' — nothing to colour yet' : ''}`));
    for (const n of res.notes) if (n) box.appendChild(el('p', 'mut note', n));
  }

  // ------------------------------------------------------------------ tooltip lines for hover (3D) — used by main.js
  function tipLines(name) { const r = st.res && st.res.ports.get(name); return r && !r.unknown ? r.tip || [] : (st.res ? ['no data for this port in this layer'] : []); }
  const layerLabel = () => (LAYER_BY_ID.get(st.layer) || {}).label;

  // ------------------------------------------------------------------ side panel
  function decorate(name) {
    const box = $('detail'), ctx = ctxOf(); if (!ctx) return;
    let wrap = box.querySelector('.layfacts');
    if (wrap && wrap.dataset.port !== name) { wrap.remove(); wrap = null; }
    if (!wrap) {      // built once per selected port, so a Why?/Ask answer is not wiped by the 5-second refresh
      wrap = el('div', 'layfacts'); wrap.dataset.port = name; wrap.appendChild(el('div', 'lf-dyn'));
      const row = el('div', 'faceact'), stat = el('div', 'askstat mut'), out = el('div', 'faceout'); stat.setAttribute('role', 'status'); stat.setAttribute('aria-live', 'polite');
      const mk = (t, fn, title) => { const b = el('button', 'fbtn', t); b.type = 'button'; if (title) b.title = title; b.addEventListener('click', () => fn(b)); row.appendChild(b); return b; };
      mk('Why?', () => whyRun(name, out, stat), 'Explains the card behind this layer in plain words, from the switch’s real values (read-only)');
      mk('Ask NetClaw about this port', (b) => askRun(name, out, stat, b), 'Read-only: NetClaw explains the evidence, it cannot change anything');
      mk('Copy port facts', async (b) => { await copyText(factsText(ctxOf(), name)); b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy port facts'; }, 1800); });
      mk('Copy link', async (b) => { await copyText(location.origin + buildDeepLink(location.pathname, name, st.layer)); b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy link'; }, 1800); }, 'A link that opens this port in this layer');
      mk('Clear', () => onSelect(null));
      wrap.append(row, stat, out); box.appendChild(wrap);
    }
    const dyn = wrap.querySelector('.lf-dyn'); dyn.textContent = '';
    const L = LAYER_BY_ID.get(st.layer);
    if (L.compute) { dyn.appendChild(el('h4', '', `In the “${L.label}” layer`)); const r = st.res && st.res.ports.get(name); const ul = el('ul'); for (const t of (r && !r.unknown ? r.tip : ['no data for this port in this layer'])) ul.appendChild(el('li', '', t)); dyn.appendChild(ul); }
    const det = el('details', 'allay'); det.open = !!wrap.dataset.open; det.addEventListener('toggle', () => { wrap.dataset.open = det.open ? '1' : ''; }); det.appendChild(el('summary', '', 'All layers for this port'));
    const ul = el('ul');
    for (const l of LAYERS) { if (!l.compute) continue; let r; try { r = (l.id === st.layer && st.res ? st.res : l.compute(ctx)).ports.get(name); } catch { r = null; } if (!r || r.unknown) continue; const li = el('li'); li.appendChild(el('b', '', l.label + ': ')); li.append((r.tip || []).join('; ')); ul.appendChild(li); }
    if (!ul.children.length) ul.appendChild(el('li', 'mut', 'no layer has data for this port yet'));
    det.appendChild(ul); dyn.appendChild(det);
  }
  async function copyText(t) {
    try { await navigator.clipboard.writeText(t); } catch { const ta = el('textarea'); ta.value = t; ta.setAttribute('readonly', ''); document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); } catch { /* nothing to do */ } ta.remove(); }
  }
  async function getJson(url, opts) { const r = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' }, ...opts }); if (r.status === 401) { location.href = '/'; throw new Error('signed out'); } return r.json(); }
  async function whyRun(name, out, stat) {
    const L = LAYER_BY_ID.get(st.layer), card = L.card; stat.textContent = 'Reading the evidence…'; out.textContent = '';
    try {
      const d = await getJson('/edge/api/explain?card=' + encodeURIComponent(card));
      stat.textContent = ''; if (!d || d.ok === false) { out.appendChild(el('p', 'mut', (d && d.message) || 'No explanation is available for this layer.')); return; }
      const k = portKey(name), mentions = (t) => String(t).match(/[A-Za-z][A-Za-z-]*\d+(?:\/\d+){1,3}/g)?.some((x) => portKey(x) === k);
      const b = el('div', 'faceans'); b.appendChild(el('b', '', `${d.title || card}: ${d.verdict || ''}`)); if (d.reason) b.appendChild(el('p', '', String(d.reason)));
      const f = (d.findings || []).filter((x) => mentions(x.text) || mentions(x.evidence || '')); const v = (d.values || []).filter((x) => mentions(x.label) || mentions(x.value));
      if (f.length || v.length) { b.appendChild(el('p', 'mut', `Parts of this card that name ${shortName(name)}:`)); const ul = el('ul'); for (const x of f) ul.appendChild(el('li', '', `${x.severity}: ${x.text}${x.evidence ? ' (' + x.evidence + ')' : ''}`)); for (const x of v) ul.appendChild(el('li', '', `${x.label}: ${x.value}`)); b.appendChild(ul); }
      else b.appendChild(el('p', 'mut', `Nothing in this card singles out ${shortName(name)}; the explanation above is for the whole card.`));
      out.appendChild(b);
    } catch (e) { stat.textContent = 'Could not load the explanation: ' + e.message; }
  }
  async function askRun(name, out, stat, btn) {
    if (st.busy) return; st.busy = true; btn.disabled = true; const L = LAYER_BY_ID.get(st.layer); stat.textContent = 'NetClaw is reading the evidence…'; out.textContent = '';
    try {
      let inst = ''; try { inst = (await (await fetch('/api/runtime', { credentials: 'omit' })).json()).installationId || ''; } catch { /* unreachable: the server will say so */ }
      const question = `About port ${shortName(name)} only: ${L.question} Use only the evidence you were given and say plainly when it says nothing about this port.`.slice(0, 500);
      const r = await fetch('/edge/api/explain/ask', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-edge-action': 'explain', 'x-netclaw-installation': inst }, body: JSON.stringify({ card: L.card, question }) });
      if (r.status === 401) { location.href = '/'; return; }
      const d = await r.json().catch(() => null);
      if (d && d.ok) { stat.textContent = ''; const b = el('div', 'faceans'); String(d.answer).split(/\n{2,}/).forEach((t) => { if (t.trim()) b.appendChild(el('p', '', t.trim())); }); b.appendChild(el('p', 'mut', `Answered by NetClaw (model: ${d.model || 'unknown'}), read-only.`)); out.appendChild(b); }
      else stat.textContent = (d && d.message) || 'NetClaw could not be reached right now. The facts above are still current.';
    } catch (e) { stat.textContent = 'NetClaw could not be reached: ' + e.message; }
    finally { st.busy = false; btn.disabled = false; }
  }

  // ------------------------------------------------------------------ selection side effects
  function selected(name) {
    const face = getFace(); if (face) face.setSelected(name);
    if (name) { decorate(name); const c = ctxOf(); const f = c && portFacts(c, name); live.textContent = `${name} selected. ${tipLines(name).join('. ')}${f && f.neighbour ? '. Neighbour ' + f.neighbour : ''}`; } else live.textContent = 'Selection cleared';
    writeHash();
  }
  function writeHash() {
    const sel = getSelected(); const h = buildDeepLink(location.pathname + location.search, sel, st.layer), cur = location.pathname + location.search + location.hash;
    if (h !== cur && (sel || st.layer !== 'traffic' || /port=|layer=/.test(location.hash))) history.replaceState(null, '', h);
  }

  // ------------------------------------------------------------------ toolbar
  const dl = (blob, name) => { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
  const stamp = () => new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-');
  $('face-reset').addEventListener('click', () => { const f = getFace(); if (f) f.resetView(); st.filters.clear(); st.q = ''; search.value = ''; fl.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', 'false')); setLayer('traffic'); onSelect(null); });
  $('face-png').addEventListener('click', () => { const f = getFace(); if (f) f.toPNG((b) => b && dl(b, `faceplate-${st.layer}-${stamp()}.png`)); });
  $('face-svg').addEventListener('click', () => { const s = buildSvg(); if (s) dl(new Blob([s], { type: 'image/svg+xml' }), `faceplate-${st.layer}-${stamp()}.svg`); });
  const fsBtn = $('face-fs'), fsHost = $('face').closest('.face-wrap') || $('face');
  if (!document.fullscreenEnabled) fsBtn.hidden = true;
  fsBtn.addEventListener('click', () => { if (document.fullscreenElement) document.exitFullscreen(); else fsHost.requestFullscreen().catch(() => {}); });
  document.addEventListener('fullscreenchange', () => { const f = getFace(); fsBtn.setAttribute('aria-pressed', String(!!document.fullscreenElement)); if (f) setTimeout(() => { f.v.resize(); f.v.dirty = true; }, 60); });
  $('face-link').addEventListener('click', async (e) => { await copyText(location.origin + buildDeepLink(location.pathname, getSelected(), st.layer)); const b = e.currentTarget; const t = b.textContent; b.textContent = 'Link copied'; setTimeout(() => { b.textContent = t; }, 1800); });

  function buildSvg() {
    const face = getFace(), ctx = ctxOf(); if (!face || !ctx || !face.pos) return null;
    const P = 34, pts = [...face.pos.entries()], xs = pts.map(([, p]) => p.x), zs = pts.map(([, p]) => p.z), x0 = Math.min(...xs), z0 = Math.min(...zs), W = (Math.max(...xs) - x0) * P + 2 * P + 20, legend = st.res ? st.res.legend : [];
    const H = (Math.max(...zs) - z0) * P + 2 * P + 50 + legend.length * 18 + 22;
    const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('xmlns', NS); svg.setAttribute('width', String(Math.round(W))); svg.setAttribute('height', String(Math.round(H))); svg.setAttribute('viewBox', `0 0 ${Math.round(W)} ${Math.round(H)}`);
    const add = (tag, a, t) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(a)) e.setAttribute(k, String(v)); if (t != null) e.textContent = t; svg.appendChild(e); return e; };
    add('rect', { width: W, height: H, fill: '#0d1117' });
    add('text', { x: 12, y: 20, fill: '#e6edf3', 'font-family': 'sans-serif', 'font-size': 14, 'font-weight': 700 }, `NetClaw Edge faceplate — ${layerLabel()} — ${new Date().toISOString().slice(0, 19)}Z`);
    for (const [n, p] of pts) {
      const r = (st.res && st.res.ports.get(n)) || null, dim = st.vis && !st.vis.has(n), x = 12 + (p.x - x0) * P, y = 36 + (p.z - z0) * P;
      const col = dim ? [0.1, 0.12, 0.15] : r ? r.rgb : [0.23, 0.25, 0.28];
      const g = add('rect', { x, y, width: P - 4, height: P - 4, rx: 3, fill: css(col), stroke: r && r.flag && !dim ? '#ff7b7b' : '#30363d', 'stroke-width': r && r.flag ? 2 : 1 });
      const tt = document.createElementNS(NS, 'title'); tt.textContent = `${n}: ${r && !r.unknown ? (r.tip || []).join('; ') : 'no data'}`; g.appendChild(tt);
      add('text', { x: x + (P - 4) / 2, y: y + P - 8, fill: '#c9d1d9', 'font-family': 'sans-serif', 'font-size': 7, 'text-anchor': 'middle' }, shortName(n).replace(/^[A-Za-z]+/, ''));
      if (r && r.chip && !dim) add('text', { x: x + (P - 4) / 2, y: y + 13, fill: '#ffffff', 'font-family': 'sans-serif', 'font-size': 9, 'font-weight': 700, 'text-anchor': 'middle', stroke: '#010409', 'stroke-width': 2, 'paint-order': 'stroke' }, String(r.chip).slice(0, 7));
    }
    let ly = 36 + (Math.max(...zs) - z0) * P + P + 14;
    for (const k of legend) { add('rect', { x: 12, y: ly - 10, width: 12, height: 12, fill: css(k.rgb || UNKNOWN.rgb) }); add('text', { x: 30, y: ly, fill: '#c9d1d9', 'font-family': 'sans-serif', 'font-size': 11 }, `${k.glyph ? k.glyph + ' ' : ''}${k.label}`); ly += 18; }
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(svg);
  }

  // ------------------------------------------------------------------ rear view
  const rear = $('rearview'), stage = $('face');
  document.querySelectorAll('input[name=faceside]').forEach((r) => r.addEventListener('change', () => { if (r.checked) setSide(r.value); }));
  function setSide(v) {
    st.side = v; rear.hidden = v !== 'rear'; stage.hidden = v === 'rear'; $('laylegend').hidden = v === 'rear'; $('layersw').hidden = v === 'rear'; $('facetools2').hidden = v === 'rear'; $('detail').hidden = v === 'rear';
    if (v === 'rear') renderRear(); else { const f = getFace(); if (f) { f.v.resize(); f.v.dirty = true; } }
  }
  function renderRear() {
    rear.textContent = ''; const ctx = ctxOf(), ex = (ctx && ctx.ext) || {}, hw = ex.hardware, ph = ex.physical;
    rear.appendChild(el('p', 'mut', 'The back of the switch as far as the switch reports it. Items the switch does not report are labelled, never drawn as healthy.'));
    const grid = el('div', 'rear');
    const tile = (title, state, lines, cls) => { const t = el('div', 'rtile ' + (cls || '')); t.setAttribute('role', 'group'); t.setAttribute('aria-label', `${title}: ${state}`); t.appendChild(el('b', '', title)); t.appendChild(el('span', 'rs', state)); lines.forEach((l) => t.appendChild(el('span', 'mut', l))); grid.appendChild(t); };
    const lvl = (s) => (/ok|good|ready|present|normal|on\b/i.test(s) && !/not|fail|bad/i.test(s) ? 'ok' : /not present/i.test(s) ? 'dim' : 'bad');
    if (hw && hw.available !== false) {
      for (const p of hw.psus || []) tile(`Power supply ${p.slot}`, p.status, [p.model, p.watts != null ? `${p.watts} W` : ''].filter(Boolean), lvl(p.status));
      if (hw.psu_redundancy) tile('PSU redundancy', String(hw.psu_redundancy).slice(0, 80), [], /^redundant/i.test(String(hw.psu_redundancy)) ? 'ok' : /unknown/i.test(String(hw.psu_redundancy)) ? 'dim' : 'bad');
      for (const f of hw.fans || []) tile(f.name, f.status, [], lvl(f.status));
      for (const t of hw.temps || []) tile(`Temperature: ${t.sensor || 'sensor'}`, t.value != null ? `${t.value} °C` : (t.state || 'no data'), [t.state && t.value != null ? t.state : '', t.yellow != null ? `warn at ${t.yellow} °C` : ''].filter(Boolean), /red|crit|fail/i.test(t.state || '') ? 'bad' : /yellow|warn/i.test(t.state || '') ? 'bad' : 'ok');
      if (!(hw.psus || []).length && !(hw.fans || []).length) tile('Power and fans', 'not reported', ['the switch printed no power/fan rows']);
    } else tile('Power and fans', 'no data', [(hw && hw.error) || 'hardware card not available yet'], 'dim');
    const stack = ph && ph.available !== false ? ph.stack : null;
    if (stack && stack.length) for (const s of stack) tile(`Stack member ${s.num}${s.local ? ' (this)' : ''}`, `${s.role} · ${s.state}`, [`priority ${s.priority}`], s.state === 'Ready' ? 'ok' : 'bad'); else tile('Stack members', 'no data', [(ph && ph.error) || 'stack could not be read'], 'dim');
    for (const sp of (ph && ph.stack_power) || []) tile(`Stack power ${sp.name}`, `${sp.avail_w} W free`, [`${sp.alloc_w} of ${sp.total_w} W allocated`], sp.avail_w > 0 ? 'ok' : 'bad');
    const mg = ctx && ctx.sample && ctx.sample.interfaces.find((i) => /^GigabitEthernet0\/0$/.test(i.name));
    tile('Management port (Gi0/0)', mg ? (mg.up ? 'link up' : 'no link') : 'not on the interface list', [], mg ? (mg.up ? 'ok' : 'dim') : 'dim');
    tile('Console, USB, stack ports', 'not monitored', ['this switch gives no counters or state for them to this view'], 'dim');
    rear.appendChild(grid);
  }

  // ------------------------------------------------------------------ keyboard on the 3D canvas
  const canvasKey = (e) => {
    const f = getFace(), ctx = ctxOf(); if (!f || !ctx || !ctx.names.length) return;
    const dirs = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] };
    if (e.key === 'Escape') { onSelect(null); return; }
    if (!dirs[e.key] && e.key !== 'Home') return;
    e.preventDefault(); const cur = getSelected(); let next;
    if (!cur || e.key === 'Home') next = ctx.names.find((n) => !st.vis || st.vis.has(n)); else { next = f.neighbourOf(cur, ...dirs[e.key]); let guard = 0; while (next && st.vis && !st.vis.has(next) && guard++ < 60) next = f.neighbourOf(next, ...dirs[e.key]); }
    if (next) onSelect(next);
  };
  function attachCanvas() { const c = getFace() && getFace().v.canvas; if (c && !c.dataset.fk) { c.dataset.fk = '1'; c.tabIndex = 0; c.addEventListener('keydown', canvasKey); c.setAttribute('aria-describedby', 'facekeys'); } }

  // ------------------------------------------------------------------ deep link
  function applyHash() {
    const ctx = ctxOf(); const d = parseDeepLink(location.hash, ctx ? ctx.names : []);
    if (d.layer) setLayer(d.layer);
    if (d.port) { onSelect(d.port); $('c-face').scrollIntoView({ block: 'start' }); st.wantPort = null; }
    else if (d.wanted && !ctx) st.wantPort = d.wanted;
  }
  window.addEventListener('hashchange', () => { if (/port=|layer=/.test(location.hash)) applyHash(); });
  if (/port=|layer=/.test(location.hash)) $('c-face').scrollIntoView({ block: 'start' });

  return { refresh, tipLines, selected, applyHash, attachCanvas, getLayer: () => st.layer, setLayer, renderRear: () => { if (st.side === 'rear') renderRear(); } };
}
