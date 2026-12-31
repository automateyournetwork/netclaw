// NetClaw Edge live telemetry tab. Real switch data only (see /edge/viz/api/*); "no data" + the reason wherever a source is silent.
// Not a single value is simulated, smoothed across a gap or back-filled. The 2D table and sparklines carry every number, so nothing depends on WebGL.
import './style.css';
import './nav.js';
import { peerClass, History, SYSTEM_SERIES, topTalkers, hasErrors, fmtRate, fmtPerSec, fmtPct, fmtMB, fmtInt, shortName, sparkSegments, rampCss, PALETTE, SEVERITY_COLORS, SEVERITY_LABELS } from './data.js';
import { webglAvailable } from './view.js';
import { Layout } from './layout.js';
import { initStpTree } from './stpview.js';
import { initEndpointChain } from './endpointchain.js';
import { portKey } from './extdata.js';
import { ext, startExtPolling, renderExt, renderProto, buildProtoLegend } from './ext.js';
import { FaceOverlay } from './overlay.js';
import { initFaceControls } from './facecontrols.js';
import { initVisuals, onSample as visualsOnSample } from './visuals.js';

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const state = { sample: null, hist: new History(), windowS: 300, paused: false, units: 'bps', selected: null, hover: null, onlyUp: false, config: null,
  reduced: window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches, streamState: 'connecting', lastSampleAt: 0, noGL: false, fed: null };
const views = {};
let fc = null;      // faceplate controls (layers, filters, panel)
const faceExtra = { timeline: null, flips: new Map() };
const reduced = () => state.reduced;

