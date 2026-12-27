// Faceplate LAYERS: pure functions (no DOM, no three.js) that turn the data the page already holds into a colour + height + chip + tooltip per port.
// One layer = one question about the ports ("which are erroring?", "which VLAN?", "who is the neighbour?"). Rules shared by every layer:
//   * REAL DATA ONLY. A port the source did not report is `unknown` (neutral grey, no chip, tooltip says "no data" and why). A missing value is never 0.
//   * Colour is never the only channel: every layer gives a chip (short text/glyph) and tooltip lines, and the legend names each colour.
//   * A source that could not be read is reported in `notes`; `coverage` says how many ports the source actually described.
// Inputs (ctx): { names: [port names on the faceplate], sample, ext: {id -> card dict}, hist: History, windowS, timeline: [entries], flips: Map key -> [{t, up}], now }
import { portKey, stpByPort, neighboursByPort, fmtBytes, fmtDur, KNOWN_NODES } from './extdata.js';
import { rampColor, fmtRate, towerFrac, PALETTE, shortName, parsePort } from './data.js';

const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
const C = { ok: hex('#3fb950'), warn: hex('#d28e05'), bad: hex('#dc3c3d'), blue: hex(PALETTE.blue), orange: hex(PALETTE.orange), aqua: hex(PALETTE.aqua), magenta: hex(PALETTE.magenta),
  violet: hex(PALETTE.violet), grey: hex('#4a525c'), dim: hex('#262c34'), none: hex('#1f3a3a') };
export const UNKNOWN = { rgb: hex('#39414b'), h: 0.06, chip: null, unknown: true };
export const css = (rgb) => `rgb(${rgb.map((v) => Math.round(v * 255)).join(',')})`;
const CAT = [C.blue, C.orange, C.aqua, C.magenta, C.violet, C.warn, hex('#7bc1ff'), hex('#b3d96a')];   // categorical (dataviz skill order)
const heat = (u) => { const x = Math.min(1, Math.max(0, u)); return [0.82 + 0.1 * x, 0.62 - 0.38 * x, 0.12 + 0.05 * x]; };   // amber -> red
const fnum = (v, d = 2) => (v == null || !Number.isFinite(v) ? 'no data' : v >= 100 ? v.toFixed(0) : v.toFixed(d));
const okCard = (d) => d && d.available !== false && !d.error;
const why = (d, what) => `${what}: ${(d && d.error) || 'not available yet'}`;
const lookup = (map, name) => map.get(portKey(name));

function ifaceMap(ctx) { return new Map(((ctx.sample && ctx.sample.interfaces) || []).map((i) => [i.name, i])); }
function factsMap(ctx) { const d = ctx.ext && ctx.ext.portfacts; return okCard(d) ? new Map((d.ports || []).map((p) => [portKey(p.port), p])) : null; }

/** shared result builder */
function result(ctx, fn, { legend = [], notes = [], total } = {}) {
  const ports = new Map(); let have = 0;
  for (const n of ctx.names) { const r = fn(n); if (r && !r.unknown) have++; ports.set(n, r || { ...UNKNOWN, tip: ['no data for this port'] }); }
  return { ports, legend, notes, coverage: { have, total: total == null ? ctx.names.length : total } };
}

// ---------------------------------------------------------------------------------------------------------------- layer definitions
const SPEEDS = [[1e7, '10M', 0.2], [1e8, '100M', 0.3], [1e9, '1G', 0.45], [2.5e9, '2.5G', 0.55], [5e9, '5G', 0.65], [1e10, '10G', 0.78], [2.5e10, '25G', 0.9], [4e10, '40G+', 1]];
/* Port facts carry the negotiated speed as text ('a-1000', '1000', '10G', 'auto'); use it when telemetry gave no speed_bps, so a port with facts is never 'not described'. */
const speedFromFacts = (f) => { const m = f && /(\d+(?:\.\d+)?)\s*([gGmM])?/.exec(String(f.speed || '').replace(/^[as]-/i, '')); if (!m) return null; const v = parseFloat(m[1]), g = m[2] && /g/i.test(m[2]); return g ? v * 1e9 : v * 1e6; };
const speedBucket = (bps) => { for (let k = 0; k < SPEEDS.length; k++) if (bps <= SPEEDS[k][0] * 1.01) return k; return SPEEDS.length - 1; };
const SPEED_COL = [hex('#5b4fc7'), hex('#6f63da'), C.violet, hex('#b3a9ff'), hex('#8fd0ff'), C.blue, C.aqua, hex('#9be8d6')];

