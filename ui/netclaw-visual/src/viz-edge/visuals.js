// Wires the visual panels (hero overview, NetFlow river and companions, QoS visuals, topology, trends, clocks, health rings, timeline ribbon)
// to the ext poller. main.js calls initVisuals() once and onSample() for each interface sample; everything else is driven by ext.listeners.
import { ext } from './ext.js';
import { netflowView } from './extdata.js';
import { River } from './river.js';
import { Topo } from './topo.js';
import { renderTalkers, renderDonut, renderSeries, portItems, dscpItems } from './nfviz.js';
import * as Q from './qosviz.js';
import { renderTrends } from './trendviz.js';
import { renderTimeline, ClockDial, renderHealth, HEALTH } from './extras.js';
import { $, noData } from './vizkit.js';

const sigGuard = (host, sig) => { if (!host) return false; if (host.__sig === sig) return false; host.__sig = sig; return true; };
const J = JSON.stringify;
const V = {};   // live instances

export function initVisuals({ getSample, onTimeline }) {
  const data = () => ext.data;
  V.river = $('riverstage') && new River($('riverstage'), { legend: $('riverlegend'), table: $('rivertab') });
  V.heroRiver = $('hero-river') && new River($('hero-river'), { compact: true });
  V.topo = $('topostage') && new Topo($('topostage'), { detail: $('topodetail'), table: $('topotab'), nodeList: $('topolist'), getData: data, getSample });
  V.heroTopo = $('hero-topo') && new Topo($('hero-topo'), { compact: true, getData: data, getSample, onPick: (k) => { if (k) { const c = $('c-topo'); if (c) c.scrollIntoView({ behavior: 'smooth', block: 'start' }); } } });
  V.clock = $('clockstage') && new ClockDial($('clockstage'), $('clocktext'));
  const pol = $('qv-pol'), port = $('qv-port');
  if (pol) pol.addEventListener('change', () => { Q.qstate.polKey = pol.value; renderQosAll(); });
  if (port) port.addEventListener('change', () => { Q.qstate.port = port.value; renderQueuesAll(); });
  const detail = $('detail');       // follow the faceplate's selected port when the queue card read it
  if (detail && typeof MutationObserver !== 'undefined') new MutationObserver(() => { const h = detail.querySelector('h3'); if (h && Q.selectPortByName(h.textContent)) renderQueuesAll(); }).observe(detail, { childList: true, subtree: true, characterData: true });
  renderNetflowAll(); renderQosAll(); renderQueuesAll(); renderTrendsAll(); renderClockAll(); renderHealthAll(); topoAll();
  ext.listeners.push((id) => { try { onExt(id); } catch (e) { console.error(e); } });
  startTimeline(onTimeline);
}
export function onSample() { for (const t of [V.topo, V.heroTopo]) if (t) t.update(); }

function onExt(id) {
  if (id === 'netflow') { Q.qstate.netflow = ext.data.netflow; renderNetflowAll(); renderDscpOnly(); }
  else if (id === 'qos') { Q.feedQos(ext.data.qos); renderQosAll(); }
  else if (id === 'qosq') { Q.feedQosq(ext.data.qosq); renderQueuesAll(); }
  else if (['protocols', 'vrf', 'cdp', 'ioxapp'].includes(id)) { topoAll(); if (id === 'ioxapp') renderHealthAll(); }
  else if (id === 'trends') renderTrendsAll();
  else if (id === 'time') renderClockAll();
  else if (HEALTH.some((h) => h[0] === id)) renderHealthAll();
}
function topoAll() { for (const t of [V.topo, V.heroTopo]) if (t) t.update(); }