// ---------------------------------------------------------------------------------------------------- network
async function api(path) {
  const r = await fetch(path, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
  if (r.status === 401) { location.href = '/'; throw new Error('signed out'); }
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}
async function loadHistory() {
  const since = 3600;
  const [rx, tx, ...sys] = await Promise.all([
    api(`/edge/viz/api/history?metric=rx_bps&iface=*&since=${since}`), api(`/edge/viz/api/history?metric=tx_bps&iface=*&since=${since}`),
    ...SYSTEM_SERIES.map((m) => api(`/edge/viz/api/history?metric=${m}&since=${since}`))]);
  const s = {}; SYSTEM_SERIES.forEach((m, i) => { s[m] = sys[i].v; });
  state.hist.load(rx.t, rx.series, tx.series, s);
}
let layout = null, fedTimer = 0, overlay = null;
let es = null, retry = 0, reconnect = 0;
function openStream() {
  closeStream();
  if (document.hidden) return;
  es = new EventSource('/edge/viz/api/stream');
  es.addEventListener('open', () => { retry = 0; setStream('live'); });
  es.addEventListener('sample', (e) => { try { onSample(JSON.parse(e.data)); } catch (err) { console.error(err); } });
  es.addEventListener('auth', () => { location.href = '/'; });
  es.addEventListener('end', () => { closeStream(); reconnect = setTimeout(openStream, 500); });
  es.onerror = () => {
    setStream('reconnecting'); // EventSource reconnects by itself; a 401/429 closes it for good, so look at why
    if (es && es.readyState === 2) { closeStream(); retry = Math.min(retry + 1, 6); reconnect = setTimeout(openStream, 2000 * retry); }
  };
}
function closeStream() { clearTimeout(reconnect); if (es) { es.close(); es = null; } }
function setStream(s) { state.streamState = s; chips(); }

// ---------------------------------------------------------------------------------------------------- data in
function onSample(s) {
  state.hist.push(s); state.lastSampleAt = Date.now();
  state.sample = s;
  if (state.paused) { chips(); return; }
  renderAll();
}
function windowS() { return state.windowS; }

// ---------------------------------------------------------------------------------------------------- DOM renderers
function chips() {
  const s = state.sample, src = $('srcchip'), st = $('statchip');
  let t = 'waiting for the first sample', cls = 'chip';
  if (s) {
    const i = s.source.interfaces;
    t = i === 'gnmi' ? 'source: gNMI telemetry (live)' : i === 'restconf' ? 'source: RESTCONF poll every ' + s.interval_s + ' s' : 'no interface data';
    cls = 'chip ' + (i ? 'ok' : 'bad');
  }
  src.textContent = t; src.className = cls;
  const age = state.lastSampleAt ? Math.round((Date.now() - state.lastSampleAt) / 1000) : null;
  st.textContent = state.paused ? 'paused (data still collected)' : state.streamState === 'live' ? (age == null ? 'stream open' : `live · last sample ${age}s ago`) : state.streamState;
  st.className = 'chip ' + (state.paused ? 'warn' : state.streamState === 'live' ? 'ok' : 'warn');
}

function renderAll() {
  const s = state.sample; if (!s) return;
  chips();
  const bad = s.status && !s.status.ok;
  const note = $('notice');
  const msgs = [];
  if (state.noGL) msgs.push('3D views unavailable. The port table and charts remain available.');
  if (bad) msgs.push('No interface data: ' + s.status.error);
  if (s.source.note && !bad) msgs.push(s.source.note);
  note.hidden = !msgs.length; note.textContent = msgs.join(' · ');
  $('meta').textContent = `sample #${s.seq} · ${new Date(s.t * 1000).toLocaleTimeString()} · every ${s.interval_s}s`;
  renderTable(s); renderFlow(s); renderRibbonChips(s); renderEvents(s); renderMem(s); renderSources(s);
  if (views.face) views.face.update(s, state.units);
  if (views.rib) views.rib.update(state.hist, windowS());
  if (views.ev) views.ev.update(state.hist, windowS());
  noteFlips(s);
  if (state.selected) showDetail(state.selected);
  if (overlay) overlay.setNames(s.interfaces.map((i) => i.name));
  if (fc) { fc.refresh(); fc.renderRear(); if (!faceExtra.hashDone) { faceExtra.hashDone = true; fc.applyHash(); } }
  visualsOnSample();
  noteLayout(s);
}

function noteLayout(s) {
  if (!layout) return;
  const tot = s.interfaces.reduce((a, i) => a + Math.round(((i.rates.rx_bps || 0) + (i.rates.tx_bps || 0)) / 1000), 0), v = s.vitals || {};
  layout.note({ ev: JSON.stringify((s.events || {}).rate || null), rib: JSON.stringify([v.cpu, v.memory, v.temperature && v.temperature.max]), mem: JSON.stringify([s.box, s.members]),
    face: String(tot), ports: String(tot), flow: String(tot), fed: JSON.stringify(state.fed),
    proto: JSON.stringify([ext.data.protocols, ext.data.vrf, ext.data.cdp]), hw: JSON.stringify(ext.data.hardware), tok: JSON.stringify((ext.data.tokens || {}).today), nf: JSON.stringify(((ext.data.netflow || {}).summary || {}).flows), qos: JSON.stringify((ext.data.qos || {}).policies), mon: JSON.stringify(((ext.data.monitors || {}).traps || []).length) });
}

// ---- federation panel (polled; the daemon may be absent, which is shown honestly)
async function pollFed() {
  try { state.fed = await api('/edge/viz/api/federation'); } catch (e) { state.fed = { available: false, peers: [], error: 'could not load: ' + e.message }; }
  renderFed(); if (views.fed) views.fed.update(state.fed);
  if (layout && state.sample) noteLayout(state.sample);
}
function renderFed() {
  const f = state.fed, head = $('fedhead'), tb = $('fedtab').tBodies[0]; head.textContent = ''; tb.textContent = '';
  if (!f) { $('fedsrc').textContent = 'loading'; return; }
  if (!f.available) { $('fedsrc').textContent = `no data: ${f.error || f.reason || 'federation unavailable'}`; head.appendChild(el('span', 'mut', 'No federation data.')); return; }
  $('fedsrc').textContent = `${f.peers.length} peer${f.peers.length === 1 ? '' : 's'}`;
  for (const [k, v] of [['Border', f.identity || 'unknown'], ['Certificates', f.cert_mode || 'unknown']]) { const d = el('span'); d.append(el('b', '', k + ' '), v); head.appendChild(d); }
  if (!f.peers.length) { const tr = el('tr'); const td = el('td', 'mut', 'no peers enrolled'); td.colSpan = 8; tr.appendChild(td); tb.appendChild(tr); }
  for (const p of f.peers) {
    const tr = el('tr'), k = peerClass(p), cell = (t, c) => { const d = el('td', c, t == null || t === '' ? '—' : String(t)); tr.appendChild(d); return d; };
    cell(p.display_name || p.identity); cell(p.state);
    const ch = el('td'); ch.appendChild(el('span', 'pill ' + k, k === 'up' ? 'up' : k === 'down' ? 'down' : 'unknown')); if (p.channel_state && k !== 'up') ch.append(' ', p.channel_state); tr.appendChild(ch);
    cell(p.trust_model); cell(p.verify_state);
    const g = cell((p.granted || []).length, 'r'); g.title = (p.granted || []).join(', '); cell(p.in_flight_tasks, 'r');
    cell(k === 'up' ? '' : p.last_cause);
    tb.appendChild(tr);
  }
}

function ifaceByName(n) { return state.sample && state.sample.interfaces.find((i) => i.name === n); }

function spark(name, i0, vmax) {
  const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('class', 'spark'); svg.setAttribute('viewBox', '0 0 110 22'); svg.setAttribute('role', 'img');
  const tot = state.hist.total(name), segs = sparkSegments(state.hist.t, tot, i0, 110, 22, vmax);
  const last = tot.length ? tot[tot.length - 1] : null;
  svg.setAttribute('aria-label', `${name} total traffic over the last ${state.windowS === 300 ? '5 minutes' : 'hour'}, now ${fmtRate(last, state.units)}`);
  for (const d of segs) { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('stroke', PALETTE.blue); svg.appendChild(p); }
  if (!segs.length) { const t = document.createElementNS(NS, 'text'); t.setAttribute('x', '2'); t.setAttribute('y', '15'); t.setAttribute('fill', PALETTE.muted); t.setAttribute('font-size', '10'); t.textContent = 'no data'; svg.appendChild(t); }
  return svg;
}

function renderTable(s) {
  let rows = s.interfaces.map((i) => ({ i, total: (i.rates.rx_bps || 0) + (i.rates.tx_bps || 0) }));
  if (state.onlyUp) rows = rows.filter((r) => r.i.up);
  rows.sort((a, b) => b.total - a.total || a.i.name.localeCompare(b.i.name));
  $('tabn').textContent = `${rows.length} of ${s.interfaces.length} · busiest first`;
  const tb = $("ptab").tBodies[0], keep = $('tabscroll').scrollTop;
  tb.textContent = '';
  const i0 = state.hist.from(windowS());
  let vmax = 0;
  for (const { i } of rows) for (const v of state.hist.total(i.name).slice(i0)) if (v != null && v > vmax) vmax = v;
  for (const { i } of rows) {
    const r = i.rates, tr = el('tr', i.name === state.selected ? 'sel' : ''), cell = (t, c) => { const d = el('td', c, t); tr.appendChild(d); return d; };
    tr.tabIndex = 0; tr.dataset.name = i.name; tr.setAttribute('aria-label', `${i.name}, ${i.up ? 'up' : 'down'}`);
    cell(i.name); cell(i.up ? 'up' : 'down', i.up ? '' : 'down'); cell(i.speed_bps ? fmtRate(i.speed_bps, 'bps') : 'unknown');
    cell(fmtRate(r.rx_bps, state.units), 'r'); cell(fmtRate(r.tx_bps, state.units), 'r');
    const u = cell(r.util_pct == null ? 'no data' : fmtPct(r.util_pct), 'r');
    if (r.util_pct != null) { const b = el('span', 'utilbar'), f = el('i'); f.style.width = Math.min(100, r.util_pct) + '%'; f.style.background = rampCss(r.util_pct / 100); b.appendChild(f); u.appendChild(b); }
    const sp = cell(''); sp.appendChild(spark(i.name, i0, vmax));
    for (const k of ['err_ps', 'disc_ps', 'crc_ps']) { const v = r[k], c = cell(v == null ? 'no data' : (v > 0 ? '⚠ ' : '') + v.toFixed(v >= 10 ? 0 : 2), 'r'); if (v > 0) c.className = 'r flag'; }
    cell(fmtPerSec(r.bcast_pps, 'pkt').replace('/s', ''), 'r'); cell(fmtPerSec(r.mcast_pps, 'pkt').replace('/s', ''), 'r');
    cell(i.note === 'ok' ? '' : i.note);
    tr.addEventListener('click', () => select(i.name)); tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(i.name); } });
    tb.appendChild(tr);
  }
  $('tabscroll').scrollTop = keep; moreHint('tabscroll', 'tabmore');
}

