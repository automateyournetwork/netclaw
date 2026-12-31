import './nexus.css';
import { nexusObservations } from './nexus-observations.js';
import { layersFor } from './nexus-layers.js';
import { Faceplate } from './faceplate.js';
import { Fed } from './federation.js';
import { webglAvailable } from './view.js';
import { fmtRate, fmtPct, fmtSpeed, peerClass } from './data.js';

const $ = (id) => document.getElementById(id);
const observations = nexusObservations();
const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
function el(tag, value, cl) {
  const e = document.createElement(tag);
  if (value != null) e.textContent = String(value);
  if (cl) e.className = cl;
  return e;
}
function line(name, text, style) {
  const x = el('div', null, 'line');
  x.append(el('b', name), el('span', text, style));
  return x;
}
function box(label, value) {
  const x = el('div', null, 'box');
  x.append(el('span', label), el('b', value));
  return x;
}
const clock = (at) => (at ? new Date(at * 1000).toLocaleTimeString() : 'waiting');
let snap,
  face,
  mesh,
  selected,
  layer = 'fabric',
  paused = false,
  all = true,
  pending = false,
  rows = [];
const rate = (v) => (v == null ? '—' : fmtRate(v));
function inspect(name) {
  const r = rows.find((it) => it.name === (name || selected));
  $('inspect').textContent = r
    ? [r.name, r.state, 'In ' + rate(r.rates.rx_bps), 'Out ' + rate(r.rates.tx_bps), r.source].join('   ·   ')
    : 'Pick a port to see its history. Select it again to return to all active ports.';
}
function select(name) {
  selected = selected === name ? null : name;
  if (face?.cur) face.setSelected(selected);
  inspect();
  renderPorts();
  showPaths();
  charts();
}
function portButton(row, tiny = false) {
  const b = el('button', tiny ? row.name.split('/').pop() : row.name, row.up ? 'live' : '');
  b.title = row.name + ' · ' + row.state;
  b.setAttribute('aria-label', b.title);
  b.setAttribute('aria-pressed', String(row.name === selected));
  if (row.name === selected) b.classList.add('selected');
  b.addEventListener('click', () => select(row.name));
  b.addEventListener('pointerenter', () => inspect(row.name));
  b.addEventListener('pointerleave', () => inspect());
  return b;
}
function renderPorts() {
  const map = rows.filter((r) => all || r.up);
  $('port-map').replaceChildren(...map.map((r) => portButton(r, true)));
  const text = $('filter').value.trim().toLowerCase();
  const matches = rows.filter((r) => (!$('up').checked || r.up) && r.name.toLowerCase().includes(text));
  const body = matches.map((r) => {
    const tr = el('tr', null, r.name === selected ? 'selected' : '');
    const first = el('td');
    first.append(portButton(r));
    tr.append(
      first,
      el('td', r.state, r.up ? 'good' : ''),
      el('td', r.source),
      el('td', r.mtu ?? '—'),
      el('td', fmtSpeed(r.speed_bps)),
      el('td', rate(r.rates.rx_bps)),
      el('td', rate(r.rates.tx_bps)),
      el('td', fmtPct(r.rates.util_pct)),
      el('td', r.errors ?? '—', r.errors > 0 ? 'warn' : ''),
    );
    return tr;
  });
  if (!body.length) {
    const tr = el('tr'),
      td = el('td', rows.length ? 'No interfaces match the filter.' : 'No physical port samples yet.');
    td.colSpan = 9;
    tr.append(td);
    body.push(tr);
  }
  $('interfaces').replaceChildren(...body);
}