function sparkline(vals) {
  const bars = '▁▂▃▄▅▆▇█', v = vals.filter((x) => x != null), max = Math.max(1, ...v);
  return vals.map((x) => (x == null ? '·' : bars[Math.min(7, Math.floor((x / max) * 7.999))])).join('');
}
function histSeries(ctx, name, n = 24) {   // last n history points of rx+tx for a port, null where unknown
  const h = ctx.hist; if (!h || !h.t.length) return null;
  const tot = h.total(name); const from = h.from(ctx.windowS || 300);
  const seg = tot.slice(from); if (!seg.length || seg.every((x) => x == null)) return null;
  const step = Math.max(1, Math.ceil(seg.length / n)), out = [];
  for (let i = 0; i < seg.length; i += step) { const w = seg.slice(i, i + step).filter((x) => x != null); out.push(w.length ? Math.max(...w) : null); }
  return { seg, spark: sparkline(out) };
}

export const LAYERS = [
  { id: 'traffic', group: 'Traffic and health', label: 'Traffic', needs: [], card: 'physical', question: 'How busy is each port right now?' },
  { id: 'trend', group: 'Traffic and health', label: 'Busy over time', needs: ['trends'], card: 'trends', question: 'Which ports were busiest over the chosen time window, and which are higher than usual?',
    compute(ctx) {
      const ifs = ifaceMap(ctx), tr = ctx.ext.trends, flags = new Map();
      if (okCard(tr)) for (const m of tr.metrics || []) { const mm = /^if:(.+):(in|out)_bps$/.exec(m.metric || ''); if (mm && /higher/.test(m.flag || '')) flags.set(portKey(mm[1]), `${mm[2]} ${m.flag}${m.usual != null ? ` (usual about ${fmtRate(m.usual)})` : ''}`); }
      const res = result(ctx, (n) => {
        const i = ifs.get(n), hs = histSeries(ctx, n); if (!i || !hs) return null;
        const peak = Math.max(0, ...hs.seg.filter((x) => x != null)), sp = i.speed_bps, u = sp ? peak / sp : null, hi = flags.get(portKey(n));
        return { rgb: u == null ? C.grey : rampColor(u), h: Math.max(0.05, towerFrac(peak)), chip: hi ? '▲' : (u != null && u >= 0.005 ? `${Math.round(u * 100)}%` : null),
          tip: [`peak in+out ${fmtRate(peak)} over the window${u != null ? ` (${(u * 100).toFixed(1)} % of link speed)` : ''}`, `shape: ${hs.spark}`, ...(hi ? [`▲ ${hi}`] : [])] };
      }, { legend: [{ rgb: rampColor(0.05), label: 'quiet' }, { rgb: rampColor(0.5), label: 'busy' }, { rgb: rampColor(1), label: 'peak at link speed' }, { glyph: '▲', label: 'higher than usual for this hour' }] });
      if (!okCard(tr)) res.notes.push(why(tr, '"higher than usual" flags'));
      res.notes.push('height and colour = the highest in+out rate in the window (the window buttons above); the sparkline text is that window, newest on the right');
      return res;
    } },
  { id: 'errors', group: 'Traffic and health', label: 'Errors / discards', needs: ['physical'], card: 'physical', question: 'Which ports have errors or discards, and are they still growing?',
    compute(ctx) {
      const ifs = ifaceMap(ctx), ph = ctx.ext.physical, boot = new Map(okCard(ph) ? (ph.errors || []).map((e) => [portKey(e.port), e]) : []);
      const res = result(ctx, (n) => {
        const i = ifs.get(n); if (!i) return null; const r = i.rates, now = [r.err_ps, r.disc_ps, r.crc_ps], b = lookup(boot, n);
        if (now.every((x) => x == null) && !b) return { ...UNKNOWN, tip: ['no error rate yet (waiting for a second sample)'] };
        const rate = Math.max(0, ...now.filter((x) => x != null)), tip = [`now: errors ${fnum(r.err_ps, 3)}/s · discards ${fnum(r.disc_ps, 3)}/s · CRC ${fnum(r.crc_ps, 3)}/s`];
        if (b) tip.push(`since boot: CRC ${b.crc} · input errors ${b.input} · output discards ${b.out_discards}${b.growing ? ' · still increasing' : ''}`);
        else if (okCard(ph)) tip.push('since boot: no error counters');
        if (rate > 0 || (b && b.growing)) return { rgb: heat(Math.min(1, Math.log10(1 + rate * 100) / 2.5 + 0.35)), h: Math.min(0.85, 0.3 + Math.log10(1 + rate * 100) / 4), chip: '!', tip, flag: true };
        if (b) return { rgb: C.warn, h: 0.3, chip: '·', tip: [...tip, 'old errors, not growing now'] };
        return { rgb: C.none, h: 0.12, chip: null, tip };
      }, { legend: [{ rgb: C.none, label: 'no errors' }, { rgb: C.warn, label: 'errors since boot, not growing' }, { rgb: heat(0.5), label: 'errors/discards happening now' }, { rgb: heat(1), label: 'many per second' }] });
      if (!okCard(ph)) res.notes.push(why(ph, 'since-boot counters (Cables, optics and power card)'));
      else res.notes.push('the since-boot list holds the 8 worst ports only; a port not in it simply has fewer errors than those');
      return res;
    } },
  { id: 'status', group: 'Traffic and health', label: 'Link status', needs: ['portfacts'], card: 'l2stability', question: 'Which ports are up, down, administratively off or err-disabled?',
    compute(ctx) {
      const ifs = ifaceMap(ctx), pf = factsMap(ctx);
      const res = result(ctx, (n) => {
        const i = ifs.get(n); if (!i) return null; const f = pf && lookup(pf, n), tip = [`oper ${i.oper || '?'} · admin ${i.admin || '?'}`];
        if (f) tip.push(`switch status: ${f.status}`);
        if (f && f.status === 'err-disabled') return { rgb: C.bad, h: 0.7, chip: '✕', tip: [...tip, 'shut down by the switch to protect itself (err-disabled)'], flag: true };
        if (i.up) return { rgb: C.ok, h: 0.5, chip: null, tip: [...tip, 'link up'] };
        if (/down|disabled/.test(String(i.admin || '')) && !/up/.test(String(i.admin || ''))) return { rgb: C.dim, h: 0.1, chip: '⏻', tip: [...tip, 'administratively shut down'] };
        return { rgb: C.grey, h: 0.2, chip: null, tip: [...tip, 'no link (nothing connected or the far end is down)'] };
      }, { legend: [{ rgb: C.ok, label: 'link up' }, { rgb: C.grey, label: 'no link' }, { rgb: C.dim, glyph: '⏻', label: 'admin down' }, { rgb: C.bad, glyph: '✕', label: 'err-disabled' }] });
      if (!pf) res.notes.push(why(ctx.ext.portfacts, 'err-disabled detection'));
      return res;
    } },
  { id: 'speed', group: 'Layer 2', label: 'Speed / duplex', needs: ['portfacts'], card: 'portfacts', question: 'What speed and duplex did each port negotiate, and is any port half duplex or slower than it should be?',
    compute(ctx) {
      const ifs = ifaceMap(ctx), pf = factsMap(ctx);
      const res = result(ctx, (n) => {
        const i0 = ifs.get(n), f = pf && lookup(pf, n); const bps = (i0 && i0.speed_bps) || speedFromFacts(f); if (!bps) return null;
        const i = { ...(i0 || {}), speed_bps: bps, up: i0 ? i0.up : !!(f && /connected/i.test(f.status || '')) }, k = speedBucket(bps), half = f && /half/.test(f.duplex || '');
        const tip = [`speed ${fmtRate(i.speed_bps)}${f ? ` (${f.speed})` : ''}`, f ? `duplex ${f.duplex}${f.type ? ` · ${f.type}` : ''}` : 'duplex: no data'];
        return { rgb: i.up ? SPEED_COL[k] : C.dim, h: i.up ? SPEEDS[k][2] : 0.08, chip: i.up ? `${SPEEDS[k][1]}${half ? ' ½' : ''}` : null, tip: i.up ? tip : [...tip, 'link down: the speed shown is the last known or the maximum'], flag: !!half };
      }, { legend: [...SPEEDS.map((s, k) => ({ rgb: SPEED_COL[k], label: s[1] })), { glyph: '½', label: 'half duplex (a likely cable or setting mismatch)' }] });
      res.notes.push('tile height = link speed; down ports are dim');
      if (!pf) res.notes.push(why(ctx.ext.portfacts, 'duplex'));
      return res;
    } },
  { id: 'vlan', group: 'Layer 2', label: 'VLAN', needs: ['portfacts'], card: 'portfacts', question: 'Which VLAN is each port in, and which ports are trunks?',
    compute(ctx) {
      const pf = factsMap(ctx); if (!pf) return { ports: new Map(), legend: [], notes: [why(ctx.ext.portfacts, 'VLANs')], coverage: { have: 0, total: ctx.names.length } };
      const vl = [...new Set([...pf.values()].filter((p) => p.mode === 'access' && p.vlan != null).map((p) => p.vlan))].sort((a, b) => a - b), col = (v) => { const k = vl.indexOf(v); return k < 0 ? C.grey : k < CAT.length - 1 ? CAT[k] : hex('#8b949e'); };
      const res = result(ctx, (n) => {
        const f = lookup(pf, n); if (!f) return null;
        if (f.mode === 'trunk') return { rgb: C.violet, h: 0.6, chip: `T${f.native != null ? ' ' + f.native : ''}`, tip: ['trunk', `native VLAN ${f.native == null ? 'no data' : f.native}`, 'allowed VLAN list is not read by this view'] };
        if (f.mode === 'routed') return { rgb: hex('#7ea3b8'), h: 0.5, chip: 'R', tip: ['routed port (no VLAN)'] };
        return { rgb: col(f.vlan), h: 0.4, chip: f.vlan == null ? '?' : String(f.vlan), tip: [`access VLAN ${f.vlan == null ? 'no data' : f.vlan}`, `status ${f.status}`] };
      }, { legend: [...vl.slice(0, CAT.length - 1).map((v) => ({ rgb: col(v), label: `VLAN ${v}` })), ...(vl.length > CAT.length - 1 ? [{ rgb: hex('#8b949e'), label: 'other VLANs' }] : []), { rgb: C.violet, glyph: 'T', label: 'trunk (number = native VLAN)' }] });
      res.notes.push('VLAN colours are assigned by VLAN number on this switch, so the same VLAN keeps its colour while the page is open');
      return res;
    } },
  { id: 'macs', group: 'Layer 2', label: 'Learned MACs', needs: ['portfacts'], card: 'portfacts', question: 'How many hosts has the switch learned behind each port?',
    compute(ctx) {
      const pf = factsMap(ctx), max = pf ? Math.max(1, ...[...pf.values()].map((p) => p.macs || 0)) : 1;
      const res = result(ctx, (n) => {
        const f = pf && lookup(pf, n); if (!f || f.macs == null) return null;
        return { rgb: f.macs ? rampColor(Math.log10(1 + f.macs) / Math.log10(1 + max)) : C.none, h: f.macs ? 0.2 + 0.8 * (Math.log10(1 + f.macs) / Math.log10(1 + max)) : 0.08, chip: f.macs ? String(f.macs) : null, tip: [`${f.macs} dynamic MAC address(es) learned`, f.macs > 50 ? 'many hosts behind one port: a downstream switch, hub or access point' : f.macs > 1 ? 'more than one host behind this port' : f.macs ? 'one host' : 'none learned'] };
      }, { legend: [{ rgb: C.none, label: 'none' }, { rgb: rampColor(0.3), label: 'few' }, { rgb: rampColor(1), label: `most (${max})` }] });
      if (!pf) res.notes.push(why(ctx.ext.portfacts, 'MAC table')); else if (pf && ![...pf.values()].some((p) => p.macs != null)) res.notes.push('the MAC table could not be read, so no value is shown (not "none")');
      return res;
    } },
  { id: 'auth', group: 'Layer 2', label: '802.1X / security', needs: ['portfacts'], card: 'l2stability', question: 'Which ports have an authenticated session (802.1X or MAB) or port-security, and which are failing?',
    compute(ctx) {
      const pf = factsMap(ctx), any = pf && [...pf.values()].some((p) => p.auth || p.psec);
      const res = result(ctx, (n) => {
        const f = pf && lookup(pf, n); if (!f || (f.auth === null && f.psec === null)) return null;
        const tip = []; let out = { rgb: C.dim, h: 0.1, chip: null, tip };
        if (f.psec) { tip.push(`port-security: ${f.psec.current}/${f.psec.max} addresses · ${f.psec.violations} violation(s) · action ${f.psec.action}`); out = f.psec.violations ? { rgb: C.bad, h: 0.8, chip: '🔒!', tip, flag: true } : { rgb: C.aqua, h: 0.4, chip: '🔒', tip }; }
        if (f.auth) { const ok = /^auth/.test(f.auth.status) && f.auth.status !== 'unauth'; tip.push(`${f.auth.method} · ${f.auth.domain} · ${f.auth.status}${f.auth.sessions > 1 ? ` · ${f.auth.sessions} sessions` : ''}`);
          if (!out.flag) out = { rgb: ok ? C.ok : f.auth.status === 'unauth' ? C.bad : C.warn, h: 0.5, chip: f.auth.method === 'dot1x' ? '.1X' : f.auth.method.toUpperCase().slice(0, 4), tip, flag: !ok }; }
        if (!tip.length) tip.push('no 802.1X/MAB session and no port-security on this port');
        return out;
      }, { legend: [{ rgb: C.ok, glyph: '.1X', label: 'authenticated session' }, { rgb: C.warn, label: 'session in progress' }, { rgb: C.bad, label: 'unauthorized / port-security violation' }, { rgb: C.aqua, glyph: '🔒', label: 'port-security on, no violations' }, { rgb: C.dim, label: 'nothing configured or no session' }] });
      if (pf && !any) res.notes.push('no 802.1X/MAB session and no port-security were reported: either they are not configured or no host has authenticated');
      if (!pf) res.notes.push(why(ctx.ext.portfacts, '802.1X and port-security'));
      return res;
    } },
  { id: 'stp', group: 'Layer 2', label: 'Spanning tree', needs: ['stp'], card: 'stp', question: 'What role does each port play in spanning tree?',
    compute(ctx) {
      const s = stpByPort(ctx.ext.stp), K = { root: [C.blue, '■ R', 'root port'], designated: [C.aqua, '● D', 'designated'], blocked: [C.bad, '◆✕', 'blocked / inconsistent'], other: [C.grey, '?', 'role not classified'] };
      const res = result(ctx, (n) => { const v = lookup(s.byPort, n); if (!v) return null; const [rgb, chip, label] = K[v.kind] || K.other; return { rgb, h: v.kind === 'blocked' ? 0.8 : 0.45, chip, tip: [label, ...v.detail], flag: v.kind === 'blocked' }; },
        { legend: [{ rgb: C.blue, glyph: '■ R', label: 'root port' }, { rgb: C.aqua, glyph: '● D', label: 'designated' }, { rgb: C.bad, glyph: '◆✕', label: 'blocked / inconsistent' }, { rgb: UNKNOWN.rgb, label: 'role not reported: unknown, not assumed healthy' }], notes: [s.note].filter(Boolean) });
      return res;
    } },
  { id: 'nbr', group: 'Neighbours and paths', label: 'CDP / LLDP', needs: ['cdp', 'protocols'], card: 'cdp', question: 'Which device is plugged into each port?',
    compute(ctx) {
      const n = neighboursByPort(ctx.ext.cdp, ctx.ext.protocols);
      return result(ctx, (p) => { const v = lookup(n.byPort, p); return v ? { rgb: C.aqua, h: 0.55, chip: '▸ ' + (v.names.join(', ').length > 14 ? v.names.join(', ').slice(0, 13) + '…' : v.names.join(', ')), tip: v.items } : null; },
        { legend: [{ rgb: C.aqua, glyph: '▸ name', label: 'CDP/LLDP neighbour' }, { rgb: UNKNOWN.rgb, label: 'none learned (or the source was unreadable, see notes)' }], notes: n.sources });
    } },
  { id: 'uplink', group: 'Neighbours and paths', label: 'Path to the Border', needs: ['protocols', 'portfacts'], card: 'protocols', question: 'Which ports carry the path to the Border and to the other routers?',
    compute(ctx) {
      const pr = ctx.ext.protocols, by = new Map(), pf = factsMap(ctx);
      if (okCard(pr)) for (const [k, p] of Object.entries(pr.protocols || {})) for (const nb of p.neighbours || []) {
        const key = nb.interface && portKey(nb.interface); if (!key) continue; const kn = KNOWN_NODES[nb.address] || KNOWN_NODES[nb.id];
        const cur = by.get(key) || { items: [], border: false, frr: false, up: false }; cur.items.push(`${p.name || k} neighbour ${kn ? kn.label + ' ' : ''}${nb.address || nb.id}: ${nb.state}${nb.uptime_s ? ' for ' + fmtDur(nb.uptime_s) : ''}`);
        cur.border = cur.border || (kn && kn.key === 'border'); cur.frr = cur.frr || (kn && kn.key === 'frr'); cur.up = cur.up || !!nb.up; by.set(key, cur);
      }
      const res = result(ctx, (n) => {
        const key = portKey(n), r = by.get(key), f = pf && lookup(pf, n), pp = parsePort(n), isApp = /^AppGig/i.test(n), up = !!(pf ? f && f.mode === 'trunk' : false) || (pp && pp.slot > 0);
        if (isApp) return { rgb: C.orange, h: 0.9, chip: '→ B', tip: ['the Border container’s own port (AppGigabitEthernet 1/0/1): the path between the switch and the NetClaw Border', ...(r ? r.items : ['no routing neighbour reported on it'])], flag: !!(r && !r.up) };
        if (r) return { rgb: r.up ? C.aqua : C.bad, h: 0.75, chip: r.border ? '→ B' : r.frr ? '→ FRR' : '↗ rtr', tip: r.items, flag: !r.up };
        if (up) return { rgb: C.violet, h: 0.35, chip: '↑', tip: [pp && pp.slot > 0 ? 'uplink module port' : 'trunk port', 'no routing neighbour reported on it'] };
        return { rgb: C.dim, h: 0.1, chip: null, tip: ['an access port: not on a path to the Border'] };
      }, { legend: [{ rgb: C.orange, glyph: '→ B', label: 'the Border container’s port / path to the Border' }, { rgb: C.aqua, glyph: '↗ rtr', label: 'routing neighbour up' }, { rgb: C.bad, label: 'routing neighbour down' }, { rgb: C.violet, glyph: '↑', label: 'uplink or trunk without a routing neighbour' }] });
      if (!okCard(pr)) res.notes.push(why(pr, 'routing neighbours'));
      return res;
    } },
  { id: 'qos', group: 'Hardware and flows', label: 'QoS queue drops', needs: ['qosq'], card: 'qosq', question: 'Which ports are dropping traffic in their hardware queues?',
    compute(ctx) {
      const q = ctx.ext.qosq, by = new Map(okCard(q) ? (q.ports || []).map((p) => [portKey(p.port), p]) : []);
      const res = result(ctx, (n) => {
        const p = lookup(by, n); if (!p) return null; const worst = (p.queues || []).reduce((a, x) => (x.drop_pct > (a ? a.drop_pct : -1) ? x : a), null), pct = worst ? worst.drop_pct : 0;
        const tip = [`${p.total_dropped} bytes dropped of ${p.total_enqueued} enqueued since boot${p.drops_growing ? ' · still growing' : ''}`, ...(p.queues || []).filter((x) => x.dropped).map((x) => `queue ${x.queue}: ${x.dropped} dropped (${x.drop_pct} %)`)];
        return { rgb: pct >= 5 ? C.bad : pct >= 1 ? C.warn : pct > 0 ? hex('#b09a3a') : C.none, h: Math.min(1, 0.15 + pct / 10), chip: pct > 0 ? `Q${worst.queue} ${pct}%` : null, tip: tip.length > 1 ? tip : [...tip, 'no queue drops'], flag: pct >= 1 };
      }, { legend: [{ rgb: C.none, label: 'no drops' }, { rgb: hex('#b09a3a'), label: 'under 1 %' }, { rgb: C.warn, label: '1-5 %' }, { rgb: C.bad, label: 'over 5 %' }, { rgb: UNKNOWN.rgb, label: 'queue statistics not read for this port' }] });
      res.notes.push(okCard(q) ? `the switch's queue counters are read for up to 4 connected ports (${by.size} here); the other ports are unknown, not clean` : why(q, 'queue statistics'));
      return res;
    } },
  { id: 'flows', group: 'Hardware and flows', label: 'NetFlow by port', needs: ['netflow', 'portfacts'], card: 'netflow', question: 'Which ports carry the most NetFlow-measured traffic?',
    compute(ctx) {
      const nf = ctx.ext.netflow, pf = factsMap(ctx), s = okCard(nf) && nf.summary;
      const tab = new Map(); let note = null;
      if (!s || !(Number(s.flows) > 0)) note = !okCard(nf) ? why(nf, 'NetFlow') : 'no flows in the current window (no exporter has sent records yet)';
      else if (!pf) note = why(ctx.ext.portfacts, 'ifIndex-to-port mapping');
      else {
        const idx = new Map([...pf.values()].filter((p) => p.ifindex != null).map((p) => [String(p.ifindex), portKey(p.port)]));
        if (!idx.size) note = 'the switch did not report ifIndex numbers, so NetFlow interface numbers cannot be put on a port';
        for (const [dir, rows] of [['in', s.in_if || []], ['out', s.out_if || []]]) for (const r of rows) { const k = idx.get(String(r.key)); if (!k) continue; const c = tab.get(k) || { in: 0, out: 0 }; c[dir] += Number(r.bytes) || 0; tab.set(k, c); }
      }
      const max = Math.max(1, ...[...tab.values()].map((v) => v.in + v.out));
      const res = result(ctx, (n) => { const v = lookup(tab, n); if (!note && !v) return { rgb: C.dim, h: 0.08, chip: null, tip: ['not among the busiest interfaces in the NetFlow window'] }; if (!v) return null;
        const t = v.in + v.out; return { rgb: rampColor(Math.log10(1 + t) / Math.log10(1 + max)), h: 0.2 + 0.8 * (Math.log10(1 + t) / Math.log10(1 + max)), chip: fmtBytes(t), tip: [`in ${fmtBytes(v.in)} · out ${fmtBytes(v.out)} in the last ${s.window_min || 15} min (flow records, sampled by the exporter)`] }; },
      { legend: [{ rgb: C.dim, label: 'not in the top interfaces' }, { rgb: rampColor(0.3), label: 'some' }, { rgb: rampColor(1), label: 'most' }] });
      if (note) res.notes.push(note); else res.notes.push('only the 8 busiest interfaces (each direction) are kept by the collector; the rest are shown as "not in the top"');
      return res;
    } },
  { id: 'poe', group: 'Hardware and flows', label: 'PoE draw', needs: ['physical'], card: 'physical', question: 'How much power is each port delivering, and is any PoE port faulty?',
    compute(ctx) {
      const ph = ctx.ext.physical, poe = okCard(ph) ? ph.poe : null, by = new Map(poe && poe.supported ? (poe.ports || []).map((p) => [portKey(p.port), p]) : []);
      const notes = !okCard(ph) ? [why(ph, 'PoE')] : !poe ? ['PoE could not be read'] : !poe.supported ? ['this switch reports no PoE (a data-only model or PoE not present), so there is nothing to colour'] : [`budget: ${poe.used_w} W used of ${poe.available_w} W`];
      const res = result(ctx, (n) => {
        if (!poe || !poe.supported) return null; const p = lookup(by, n); if (!p) return { rgb: C.dim, h: 0.06, chip: null, tip: ['not a PoE port'] };
        const bad = ['faulty', 'power-deny', 'fault'].includes(p.oper), w = p.watts || 0, max = p.max_w || 30;
        return { rgb: bad ? C.bad : w > 0 ? rampColor(Math.min(1, w / max)) : C.none, h: bad ? 0.8 : Math.max(0.1, Math.min(1, w / max)), chip: bad ? '⚡!' : w > 0 ? `${w}W` : null, tip: [`${p.oper} · admin ${p.admin} · ${w} W of ${max} W · class ${p.cls}`], flag: bad };
      }, { legend: [{ rgb: C.none, label: 'PoE port, no draw' }, { rgb: rampColor(0.3), label: 'light draw' }, { rgb: rampColor(1), label: 'at the port limit' }, { rgb: C.bad, glyph: '⚡!', label: 'faulty / denied' }, { rgb: C.dim, label: 'not a PoE port' }] });
      res.notes.push(...notes); return res;
    } },
  { id: 'optics', group: 'Hardware and flows', label: 'Optics (light)', needs: ['physical'], card: 'physical', question: 'Are the optics receiving and sending good light, and are they within temperature limits?',
    compute(ctx) {
      const ph = ctx.ext.physical, opt = okCard(ph) ? ph.optics : null, by = new Map();
      if (opt) for (const r of opt.readings || []) { const k = portKey(r.port), c = by.get(k) || { rows: [], level: 'ok' }; c.rows.push(r); if (r.level === 'critical' || (r.level === 'warning' && c.level !== 'critical')) c.level = r.level; by.set(k, c); }
      const notes = !okCard(ph) ? [why(ph, 'optics')] : !opt ? ['optics could not be read'] : !opt.present ? ['no optics (transceivers) are installed on this switch, so there is no light level to show'] : [];
      const res = result(ctx, (n) => {
        if (!opt || !opt.present) return null; const c = lookup(by, n); if (!c) return { rgb: C.dim, h: 0.06, chip: null, tip: ['no optic with readings in this port'] };
        const rx = c.rows.find((r) => /receive/i.test(r.metric));
        return { rgb: c.level === 'critical' ? C.bad : c.level === 'warning' ? C.warn : C.ok, h: c.level === 'ok' ? 0.4 : 0.85, chip: rx && rx.value != null ? `${rx.value}${rx.unit === 'dBm' ? '' : ' ' + rx.unit}` : null,
          tip: c.rows.map((r) => `${r.metric}: ${r.value == null ? 'no data' : r.value + ' ' + r.unit} (alarm ${r.lo_alarm == null ? '?' : r.lo_alarm} to ${r.hi_alarm == null ? '?' : r.hi_alarm}) ${r.level || ''}`), flag: c.level !== 'ok' };
      }, { legend: [{ rgb: C.ok, label: 'light and temperature in range' }, { rgb: C.warn, label: 'near a limit' }, { rgb: C.bad, label: 'out of range' }, { rgb: C.dim, label: 'no optic here' }] });
      res.notes.push(...notes); return res;
    } },
  { id: 'changed', group: 'Hardware and flows', label: 'What changed', needs: [], card: 'l2stability', question: 'Which ports had something happen recently (link flap, events, state flips)?',
    compute(ctx) {
      const hit = new Map(), now = ctx.now || Date.now() / 1000;
      const add = (key, t, text) => { if (!key) return; const a = hit.get(key) || []; a.push({ t, text }); hit.set(key, a); };
      for (const e of ctx.timeline || []) {
        const t = e.t || (e.item && e.item.t), txt = e.type === 'episode' ? e.summary : e.item ? `${e.item.title}${e.item.detail ? ' (' + e.item.detail + ')' : ''}` : ''; if (!t || now - t > 3600 || !txt) continue;
        for (const m of String(txt).matchAll(/\b([A-Za-z][A-Za-z-]*\d+(?:\/\d+){1,3})\b/g)) add(portKey(m[1]), t, txt);
      }
      for (const [k, fl] of ctx.flips || []) for (const f of fl) if (now - f.t <= 3600) add(k, f.t, `link went ${f.up ? 'up' : 'down'} (seen live on this page)`);
      const res = result(ctx, (n) => {
        const a = hit.get(portKey(n)); if (!a) return { rgb: C.dim, h: 0.08, chip: null, tip: ['nothing recorded in the last hour'] };
        a.sort((x, y) => y.t - x.t); const age = now - a[0].t;
        return { rgb: age <= 900 ? C.orange : C.blue, h: age <= 900 ? 0.9 : 0.5, chip: a.length > 1 ? `↻${a.length}` : '↻', tip: a.slice(0, 5).map((x) => `${fmtDur(Math.max(0, now - x.t))} ago: ${x.text}`), flag: age <= 900 };
      }, { legend: [{ rgb: C.orange, glyph: '↻', label: 'changed in the last 15 minutes' }, { rgb: C.blue, label: 'changed 15-60 minutes ago' }, { rgb: C.dim, label: 'quiet for an hour' }] });
      res.notes.push('events come from the Timeline (syslog, findings, changes) that name the port, plus link flips this page saw live; a port that is quiet may simply not have been named');
      if (!ctx.timeline) res.notes.push('the timeline could not be read, so only live flips are shown');
      return res;
    } },
];
export const LAYER_BY_ID = new Map(LAYERS.map((l) => [l.id, l]));
export const GROUPS = [...new Set(LAYERS.map((l) => l.group))];