function renderFlow(s) {
  const top = topTalkers(s, 6), box = $('flowlabels'); box.textContent = '';
  for (const i of top) {
    const d = el('div'); d.appendChild(el('b', '', shortName(i.name)));
    d.appendChild(el('span', '', `in ${fmtRate(i.rates.rx_bps, state.units)}`)); d.appendChild(el('span', '', `out ${fmtRate(i.rates.tx_bps, state.units)}`));
    box.appendChild(d);
  }
  if (!top.length) box.appendChild(el('div', 'mut', 'no rates yet (the first sample only sets the baseline)'));
  $('flow').style.height = Math.max(1, top.length) * 60 + 'px';
  if (views.flow) { views.flow.v.resize(); views.flow.update(top); }
}

function renderRibbonChips(s) {
  const v = s.vitals || {}, box = $('ribchips'); box.textContent = '';
  const items = [['CPU 5 s', PALETTE.blue, fmtPct((v.cpu || {})['five-seconds'])], ['CPU 5 min', PALETTE.aqua, fmtPct((v.cpu || {})['five-minutes'])],
    ['Memory', PALETTE.orange, fmtPct((v.memory || {}).used_pct)], ['Hottest sensor', PALETTE.magenta, (v.temperature || {}).max == null ? 'no data' : `${Number(v.temperature.max).toFixed(1)} °C`]];
  for (const [n, c, t] of items) { const sp = el('span'); const sw = el('i'); sw.style.background = c; sp.append(sw, `${n}: ${t}`); box.appendChild(sp); }
  $('ribsrc').textContent = v.reason ? `no data: ${v.reason}` : `${v.source}${v.age_s != null ? `, ${v.age_s}s old` : ''}`;
}