function plot(id, points, format, maxGap, ceiling) {
  const c = $(id),
    ctx = c.getContext('2d'),
    w = c.clientWidth,
    h = c.clientHeight;
  const scale = Math.min(devicePixelRatio || 1, 2);
  c.width = w * scale;
  c.height = h * scale;
  ctx.scale(scale, scale);
  ctx.font = '11px system-ui';
  ctx.fillStyle = '#91a9bd';
  const valid = points.filter((p) => p.slice(1).some(Number.isFinite));
  if (!valid.length) {
    ctx.fillText('Waiting for measurements…', 18, 40);
    return;
  }
  const top = ceiling || Math.max(1, ...valid.flatMap((p) => p.slice(1).filter(Number.isFinite))) * 1.1;
  const start = points[0][0],
    stop = points.at(-1)[0];
  const x = (at) => 88 + ((w - 110) * (at - start)) / Math.max(1, stop - start),
    y = (v) => 16 + (h - 51) * (1 - v / top);
  for (let i = 0; i <= 4; i++) {
    const value = (i * top) / 4;
    ctx.fillText(format(value), 12, y(value) + 4);
    ctx.fillStyle = '#253847';
    ctx.fillRect(86, y(value), w - 100, 1);
    ctx.fillStyle = '#91a9bd';
  }
  ctx.fillText(clock(start), 85, h - 11);
  if (stop > start && w > 280) ctx.fillText(clock(stop), w - 88, h - 11);
  for (const k of [1, 2]) {
    ctx.strokeStyle = ctx.fillStyle = k === 1 ? '#50dfc1' : '#60aeff';
    ctx.lineWidth = 2;
    let prev;
    for (const p of points) {
      if (!Number.isFinite(p[k])) {
        prev = null;
        continue;
      }
      if (prev && p[0] - prev[0] <= maxGap) {
        ctx.beginPath();
        ctx.moveTo(x(prev[0]), y(prev[k]));
        ctx.lineTo(x(p[0]), y(p[k]));
        ctx.stroke();
      }
      ctx.beginPath();
      ctx.arc(x(p[0]), y(p[k]), 2.1, 0, 2 * Math.PI);
      ctx.fill();
      prev = p;
    }
  }
}
function charts() {
  if (!snap) return;
  $('traffic-title').textContent = selected ? selected + ' traffic' : 'Physical port totals';
  const traffic = snap.measurement.history.map(({ at, ports }) => {
    const group = selected ? [ports[selected]] : Object.values(ports);
    const sum = (k) =>
      group.length && group.every((p) => Number.isFinite(p?.[k]))
        ? group.reduce((acc, p) => acc + p[k], 0)
        : null;
    return [at, sum(0), sum(1)];
  });
  plot('traffic', traffic, rate, 45);
  plot(
    'load',
    snap.history.map((f) => [f.at, f.cpu, f.memory]),
    fmtPct,
    120,
    100,
  );
  const last = traffic.at(-1);
  $('traffic-info').textContent =
    'In ' +
    rate(last?.[1]) +
    ' · Out ' +
    rate(last?.[2]) +
    ' · Last counters ' +
    clock(snap.measurement.last_counters);
  $('load-info').textContent =
    'CPU ' +
    fmtPct(snap.facts.cpu) +
    ' · Memory ' +
    fmtPct(snap.facts.memory) +
    ' · ' +
    snap.history.length +
    ' samples';
}

