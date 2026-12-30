import { River } from './river.js';
import { dscpItems, portItems, renderDonut, renderTalkers } from './nfviz.js';
import { $, el, sv, fmtB, fmtBits, register, unregister } from './vizkit.js';

const clock = (t) => (t ? new Date(t * 1000).toLocaleTimeString() : '—');
const fmt = (x) => (Number.isFinite(x) ? x.toLocaleString() : '—');
const foot = (text) => el('p', 'foot', text);
function row(key, value, cls) {
  const div = el('div', 'line');
  div.append(el('b', null, key), el('span', cls, value));
  return div;
}
function bar(label, value, max, units, child) {
  const line = el('div', 'density');
  const scale = el('progress');
  scale.max = Math.max(1, max);
  scale.value = value;
  scale.setAttribute('aria-label', label);
  line.append(child || el('span', null, label), scale, el('b', null, units));
  return line;
}
function arc(label, value) {
  const box = el('div', 'gauge');
  const svg = sv('svg', { viewBox: '0 0 120 88', 'aria-hidden': true });
  const track = {
    d: 'M 16 76 A 49 49 0 1 1 104 76',
    fill: 'none',
    'stroke-width': 9,
    'stroke-linecap': 'round',
    pathLength: 100,
  };
  svg.append(sv('path', { ...track, stroke: '#263b4e' }));
  if (Number.isFinite(value))
    svg.append(
      sv('path', {
        ...track,
        stroke: value >= 90 ? '#ff975e' : '#50dfc1',
        'stroke-dasharray': Math.min(value, 100) + ' 100',
      }),
    );
  svg.append(
    sv(
      'text',
      { x: '60', y: '63', 'text-anchor': 'middle', fill: '#edf7ff', 'font-size': 19 },
      Number.isFinite(value) ? Math.round(value) + '%' : '—',
    ),
  );
  box.append(svg, el('b', null, label));
  return box;
}
function operational(s, select) {
  const { layers: l, facts: f, measurement: m } = s;
  const tables = l.tables || {};
  const sensors = l.sensors || {};
  const sorted = m.interfaces
    .filter((r) => r.up && Number.isFinite(r.rates.rx_bps) && Number.isFinite(r.rates.tx_bps))
    .map((r) => ({ name: r.name, load: r.rates.rx_bps + r.rates.tx_bps }))
    .sort((a, b) => b.load - a.load)
    .slice(0, 7);
  $('ranking').replaceChildren(
    ...sorted.map((r) => {
      const b = el('button', null, r.name);
      b.onclick = () => {
        select(r.name);
        $('measurements').scrollIntoView({ block: 'start' });
      };
      return bar(r.name, r.load, sorted[0].load, fmtBits(r.load), b);
    }),
  );
  if (!sorted.length) $('ranking').append(foot('Awaiting two valid port counter reads.'));
  $('health').replaceChildren(
    arc('Switch CPU', f.cpu),
    arc('Switch memory', f.memory),
    arc(
      'Edge memory',
      l.runtime.limit_mib && Number.isFinite(l.runtime.used_mib)
        ? (100 * l.runtime.used_mib) / l.runtime.limit_mib
        : null,
    ),
  );
  $('ram').replaceChildren(
    row('Switch RAM', fmt(f.used_mib) + ' of ' + fmt(f.total_mib) + ' MiB'),
    row('Free RAM', fmt(f.free_mib) + ' MiB'),
  );
  const ntp = tables.ntp;
  const selected = ntp?.filter((r) => r.selected).length;
  $('clocks').replaceChildren(
    row('NX-OS sample', l.clock?.display || 'Unavailable'),
    row('Reported source', l.clock?.source || 'Unknown'),
    row('Selected NTP peer', ntp ? selected + ' of ' + ntp.length : 'No reading', selected ? 'good' : 'warn'),
    row('Collection finished', clock(s.finished)),
    row('Latest gNMI state', clock(m.last_state)),
    foot('The reported clock source by itself cannot prove synchronization.'),
  );
  const temp = s.history?.at(-1)?.hottest;
  const modules = tables.modules || [];
  $('chassis').replaceChildren(
    ...modules.map((x) => row('Slot ' + x.slot + ' · ' + x.model, x.state)),
    row('Highest temperature', Number.isFinite(temp) ? temp + ' °C' : 'No sensor data'),
    row('Fan samples', fmt(sensors.fans)),
    row('Power samples', fmt(sensors.power)),
  );
  if (!modules.length) $('chassis').append(foot('Module readings unavailable.'));
  const protocols = [
    ['ospf', 'OSPF'],
    ['isis', 'IS-IS'],
    ['bgp', 'BGP'],
    ['evpn', 'BGP EVPN'],
    ['nve', 'NVE'],
  ];
  const neighbors = [];
  for (const [key, name] of protocols) {
    const list = tables[key];
    if (!list?.length) neighbors.push(row(name, list ? 'No rows' : 'Unavailable'));
    for (const p of list?.slice(0, 8) || [])
      neighbors.push(
        row(
          name + ' · ' + (p.peer || p.router || p.ip),
          p.state + (p.interface ? ' · ' + p.interface : ''),
          /^(up|full|established)$/i.test(p.state) ? 'good' : 'warn',
        ),
      );
  }
  $('adjacent').replaceChildren(...neighbors);
  const segments = tables.vni || [];
  $('segments').replaceChildren(
    ...segments
      .slice(0, 16)
      .map((x) =>
        row(
          x.type + ' · ' + x.vni + ' · ' + (x.vrf || '—'),
          x.state + ' · ' + x.mode,
          /^up$/i.test(x.state) ? 'good' : 'warn',
        ),
      ),
  );
  if (!segments.length) $('segments').append(foot('No current VNIs.'));
  for (const p of (tables.evpn || []).slice(0, 4))
    $('segments').append(row('EVPN prefixes · ' + p.peer, fmt(p.prefixes)));
  const counters = tables.queue_counts;
  const cards = $('classes');
  cards.replaceChildren(
    ...(tables.queuing || []).map((q) =>
      Number.isFinite(q.remaining)
        ? bar(q.name, q.remaining, 100, q.remaining + '%')
        : row(q.name, q.priority == null ? 'Unknown allocation' : 'Priority ' + q.priority),
    ),
  );
  if (!tables.queuing?.length) cards.append(foot('No verified scheduling policy.'));
  else
    cards.append(foot(tables.queuing[0].policy + ' · share of remaining bandwidth after priority service.'));
  if (counters?.length) {
    for (const r of counters.slice(0, 8))
      cards.append(
        row(r.interface + ' · group ' + r.group, fmt(r.sent) + ' sent · ' + fmt(r.dropped) + ' drops'),
      );
  } else
    cards.append(
      foot(
        counters
          ? 'The switch reported no per-queue counters. Drop counts are unknown.'
          : 'Hardware counters unavailable.',
      ),
    );
  const total = l.event_sources || {};
  const feeds = s.feeds || {};
  $('monitors').replaceChildren(
    ...['Syslog', 'SNMPv3', 'gNMI'].map((k) =>
      row(k + ' · ' + (feeds[k]?.state || 'unknown'), clock(feeds[k]?.last)),
    ),
    row('Syslog · last hour', fmt(total.syslog)),
    row('SNMP traps · last hour', fmt(total['snmp-trap'])),
    foot('Receipt counts cover the latest 500 events. A quiet feed does not prove delivery.'),
  );
  $('coverage').replaceChildren(
    ...Object.entries(l.source || {}).map(([k, n]) => row('Source cards · ' + k, n)),
    foot('Use Sources to review the commands and collection errors behind each card.'),
  );
  const names = { netbox: 'NetBox', pyats: 'pyATS', psirt: 'Cisco PSIRT', cve: 'CVE' };
  $('risk-activity').replaceChildren(
    ...(s.risk_status?.length
      ? s.risk_status.map((r) => {
          const status = !r.scoped ? 'Check scope' : r.live && r.state === 'active' ? 'Live' : 'Check member';
          const age = Number.isFinite(r.heartbeat_age_s) ? fmt(r.heartbeat_age_s) + 's ago' : 'No receipt';
          return row(names[r.name] || r.name, status + ' · ' + age);
        })
      : [foot(s.risk_status ? 'No enrolled members.' : 'Member state unavailable.')]),
    foot('Heartbeat age comes from the local Border. Run a check to verify a member can answer.'),
  );
  $('chat-usage').replaceChildren(
    row('Chat', s.chat_mode === 'local' ? 'Local fabric lookup' : 'Configured Gateway'),
    row('Replies this sign-in', fmt(s.chat_usage?.answers)),
    row('Last reply', clock(s.chat_usage?.last)),
    row('Model usage', s.chat_mode === 'local' ? 'No model call' : 'Not reported'),
    foot(
      s.chat_mode === 'local'
        ? 'Local answers use switch evidence without a model call. Advisory work has its own provider budget.'
        : 'Provider usage is not measured here.',
    ),
  );
}
export function nexusObservations() {
  const river = new River($('river'), { legend: $('services'), table: $('conversations') });
  let previous;
  return {
    pause(stopped) {
      if (stopped) unregister(river);
      else register(river);
    },
    render(s, select) {
      operational(s, select);
      const v = s.traffic || { state: 'off' };
      const sum = v.summary;
      const locked = sum && !sum.talkers;
      const reason = locked
        ? 'Source addresses require an approver session.'
        : !sum
          ? 'No current observation · ' + v.state
          : 'No matching packets in the retained windows.';
      const key = JSON.stringify([v.finished, v.state, sum]);
      if (key === previous) return;
      previous = key;
      if (sum?.conversations?.length) river.setSummary(sum);
      else river.setEmpty(locked ? 'Aggregate view' : 'No current conversations', reason);
      $('riverinfo').textContent = sum
        ? [
            sum.window_min + ' min rolling window',
            sum.flows + ' observed records',
            fmtB(sum.bytes),
            'width shows sampled IP bytes',
            'software export · ' + v.state,
          ].join('   ·   ')
        : reason;
      renderTalkers($('talkers'), v, reason);
      renderDonut($('mix'), portItems(v), {
        title: 'Sampled bytes by destination service',
        empty: 'No service data in the current window.',
      });
      renderDonut($('markings'), dscpItems(v), {
        title: 'Sampled bytes by DSCP',
        empty: 'No marking data in the current window.',
      });
      const windows = v.history || [];
      const chart = $('windows');
      const max = Math.max(1, ...windows.map((w) => w.bytes));
      chart.replaceChildren(
        ...windows.slice(-9).map((w) => bar(clock(w.at), w.bytes, max, fmtB(w.bytes) + ' · ' + w.flows)),
      );
      chart.append(
        foot(
          windows.length ? 'IP bytes and records per window. Gaps between windows are unobserved.' : reason,
        ),
      );
      $('captures').replaceChildren(
        ...(v.ports || []).map((p) =>
          row(
            p.interface + ' · ' + p.format,
            p.state === 'observed' ? p.frames + ' headers · ' + p.records + ' records' : p.state,
            p.state === 'observed' ? 'good' : p.state === 'quiet' ? null : 'warn',
          ),
        ),
      );
      $('captures').append(
        foot(
          v.finished && v.ports
            ? 'Ended ' + clock(v.finished) + ' · ' + v.snaplen + ' bytes per header · no application payload.'
            : reason,
        ),
      );
    },
  };
}