function renderEvents(s) {
  const box = $('evlabels'); box.textContent = '';
  const ev = s.events || {}, rate = ev.rate;
  for (const b of ['crit', 'err', 'warn', 'notice', 'info']) {
    const d = el('div'), dot = el('i'); dot.style.background = SEVERITY_COLORS[b];
    d.append(dot, `${SEVERITY_LABELS[b]}: ${rate ? fmtPerSec(rate[b], 'ev') : 'no data'}`); box.appendChild(d);
  }
  if (!rate) box.title = ev.reason || '';
}

function renderMem(s) {
  const b = s.box || {}, configured = state.config?.budget_mb || b.budget_mb || 1792;
  const hostOnly = b.source?.startsWith('/proc/meminfo');
  const budget = !hostOnly && b.limit_mb > 0 ? Math.min(configured, b.limit_mb) : configured;
  const items = [{ name: 'Container', used: hostOnly ? null : b.used_mb, of: budget, color: PALETTE.blue,
    sub: hostOnly ? 'Only host memory is visible' : (b.source || b.reason || 'no data') },
    { name: 'Edge app', used: b.proc_rss_mb, of: budget, color: PALETTE.aqua, sub: 'RSS' }];
  for (const m of s.members || []) items.push({ name: m.name, used: m.rss_mb, of: budget, color: PALETTE.orange, sub: `${m.mode || '?'} · ${m.state}` });
  const headroom = items[0].used == null ? null : budget - items[0].used;
  $('memsrc').textContent = `budget ${fmtMB(budget)}` + (headroom == null ? ' · usage unknown' :
    headroom < 0 ? ` · ${fmtMB(-headroom)} over budget` : ` · ${fmtMB(headroom)} remaining`);
  const lab = $('tanklabels'); lab.textContent = ''; lab.style.gridTemplateColumns = `repeat(${items.length},minmax(0,1fr))`;
  for (const it of items) {
    const frac = it.used == null ? null : it.used / it.of, d = el('div');
    d.appendChild(el('b', '', it.name)); d.appendChild(el('span', '', it.used == null ? 'no data' : `${fmtMB(it.used)} (${(frac * 100).toFixed(0)}%)`)); d.appendChild(el('div', 'mut', it.sub));
    if (frac != null && frac > 0.85) { d.appendChild(el('span', 'flag', '⚠ near budget')); it.color = PALETTE.critical; }
    lab.appendChild(d); it.frac = frac;
  }
  if (views.tanks) views.tanks.setItems(items);
}