function warn(text) {
  $('alarm').hidden = !text;
  $('alarm').textContent = text;
}
function render(s) {
  snap = s;
  const { facts, measurement: m, federation: fed } = s;
  rows = m.interfaces;
  const up = rows.filter((r) => r.up);
  const peers = fed?.available ? fed.peers : [];
  $('stamp').textContent =
    'Switch sample ' + clock(s.finished) + ' · ' + s.state + ' · ' + (s.age ?? '—') + 's old';
  $('switch').textContent = s.name || 'Switch';
  $('summary').replaceChildren(
    box('Physical links up', up.length + ' / ' + rows.length),
    box('Last gNMI sample', clock(m.last_state)),
    box('Rate samples', m.rate_state),
    box('VTEPs up', facts.nve?.up ?? '—'),
    box('VNIs up', facts.vni?.up ?? '—'),
    box('Fabric and feed issues', facts.issues),
  );
  const results = s.specialists || [];
  const review = results.filter((r) => r.status === 'warn').length;
  const unknown = results.filter((r) => r.status === 'unknown').length;
  $('specialist-link').textContent = results.length
    ? `Specialists · ${review} review · ${unknown} unknown`
    : 'Specialist results unavailable';
  $('protocols').replaceChildren(
    ...Object.entries({
      ospf: 'OSPF',
      isis: 'IS-IS',
      bgp: 'BGP unicast',
      evpn: 'EVPN peers',
      nve: 'NVE peers',
      vni: 'VXLAN segments',
    }).map(([k, name]) => {
      const entry = facts[k];
      return line(
        name,
        entry ? entry.up + ' / ' + entry.total + ' up' : 'No sample',
        entry?.total && entry.up === entry.total ? 'good' : 'warn',
      );
    }),
  );
  $('feeds').replaceChildren(
    ...Object.entries(s.feeds).map(([k, v]) => {
      const l = line(
        k,
        v.state,
        v.state === 'current' ? 'good' : ['stale', 'error'].includes(v.state) ? 'warn' : '',
      );
      l.title = v.detail || '';
      return l;
    }),
  );
  const connected = peers.filter((p) => peerClass(p) === 'up');
  $('trust').textContent = fed?.available
    ? connected.length + ' / ' + peers.length + ' connected'
    : 'No peer status';
  $('peers').replaceChildren(
    ...(peers.length
      ? peers.map((p) =>
          line(
            p.display_name || p.identity,
            p.channel_state + (p.pinned ? ' · pinned' : ''),
            peerClass(p) === 'up' ? 'good' : 'warn',
          ),
        )
      : [line('Agent links', fed?.available ? 'No consented peers' : 'Status unavailable')]),
  );
  $('rate-note').textContent = m.suspect.length
    ? 'Counter mismatch on ' + m.suspect.length + ' ports. gNMI octets excluded. Using NX-API for rates.'
    : 'Link state uses fresh gNMI when available. Rates use NX-API.';
  if (selected && !rows.some((r) => r.name === selected)) selected = null;
  $('face').hidden = !face || !rows.length;
  $('mesh').hidden = !mesh || !peers.length;
  if (face && rows.length) {
    const first = face.names.length !== rows.length;
    if (first) face.v.resize();
    face.update({ interfaces: rows }, 'bps');
    if (first) {
      face.v.onResize = fitFace;
      fitFace();
    }
    face.setSelected(selected);
  }
  if (mesh) mesh.update(fed);
  renderPorts();
  showPaths();
  renderActivity();
  observations.render(s, select);
  inspect();
  charts();
  warn(
    s.state === 'current'
      ? ''
      : 'Fabric snapshot ' + s.state + '. Check the dashboard for missing or stale evidence.',
  );
}
async function refresh() {
  if (paused || document.hidden || pending) return;
  pending = true;
  try {
    const response = await fetch('/edge/viz/api/snapshot', {
      cache: 'no-store',
      signal: AbortSignal.timeout(8000),
    });
    if (response.status === 401) {
      location.replace('/');
      return;
    }
    if (!response.ok) throw Error();
    const data = await response.json();
    if (!paused) render(data);
  } catch {
    warn('Refresh failed. The last displayed sample may be stale. Retrying automatically.');
  } finally {
    pending = false;
  }
}
$('pause').onclick = () => {
  paused = !paused;
  observations.pause(paused);
  $('pause').setAttribute('aria-pressed', String(paused));
  $('pause').textContent = paused ? 'Resume' : 'Pause';
  if (!paused) refresh();
  else warn('Updates paused. Measurements are frozen at the last sample.');
};
$('ports-toggle').onclick = () => {
  all = !all;
  $('ports-toggle').setAttribute('aria-pressed', String(all));
  $('ports-toggle').textContent = all ? 'All ports' : 'Active only';
  renderPorts();
};
$('filter').oninput = renderPorts;
$('up').onchange = renderPorts;
function fitFace() {
  if (!face?.cur || face.v.w <= 1) return;
  const { w, d, cx, cz } = face.box;
  const dist = Math.max((w / 2 + 2.5) / (0.417 * (face.v.w / face.v.h)), d * 1.4, 9.5);
  face.v.camera.position.set(cx, dist * 0.95, cz + dist * 0.75);
  face.controls.target.set(cx, 0, cz);
  face.controls.update();
  face.v.dirty = true;
}
$('reset').onclick = fitFace;
if (webglAvailable()) {
  try {
    face = new Faceplate($('face'), { onHover: inspect, onPick: select, reduced });
    mesh = new Fed($('mesh'), { reduced });
  } catch {
    face = mesh = null;
  }
}
$('reset').hidden = !face;
$('face').hidden = $('mesh').hidden = true;
let prev = 0;
function tick(now) {
  if (!document.hidden && !paused && now - prev >= (reduced() ? 150 : 32)) {
    if (face?.cur && rows.length) face.tick(now / 1000);
    if (mesh && !$('mesh').hidden) mesh.tick(Math.min(0.1, (now - prev) / 1000));
    prev = now;
  }
  requestAnimationFrame(tick);
}
if (face || mesh) requestAnimationFrame(tick);
window.addEventListener('resize', charts);
document.addEventListener('visibilitychange', refresh);
refresh();
setInterval(refresh, 10000);

