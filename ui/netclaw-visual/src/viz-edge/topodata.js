// Pure model for the topology map: the existing neighbour graph (protocols, VRFs, CDP, LLDP) plus the Border container on the app port,
// with each link joined to the traffic of the switch port it rides on. No DOM. Missing data is "unknown", never zero.
import { buildGraph, portKey } from './extdata.js';

export const STATE_RANK = { down: 3, unknown: 2, up: 1 };
/** Link width in px from bit/s: log scale so a 10 Gbit/s uplink and a 10 kbit/s management link are both readable. null (no port match) = thin. */
export function edgeWidth(bps) { if (bps == null || !Number.isFinite(bps)) return 2; return 2 + 7 * Math.min(1, Math.log10(1 + Math.max(0, bps)) / 10); }
export function ifaceBps(sample, iface) {
  if (!sample || !iface) return null;
  const k = portKey(iface); if (!k) return null;
  const i = (sample.interfaces || []).find((x) => portKey(x.name) === k); if (!i || !i.rates) return null;
  const rx = i.rates.rx_bps, tx = i.rates.tx_bps;
  return rx == null && tx == null ? null : (rx || 0) + (tx || 0);
}
export function buildTopo(data, sample) {
  const g = buildGraph({ protocols: data.protocols, vrf: data.vrf, cdp: data.cdp });
  const nodes = g.nodes.map((n) => ({ ...n })), edges = g.edges.map((e) => ({ ...e })), status = g.status.slice();
  let present = g.present;
  const io = data.ioxapp;
  if (io && io.available !== false && io.app_id) {
    present = true;
    let b = nodes.find((n) => n.kind === 'border');
    if (!b) { b = { key: 'border-app', label: 'Border', kind: 'border', note: `IOx app ${io.app_id}` }; nodes.push(b); }
    const own = io.own || {}, appIf = (sample && (sample.interfaces || []).find((i) => /^appgig/i.test(i.name))) || null;
    const st = io.status === 'red' ? 'down' : io.status === 'green' || io.status === 'yellow' ? 'up' : 'unknown';
    edges.push({ id: `${b.key}|app|${edges.length}`, a: 'switch', b: b.key, proto: 'app', state: st, detail: `Border container ${io.app_id}: ${io.line || own.state || 'state not reported'}`, timing: own.state || '', iface: appIf ? appIf.name : 'AppGigabitEthernet1/0/1', lane: 0, lanes: 1 });
    status.push({ proto: 'app', label: 'IOx app', state: st, text: io.line || 'state not reported' });
  } else if (io && io.available === false) status.push({ proto: 'app', label: 'IOx app', state: 'unknown', text: `not readable: ${io.error || 'no data'}` });
  const lane = new Map();
  for (const e of edges) { e.lane = lane.get(e.b) || 0; lane.set(e.b, e.lane + 1); }
  for (const e of edges) { e.lanes = lane.get(e.b); e.bps = ifaceBps(sample, e.iface); e.width = edgeWidth(e.bps); }
  return { nodes, edges, status, present };
}
export const PROTO_LABEL = { bgp: 'BGP', ospf: 'OSPF', eigrp: 'EIGRP', isis: 'IS-IS', lldp: 'LLDP', cdp: 'CDP', app: 'app port' };