function renderSources(s) {
  const box = $('srcinfo'); box.textContent = '';
  const add = (h, t) => { const d = el('div'); d.append(el('b', '', h), t); box.appendChild(d); };
  const m = (state.config && state.config.interval_s) || s.interval_s;
  add('Interface counters', s.source.interfaces === 'gnmi' ? 'gNMI dial-out feed (live), no RESTCONF request' : s.source.interfaces === 'restconf' ? `RESTCONF, one bulk read of the interface operational model every ${m} s` : 'none right now');
  add('gNMI feed', s.source.telemetry || '');
  add('CPU / memory / temperature', `${(s.vitals || {}).source || ''}${(s.vitals || {}).reason ? ' · no data: ' + s.vitals.reason : ''}`);
  add('Events', 'the Edge event store: syslog and SNMP traps (the poller’s own derived events are excluded)');
  add('Box', `${(s.box || {}).source || 'unreadable'}`);
  add('Switch load', `${s.status.restconf_requests} RESTCONF reads since the sampler started · sampling stops ${Math.round(((state.config && state.config.idle_after_s) || 120) / 60)} min after the last viewer leaves`);
  add('History kept', 'in memory on the box only: 1 h, lost on restart. Gaps are shown as gaps.');
  if (s.status.error) add('Last error', s.status.error);
}

function showDetail(name, hoverOnly) {
  const i = ifaceByName(name), box = $('detail'); if (!i) return;
  const keep = hoverOnly ? null : box.querySelector('.layfacts');
  box.textContent = ''; box.appendChild(el('h3', '', i.name));
  const dl = el('dl'), row = (k, v) => { dl.append(el('dt', '', k), el('dd', '', v)); };
  row('state', i.up ? 'up' : 'down'); row('oper / admin', `${i.oper || '?'} / ${i.admin || '?'}`); row('speed', i.speed_bps ? fmtRate(i.speed_bps, 'bps') : 'unknown');
  const r = i.rates; row('in', fmtRate(r.rx_bps, state.units)); row('out', fmtRate(r.tx_bps, state.units)); row('utilisation', fmtPct(r.util_pct));
  row('errors/s', r.err_ps == null ? 'no data' : r.err_ps.toFixed(3)); row('discards/s', r.disc_ps == null ? 'no data' : r.disc_ps.toFixed(3)); row('CRC/s', r.crc_ps == null ? 'no data' : r.crc_ps.toFixed(3));
  if (i.note && i.note !== 'ok') row('note', i.note);
  for (const [k, v] of Object.entries(i.counters)) row(k, v == null ? 'not reported' : fmtInt(v));
  box.appendChild(dl);
  if (keep) box.appendChild(keep);
}
function select(name) {
  state.selected = name || null;
  if (name) showDetail(name); else { $('detail').textContent = ''; const h = el('h3', '', 'Port details'); $('detail').append(h, el('p', 'mut', 'Hover a tower for its counters; click to pin it here (or click a table row). Keyboard: Tab to the 3D view, arrow keys move between ports, Esc clears.')); }
  document.querySelectorAll('#ptab tbody tr').forEach((r) => r.classList.toggle('sel', r.dataset.name === name));
  if (fc) fc.selected(name || null);
}
// link flips seen live on this page (feeds the "What changed" layer); bounded
let prevUp = null;
function noteFlips(s) {
  const now = s.t || Date.now() / 1000;
  if (prevUp) for (const i of s.interfaces) { const was = prevUp.get(i.name); if (was != null && was !== i.up) { const k = portKey(i.name), a = faceExtra.flips.get(k) || []; a.push({ t: now, up: i.up }); faceExtra.flips.set(k, a.slice(-10)); } }
  prevUp = new Map(s.interfaces.map((i) => [i.name, i.up]));
}
function onTimeline(data) {
  faceExtra.timeline = Array.isArray(data?.entries) ? data.entries : null;
  if (fc) fc.refresh();
}
function faceCtx() {
  const sm = state.sample; if (!sm) return null;
  return { names: sm.interfaces.map((i) => i.name), sample: sm, ext: ext.data, hist: state.hist, windowS: state.windowS, timeline: faceExtra.timeline, flips: faceExtra.flips, now: Date.now() / 1000 };
}