/** compute one layer (traffic is drawn by the faceplate itself and returns null). */
export function computeLayer(id, ctx) { const l = LAYER_BY_ID.get(id); return l && l.compute ? l.compute(ctx) : null; }

// ---------------------------------------------------------------------------------------------------------------- facts, filters, search
/** One flat record per port used by filters, search, the panel and Copy. Only fields the data really gave; others stay null. */
export function portFacts(ctx, name) {
  const i = ifaceMap(ctx).get(name), pf = factsMap(ctx), f = pf && lookup(pf, name), nb = neighboursByPort(ctx.ext.cdp, ctx.ext.protocols).byPort.get(portKey(name));
  const r = (i && i.rates) || {}, ph = ctx.ext.physical, poe = okCard(ph) && ph.poe && ph.poe.supported ? (ph.poe.ports || []).find((p) => portKey(p.port) === portKey(name)) : null;
  const pp = parsePort(name);
  return { name, short: shortName(name), up: i ? !!i.up : null, speed_bps: i ? i.speed_bps : null, mode: f ? f.mode : null, vlan: f ? f.vlan : null, native: f ? f.native : null,
    errors: [r.err_ps, r.disc_ps, r.crc_ps].some((x) => x != null && x > 0), poe: !!poe, neighbour: nb ? nb.names.join(', ') : null,
    uplink: /^AppGig/i.test(name) || !!(pp && pp.slot > 0) || (f ? f.mode === 'trunk' : false), errdisabled: !!(f && f.status === 'err-disabled') };
}
export const FILTERS = [['up', 'Up', (f) => f.up === true], ['down', 'Down', (f) => f.up === false], ['trunk', 'Trunk', (f) => f.mode === 'trunk'], ['access', 'Access', (f) => f.mode === 'access'],
  ['errors', 'Errors', (f) => f.errors || f.errdisabled], ['poe', 'PoE', (f) => f.poe], ['nbr', 'Has neighbour', (f) => !!f.neighbour], ['uplink', 'Uplinks', (f) => f.uplink]];