// ---------------------------------------------------------------------------------------------------- NetFlow
function renderNetflowAll() {
  const d = ext.data.netflow, v = d ? netflowView(d) : null;
  let title = 'no flows yet', why = '';
  if (!d) { title = 'waiting for the first NetFlow read'; }
  else if (v.state === 'unreadable') { title = 'no NetFlow data'; why = v.note; }
  else if (v.state === 'off') { title = 'NetFlow collector is off'; why = v.note; }
  else if (v.state === 'empty') { title = 'no flows yet'; why = v.note; }
  const summary = v && v.state === 'live' ? d.summary : null;
  for (const r of [V.river, V.heroRiver]) { if (!r) continue; const sig = J([summary, title, why]); if (!sigGuard(r.host, sig)) continue; if (summary) r.setSummary(summary, { title, why }); else r.setEmpty(title, why); }
  const reason = !d ? 'waiting for the first read' : v.state === 'live' ? '' : (why || title);
  const live = v && v.state === 'live';
  const ok = (host, sig, fn) => { if (sigGuard(host, sig)) fn(); };
  ok($('nf-talk'), J([live && d.summary.talkers, reason]), () => renderTalkers($('nf-talk'), live ? d : null, reason));
  ok($('nf-ports'), J([live && d.summary.ports, reason]), () => (live ? renderDonut($('nf-ports'), portItems(d), { title: 'bytes by port', empty: 'no ports in the window' }) : noData($('nf-ports'), reason)));
  ok($('nf-dscp'), J([live && d.summary.dscp, reason]), () => (live ? renderDonut($('nf-dscp'), dscpItems(d), { title: 'bytes by DSCP', empty: 'no DSCP data in the window' }) : noData($('nf-dscp'), reason)));
  ok($('nf-series'), J([d && d.series, reason]), () => renderSeries($('nf-series'), d && d.available === true ? d : null, reason));
  const head = $('rivernote');
  if (head) head.textContent = live ? `${v.exporters.length} exporter${v.exporters.length === 1 ? '' : 's'} \u00b7 ${d.summary.flows} flows \u00b7 ${d.summary.window_min} min window \u00b7 ribbon colour = service class (flow records carry DSCP per class, not per conversation: see the DSCP donut)` : (why || title);
}
function renderDscpOnly() { if ($('qv-dscp')) Q.renderDscp($('qv-dscp')); }

// ---------------------------------------------------------------------------------------------------- QoS
function renderQosAll() {
  const pol = $('qv-pol'), ps = Q.policies();
  if (pol) {
    pol.hidden = ps.length < 2; if (pol.parentElement) pol.parentElement.hidden = ps.length < 2; const cur = Q.currentPolicy();
    const want = ps.map((p) => `${p.interface} ${p.direction} ${p.policy}`);
    if (pol.__want !== want.join('|')) { pol.__want = want.join('|'); pol.textContent = ''; for (const w of want) { const o = document.createElement('option'); o.value = w; o.textContent = w; pol.appendChild(o); } }
    if (cur) pol.value = `${cur.interface} ${cur.direction} ${cur.policy}`;
  }
  if ($('qv-bars')) Q.renderClassBars($('qv-bars'));
  if ($('qv-stack')) Q.renderStack($('qv-stack'));
  if ($('qv-heat')) Q.renderHeat($('qv-heat'));
  if ($('qv-dscp')) Q.renderDscp($('qv-dscp'));
  if ($('qv-uplinks')) Q.renderUplinks($('qv-uplinks'));
  if ($('hero-qbars')) Q.renderClassBars($('hero-qbars'), { compact: true });
  if ($('hero-up')) Q.renderUplinks($('hero-up'));
}
function renderQueuesAll() {
  if ($('qv-queues')) Q.renderQueues($('qv-queues'), { select: $('qv-port') });
  if ($('hero-queues')) Q.renderQueues($('hero-queues'), { compact: true });
}

// ---------------------------------------------------------------------------------------------------- the rest
function renderTrendsAll() { if (sigGuard($('trendbody'), J(ext.data.trends || null))) renderTrends($('trendbody'), ext.data.trends); }
function renderClockAll() { if (V.clock) V.clock.set(ext.data.time || null, ext.at.time || Date.now()); }
function renderHealthAll() { const h = $('healthbody'); if (h && sigGuard(h, J(HEALTH.map(([id]) => ext.data[id] || null)))) renderHealth(h, ext.data); }

let tlTimer = 0;
function startTimeline(onTimeline) {
  let loading = false;
  const rail = $('tlrail'), info = $('tlinfo'); if (!rail || !info) return;
  const load = async () => {
    if (document.hidden || loading) return;
    loading = true;
    try {
      const r = await fetch('/edge/api/timeline?window=1h', { credentials: 'same-origin', headers: { Accept: 'application/json' }, signal: AbortSignal.timeout(30000) });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const data = await r.json();
      onTimeline(data);
      renderTimeline(rail, info, data, null);
    } catch (e) { onTimeline(null); renderTimeline(rail, info, null, e.message); }
    finally { loading = false; }
  };
  info.textContent = 'loading the last hour\u2026';
  setTimeout(load, 1500); tlTimer = setInterval(load, 60000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
  void tlTimer;
}