function moreHint(scrollId, hintId) {
  const s = $(scrollId), h = $(hintId); h.hidden = !(s.scrollHeight > s.clientHeight + s.scrollTop + 6);
}

// hover tooltip (3D towers)
function onHover(name, px) {
  const tip = $('tip');
  if (!name) { tip.hidden = true; return; }
  const i = ifaceByName(name); if (!i) return;
  tip.textContent = ''; tip.appendChild(el('b', '', i.name));
  const r = i.rates;
  for (const t of [`${i.up ? 'up' : 'down'}${i.speed_bps ? ' · ' + fmtRate(i.speed_bps, 'bps') : ''}`, `in ${fmtRate(r.rx_bps, state.units)}`, `out ${fmtRate(r.tx_bps, state.units)}`,
    `util ${fmtPct(r.util_pct)}`, `errors ${r.err_ps == null ? 'no data' : r.err_ps.toFixed(2)}/s · discards ${r.disc_ps == null ? 'no data' : r.disc_ps.toFixed(2)}/s · CRC ${r.crc_ps == null ? 'no data' : r.crc_ps.toFixed(2)}/s`,
    `in octets ${fmtInt(i.counters['in-octets'])}`, `out octets ${fmtInt(i.counters['out-octets'])}`]) tip.appendChild(el('span', '', t));
  const lt = fc ? fc.tipLines(name) : []; if (lt.length) { tip.appendChild(el('b', 'laytip', 'This layer')); for (const t of lt.slice(0, 6)) tip.appendChild(el('span', '', t)); }
  tip.hidden = false;
  const w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.min(px[0] + 14, window.innerWidth - w - 8) + 'px'; tip.style.top = Math.min(px[1] + 14, window.innerHeight - h - 8) + 'px';
}