/** AND of the active filter chips and the search text. Search matches port name (any spelling), VLAN ("10" or "v10"), neighbour name, "trunk"/"access". */
export function matchPort(f, active, q) {
  for (const [id, , fn] of FILTERS) if (active.has(id) && !fn(f)) return false;
  const s = String(q || '').trim().toLowerCase(); if (!s) return true;
  const hay = [f.name, f.short, f.neighbour, f.mode, f.vlan != null ? `v${f.vlan} vlan${f.vlan} ${f.vlan}` : ''].filter(Boolean).join(' ').toLowerCase();
  const k = portKey(s); return hay.includes(s) || (!!k && portKey(f.name) === k);
}
export function visiblePorts(ctx, active, q) { return new Set(ctx.names.filter((n) => matchPort(portFacts(ctx, n), active, q))); }

// ---------------------------------------------------------------------------------------------------------------- deep link  #port=Gi1/0/5&layer=errors
export function parseDeepLink(hash, names = [], layerIds = LAYERS.map((l) => l.id)) {
  const out = { port: null, layer: null }; const h = String(hash || '').replace(/^#/, ''); if (!h.includes('=')) return out;
  let p; try { p = new URLSearchParams(h); } catch { return out; }
  const layer = p.get('layer'); if (layer && layerIds.includes(layer)) out.layer = layer;
  const port = p.get('port'); if (port && port.length <= 48) { const k = portKey(port); out.port = (k && names.find((n) => portKey(n) === k)) || null; out.wanted = k ? port : null; }
  return out;
}
export function buildDeepLink(base, port, layer) {
  const p = new URLSearchParams(); if (port) p.set('port', shortName(port)); if (layer && layer !== 'traffic') p.set('layer', layer);
  const s = p.toString().replace(/%2F/gi, '/'); return `${base}${s ? '#' + s : ''}`;
}

/** plain text for the Copy button: only the facts the page really holds */
export function factsText(ctx, name, layerIds = LAYERS.map((l) => l.id)) {
  const f = portFacts(ctx, name), L = [`${name}${f.up == null ? '' : f.up ? ' (up)' : ' (down)'}`];
  for (const id of layerIds) { const l = LAYER_BY_ID.get(id); if (!l || !l.compute) continue; const r = l.compute(ctx).ports.get(name); if (!r || r.unknown) continue; L.push(`${l.label}: ${(r.tip || []).join('; ')}`); }
  return L.join('\n');
}
