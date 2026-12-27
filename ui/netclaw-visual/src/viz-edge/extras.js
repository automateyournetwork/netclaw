// Smaller visuals: the timeline ribbon (bottom strip), the clock dial (switch vs Border vs bridge) and the health rings.
import { timelineBeads, placeBeads, parseUtcClock, handAngles, skewWords, skewLevel, healthCounts, worstSeverity, ringSegments, healthSentence } from './vizdata.js';
import { el, sv, tipOn, noData, SEV, SEV_GLYPH, C } from './vizkit.js';

// ---------------------------------------------------------------------------------------------------- timeline ribbon
const WINDOW_S = 3600;
export function renderTimeline(rail, info, tl, err, now = Date.now() / 1000) {
  rail.textContent = ''; info.textContent = '';
  if (err || !tl || tl.ok === false) { info.textContent = `timeline unavailable: ${err || (tl && (tl.message || tl.code)) || 'no data'}`; rail.classList.add('empty'); return; }
  rail.classList.remove('empty');
  const beads = placeBeads(timelineBeads(tl), now - WINDOW_S, now, 1000, 8);
  info.textContent = beads.length ? `${beads.length} change${beads.length === 1 ? '' : 's'} in the last hour` : 'nothing changed in the last hour';
  for (const [i, lab] of [[0, '-60m'], [250, '-45m'], [500, '-30m'], [750, '-15m'], [1000, 'now']]) { const t = el('span', 'tl-tick', lab); t.style.left = `${Math.min(97, Math.max(1, i / 10))}%`; rail.appendChild(t); }
  let prevX = -99, row = 0;
  for (const b of beads) {
    row = b.x - prevX < 12 ? (row + 1) % 3 : 0; prevX = b.x;
    const a = el('a', `bead ${b.severity}${b.episode ? ' ep' : ''}`); a.href = '/edge#timeline';
    a.style.left = `${b.x / 10}%`; a.style.top = `${4 + row * 10}px`;
    const ago = Math.max(0, Math.round((now - b.t) / 60));
    a.appendChild(el('span', 'sr', `${b.severity}: ${b.title}`));
    tipOn(a, [b.title, `${b.severity} \u00b7 ${ago < 1 ? 'just now' : ago + ' min ago'}${b.kind ? ' \u00b7 ' + b.kind : ''}`, b.detail || '', 'click to open the timeline'].filter(Boolean), 'link');
    a.setAttribute('aria-label', `${b.severity}, ${ago} minutes ago: ${b.title}. Opens the timeline.`);
    rail.appendChild(a);
  }
}

// ---------------------------------------------------------------------------------------------------- clock dial
const HAND = { switch: '#56B4E9', border: '#E69F00', bridge: '#CC79A7' };
export class ClockDial {
  constructor(host, text) {
    this.host = host; this.text = text; this.state = null; this.hands = {};
    this.svg = sv('svg', { viewBox: '0 0 200 200', class: 'dial', role: 'img', 'aria-label': 'Clock dial: no data yet' });
    this.svg.appendChild(sv('circle', { cx: 100, cy: 100, r: 92, fill: '#0f141a', stroke: '#3a434d', 'stroke-width': 2 }));
    for (let i = 0; i < 60; i++) { const a = (i / 60) * Math.PI * 2, r1 = i % 5 ? 86 : 80; this.svg.appendChild(sv('line', { x1: 100 + 90 * Math.sin(a), y1: 100 - 90 * Math.cos(a), x2: 100 + r1 * Math.sin(a), y2: 100 - r1 * Math.cos(a), stroke: i % 5 ? '#3a434d' : C.mut, 'stroke-width': i % 5 ? 1 : 2 })); }
    for (const [n, a] of [['12', 0], ['3', 90], ['6', 180], ['9', 270]]) { const r = a / 180 * Math.PI; this.svg.appendChild(sv('text', { x: 100 + 68 * Math.sin(r), y: 100 - 68 * Math.cos(r) + 4, 'text-anchor': 'middle', fill: C.mut, 'font-size': 12 }, n)); }
    this.svg.appendChild(sv('text', { x: 100, y: 128, 'text-anchor': 'middle', fill: C.mut, 'font-size': 9 }, 'UTC'));
    const mk = (id, len, w, col, tail) => { const g = sv('g'); g.appendChild(sv('line', { x1: 100, y1: 100 + tail, x2: 100, y2: 100 - len, stroke: col, 'stroke-width': w, 'stroke-linecap': 'round' })); g.setAttribute('visibility', 'hidden'); this.svg.appendChild(g); this.hands[id] = g; };
    mk('hour', 44, 5, '#8b949e', 8); mk('minute', 64, 3.5, '#8b949e', 8); mk('bridge', 74, 1.5, HAND.bridge, 14); mk('border', 82, 2, HAND.border, 14); mk('switch', 88, 2, HAND.switch, 14);
    this.svg.appendChild(sv('circle', { cx: 100, cy: 100, r: 4, fill: '#e6edf3' }));
    host.appendChild(this.svg);
    this.timer = setInterval(() => { if (!document.hidden) this.tick(); }, 1000);
  }
  set(d, at = Date.now()) {
    this.text.textContent = '';
    if (!d) { noData(this.text, 'waiting for the first read'); this.state = null; this.tick(); return; }
    if (d.available !== true) { noData(this.text, d.error || 'unavailable'); this.state = null; this.tick(); return; }
    const sw = parseUtcClock(d.switch_clock), bo = parseUtcClock(d.border_clock), off = d.bridge && Number.isFinite(Number(d.bridge.offset_s)) ? Number(d.bridge.offset_s) : null;
    this.state = { sw, bo, br: bo != null && off != null ? bo + off * 1000 : null, at };
    const lvl = skewLevel(d.skew_s), rows = [['switch', HAND.switch, `Switch ${d.switch_clock || 'clock unreadable'}`], ['border', HAND.border, `Border ${d.border_clock || 'unknown'}`],
      ['bridge', HAND.bridge, d.bridge ? `Bridge: ${d.bridge.synced ? 'synced' : 'not synced'}${off != null ? `, ${off} s from true time (hand drawn at Border + that offset)` : ', offset unknown'}` : 'Bridge: not running (no hand)']];
    const ul = el('ul', 'clk');
    for (const [id, col, t] of rows) { const li = el('li'), sw = el('i'); sw.style.background = col; li.append(sw, t); ul.appendChild(li); void id; }
    const skew = el('div', 'skew ' + lvl, `${lvl === 'ok' ? '\u2713' : lvl === 'unknown' ? '?' : '!'} ${d.skew_s == null ? 'skew unknown' : `skew ${d.skew_s} s`} \u2014 ${skewWords(d.skew_s)}`);
    this.text.append(skew, ul, el('div', 'mut sm', `NTP: ${d.ntp ? d.ntp.text : 'unknown'}. Hands tick locally from the last read; they are not a live feed.`));
    this.svg.setAttribute('aria-label', `Clock dial in UTC. ${skewWords(d.skew_s)}${d.skew_s == null ? '' : ` (${d.skew_s} seconds)`}. ${d.ntp ? 'NTP ' + d.ntp.text : ''}`);
    this.tick();
  }
  tick() {
    const s = this.state, el0 = s ? Date.now() - s.at : 0, rot = (g, ang) => g.setAttribute('transform', `rotate(${(ang * 180) / Math.PI} 100 100)`);
    const show = (id, ms) => { const g = this.hands[id]; if (ms == null) { g.setAttribute('visibility', 'hidden'); return; } g.setAttribute('visibility', 'visible'); rot(g, handAngles(ms + el0).second); };
    show('switch', s && s.sw); show('border', s && s.bo); show('bridge', s && s.br);
    if (s && s.bo != null) { const a = handAngles(s.bo + el0); this.hands.hour.setAttribute('visibility', 'visible'); this.hands.minute.setAttribute('visibility', 'visible'); rot(this.hands.hour, a.hour); rot(this.hands.minute, a.minute); }
    else { this.hands.hour.setAttribute('visibility', 'hidden'); this.hands.minute.setAttribute('visibility', 'hidden'); }
  }
}