// ---------------------------------------------------------------------------------------------------- 3D
async function init3D() {
  if (!webglAvailable()) { state.noGL = true; for (const id of ['face-fallback', 'rib-fallback']) $(id).hidden = false; $('fed').hidden = true; $('notice').hidden = false; $('notice').textContent = 'WebGL is not available here: the 3D views are off. The table, sparklines and numbers below are complete.'; ['flow', 'ev', 'tanks'].forEach((id) => { $(id).hidden = true; }); return; }
  try {
    const [{ Faceplate }, { Ribbons }, { Flow }, { Pulses, Tanks }, { Fed }] = await Promise.all([import('./faceplate.js'), import('./ribbons.js'), import('./flow.js'), import('./pulses.js'), import('./federation.js')]);
    const opts = { reduced };
    views.face = new Faceplate($('face'), { ...opts, onHover, onPick: select });
    views.rib = new Ribbons($('rib'), opts); views.flow = new Flow($('flow'), opts); views.ev = new Pulses($('ev'), opts); views.tanks = new Tanks($('tanks'), opts); views.fed = new Fed($('fed'), opts);
    for (const v of Object.values(views)) v.v.onLost = () => { $('notice').hidden = false; $('notice').textContent = 'The graphics context was lost; reload to restore the 3D views. The table is unaffected.'; };
  } catch (e) {
    console.error(e); state.noGL = true; $('notice').hidden = false; $('notice').textContent = 'The 3D views could not start on this device; the table has everything.';
    for (const k of Object.keys(views)) { try { views[k].dispose(); } catch { /* ignore */ } delete views[k]; }
  }
}
let raf = 0, last = 0;
function loop(now) {
  raf = 0;
  if (document.hidden) return;                     // nothing is drawn (or scheduled) while the tab is hidden
  if (now - last >= 33) {                          // 30 fps cap
    const dt = Math.min(0.1, (now - last) / 1000); last = now;
    for (const v of Object.values(views)) { if (v.v.visible) v.tick(v === views.face ? now / 1000 : dt); }
  }
  raf = requestAnimationFrame(loop);
}
function startLoop() { if (!state.noGL && !document.hidden && !raf) { last = performance.now(); raf = requestAnimationFrame(loop); } }

// ---- extra panels (hardware, protocols, tokens, monitors) + faceplate overlays
function initExtPanels() {
  buildProtoLegend();
  overlay = new FaceOverlay($('face'), { getFace: () => views.face, list: $('ovlist'), note: $('ovnote') });
  if (views.face) views.face.onRendered = () => overlay.place();
  if (state.sample) overlay.setNames(state.sample.interfaces.map((i) => i.name));
  if (state.noGL || !views.face) { for (const id of ['facebar', 'facetools2']) { const n = $(id); if (n) n.hidden = true; } }
  else {
    fc = initFaceControls({ $, getFace: () => views.face, overlay, getCtx: faceCtx, onSelect: select, getSelected: () => state.selected, reduced });
    fc.attachCanvas();
  }
  ext.listeners.push((id) => {
    renderExt(id); overlay.setData(ext.data); if (fc) { fc.refresh(); if (id === 'hardware' || id === 'physical') fc.renderRear(); }
    if (layout && state.sample) noteLayout(state.sample);
  });
  for (const id of ['protocols', 'hardware', 'tokens', 'monitors', 'netflow', 'qos']) renderExt(id);   // first paint: honest 'waiting' states
  initVisuals({ getSample: () => state.sample, onTimeline });
  initStpTree();
  initEndpointChain();
  startExtPolling();
}

// ---------------------------------------------------------------------------------------------------- wiring
function wire() {
  document.querySelectorAll('input[name=win]').forEach((r) => r.addEventListener('change', () => { state.windowS = +r.value; if (state.sample) renderAll(); }));
  $('pause').addEventListener('click', () => { state.paused = !state.paused; $('pause').textContent = state.paused ? 'Resume' : 'Pause'; $('pause').setAttribute('aria-pressed', String(state.paused)); if (!state.paused) renderAll(); chips(); });
  $('units').addEventListener('change', (e) => { state.units = e.target.value; if (state.sample) renderAll(); });
  $('reduced').checked = state.reduced; $('reduced').addEventListener('change', (e) => { state.reduced = e.target.checked; if (state.sample) renderAll(); });
  $('onlyup').addEventListener('change', (e) => { state.onlyUp = e.target.checked; if (state.sample) renderTable(state.sample); });
  $('tabscroll').addEventListener('scroll', () => moreHint('tabscroll', 'tabmore'));
  document.addEventListener('visibilitychange', async () => {
    if (document.hidden) { closeStream(); return; }          // a hidden tab keeps no stream open: the sampler can idle
    try { await loadHistory(); } catch (e) { console.error(e); }
    openStream(); startLoop(); if (state.sample && !state.paused) renderAll();
  });
  let lastPing = 0;      // a stream does not keep the sign-in alive; real use of the page does
  const ping = () => { const n = Date.now(); if (n - lastPing > 60000) { lastPing = n; api('/edge/viz/api/snapshot?ping=1').catch(() => {}); } };
  ['pointerdown', 'keydown', 'wheel'].forEach((e) => window.addEventListener(e, ping, { passive: true }));
  setInterval(chips, 1000);
  window.addEventListener('resize', () => { if (views.flow) views.flow.v.resize(); });
}