function showPaths() {
  if (!snap) return;
  const t = snap.layers?.tables || {};
  const filter = $('tree-filter'),
    last = filter.value;
  const vlans = [...new Set((t.tree || []).map((r) => String(r.vlan)))];
  filter.hidden = layer !== 'stp' || !vlans.length;
  filter.replaceChildren(...vlans.map((id) => new Option('VLAN ' + id, id)));
  if (vlans.includes(last)) filter.value = last;
  const lanes = layersFor(layer, t, snap.name, filter.value);
  const zone = $('path-list');
  zone.replaceChildren();
  $('paths-note').textContent = snap.layers?.trimmed?.length
    ? 'Partial inventory'
    : 'Local observation · ' + clock(snap.finished);
  let located = false;
  for (const lane of lanes) {
    const info = rows.find((r) => r.name === lane.port);
    const item = el('button', null, 'circuit');
    if (lane.active) item.classList.add('valid');
    if (lane.port && lane.port === selected) {
      item.classList.add('chosen');
      located = true;
    }
    const orig = el('span', null, 'end');
    orig.append(el('b', lane.left), el('span', lane.port || 'Unknown port'));
    const far = el('span', null, 'end');
    far.append(el('b', lane.end), el('span', lane.note));
    const edge = el('span', null, 'port-link');
    edge.append(
      el('b', lane.name),
      el(
        'span',
        info ? 'IN ' + rate(info.rates.rx_bps) + ' · OUT ' + rate(info.rates.tx_bps) : 'No matched counters',
      ),
    );
    item.append(orig, edge, far);
    item.disabled = !info;
    item.setAttribute('aria-pressed', String(!!lane.port && lane.port === selected));
    if (info) item.onclick = () => select(lane.port);
    zone.append(item);
  }
  if (!lanes.length)
    zone.append(
      el(
        'p',
        'No current ' +
          { stp: 'spanning-tree roles', hosts: 'local endpoint bindings', fabric: 'discovered neighbors' }[
            layer
          ] +
          ' for this view.',
        'foot',
      ),
    );
  const note = selected && !located ? selected + ' has no observation in this layer. ' : '';
  $('path-info').textContent =
    note +
    (layer === 'stp'
      ? 'One switch’s reported roots and roles. Unseen bridges are omitted.'
      : layer === 'hosts'
        ? 'Local attachments and matching SVIs. Port rates include all traffic on that link.'
        : 'Select a port to link its faceplate, traffic and routing evidence. Discovery alone cannot prove forwarding.');
}
for (const pick of document.querySelectorAll('[data-layer]')) {
  pick.addEventListener('click', () => {
    layer = pick.dataset.layer;
    for (const item of document.querySelectorAll('[data-layer]'))
      item.setAttribute('aria-pressed', String(item === pick));
    showPaths();
  });
}
$('tree-filter').onchange = showPaths;
function renderActivity() {
  const data = snap.layers;
  const list = data?.events || [];
  const max = Math.max(1, ...list.map((r) => r.total));
  const total = list.reduce((a, r) => a + r.total, 0);
  const high = list.reduce((a, r) => a + r.high, 0);
  $('event-counts').replaceChildren(
    ...list.map((r, i) => {
      const tile = el('div', null, 'event-tile');
      const at = clock(r.at);
      tile.title = at + ' · ' + r.total + ' events, ' + r.high + ' error or higher';
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 60');
      svg.setAttribute('preserveAspectRatio', 'none');
      for (const [value, color] of [
        [r.total, '#50dfc1'],
        [r.high, '#ff975e'],
      ]) {
        const rect = document.createElementNS(svg.namespaceURI, 'rect');
        const h = (60 * value) / max;
        for (const [k, v] of Object.entries({ x: 1, y: 60 - h, width: 22, height: h, rx: 1, fill: color }))
          rect.setAttribute(k, String(v));
        svg.append(rect);
      }
      tile.append(el('b', r.total), svg, el('span', i % 3 === 0 ? '-' + (60 - i * 5) + 'm' : ' '));
      return tile;
    }),
  );
  $('event-info').textContent = list.length
    ? (data.limited ? 'Up to the latest 500 events. ' : '') +
      total +
      ' received in the last hour · ' +
      high +
      ' error or higher · five-minute intervals.'
    : 'No event sample';
  const m = data?.runtime || {};
  const fmt = (x) => (Number.isFinite(x) ? x + ' MiB' : 'unknown');
  const budget = $('edge-budget');
  budget.replaceChildren(line('App memory', fmt(m.used_mib) + ' / ' + fmt(m.limit_mib)));
  if (Number.isFinite(m.used_mib) && m.limit_mib > 0) {
    const bar = el('progress');
    bar.max = m.limit_mib;
    bar.value = m.used_mib;
    bar.setAttribute('aria-label', 'Application memory');
    budget.append(bar);
  }
  const classes = data?.tables?.qos || [];
  for (const q of classes.slice(0, 8)) budget.append(line(q.name, 'Group ' + q.group + ' · MTU ' + q.mtu));
  if (!classes.length) budget.append(line('Policy classes', 'No current class data'));
  budget.append(
    el('p', 'Configured class limits. Hardware queue statistics require a measured source.', 'foot'),
  );
}