// ---------------------------------------------------------------------------------------------------- health rings
export const HEALTH = [['l2stability', 'Layer 2 stability'], ['controlplane', 'Control plane'], ['physical', 'Physical layer'], ['identity', 'Identity'], ['ioxapp', 'Border container']];
const ORDER = ['critical', 'warning', 'info', 'ok'], CIRC = 2 * Math.PI * 30;
export function healthRing(label, d) {
  const fig = el('figure', 'ring'), cap = el('figcaption');
  const svg = sv('svg', { viewBox: '0 0 80 80', class: 'rsvg', role: 'img' });
  svg.appendChild(sv('circle', { cx: 40, cy: 40, r: 30, fill: 'none', stroke: '#2a3139', 'stroke-width': 9 }));
  let worst = 'unknown', counts = null;
  if (d && d.available !== false) {
    counts = healthCounts(d.findings); worst = worstSeverity(counts);
    for (const sg of ringSegments(counts, ORDER)) {
      const len = (sg.end - sg.start) * CIRC, c = sv('circle', { cx: 40, cy: 40, r: 30, fill: 'none', stroke: SEV[sg.key], 'stroke-width': 9, 'stroke-dasharray': `${Math.max(0, len - 1.2)} ${CIRC - Math.max(0, len - 1.2)}`, 'stroke-dashoffset': -sg.start * CIRC, transform: 'rotate(-90 40 40)' });
      tipOn(c, [`${label}: ${sg.count} ${sg.key} finding${sg.count === 1 ? '' : 's'}`]); svg.appendChild(c);
    }
  }
  svg.appendChild(sv('text', { x: 40, y: 38, 'text-anchor': 'middle', fill: SEV[worst], 'font-size': 18, 'font-weight': 700 }, SEV_GLYPH[worst]));
  svg.appendChild(sv('text', { x: 40, y: 52, 'text-anchor': 'middle', fill: C.mut, 'font-size': 8 }, counts ? (() => { const n = counts.critical + counts.warning + counts.info + counts.ok; return `${n} check${n === 1 ? '' : 's'}`; })() : 'no data'));
  const sentence = healthSentence(d);
  svg.setAttribute('aria-label', `${label}: ${worst}. ${counts ? ORDER.map((k) => `${counts[k]} ${k}`).join(', ') : 'no data'}. ${sentence}`);
  fig.appendChild(svg);
  cap.appendChild(el('b', '', label));
  cap.appendChild(el('span', 'rs ' + worst, counts ? ORDER.filter((k) => counts[k]).map((k) => `${counts[k]} ${k}`).join(' \u00b7 ') || 'nothing reported' : 'no data'));
  cap.appendChild(el('span', 'mut sm', sentence));
  fig.appendChild(cap);
  return fig;
}
export function renderHealth(host, data) {
  host.textContent = '';
  for (const [id, label] of HEALTH) host.appendChild(healthRing(label, data[id] || null));
}