async function boot() {
  wire();
  layout = new Layout($('grid'), [
    { id: 'hero', card: 'c-hero', title: 'Visual overview', size: 'l' }, { id: 'river', card: 'c-river', title: 'NetFlow flow river', size: 'l' }, { id: 'nfv', card: 'c-nfv', title: 'NetFlow talkers, mix and history', size: 'l' },
    { id: 'qosv', card: 'c-qosv', title: 'QoS visuals', size: 'l' }, { id: 'topo', card: 'c-topo', title: 'Topology map', size: 'l' }, { id: 'stp', card: 'c-stp', title: 'Spanning-tree tree', size: 'l' }, { id: 'endpoints', card: 'c-endpoints', title: 'Endpoint chain', size: 'l' }, { id: 'trend', card: 'c-trend', title: 'Trends', size: 'l' },
    { id: 'clock', card: 'c-clock', title: 'Clocks', size: 'm' }, { id: 'health', card: 'c-health', title: 'Health rings', size: 'm' },
    { id: 'face', card: 'c-face', title: 'Switch faceplate', size: 'l' }, { id: 'ports', card: 'c-ports', title: 'Ports', size: 'l' },
    { id: 'rib', card: 'c-rib', title: 'CPU, memory, temperature', size: 'm' }, { id: 'flow', card: 'c-flow', title: 'Busiest ports', size: 'm' },
    { id: 'ev', card: 'c-ev', title: 'Event rate', size: 'm' }, { id: 'mem', card: 'c-mem', title: 'Box memory', size: 'm' },
    { id: 'fed', card: 'c-fed', title: 'Federation', size: 'm' }, { id: 'proto', card: 'c-proto', title: 'Protocol neighbours', size: 'l' },
    { id: 'nf', card: 'c-nf', title: 'NetFlow', size: 'm' }, { id: 'qos', card: 'c-qos', title: 'QoS', size: 'm' }, { id: 'hw', card: 'c-hw', title: 'Hardware', size: 'm' }, { id: 'tok', card: 'c-tok', title: 'Tokenomics', size: 'm' }, { id: 'mon', card: 'c-mon', title: 'Traps and monitors', size: 'l' }, { id: 'src', card: 'c-src', title: 'Data sources', size: 'l' }],
    { onResize: () => { for (const v of Object.values(views)) { try { v.v.resize(); } catch { /* ignore */ } } } });
  await init3D();
  initExtPanels();
  pollFed(); fedTimer = setInterval(() => { if (!document.hidden) pollFed(); }, 10000);
  // The live stream is what the page is waiting for, so open it first; the snapshot and the 13 history calls (slow on a busy box, and
  // the browser only runs six requests at a time) fill in behind it instead of holding the whole page on "connecting".
  openStream(); startLoop();
  try {
    const snap = await api('/edge/viz/api/snapshot');
    state.config = snap.config;
    if (snap.sample && !state.sample) { state.sample = snap.sample; renderAll(); }
    else if (!state.sample) { $('notice').hidden = false; $('notice').textContent = snap.reason || 'waiting for the first sample'; }
  } catch (e) { console.error(e); if (!state.sample) { $('notice').hidden = false; $('notice').textContent = 'Could not load telemetry: ' + e.message; } }
  try { await loadHistory(); if (state.sample && !state.paused) renderAll(); } catch (e) { console.error(e); }
}
boot();
