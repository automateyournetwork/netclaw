'use strict';
const $ = (id) => document.getElementById(id);
const esc = (x) =>
  String(x ?? '—').replace(
    /[&<>"']/g,
    (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[m],
  );
const pretty = (key) => key.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
const when = (at) => (at ? new Date(at * 1000).toLocaleTimeString() : '—');
const pct = (n) => (n == null ? '—' : n + '%');
const age = (v) =>
  v == null ? '' : v < 60 ? v + 's' : v < 3600 ? Math.floor(v / 60) + 'm' : Math.floor(v / 3600) + 'h';
const pages = {
  overview: ['◫', 'Overview'],
  map: ['◇', 'Fabric map'],
  routing: ['⑂', 'Routing'],
  evpn: ['⬡', 'EVPN & VXLAN'],
  tenants: ['▤', 'Tenants'],
  endpoints: ['◎', 'Endpoints'],
  ports: ['⇄', 'Interfaces'],
  traffic: ['≋', 'NetFlow & IPFIX'],
  capture: ['⌖', 'Packet capture'],
  qos: ['≣', 'QoS & queues'],
  availability: ['◈', 'Redundancy'],
  operations: ['◩', 'Operations'],
  telemetry: ['∿', 'Telemetry'],
  agents: ['⌘', 'Agents'],
  members: ['◉', 'Risk members'],
  remote: ['⇆', 'Remote members'],
  jev: ['◌', 'Jev decisions'],
  security: ['▱', 'Security'],
  diagnostics: ['◷', 'Diagnostics'],
  assistant: ['◍', 'Chat & clients'],
  changes: ['↺', 'Changes'],
  evidence: ['≡', 'Evidence'],
};
const viewFor = {
  ...Object.fromEntries(
    ['time', 'hardware', 'physical', 'identity', 'controlplane', 'stability', 'tree', 'ipv6', 'runtime'].map(
      (k) => [k, 'operations'],
    ),
  ),
  agents: 'agents',
  netbox: 'members',
  pyats: 'members',
  psirt: 'security',
  cve: 'security',
  system: 'overview',
  features: 'evidence',
  underlay: 'routing',
  isis: 'routing',
  bgp: 'routing',
  rib: 'routing',
  routes: 'evpn',
  tunnels: 'evpn',
  evpn: 'evpn',
  segments: 'tenants',
  replication: 'evpn',
  tenants: 'tenants',
  gateways: 'tenants',
  endpoints: 'endpoints',
  interfaces: 'ports',
  neighbors: 'ports',
  stp: 'ports',
  redundancy: 'availability',
  fhrp: 'availability',
  resilience: 'availability',
  telemetry: 'telemetry',
  qos: 'qos',
  traffic: 'traffic',
  capture: 'capture',
};
let sample,
  t = {},
  page = 'overview',
  search = '',
  vrf = '',
  loaded = 0,
  offline = false,
  fetching = false;
function tone(value) {
  const s = String(value).toLowerCase();
  if (
    [
      'up',
      'ok',
      'verified',
      'approved',
      'observed',
      'full',
      'current',
      'connected',
      'established',
      'active',
      'complete',
      'master',
      'forwarding',
      'aligned',
      'pass',
      'detected',
      'agrees',
      'federated',
    ].includes(s)
  )
    return 'good';
  if (
    [
      'critical',
      'missed',
      'unknown',
      'fault',
      'unreachable',
      'verification_failed',
      'down',
      'error',
      'unavailable',
      'idle',
      'errdisabled',
      'failed',
    ].includes(s)
  )
    return 'critical';
  if (
    [
      'warning',
      'drift',
      'review',
      'absent',
      'proposed',
      'applying',
      'waiting',
      'stale',
      'unknown',
      'partial',
      'quiet',
      'init',
      'connect',
    ].includes(s)
  )
    return 'warning';
  return '';
}
const chip = (v, c = tone(v)) => `<span class="pill ${c}">${esc(v)}</span>`;
const jump = (key, label) => `<a href="/edge#${key}">${esc(label)} ↗</a>`;
function rows(key) {
  const all = t[key] || [];
  return vrf && all.some((x) => 'vrf' in x) ? all.filter((x) => x.vrf === vrf) : all;
}
function table(data, cols, options = {}) {
  let shown =
    search && !options.all ? data.filter((x) => JSON.stringify(x).toLowerCase().includes(search)) : data;
  if (!shown.length)
    return `<p class="empty">${esc(data.length ? 'No matching rows.' : options.empty || 'No rows in this view.')}</p>`;
  const columns = Object.entries(cols);
  const headings = columns.map(([, c]) => (Array.isArray(c) ? c[0] : c));
  const label = options.label || headings.slice(0, 3).join(', ');
  const limit = options.limit || 300;
  return (
    `<div class="scroller" tabindex="0" role="group" aria-label="${esc(label)}"><table><thead><tr>${headings.map((name) => '<th>' + esc(name) + '</th>').join('')}</tr></thead><tbody>${shown
      .slice(0, limit)
      .map(
        (r) =>
          '<tr>' +
          columns.map(([k, c]) => '<td>' + (Array.isArray(c) ? c[1](r) : esc(r[k])) + '</td>').join('') +
          '</tr>',
      )
      .join('')}</tbody></table></div>` +
    (shown.length > limit
      ? `<p class="pad">Showing ${limit} of ${shown.length}. Narrow the search to inspect more rows.</p>`
      : '')
  );
}
const state = ['State', (r) => chip(r.state)];
const vl = ['VNI', (r) => linkLookup(r.vni)];
const linkLookup = (v) =>
  v == null ? '—' : `<button class="plain" data-lookup="${esc(v)}">${esc(v)}</button>`;
const lookup = (k) => [pretty(k), (r) => linkLookup(r[k])];
function panel(id, body, wide = false, title = '', controls = '') {
  const meta = sample.cards.find((c) => c.id === id);
  const problem = meta?.errors || {};
  const note = Object.keys(problem).length
    ? `<div class="alert">Read incomplete · ${Object.entries(problem)
        .map(([k, v]) => esc(k) + ' ' + esc(v))
        .join(' · ')}</div>`
    : '';
  const off = meta?.state === 'disabled';
  const tools = meta
    ? `${chip(meta.state)}<button data-why="${id}">Why?</button><button data-ask="${id}">Ask ↗</button>`
    : '';
  return `<article class="card ${wide ? 'wide' : ''}" id="card-${id}"><div class="cardhead"><h2>${esc(title || meta?.title || id)}</h2>${controls}${tools}</div>${note}${off ? '<p class="empty">Disabled on this switch.</p>' : body}</article>`;
}
const kv = (data) =>
  '<div class="kv">' +
  Object.entries(data)
    .map(([k, v]) => `<span>${esc(k)}</span><strong>${esc(v)}</strong>`)
    .join('') +
  '</div>';
const subtitle = (txt) => '<h3 class="sub">' + esc(txt) + '</h3>';
const metric = (key, label, value, note) =>
  `<a class="metric" href="/edge#${key}"><b>${esc(label)}</b><span class="number">${value}</span><span>${esc(note)}</span></a>`;
function ratio(key) {
  if (!t[key]) return '—';
  const data = rows(key);
  return data.filter((r) => tone(r.state) === 'good').length + '<small> / ' + data.length + '</small>';
}
function metrics() {
  const eps = rows('l2'),
    peers = rows('evpn'),
    total = peers.reduce((n, r) => n + (r.prefixes || 0), 0);
  return (
    '<section class="metrics">' +
    [
      metric('routing', 'OSPF adjacencies', ratio('ospf'), 'Full · selected scope'),
      metric(
        'evpn',
        'EVPN sessions',
        ratio('evpn'),
        t.evpn ? total + ' received prefixes' : 'No peer sample',
      ),
      metric(
        'tenants',
        'VXLAN segments',
        ratio('vni'),
        t.vni
          ? rows('vni').filter((v) => v.type === 'L2').length +
              ' L2 · ' +
              rows('vni').filter((v) => v.type === 'L3').length +
              ' L3'
          : 'No segment sample',
      ),
      metric(
        'endpoints',
        'MAC/IP bindings',
        t.l2 ? eps.length : '—',
        t.l2
          ? eps.filter((r) => r.location === 'local').length +
              ' local · ' +
              eps.filter((r) => r.location === 'remote').length +
              ' remote'
          : 'No L2RIB sample',
      ),
    ].join('') +
    '</section>'
  );
}
function map() {
  const peers = (t.adjacency || []).reduce((m, r) => {
    const item = m.get(r.device) || [];
    item.push(r.local);
    m.set(r.device, item);
    return m;
  }, new Map());
  const nodes = Array.from(peers),
    seg = rows('vni'),
    tunnels = t.nve || [];
  const height = Math.max(310, Math.max(nodes.length, seg.length, tunnels.length, 1) * 90 + 64);
  const mid = height / 2 + 12;
  const pos = (i, n) => mid + (i - (n - 1) / 2) * 90;
  const draw = [],
    boxes = [];
  function box(x, y, w, head, body, foot, color, target) {
    const line = (str, dy, cls = '') =>
      `<text class="${cls}" x="${x}" y="${y + dy}">${esc(String(str ?? '—').slice(0, 25))}</text>`;
    boxes.push(
      `<a href="/edge#${target}"><rect x="${x - w / 2}" y="${y - 34}" width="${w}" height="68" fill="#122631" rx="9" stroke="${color}"/>${line(head, -12, 'node-label')}${line(body, 7)}${line(foot, 24, 'tiny')}</a>`,
    );
  }
  function wire(x1, y1, x2, y2, color, dashed = false) {
    const x = (x1 + x2) / 2;
    draw.push(
      `<path d="M${x1} ${y1} C${x} ${y1} ${x} ${y2} ${x2} ${y2}" stroke="${color}" ${dashed ? 'stroke-dasharray="5 4"' : ''}/>`,
    );
  }
  const mint = '#55e3c0',
    blue = '#7cbbfc',
    amber = '#f0b55f',
    grey = '#4a6576';
  box(
    365,
    mid,
    190,
    t.host,
    t.nved?.[0]?.ip || 'No local VTEP',
    t.version?.model || 'NX-OS',
    mint,
    'overview',
  );
  nodes.forEach(([peer, ports], i) => {
    const y = pos(i, nodes.length);
    box(
      117,
      y,
      187,
      peer,
      ports.join(' · '),
      ports.length + ' discovered link' + (ports.length === 1 ? '' : 's'),
      grey,
      'ports',
    );
    ports.forEach((p, j) => {
      const offset = (j - (ports.length - 1) / 2) * 8;
      const adj = [...(t.ospf || []), ...(t.isis || [])].find((r) => r.interface === p);
      wire(211, y + offset, 270, mid + offset, adj ? (tone(adj.state) === 'good' ? mint : amber) : grey);
    });
  });
  tunnels.forEach((r, i) => {
    const y = pos(i, tunnels.length);
    box(
      653,
      y,
      188,
      r.ip,
      r.interface + ' · ' + r.state,
      (r.paths?.length ?? '?') + ' route paths',
      r.state === 'Up' ? blue : amber,
      'evpn',
    );
    wire(460, mid, 559, y, r.state === 'Up' ? blue : amber, true);
  });
  seg.forEach((r, i) => {
    const y = pos(i, seg.length);
    box(
      916,
      y,
      186,
      r.type + ' · ' + r.vni,
      r.type === 'L2' ? 'VLAN ' + r.binding : 'VRF ' + r.binding,
      r.gateway || r.replication,
      r.state === 'Up' ? mint : amber,
      'tenants',
    );
    tunnels.forEach((peer, j) => {
      const local = rows('vnidata').some((x) => x.vni === r.vni && x.peer === peer.ip);
      const routed = rows('vroutes').some((x) => x.vni === r.vni && x.hop === peer.ip);
      if (local || routed) wire(747, pos(j, tunnels.length), 823, y, local ? blue : mint, true);
    });
  });
  const labels = ['Discovered devices', 'This switch', 'Remote VTEPs', 'VNI bindings'];
  const label = labels
    .map((x, i) => `<text class="layer" x="${[117, 365, 653, 916][i]}" y="26">${x.toUpperCase()}</text>`)
    .join('');
  return panel(
    'map',
    `<div class="map"><svg viewBox="0 0 1030 ${height}" role="img" aria-label="Observed neighbors, VTEPs and VXLAN segment membership">${label}${draw.join('')}${boxes.join('')}</svg></div>
  <div class="legend"><span><b class="good">━━</b> Routing adjacency</span><span>━━ Discovery only</span><span><b class="plain">┅┅</b> NVE / replication</span><span><b class="good">┅┅</b> Routed VNI</span><span class="spacer"></span>Local observations only</div>`,
    true,
    'Fabric relationships',
    jump(page === 'map' ? 'overview' : 'map', page === 'map' ? 'Overview' : 'Explore'),
  );
}

function system() {
  const v = t.version || {},
    r = t.resources || {};
  return panel(
    'system',
    kv({
      Model: v.model,
      'NX-OS': v.version,
      'Free memory': r.free_mib == null ? '—' : r.free_mib + ' MiB',
      Uptime: v.uptime,
    }) +
      '<div class="bars">' +
      [
        ['CPU', r.cpu],
        ['Memory', r.memory],
      ]
        .map(
          ([label, n]) =>
            `<div>${label}<span>${pct(n)}</span><progress max="100" ${n == null ? '' : 'value="' + esc(n) + '"'} aria-label="${label}"></progress></div>`,
        )
        .join('') +
      '</div>',
  );
}
function findings() {
  const entries = sample.findings
    .map(
      (r) =>
        `<a class="issue" href="/edge#${viewFor[r.card] || 'evidence'}">${chip(r.severity)} ${esc(r.title)}<p>${esc(r.detail)}</p></a>`,
    )
    .join('');
  const results = sample.specialists || [];
  const specialists = results
    .map((r) => {
      const label = r.status === 'warn' ? 'Review' : r.status === 'ok' ? 'OK' : 'Unknown';
      const at = Number.isFinite(r.observed_at) ? new Date(r.observed_at * 1000).toLocaleString() : '';
      const target = ['psirt', 'cve'].includes(r.role) ? 'security' : 'members';
      return `<a class="issue" href="/edge#${target}">${chip(label, r.status === 'ok' ? 'good' : 'warning')} ${esc(r.name)} ↗<p>${esc(r.detail)}</p>${at ? '<small>Observed ' + esc(at) + '</small>' : ''}</a>`;
    })
    .join('');
  const observations =
    entries || '<p class="empty">No issues found in the available fabric and feed checks.</p>';
  return panel(
    'issues',
    observations +
      (specialists
        ? '<div class="issue"><strong>Specialist results</strong><p>Cisco and NVD references can overlap. Review applicability on this device.</p></div>' +
          specialists
        : ''),
    false,
    'Findings',
    jump('changes', 'History'),
  );
}
function sessions(key) {
  return table(rows(key), {
    peer: lookup('peer'),
    vrf: 'VRF',
    family: 'Family',
    kind: 'Session',
    state,
    remote_as: 'Remote AS',
    prefixes: 'Received',
    uptime: 'Up/down',
    inq: 'InQ',
    outq: 'OutQ',
  });
}
function ospfInterfaces() {
  const interfaces = rows('spines').filter((r) => String(r.type).toUpperCase() !== 'LOOPBACK');
  if (!interfaces.length) return '';
  return (
    subtitle('OSPF interface counts') +
    table(interfaces, {
      interface: 'Port',
      state,
      type: 'Type',
      neighbors: 'Neighbors',
      process: 'Process',
      area: 'Area',
      vrf: 'VRF',
    })
  );
}
function routing() {
  return (
    panel(
      'underlay',
      table(
        rows('ospf'),
        {
          interface: 'Port',
          router: 'Neighbor ID',
          state,
          area: 'Area',
          address: 'Peer IP',
          cost: 'Cost',
          mtu: 'MTU',
          uptime: 'Uptime',
          vrf: 'VRF',
        },
        { empty: sample.errors?.ospf ? 'Neighbor table unavailable.' : 'No neighbors in this view.' },
      ) + ospfInterfaces(),
      true,
    ) +
    panel(
      'isis',
      table(rows('isis'), {
        peer: 'System',
        interface: 'Port',
        state,
        level: 'Level',
        process: 'Process',
        hold: 'Hold',
        vrf: 'VRF',
      }),
      true,
    ) +
    panel('bgp', sessions('bgp') + (rows('bgp6').length ? sessions('bgp6') : ''), true) +
    panel(
      'rib',
      table(rows('vroutes'), {
        vrf: 'VRF',
        prefix: 'Prefix',
        hop: lookup('hop'),
        interface: 'Port',
        protocol: 'Protocol',
        metric: 'Metric',
        distance: 'Distance',
        vni: vl,
      }),
      true,
    )
  );
}
function tunnels() {
  const paths = (t.nve || []).flatMap((n) => (n.paths || []).map((p) => ({ ...p, peer: n.ip })));
  return panel(
    'tunnels',
    table(t.nved || [], {
      interface: 'NVE',
      state,
      ip: lookup('ip'),
      source: 'Source',
      learning: 'Learning',
      router_mac: 'Router MAC',
    }) +
      subtitle('Remote tunnel endpoints') +
      table(t.nve || [], {
        ip: lookup('ip'),
        state,
        learning: 'Mode',
        uptime: 'Uptime',
        router_mac: 'Router MAC',
        paths: ['Paths', (r) => esc(r.paths?.length)],
      }) +
      subtitle('Selected underlay paths') +
      table(paths, {
        peer: 'VTEP',
        interface: 'Port',
        hop: lookup('hop'),
        metric: 'Metric',
        protocol: 'Protocol',
      }),
    true,
  );
}
function evpn() {
  return (
    panel(
      'evpn',
      sessions('evpn') +
        subtitle('Received by route type · all EVPN peers') +
        table(t.received || [], { type: 'Type', name: 'Purpose', count: 'Received' }),
      true,
    ) +
    tunnels() +
    panel(
      'replication',
      table(t.vnidata || [], {
        interface: 'NVE',
        vni: vl,
        peer: lookup('peer'),
        source: 'Source',
        uptime: 'Uptime',
      }) +
        subtitle('IMET membership') +
        table(t.evinst || [], { vlan: 'VLAN', vni: vl, ip: lookup('ip'), source: 'Producer' }),
      true,
    ) +
    panel(
      'routes',
      table(t.evpntable || [], {
        type: 'Type',
        rd: 'RD',
        vni: vl,
        route: 'Route',
        source: 'Best path',
        hop: lookup('hop'),
      }),
      true,
    )
  );
}
function tenants() {
  return (
    panel(
      'segments',
      table(rows('vni'), {
        vni: vl,
        state,
        type: 'Type',
        mode: 'Mode',
        binding: 'BD / VRF',
        name: 'Name',
        vrf: 'VRF',
        gateway: 'SVI IP',
        replication: 'Replication',
        flags: 'Flags',
      }),
      true,
    ) +
    panel(
      'gateways',
      kv({ 'Fabric MAC': t.gateway }) +
        table(rows('gateways'), {
          interface: 'SVI',
          vrf: 'VRF',
          ip: lookup('ip'),
          vni: vl,
          l3vni: 'L3 VNI',
          state,
        }),
      true,
    ) +
    panel(
      'tenants',
      table(
        (t.nxvrf || []).filter((r) => !vrf || r.name === vrf),
        { name: 'VRF', id: 'ID', state, rd: 'RD', vni: vl },
      ) +
        subtitle('Layer 3 interfaces') +
        table(rows('interface'), {
          interface: 'Interface',
          vrf: 'VRF',
          ip: 'IP / mode',
          state,
          admin: 'Admin',
          link: 'Link',
        }),
      true,
    )
  );
}
function endpoints() {
  return (
    panel(
      'endpoints',
      table(rows('l2'), {
        ip: lookup('ip'),
        mac: ['MAC', (r) => linkLookup(r.mac)],
        location: 'Location',
        port: 'Learned on',
        vlan: 'VLAN',
        vni: vl,
        vrf: 'VRF',
        l3vni: 'L3 VNI',
        producer: 'Source',
        sequence: 'Seq',
        flags: 'Flags',
      }),
      true,
    ) +
    panel(
      'mac',
      table(t.mac || [], { mac: ['MAC', (r) => linkLookup(r.mac)], vlan: 'VLAN', port: 'Port' }),
      false,
      'Dynamic MAC table',
    ) +
    panel(
      'arp',
      table(t.arp || [], {
        ip: lookup('ip'),
        mac: ['MAC', (r) => linkLookup(r.mac)],
        interface: 'Interface',
      }),
      false,
      'ARP cache',
    )
  );
}
function neighbors() {
  return panel(
    'neighbors',
    table(t.adjacency || [], {
      local: 'Local port',
      device: 'Neighbor',
      remote: 'Remote port',
      protocols: ['Discovered via', (r) => esc(r.protocols.join(' + '))],
    }),
    true,
  );
}
function ports() {
  const data = [...(t.links || [])].sort(
    (a, b) => Number(b.state === 'connected') - Number(a.state === 'connected'),
  );
  const counts = (t.links || []).filter((r) => r.counters && Object.values(r.counters).some((n) => n));
  return (
    neighbors() +
    panel(
      'interfaces',
      table(data, {
        interface: 'Port',
        name: 'Name',
        state,
        vlan: 'VLAN',
        speed: 'Speed',
        duplex: 'Duplex',
        mtu: 'MTU',
        errors: [
          'Errors / drops',
          (r) => (r.counters ? esc(Object.values(r.counters).reduce((a, b) => a + b, 0)) : '—'),
        ],
      }) +
        subtitle('Nonzero counters') +
        table(
          counts,
          {
            interface: 'Port',
            counters: [
              'Counters',
              (r) =>
                esc(
                  Object.entries(r.counters)
                    .filter(([, n]) => n)
                    .map(([k, n]) => k + ' ' + n)
                    .join(' · '),
                ),
            ],
          },
          { empty: t.counters ? 'No nonzero counters in parsed rows.' : 'Counter data unavailable.' },
        ),
      true,
    ) +
    panel(
      'stp',
      kv({ Mode: t.stp?.mode, Roots: t.stp?.roots }) +
        table(t.stp?.vlans || [], {
          vlan: 'VLAN',
          active: 'Active',
          blocking: 'Blocked',
          forwarding: 'Forwarding',
        }),
      true,
    )
  );
}
function availability() {
  return (
    panel(
      'redundancy',
      (t.vpc ? kv(t.vpc) : '<p class="empty">No vPC sample.</p>') +
        table(t.ports || [], { interface: 'Group', flags: 'Flags', protocol: 'Protocol', members: 'Ports' }),
      true,
    ) +
    panel(
      'fhrp',
      table([...(t.hsrp || []), ...(t.vrrp || [])], {
        protocol: 'Protocol',
        interface: 'Interface',
        group: 'Group',
        state,
        priority: 'Priority',
        vrf: 'VRF',
        vip: 'Virtual IP',
        addresses: 'Advertised addresses',
      }),
    ) +
    panel(
      'resilience',
      subtitle('BFD') +
        table(t.bfd || [], { local: 'Local', peer: 'Peer', interface: 'Port', state }) +
        subtitle('PIM') +
        table(t.pim || [], { peer: 'Peer', interface: 'Port', uptime: 'Uptime' }),
    ) +
    panel(
      'gatewayNote',
      '<div class="pad"><p>Distributed anycast gateways do not elect an HSRP or VRRP leader.</p>' +
        jump('tenants', 'Check SVI and VNI bindings') +
        '</div>',
      true,
      'Gateway design',
    )
  );
}
function telemetry() {
  const feeds = Object.entries(sample.feeds).map(([name, r]) => ({ name, ...r }));
  const check =
    sample.role === 'approver'
      ? ['RESTCONF', 'NETCONF']
          .filter((x) => sample.feeds[x]?.interactive)
          .map((x) => `<button class="primary" data-rest-check="${x}">Check ${x}</button>`)
          .join('')
      : '';
  return (
    panel(
      'telemetry',
      table(feeds, {
        name: 'Source',
        state,
        last: ['Last data', (r) => esc(when(r.last))],
        detail: 'Evidence',
      }),
      true,
      '',
      check,
    ) +
    panel(
      'local-events',
      table(
        t.local_log || [],
        { timestamp: 'Switch time', component: 'Facility', severity: 'Severity', event: 'Event code' },
        { empty: t.local_log ? 'No matching events in the latest read.' : 'Local log read unavailable.' },
      ) +
        '<p class="pad">On-switch log · operational metadata from the latest 64 messages. Command text, users and message bodies are excluded. These entries are independent of mTLS receipts.</p>',
      true,
      'NX-OS local events',
      chip(sample.feeds['NX-OS log']?.state || 'unavailable'),
    ) +
    panel(
      'events',
      table(
        sample.events || [],
        {
          received_at: ['Time', (r) => esc(when(r.received_at))],
          source_feed: 'Feed',
          severity_name: 'Severity',
          component: 'Component',
          message: 'Event',
        },
        { empty: 'No received events in the recent window.' },
      ),
      true,
      'Recent device events',
      '<button data-event-history>Search history</button>',
    )
  );
}
function changes() {
  return (
    approvals() +
    panel(
      'transitions',
      table(
        sample.changes,
        { at: ['Time', (r) => esc(when(r.at))], item: 'Observation', before: 'Before', after: 'After' },
        { empty: 'No transitions observed in retained samples.' },
      ),
      true,
      'State transitions',
    ) +
    panel(
      'samples',
      table([...sample.history].reverse(), {
        at: ['Time', (r) => esc(when(r.at))],
        cpu: 'CPU %',
        memory: 'Memory %',
        up: 'VNIs up',
        endpoints: 'MAC/IP rows',
      }),
      true,
      'Recent samples',
    )
  );
}
function evidence() {
  const data = sample.cards.flatMap((c) =>
    c.sources.map((cmd) => ({
      name: c.title,
      cmd,
      state: c.state,
      errors: Object.keys(c.errors).join(', '),
    })),
  );
  return (
    panel(
      'reads',
      table(data, { name: 'Card', cmd: 'NX-OS source', state, errors: 'Missing reads' }),
      true,
      'Collection coverage',
    ) +
    panel(
      'features',
      table(
        Object.entries(t.feature || {}).map(([feature, state]) => ({ feature, state })),
        { feature: 'Feature', state },
      ),
      true,
    )
  );
}

let timingRunning = false;
let timing = [];
async function measureReads() {
  if (timingRunning || page !== 'diagnostics') return;
  timingRunning = true;
  timing = [];
  render();
  try {
    for (const [label, route] of [
      ['Telemetry', 'feeds'],
      ['Posture', 'posture'],
      ['Dashboard', 'state'],
    ]) {
      if (page !== 'diagnostics' || document.hidden) break;
      const start = performance.now();
      let ok = false;
      try {
        await get('/edge/api/' + route);
        ok = true;
      } catch {
        /* a failed request has no successful round trip */
      }
      timing.push({
        label,
        at: when(Date.now() / 1000),
        state: ok ? 'ok' : 'failed',
        elapsed: ok ? Math.round(performance.now() - start) + ' ms' : '—',
      });
      if (!ok) break;
    }
  } finally {
    timingRunning = false;
    if (page === 'diagnostics') render();
  }
}
document.addEventListener('click', (e) => {
  if (e.target.closest('[data-measure-reads]')) measureReads();
});
function resultSummary() {
  const results = sample.specialists || [];
  const totals = (status) => results.filter((r) => r.status === status).length;
  return results.length
    ? `Specialist results · ${totals('warn')} review · ${totals('unknown')} unknown · ${totals('ok')} OK`
    : 'Specialist results unavailable';
}
function handoverText() {
  const active = (sample.federation?.peers || []).filter(
    (p) => p.pinned && p.state === 'federated' && p.channel_state === 'up',
  ).length;
  const members = (sample.federation?.members?.rows || []).filter(
    (m) => m.live && m.scoped && m.state === 'active',
  ).length;
  const count = (key) => (sample.findings || []).filter((f) => f.severity === key).length;
  const current = Object.values(sample.feeds || {}).filter((f) => f.state === 'current').length;
  const when = sample.finished ? new Date(sample.finished * 1000).toISOString() : 'No sample';
  const state = ['current', 'partial', 'stale'].includes(sample.state) ? sample.state : 'unavailable';
  if (!['current', 'partial'].includes(state))
    return `NexusClaw · ${when} · ${state}. Verify the collector before using older observations.`;
  const coverage = sample.federation?.available ? `${active} pinned channels up` : 'Federation unavailable';
  const risk = sample.federation?.members?.enabled
    ? `${members} scoped members active`
    : 'Member status unavailable';
  const checks = resultSummary();
  return `NexusClaw · ${when} · ${state}\nFabric and feeds · ${count('critical')} critical findings · ${count('warning')} warnings · ${current} current feeds\n${coverage} · ${risk}\n${checks}\nReview evidence and timestamps on the switch before taking action.`;
}
function assistant() {
  const usage = sample.chat_usage || {};
  const local = sample.chat === 'local';
  const roles = sample.federation?.members || {};
  const roster = roles.rows || [];
  const live = roster.filter((r) => r.live && r.scoped && r.state === 'active');
  return [
    panel(
      'chat-mode',
      kv({
        'Answer source': local ? 'Local fabric lookup' : 'Configured Gateway',
        'Replies this sign-in': usage.answers,
        'Last reply': when(usage.last),
        'Model tokens': local ? 'No model call' : 'Provider usage unavailable',
        'Model cost': local ? 'No model charge' : 'Not reported',
      }) +
        '<p class="pad">Only successful chat replies in this browser session count. Jev checks are separate advisory requests.</p>' +
        '<div class="agent-foot"><a href="/chat">Open chat ↗</a><a href="/chat/canvas">Canvas ↗</a>' +
        jump('jev', 'Jev decisions') +
        '</div>',
      false,
      'Chat usage',
    ),
    panel(
      'native-access',
      kv({
        'NetClaw Mobile': sample.native_clients ? 'Enabled' : 'Off',
        'VS Code': sample.native_clients ? 'Enabled' : 'Off',
        'Sign-in': 'Switch AAA',
        'Native access': sample.native_clients ? 'Read and chat' : 'Disabled',
        'Change review': 'Browser only',
      }) +
        '<p class="pad">' +
        (sample.native_clients
          ? 'Use this switch’s HTTPS origin to connect. Check the runtime identity before signing in. Enabled access does not confirm a connected client.'
          : 'Native clients require separate opt-in at installation.') +
        '</p>' +
        (sample.native_clients
          ? '<div class="agent-foot"><code>' + esc(location.origin) + '</code></div>'
          : ''),
      false,
      'Phone and editor',
    ),
    panel(
      'member-access',
      kv({
        'Risk layer': roles.enabled ? 'Enabled' : 'Unavailable',
        'Active and scoped': roles.enabled ? live.length : null,
        'Registered on this switch': roles.enabled ? roster.length : null,
        'Member access': 'Machine only',
      }) +
        '<p class="pad">Provision members with the deployment kit. Verify their identity and device scope, then test the specific skill before relying on it.</p>' +
        '<div class="agent-foot">' +
        jump('members', 'Risk members') +
        jump('remote', 'Remote members') +
        jump('agents', 'Peer trust') +
        '</div>',
      false,
      'Member enrollment',
    ),
    panel(
      'handover',
      '<p class="pad">Review this summary before copying. It excludes switch names, addresses and message contents. Direct Slack delivery is unavailable on this profile.</p><pre class="handover" id="handover-text">' +
        esc(handoverText()) +
        '</pre>' +
        '<div class="agent-foot"><button type="button" data-copy-handover>Copy summary</button><span id="copy-result" role="status">Nothing sent</span></div>',
      false,
      'Shift handover',
    ),
  ].join('');
}
document.addEventListener('click', async (e) => {
  if (!e.target.closest('[data-copy-handover]')) return;
  const result = $('copy-result');
  try {
    await navigator.clipboard.writeText($('handover-text').textContent);
    result.textContent = 'Copied to this device';
  } catch {
    result.textContent = 'Select the text above and copy it manually';
  }
});
function diagnostics() {
  const f = sample.federation || {};
  const ready = f.members?.rows?.some(
    (m) => m.name === 'pyats' && m.scoped && m.live && m.state === 'active',
  );
  const target = f.peers?.find((p) => p.target);
  const paired = target?.pinned && target.state === 'federated' && target.channel_state === 'up';
  const protocols = [
    'ospf',
    'isis',
    'bgp',
    'eigrp',
    'pim',
    'hsrp',
    'vrrp',
    'vpc',
    'nv overlay',
    'lldp',
    'grpc',
    'netconf',
    'restconf',
    'telemetry',
    'nxapi',
  ];
  const features = Object.entries(t.feature || {}).filter(([key]) => protocols.includes(key.toLowerCase()));
  return (
    panel(
      'latency',
      '<p class="pad">Measure three authenticated reads from this browser. Times include transport, server work and JSON decoding. The switch collector runs separately.</p>' +
        table(
          timing,
          { label: 'Read', at: 'Browser time', elapsed: 'Round trip', state },
          { all: true, empty: timingRunning ? 'Reading switch APIs…' : 'No measurements in this tab yet.' },
        ),
      true,
      'Dashboard response time',
      '<button data-measure-reads ' +
        (timingRunning ? 'disabled' : '') +
        '>' +
        (timingRunning ? 'Measuring…' : 'Measure now') +
        '</button>',
    ) +
    panel(
      'acquisition',
      kv({
        'Collector state': sample.state,
        'Last collection': when(sample.finished),
        'Collection duration': sample.duration == null ? null : sample.duration + 's',
        'Traffic window': when(sample.traffic?.finished),
        'Border read': when(f.at),
        'Agent heartbeat': f.heartbeat_s ? f.heartbeat_s + 's' : null,
        Chat: sample.chat === 'local' ? 'Local lookup' : 'Gateway',
        'Native client access': sample.native_clients ? 'Enabled' : 'Off',
      }),
      false,
      'Evidence clocks',
      jump('telemetry', 'Feeds'),
    ) +
    panel(
      'protocol-checks',
      table(
        features.map(([feature, state]) => ({ feature, state })),
        { feature: 'Protocol', state },
        { empty: 'No matching feature states reported.' },
      ) +
        '<p class="pad">The NX-OS telemetry feature and the gNMI stream over gRPC have separate states. Check Telemetry for receipt times and Routing for adjacencies.</p>',
      false,
      'Protocol enablement',
      jump('evidence', 'All features'),
    ) +
    panel(
      'diagnose-fabric',
      '<p class="pad">Compare the local parsers with Genie, or ask a verified peer to compare both sides of the fabric. Results and source receipts open in the linked views.</p>' +
        checkError('pyats') +
        checkError('compare') +
        '<div class="agent-foot">' +
        agentButton('pyats', 'Check parsers', ready) +
        jump('members', 'Member results') +
        agentButton('compare', 'Compare switches', paired) +
        jump('agents', 'Comparison') +
        '</div>',
      true,
      'Independent checks',
    ) +
    panel(
      'bindings',
      table(t.l2 || [], {
        ip: lookup('ip'),
        mac: ['MAC', (r) => linkLookup(r.mac)],
        vrf: 'VRF',
        vni: vl,
        location: 'Location',
        port: 'Learned on',
      }),
      true,
      'Trace an endpoint',
      jump('endpoints', 'MAC and ARP'),
    )
  );
}
const views = {
  assistant,
  diagnostics,
  operations,
  agents,
  members,
  remote: () => directoryView(false),
  jev: () => directoryView(true),
  security: () => securityCards(),
  overview: () =>
    trafficPulse() +
    map() +
    system() +
    findings() +
    incidentPanel(true) +
    agentStatus() +
    panel('evpn', sessions('evpn'), true),
  map: () =>
    map() + neighbors() + tunnels() + endpoints() + (location.pathname.endsWith('/viz') ? telemetry() : ''),
  routing,
  evpn,
  tenants,
  endpoints,
  ports,
  traffic,
  capture,
  qos: quality,
  availability,
  telemetry,
  changes,
  evidence,
};
function render() {
  if (!sample) return;
  const next = location.hash.slice(1);
  page = Object.hasOwn(pages, next) ? next : location.pathname.endsWith('/viz') ? 'map' : 'overview';
  for (const link of $('nav').children) {
    const active = link.hash === '#' + page;
    link.classList.toggle('active', active);
    if (active) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  $('title').textContent = pages[page][1];
  $('crumb').innerHTML = `<b>${esc(t.host || 'NexusClaw')}</b><span>/</span><em>${esc(pages[page][1])}</em>`;
  $('subtitle').textContent = [
    'NexusClaw 2.2.8',
    t.version?.model,
    t.version?.version ? 'NX-OS ' + t.version.version : '',
    sample.chat === 'local' ? 'Local fabric lookup' : 'Gateway chat',
  ]
    .filter(Boolean)
    .join(' · ');
  $('profile').textContent =
    (sample.user || 'Viewer') + ' · ' + (sample.role === 'approver' ? 'Approver' : 'Read-only') + ' · 2.2.8';
  const scopes = ['', ...(t.nxvrf || []).filter((r) => r.vni || r.name === 'default').map((r) => r.name)];
  if (!scopes.includes(vrf)) vrf = '';
  $('scope').innerHTML = scopes
    .map((v) => `<option value="${esc(v)}">${esc(v || 'All VRFs')}</option>`)
    .join('');
  $('scope').value = vrf;
  $('scope').disabled = !['overview', 'endpoints', 'routing', 'tenants', 'operations'].includes(page);
  if ($('scope').disabled) {
    vrf = '';
    $('scope').value = '';
  }
  const old = new Map(
    Array.from(document.querySelectorAll('#content .card'), (card) => [
      card.id,
      Array.from(card.querySelectorAll('.scroller'), (e) => ({
        x: e.scrollLeft,
        y: e.scrollTop,
        label: e.getAttribute('aria-label'),
        focused: e === document.activeElement,
      })),
    ]),
  );
  $('content').innerHTML =
    (['map', 'overview', 'tenants', 'evpn', 'routing', 'endpoints'].includes(page) ? metrics() : '') +
    (page === 'overview' && sample.specialists?.length
      ? '<div class="review-strip"><strong>' +
        esc(resultSummary()) +
        '</strong>' +
        jump('security', 'PSIRT and CVE') +
        jump('members', 'All results') +
        '</div>'
      : '') +
    '<section class="grid">' +
    views[page]() +
    '</section>';
  window.nexusLayout.attach(sample.scope, page);
  ensureDirectory();
  document.querySelectorAll('#content .card').forEach((card) => {
    card.querySelectorAll('.scroller').forEach((e, i) => {
      const pos = old.get(card.id)?.[i];
      if (pos && pos.label === e.getAttribute('aria-label')) {
        e.scroll(pos.x, pos.y);
        if (pos.focused) e.focus({ preventScroll: true });
      }
    });
  });
  $('sample').textContent = sample.finished
    ? `Sample ${new Date(sample.finished * 1000).toLocaleString()} · ${sample.duration}s collection`
    : 'No sample available';
  clock();
}
function clock() {
  if (!sample) return;
  const delta = Math.floor((Date.now() - loaded) / 1000);
  const seconds = sample.age == null ? null : sample.age + delta;
  const status = offline ? 'offline' : sample.state;
  $('fresh').className = tone(status);
  $('fresh').textContent = '● ' + status + (seconds == null ? '' : ' · ' + age(seconds) + ' ago');
  $('notice').hidden = status === 'current';
  $('notice').textContent = offline
    ? 'Refresh failed. Previously displayed data may be out of date.'
    : sample.state === 'stale'
      ? 'Collector sample is stale. All displayed values are historical.'
      : sample.reason || 'Collection incomplete. Check Evidence for unavailable commands.';
}
async function get(path) {
  const res = await fetch(path, { cache: 'no-store', signal: AbortSignal.timeout(12000) });
  if (res.status === 401) {
    location.assign('/' + location.hash);
    throw Error('Sign in');
  }
  if (!res.ok) throw Error('Read failed');
  return res.json();
}
let pressing = false;
let refreshPending = false;
const busyContent = () =>
  pressing ||
  $('detail').open ||
  window.nexusLayout.busy() ||
  ($('content').contains(document.activeElement) &&
    document.activeElement.matches('input,select,textarea')) ||
  (!window.getSelection()?.isCollapsed && $('content').contains(window.getSelection()?.anchorNode));
document.addEventListener(
  'pointerdown',
  () => {
    pressing = true;
  },
  true,
);
for (const event of ['pointerup', 'pointercancel', 'blur'])
  window.addEventListener(
    event,
    () => {
      pressing = false;
      if (refreshPending)
        setTimeout(() => {
          if (refreshPending && !busyContent()) refresh();
        }, 200);
    },
    true,
  );
async function refresh(active = false) {
  if (fetching) return;
  fetching = true;
  $('refresh').disabled = true;
  try {
    const next = await get(active ? '/edge/api/state' : '/edge/api/nexus');
    if (sample && !active && busyContent()) {
      refreshPending = true;
      return;
    }
    refreshPending = false;
    sample = next;
    t = sample.tables;
    loaded = Date.now();
    offline = false;
    render();
  } catch (e) {
    offline = true;
    $('notice').hidden = false;
    $('notice').textContent = 'Unable to read the switch snapshot. Retry with the refresh button.';
    console.error('Nexus snapshot unavailable', e.name);
    clock();
  } finally {
    fetching = false;
    $('refresh').disabled = false;
  }
}
function openDetail(html) {
  $('detailbody').innerHTML = html;
  if (!$('detail').open) $('detail').showModal();
}
document.addEventListener('click', async (e) => {
  const x = e.target.closest('button');
  if (!x) return;
  const { why, ask, lookup } = x.dataset;
  if (why) {
    const item = sample.cards.find((c) => c.id === why);
    if (item?.why && item?.sources) return showWhy(item, why);
    openDetail('<p class="pad" role="status">Reading source evidence…</p>');
    try {
      const r = await get('/edge/api/explain?card=' + encodeURIComponent(why));
      if ($('detail').open) showWhy(r, why);
    } catch {
      if ($('detail').open) openDetail('<p>Unable to read the evidence. Refresh and retry.</p>');
    }
  }
  if (ask) {
    const item = sample.cards.find((c) => c.id === ask);
    askInChat('Explain ' + (item?.title || ask) + ' on this switch. What needs attention?');
  }
  if (lookup) {
    const scopeRows = (rows) => (vrf ? rows.filter((r) => r.vrf === vrf) : rows);
    const equal = (a, b) => a != null && b != null && String(a).toLowerCase() === String(b).toLowerCase();
    const eps = scopeRows(t.l2 || []).filter((r) =>
      [r.ip, r.mac, r.vni, r.l3vni, r.hop].some((v) => equal(v, lookup)),
    );
    const arp = (t.arp || []).filter(
      (r) =>
        equal(r.ip, lookup) ||
        equal(r.mac, lookup) ||
        eps.some((e) => equal(e.ip, r.ip) || equal(e.mac, r.mac)),
    );
    const mac = (t.mac || []).filter(
      (r) =>
        equal(r.mac, lookup) ||
        eps.some((e) => equal(e.mac, r.mac) && equal(e.vlan, r.vlan)) ||
        arp.some((a) => equal(a.mac, r.mac)),
    );
    const paths = scopeRows(t.vroutes || []).filter(
      (r) =>
        r.hop === lookup ||
        r.prefix === lookup + '/32' ||
        equal(r.vni, lookup) ||
        eps.some((e) => e.vrf === r.vrf && e.ip && r.prefix === e.ip + '/32'),
    );
    const seg = scopeRows(t.vni || []).filter(
      (v) => equal(v.vni, lookup) || v.gateway === lookup || eps.some((r) => equal(r.vni, v.vni)),
    );
    openDetail(
      '<h2>' +
        esc(lookup) +
        '</h2>' +
        subtitle('Segments') +
        table(seg, { vni: 'VNI', vrf: 'VRF', binding: 'Binding', gateway: 'SVI', state }, { all: true }) +
        subtitle('Endpoint bindings') +
        table(eps, { vrf: 'VRF', ip: 'IP', mac: 'MAC', port: 'Port', location: 'Location' }, { all: true }) +
        subtitle('Exact host routes and matching next hops') +
        table(paths, { vrf: 'VRF', prefix: 'Prefix', hop: 'Next hop', interface: 'Port' }, { all: true }) +
        subtitle('Matching switch entries · check VLAN and interface') +
        '<p>ARP and MAC entries can span routing domains. An address match alone does not prove a binding.</p>' +
        table(arp, { ip: 'IP', mac: 'ARP address', interface: 'Interface' }, { all: true }) +
        table(mac, { mac: 'Dynamic MAC', vlan: 'VLAN', port: 'Port' }, { all: true }),
    );
  }
});
function showWhy(r, why) {
  openDetail(
    '<h2>' +
      esc(r.title) +
      '</h2><p>' +
      esc(r.why) +
      '</p><h3>Collection · ' +
      esc(r.freshness) +
      '</h3><ul>' +
      r.sources.map((c) => '<li><code>' + esc(c) + '</code></li>').join('') +
      '</ul>' +
      r.findings.map((f) => '<p>' + esc(f.title) + ' · ' + esc(f.detail) + '</p>').join('') +
      '<button class="primary" data-ask="' +
      esc(why) +
      '">Ask about this card ↗</button>',
  );
}
$('nav').innerHTML = Object.entries(pages)
  .map(([k, [icon, label]]) => '<a href="/edge#' + k + '"><span>' + icon + '</span>' + esc(label) + '</a>')
  .join('');
$('nav').addEventListener('click', (e) => {
  if (e.target.closest('a')) $('rail').classList.remove('open');
});
$('menu').onclick = () => $('rail').classList.toggle('open');
$('close').onclick = () => $('detail').close();
$('scope').onchange = (e) => {
  vrf = e.target.value;
  render();
};
$('filter').oninput = (e) => {
  search = e.target.value.trim().toLowerCase();
  render();
};
$('refresh').onclick = () => refresh(true);
window.addEventListener('hashchange', () => {
  $('rail').classList.remove('open');
  search = '';
  $('filter').value = '';
  window.scrollTo(0, 0);
  render();
});
setInterval(clock, 1000);
setInterval(() => {
  if (!document.hidden && !$('detail').open && !window.nexusLayout.busy()) refresh();
}, 15000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) refresh();
});
refresh();

function approvals() {
  const config = sample.control;
  if (!config?.enabled)
    return panel(
      'approval',
      '<p class="empty">This session can inspect the fabric and its change history. Editing requires switch administrator authority and explicit device enrollment.</p>',
      true,
      'Change control',
    );
  const counts = config.items.reduce((stats, row) => {
    stats[row.state] = (stats[row.state] || 0) + 1;
    return stats;
  }, {});
  const controls =
    chip(config.mode) + '<button class="primary" data-new-change="loopback">＋ New change</button>';
  const heading = `<div class="workflow"><strong>${esc(config.device)}</strong><span>${counts.proposed || 0} awaiting review</span><span>${counts.approved || 0} ready to apply</span><span>${counts.verified || 0} verified</span></div>`;
  const caution = config.uncertain
    ? '<p class="alert">An operation is unresolved. Review its evidence before submitting another change.</p>'
    : '';
  return panel(
    'approval',
    heading +
      caution +
      table(
        config.items,
        {
          updated: ['Updated', (r) => esc(when(r.updated))],
          target: [
            'Target',
            (r) => `<button class="plain" data-review="${esc(r.id)}">${esc(r.target)}</button>`,
          ],
          operation: 'Operation',
          operator: 'Proposed by',
          approver: 'Approved by',
          state,
          review: [
            'Evidence',
            (r) =>
              `<button data-review="${esc(r.id)}">${['proposed', 'approved'].includes(r.state) ? 'Review' : 'Details'} ↗</button>`,
          ],
        },
        {
          empty:
            'No proposals yet. Start with a live read. You’ll see the exact commands and rollback before approval.',
        },
      ),
    true,
    'Change control',
    controls,
  );
}
const showValue = (v) => (v == null ? 'Absent' : v === '' ? 'Present · no explicit value' : v);
const passwordField = () =>
  `<label>Confirm switch password for ${esc(sample.user)}<input type="password" autocomplete="current-password" id="nx-password" required maxlength="128"></label>`;
const changeNotice = () => '<p id="nx-feedback" aria-live="polite" role="status" hidden></p>';
function newChange(kind) {
  const ctl = sample.control;
  if (!ctl?.enabled || !Object.hasOwn(ctl.resources, kind)) return;
  openDetail(`<div class="eyebrow">${esc(ctl.device)} / ${esc(ctl.mode)} · NX-API</div>
    <h2>Prepare a switch change</h2>
    <p>Read the current setting or prepare a proposal. The device changes only after approval and a separate Apply.</p>
    <form id="nx-proposal" class="nx-form">
    <label>Resource<select id="nx-kind">${Object.entries(ctl.resources)
      .map(([k, d]) => `<option value="${esc(k)}" ${k === kind ? 'selected' : ''}>${esc(d[0])}</option>`)
      .join('')}</select></label>
    <label>Operation<select id="nx-operation"><option value="create">Create</option><option value="update">Update</option><option value="delete">Delete</option></select></label>
    <label><span id="nx-key-label"></span><input id="nx-key" maxlength="64" required autocomplete="off"></label>
    <label id="nx-replacement"><span id="nx-value-label"></span><input id="nx-value" maxlength="79" autocomplete="off"></label>
    ${passwordField()}${changeNotice()}
    <div class="nx-actions"><button type="submit" value="read">Read current value</button><button type="submit" value="propose" class="primary">Prepare proposal</button></div></form>`);
  function labels() {
    const r = ctl.resources[$('nx-kind').value];
    $('nx-key-label').textContent = r[1];
    $('nx-key').placeholder = r[3];
    $('nx-value-label').textContent = r[2];
    $('nx-value').placeholder = r[4];
    $('nx-replacement').hidden = $('nx-operation').value === 'delete';
    $('nx-feedback').hidden = true;
  }
  $('nx-kind').onchange = () => {
    $('nx-key').value = '';
    $('nx-value').value = '';
    labels();
  };
  $('nx-operation').onchange = labels;
  labels();
  $('nx-proposal').onsubmit = async (event) => {
    event.preventDefault();
    const action = event.submitter?.value || 'read';
    const data = { kind: $('nx-kind').value, key: $('nx-key').value, password: $('nx-password').value };
    if (action === 'propose') {
      data.operation = $('nx-operation').value;
      data.value = data.operation === 'delete' ? null : $('nx-value').value;
    }
    await sendChange(action, data);
  };
}
function reviewChange(row) {
  if (!row) return;
  const action =
    row.state === 'proposed'
      ? 'approve'
      : row.state === 'approved'
        ? 'apply'
        : ['unknown', 'verification_failed'].includes(row.state)
          ? 'reconcile'
          : '';
  const label = {
    approve: 'Approve proposal',
    apply: 'Apply on switch',
    reconcile: 'Reconcile by reading switch',
  }[action];
  const effects = {
    approve: 'Approval records the reviewed commands. It does not send them.',
    apply:
      'This will change running configuration. The switch will be checked again before and after the operation.',
    reconcile: 'A fresh read records the observed state. No commands are replayed.',
  };
  const auth = action === 'approve' ? '' : passwordField();
  const cancel = ['approved', 'proposed'].includes(row.state)
    ? '<button type="button" id="nx-cancel">Withdraw</button>'
    : '';
  openDetail(`<div class="eyebrow">${esc(row.device)} / ${esc(row.id)}</div>
    <h2>${esc(pretty(row.operation))} · ${esc(row.target)}</h2>
    <p>${chip(row.state)} ${row.protected ? chip('Protected', 'warning') : ''}</p>
    ${kv({ 'Current at proposal': showValue(row.before), Requested: showValue(row.after), 'Proposed by': row.operator, 'Approved by': row.approver, Expires: when(row.expires) })}
    <div class="commands"><div>${subtitle('Commands')}<pre>${esc(row.cli.join('\n'))}</pre></div>
    <div>${subtitle('Scoped rollback')}<pre>${esc(row.rollback.join('\n'))}</pre></div></div>
    <details><summary>Evidence and hashes</summary>${[
      'baseline',
      'change_hash',
      'rollback_hash',
      'verified_digest',
      'cr_id',
    ]
      .filter((k) => row[k])
      .map((k) => `<p>${esc(pretty(k))}<br><code>${esc(row[k])}</code></p>`)
      .join('')}</details>
    ${row.reason ? `<p class="alert">${esc(row.reason)}</p>` : ''}
    ${
      action
        ? `<p>${effects[action]}</p><form id="nx-review" class="nx-form">
    <label>Type “${esc(row.target)}” to confirm<input id="nx-confirm" required autocomplete="off"></label>
    ${auth}${changeNotice()}<div class="nx-actions">${cancel}<button type="submit" class="primary">${label}</button></div></form>`
        : '<p>Refresh the fabric view to see the next collected sample.</p>'
    }`);
  if (!action) return;
  const refs = () => ({ id: row.id, hash: row.change_hash });
  if (cancel) $('nx-cancel').onclick = () => sendChange('cancel', refs());
  $('nx-review').onsubmit = async (e) => {
    e.preventDefault();
    const payload = { ...refs(), confirm: $('nx-confirm').value };
    if (action !== 'approve') payload.password = $('nx-password').value;
    await sendChange(action, payload);
  };
}
let submitting = false;
async function sendChange(action, payload) {
  if (submitting) return;
  submitting = true;
  const out = $('nx-feedback');
  const busy = (flag) => {
    for (const el of $('detail').querySelectorAll('button,select,input')) el.disabled = flag;
  };
  const note = (text) => {
    out.hidden = false;
    out.textContent = text;
  };
  busy(true);
  note(action === 'apply' ? 'Applying and verifying…' : 'Checking the switch and change record…');
  if ($('nx-password')) $('nx-password').value = '';
  try {
    const response = await fetch('/edge/api/change/' + action, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Edge-Action': action },
      body: JSON.stringify(payload),
      cache: 'no-store',
    });
    if (response.status === 401) {
      location.assign('/');
      return;
    }
    const result = await response.json();
    if (!response.ok || !result.ok) {
      note(result.error || 'Review the current record before retrying.');
      return;
    }
    if (['restconf', 'netconf'].includes(action)) {
      note(result.change.detail + ' · ' + when(result.change.last));
      await refresh(true);
      return;
    }
    if (action === 'read') {
      note(
        'Live value · ' +
          showValue(result.change.value) +
          (result.change.dependency ? ' · ' + result.change.dependency : ''),
      );
      return;
    }
    await refresh(true);
    reviewChange(result.change);
  } catch {
    note('No confirmed response. Check Changes for the recorded outcome before doing anything else.');
  } finally {
    delete payload.password;
    busy(false);
    submitting = false;
  }
}
$('detail').addEventListener('cancel', (e) => {
  if (submitting) e.preventDefault();
});
$('detail').addEventListener('close', () => {
  $('detailbody').replaceChildren();
});
document.addEventListener('click', (e) => {
  const btn = e.target.closest('button');
  if (['RESTCONF', 'NETCONF'].includes(btn?.dataset.restCheck)) {
    const protocol = btn.dataset.restCheck;
    openDetail(`<h2>Verify ${protocol}</h2><p>Read the OpenConfig hostname once using your current switch account. The monitoring account stays read-only.</p>
    <form id="nx-check" class="nx-form">${passwordField()}${changeNotice()}
    <div class="nx-actions"><button type="submit" class="primary">Read hostname</button></div></form>`);
    $('nx-check').onsubmit = (e) => {
      e.preventDefault();
      sendChange(protocol.toLowerCase(), { password: $('nx-password').value });
    };
  }
  if (btn?.dataset.newChange) newChange(btn.dataset.newChange);
  if (btn?.dataset.review) reviewChange(sample.control?.items.find((x) => x.id === btn.dataset.review));
});

const agentNames = {
  netbox: 'NetBox',
  pyats: 'pyATS · Genie and AEtest',
  psirt: 'Cisco PSIRT',
  cve: 'CVE · NVD and CISA KEV',
  compare: 'Compare switches',
};
const roleHelp = {
  netbox:
    'Checks for one exact device name and compares connected Ethernet interfaces against the configured inventory.',
  pyats:
    'AEtest checks the observed peers, segments and resources. The parser comparison shows whether Edge and Genie read the same values from that sample.',
  psirt:
    'Looks up Cisco advisories for the NX-OS release. A release match still needs an affected platform and configuration.',
  cve: 'Looks up Cisco references in NVD and the CISA Known Exploited Vulnerabilities catalog. Unlisted references still need review.',
  compare:
    'Requests one current observation from the pinned peer. Both devices must be fresh, distinct and within 90 seconds of each other. Checks assume two directly connected independent VTEPs and a common core.',
};
const checking = new Set(),
  errors = new Map();
function agentButton(key, label, enabled) {
  const running = checking.has(key) || sample.federation?.pending?.includes(key);
  return `<button data-run="${key}" ${!enabled || running ? 'disabled' : ''}>${running ? 'Checking…' : esc(label)}</button>`;
}
function agentActions(key, allowed) {
  return (
    `<button data-purpose="${key}">Why?</button><button data-question="${key}">Ask ↗</button>` +
    agentButton(key, key === 'compare' ? 'Compare switches' : 'Run check', allowed)
  );
}
function agentStatus() {
  const f = sample.federation || {},
    peers = f.peers || [],
    ms = f.members?.rows || [],
    active = ms.filter((m) => m.live && m.scoped);
  const note = peers
    .map(
      (p) =>
        `<a class="issue" href="/edge#agents">${chip(p.channel_state)} ${esc(p.display_name)}<p>${esc(p.identity)} · ${p.pinned ? 'Verified pin' : 'Trust unverified'}</p></a>`,
    )
    .join('');
  let body =
    (note || '<p class="empty">No connected agent evidence.</p>') +
    `<div class="agent-foot">${jump('agents', 'Federation')}${jump('members', active.length + ' / ' + ms.length + ' Risk members live')}${jump('security', 'Security')}</div>`;
  return panel(
    'network',
    body,
    true,
    'Network of agents',
    chip(f.available ? 'Available' : f.enabled ? 'Unavailable' : 'Off', f.available ? 'good' : 'warning'),
  );
}
function checkError(k) {
  const msg =
    errors.get(k) ||
    (sample.federation?.failed?.[k] ? 'The last check failed. Any older result is historical.' : '');
  return msg ? `<div role="alert" class="alert">${esc(msg)}</div>` : '';
}
function agents() {
  const f = sample.federation || {},
    peers = f.peers || [],
    target = peers.find((p) => p.target),
    c = f.comparison;
  const can = !!target?.pinned && target.state === 'federated' && target.channel_state === 'up';
  const identity = panel(
    'federation',
    kv({
      'Local agent': f.identity,
      'Send heartbeat': f.heartbeat_s ? f.heartbeat_s + 's' : null,
      'Receive window': f.receive_window_s ? f.receive_window_s + 's' : null,
      Observed: when(f.at),
    }) +
      table(peers, {
        display_name: 'Agent',
        identity: 'Identity',
        state,
        channel_state: ['Channel', (p) => chip(p.channel_state)],
        pin: ['Trust', (p) => chip(p.pinned ? 'Verified pin' : 'Review', p.pinned ? 'good' : 'warning')],
        target: ['Scope', (p) => (p.target ? 'Fabric peer' : 'Federation')],
      }),
    true,
    'Agent federation',
    jump('members', 'Risk members') + jump('remote', 'Remote members') + jump('jev', 'Jev'),
  );
  let body = checkError('compare') + `<p class="pad">${esc(roleHelp.compare)}</p>`;
  if (!can)
    body += `<div class="alert">${f.device ? esc(f.device) + ' needs a verified, connected peer and an observation grant.' : 'No comparison peer has been selected.'}</div>`;
  if (c) {
    const [a, b] = c.devices;
    const stale = c.stale || c.failed || !can;
    body += `<div class="agent-foot">${chip(stale ? 'Historical' : 'Current', stale ? 'warning' : 'good')}<span>${esc(a)} ${when(c.collected[0])} ↔ ${esc(b)} ${when(c.collected[1])} · ${esc(c.skew_s)}s apart</span><span>${c.cached ? 'Reused' : 'New'} peer read</span></div>`;
    body +=
      '<div class="agent-summary">' +
      Object.entries(c.counts)
        .map(([k, n]) => `<span class="${tone(k)}"><b>${n}</b> ${esc(pretty(k))}</span>`)
        .join('') +
      '</div>';
    if (!stale) body += `<p class="pad">${esc(c.next)}</p>`;
    const ordered = [...c.checks].sort(
      (x, y) =>
        ['fault', 'drift', 'unknown', 'aligned'].indexOf(x.state) -
        ['fault', 'drift', 'unknown', 'aligned'].indexOf(y.state),
    );
    body += table(ordered, {
      layer: 'Layer',
      title: [
        'Check',
        (r) => `<button data-finding="${esc(r.id)}" class="plain">${esc(r.title)} ↗</button>`,
      ],
      state,
      left: [a, (r) => `<div class="evidence">${esc(r.left)}</div>`],
      right: [b, (r) => `<div class="evidence">${esc(r.right)}</div>`],
    });
    if (c.skipped.length)
      body += `<p class="pad">No active evidence for ${esc(c.skipped.join(', '))}. Excluded from totals.</p>`;
    body += `<p class="receipt">Request ${esc(c.task)}</p>`;
  } else
    body +=
      '<p class="empty">Run a comparison for paired evidence, affected switches and the next investigation step.</p>';
  return (
    identity +
    incidentPanel() +
    panel('compare', body, true, 'Fabric comparison', agentActions('compare', can))
  );
}
function checkInfo(row, r) {
  if (!r) return '<p class="empty">No task result yet.</p>';
  const observed = ['cve', 'psirt'].includes(row) ? (r.observed ?? r.at) : r.at;
  const at = Number.isFinite(observed) ? new Date(observed * 1000).toLocaleString() : 'unknown';
  let body = `<div class="agent-foot">${specialistBadge(row, r)}<span>NX-OS ${esc(r.version)}</span><span>Observed ${esc(at)}</span></div>`;
  if (row === 'pyats') {
    body += aetestPanel(r) + subtitle('Parser comparison');
    body += table(r.checks, { key: 'Table', edge: 'Edge', genie: 'Genie', state });
    for (const c of r.checks) {
      if (c.variant && Number.isInteger(c.variant_count))
        body += `<p class="pad"><strong>${esc(c.variant)}</strong> · Genie counted ${esc(c.variant_count)} after normalizing this format in a second parse.</p>`;
    }
    body +=
      '<p class="pad">Values are row counts, except CPU in percent. Only the original Genie parse determines agreement. Check any differences against the source.</p>';
  } else if (row === 'netbox') {
    if (r.state === 'absent') {
      body += '<div class="alert">Missing from inventory. No matching device name.</div>';
      body += kv({
        Candidate: r.device,
        'Detected model': t.version?.model,
        'Observed interfaces': (t.links || []).filter((x) => x.state === 'connected').length,
      });
      body += '<div class="agent-foot"><button data-preview="netbox">Preview onboarding</button></div>';
    } else {
      body += kv({
        Matches: r.count,
        Model: r.model,
        Site: r.site,
        'Connected Ethernet': r.observed,
        Documented: r.documented,
        Missing: r.missing?.join(', '),
      });
    }
  } else if (row === 'psirt') {
    body += `<p class="pad">${esc(r.count)} release matches · ${esc(r.applicability)}</p>`;
    body += table(r.advisories, {
      severity: ['Rating', (a) => chip(a.severity, a.severity === 'Critical' ? 'critical' : 'warning')],
      title: [
        'Cisco advisory',
        (a) =>
          `<a class="evidence" rel="noopener noreferrer" target="_blank" href="https://sec.cloudapps.cisco.com/security/center/content/CiscoSecurityAdvisory/${encodeURIComponent(a.id)}">${esc(a.title)} ↗</a>`,
      ],
      refs: ['CVEs', (a) => a.cves.length],
    });
    if (r.truncated)
      body += '<div class="alert">Cisco results truncated. Review the remaining advisories.</div>';
  } else {
    body += kevCoverage(r.kev);
    if (r.kev?.ids?.length) body += `<div class="alert">Listed in KEV · ${esc(r.kev.ids.join(', '))}</div>`;
    if (r.missing?.length) body += `<div class="alert">Missing from NVD · ${esc(r.missing.join(', '))}</div>`;
    body += table(r.records, {
      id: [
        'CVE',
        (a) =>
          `<a href="https://nvd.nist.gov/vuln/detail/${encodeURIComponent(a.id)}" rel="noopener noreferrer" target="_blank">${esc(a.id)} ↗</a>`,
      ],
      cvss: 'CVSS',
      score: 'Base',
      severity: 'Rating',
      status: 'NVD status',
      kev: [
        'KEV',
        (a) => (r.kev?.ids ? (r.kev.ids.includes(a.id) ? chip('Listed', 'warning') : 'Unlisted') : 'Unknown'),
      ],
    });
  }
  return body;
}
function rolePanel(key) {
  const f = sample.federation || {},
    member = f.members?.rows?.find((m) => m.name === key),
    report = f.reports?.[key];
  const ready = member?.scoped && member?.live && member?.state === 'active';
  let body = `<p class="pad">${esc(roleHelp[key])}</p>` + checkError(key);
  const outcome = sample.specialists?.find((r) => r.role === key);
  if (outcome) body += '<p class="pad">' + esc(outcome.detail) + '</p>';
  if (report?.stale || report?.failed || (report && (!ready || (outcome && !outcome.observed_at))))
    body += '<div class="alert">Historical result. Refresh for current evidence.</div>';
  body += checkInfo(key, report?.result);
  if (report)
    body += `<p class="receipt">${esc(report.member)} · ${when(report.at)} · ${esc(report.task)}</p>`;
  return panel(
    key,
    body,
    false,
    agentNames[key],
    chip(ready ? 'Connected' : member?.state || 'Not enrolled', ready ? 'good' : 'warning') +
      agentActions(key, ready),
  );
}
function members() {
  const m = sample.federation?.members || {},
    list = m.rows || [],
    live = list.filter((r) => r.live && r.scoped);
  return (
    panel(
      'members',
      table(
        list,
        {
          member: 'Identity',
          skill: 'Delegated check',
          state,
          live: [
            'Connection',
            (r) => chip(r.live ? 'Connected' : 'Unavailable', r.live ? 'good' : 'warning'),
          ],
          scoped: ['Scope', (r) => (r.scoped ? 'Verified' : 'Check scope')],
        },
        { empty: m.reason || 'No local Risk is configured.' },
      ) +
        `<div class="agent-foot">${jump('agents', 'Federation')}${jump('remote', 'Remote members')}${jump('jev', 'Jev decisions')}</div>`,
      true,
      m.risk || 'Risk members',
      chip(live.length + ' / ' + list.length + ' live', live.length === 4 ? 'good' : 'warning') +
        agentButton('all', 'Run all four', live.length === 4 && !checking.size),
    ) + ['netbox', 'pyats', 'psirt', 'cve'].map(rolePanel).join('')
  );
}
function controlPlane() {
  return panel(
    'controlplane',
    (t.copp?.policy === null
      ? '<div class="alert">NX-OS reports no attached policy. Review the intended protection before making changes.</div>'
      : '') +
      kv({
        'Attached CoPP policy': t.copp ? (t.copp.policy ?? 'None reported') : 'Unknown',
        'Class drops': 'No measured counters',
      }) +
      '<p class="pad">Confirm the intended policy before diagnosing a control-plane drop.</p>',
  );
}
function securityCards() {
  return controlPlane() + rolePanel('psirt') + rolePanel('cve');
}

async function runAgent(key) {
  if (!Object.hasOwn(agentNames, key) || checking.has(key)) return;
  checking.add(key);
  errors.delete(key);
  render();
  try {
    const res = await fetch(key === 'compare' ? '/edge/api/compare' : '/edge/api/member/' + key + '/check', {
      method: 'POST',
      headers: { 'X-Edge-Action': 'check-' + key },
      signal: AbortSignal.timeout(40000),
    });
    if (res.status === 401) {
      location.assign('/');
      return;
    }
    const output = await res.json();
    if (!res.ok || !output.ok) throw Error(output.error || 'No verified member result.');
  } catch (e) {
    errors.set(
      key,
      e.name === 'TimeoutError' ? 'Timed out. Refresh to reconcile the task first.' : e.message,
    );
  } finally {
    checking.delete(key);
    await refresh();
    render();
  }
}
document.addEventListener('click', async (e) => {
  const b = e.target.closest('button');
  if (!b || b.disabled) return;
  const { purpose, question, run, finding, preview } = b.dataset;
  if (purpose)
    openDetail(
      `<h2>${esc(agentNames[purpose])}</h2><p>${esc(roleHelp[purpose])}</p><p>Only a fixed read is delegated. There is no change permission in this check.</p>`,
    );
  if (question) {
    askInChat(
      question === 'compare'
        ? 'Compare both switches. What should I check first?'
        : 'Explain the latest ' + agentNames[question] + ' member result.',
    );
  }
  if (run === 'all') {
    if (checking.size) return;
    checking.add('all');
    try {
      await Promise.all(['netbox', 'pyats', 'psirt', 'cve'].map(runAgent));
    } finally {
      checking.delete('all');
      await refresh();
      render();
    }
  } else if (run) await runAgent(run);
  if (finding) {
    const cmp = sample.federation?.comparison,
      c = cmp?.checks.find((r) => r.id === finding);
    if (c)
      openDetail(
        `<h2>${esc(c.title)}</h2>${chip(c.state)}<p>${esc(c.layer)} · ${esc(c.sources.join(', '))}</p>${kv({ [cmp.devices[0]]: c.left, [cmp.devices[1]]: c.right })}<h3>${cmp.stale ? 'Historical evidence' : c.affected.length ? 'Inspect ' + esc(c.affected.join(', ')) : 'If the views disagree'}</h3><p>${esc(c.next)}</p>`,
      );
  }
  if (preview === 'netbox') {
    const ports = (t.links || []).filter((r) => r.state === 'connected' && r.interface.startsWith('Eth'));
    openDetail(
      `<h2>NetBox onboarding preview</h2><p>Local discovery only. Verify the site, role and model before creating a device.</p>${kv({ Device: t.host, Model: t.version?.model, Platform: 'NX-OS' })}${subtitle('Connected interfaces')}${table(ports, { interface: 'Name', mtu: 'MTU', state })}${subtitle('Address candidates')}${table(
        (t.interface || []).filter((r) => r.vrf !== 'management' && r.ip),
        { interface: 'Interface', vrf: 'VRF', ip: 'Address' },
      )}<p>No inventory changes were sent.</p>`,
    );
  }
});

function askInChat(text) {
  try {
    sessionStorage.setItem('nexus.draft.' + sample.scope, JSON.stringify({ at: Date.now(), text }));
  } catch {
    /* Chat remains accessible when storage is blocked. */
  }
  location.assign('/chat');
}

function trendPlot(key, label, unit, max) {
  const points = (sample.history || []).filter((x) => Number.isFinite(x[key]) && Number.isFinite(x.at));
  if (!points.length) return `<div class="mini-plot"><b>${esc(label)}</b><span>No samples</span></div>`;
  const last = points[points.length - 1],
    earliest = points[0],
    span = Math.max(1, last.at - earliest.at);
  const ceiling = max || Math.max(1, ...points.map((x) => x[key]));
  let previous,
    dots = '';
  const path = points
    .map((item, i) => {
      const gap = i === 0 || item.at - previous > 150;
      previous = item.at;
      const x = (((item.at - earliest.at) / span) * 278 + 1).toFixed(1),
        y = (57 - (54 * item[key]) / ceiling).toFixed(1);
      if (gap || i === points.length - 1)
        dots += '<circle cx="' + x + '" cy="' + y + '" r="1.6" fill="currentColor"/>';
      return (gap ? 'M' : 'L') + x + ' ' + y;
    })
    .join(' ');
  return `<div class="mini-plot"><b>${esc(label)}</b><strong>${esc(last[key])}${esc(unit)}</strong>
    ${
      points.length > 1
        ? `<svg viewBox="0 0 280 60" preserveAspectRatio="none" role="img" aria-label="${esc(label)} history">
    <path d="M0 57 H280 M0 30 H280 M0 3 H280" class="ruler"/><path class="series" d="${path}"/>${dots}</svg>`
        : '<span>Waiting for another sample</span>'
    }
    <span>${esc(when(earliest.at))} – ${esc(when(last.at))} · ${points.length} reads</span></div>`;
}
function operations() {
  const runtime = sample.runtime || {};
  const mem = (v) => (v == null ? 'Unknown' : v + ' MiB');
  const clock = t.clock || {},
    zone = t.environment || {},
    license = t.license || {};
  const optic = t.optics || [],
    counters = t.counters || {};
  const active = new Set((t.links || []).filter((v) => v.state === 'connected').map((r) => r.interface));
  const ports = optic
    .filter((r) => active.has(r.interface) || r.status === 'present')
    .map((r) => ({
      ...r,
      fcs: counters[r.interface]?.['FCS-Err'],
      drops: counters[r.interface]?.OutDiscards,
    }));
  const hot = (t.storm || []).filter((r) => r.drops > 0 || active.has(r.interface));
  const selected = t.ntp?.find((r) => r.selected);
  const sync =
    clock.synchronized === false
      ? 'Unconfirmed · check time source'
      : selected
        ? 'Selected peer ' + selected.peer
        : 'No verified association';
  const apps = panel(
    'runtime',
    kv({
      'Container memory': mem(runtime.used_mib),
      'Container limit': mem(runtime.limit_mib),
      'Process uptime': age(runtime.uptime_s),
      Mode: runtime.mode,
      'Collector duration': sample.duration ? sample.duration + 's' : null,
      'Evidence age': age(sample.age),
      'Retained observations': sample.history?.length,
    }) + '<p class="pad">The switch and this application have separate memory budgets.</p>',
  );
  const trends = panel(
    'trends',
    '<div class="trends">' +
      trendPlot('cpu', 'Switch CPU', '%', 100) +
      trendPlot('memory', 'Switch memory', '%', 100) +
      trendPlot('endpoints', 'Endpoint bindings', '') +
      trendPlot('hottest', 'Hottest sensor', ' °C') +
      '</div>',
    true,
    'Recent measurements',
    jump('changes', 'Inspect samples'),
  );
  const hardware = panel(
    'hardware',
    table(t.modules || [], { slot: 'Slot', model: 'Model', ports: 'Ports', state }) +
      subtitle('Environment') +
      kv({
        'Fan readings': zone.fans?.length,
        'Power readings': zone.power?.length,
        'Temperature sensors': zone.temperatures?.length,
      }) +
      table(
        zone.temperatures || [],
        { module: 'Module', sensor: 'Sensor', celsius: '°C', minor: 'Minor °C', major: 'Major °C', state },
        { empty: 'No temperature readings provided.' },
      ) +
      (zone.fans?.length ? table(zone.fans, { name: 'Fan', state }) : '') +
      (zone.power?.length ? table(zone.power, { name: 'Supply', state }) : ''),
  );
  const optics = panel(
    'physical',
    table(
      ports,
      { interface: 'Port', status: 'Transceiver', fcs: 'FCS errors', drops: 'Output discards' },
      { empty: 'No active optics readings.' },
    ) + '<p class="pad">Connected ports and installed optics. Counters are cumulative.</p>',
  );
  const tree = panel(
    'tree',
    table(
      t.tree || [],
      {
        vlan: 'VLAN',
        root: 'Root bridge',
        local: ['Location', (r) => (r.local == null ? 'Unknown' : r.local ? 'This switch' : 'Remote')],
        port: 'Port',
        role: 'Role',
        state,
        cost: 'Cost',
      },
      { empty: 'No per-VLAN role information.' },
    ),
    true,
  );
  const stability = panel(
    'stability',
    table(
      hot,
      { interface: 'Port', drops: 'Suppressed frames', action: 'Action' },
      { empty: 'No storm-control readings.' },
    ) + '<p class="pad">Connected ports and any port with cumulative storm-control discards.</p>',
  );
  const time = panel(
    'time',
    kv({ 'Switch clock': clock.display, 'Reported source': clock.source, Synchronization: sync }) +
      table(
        t.ntp || [],
        { peer: 'NTP peer', selected: ['Selected', (r) => (r.selected ? 'Yes' : 'No')] },
        { empty: sample.optional_errors?.ntp ? 'NTP peer data unavailable.' : 'No NTP associations reported.' },
      ),
  );
  const policy = controlPlane();
  const access = panel(
    'identity',
    kv({
      'Default login': t.aaa?.default,
      'Console login': t.aaa?.console,
      SSH: t.ssh ? 'Version ' + t.ssh.version + ' · ' + t.ssh.state : 'Unknown',
      'License authorization': license.authorization,
    }) + table(license.packages || [], { package: 'Package', state }, { empty: 'No license usage records.' }),
  );
  const ipv6 = panel(
    'ipv6',
    table(
      rows('ipv6'),
      { vrf: 'VRF', interface: 'Port', address: 'Address', state },
      { empty: 'No IPv6 interface addresses reported.' },
    ) + table(rows('routes6'), { vrf: 'VRF', prefix: 'IPv6 route' }, { empty: 'No IPv6 prefixes reported.' }),
  );
  return trends + apps + time + hardware + optics + policy + qosPolicy() + access + stability + tree + ipv6;
}

function eventTable(events) {
  return table(
    events,
    {
      received_at: ['Received', (r) => esc(new Date(r.received_at * 1000).toLocaleString())],
      source_feed: 'Feed',
      severity_name: [
        'Severity',
        (r) => chip(r.severity_name, r.severity <= 3 ? 'critical' : r.severity === 4 ? 'warning' : ''),
      ],
      component: 'Component',
      message: 'Message',
    },
    { all: true, empty: 'No retained events match these filters.' },
  );
}
function eventDetails() {
  const stats = sample.event_stats || {};
  openDetail(`<h2>Device event history</h2>
   <p>${esc(stats.stored)} retained · ${esc(stats.shed_count)} shed · ${esc(stats.trimmed)} trimmed</p>
   <form id="event-search" class="filters"><label>Text<input name="q" type="search" maxlength="120" placeholder="Message contains…"></label>
   <label>Severity<select name="severity"><option value="7">All severities</option><option value="5">Notice or higher</option><option value="4">Warning or higher</option><option value="3">Error or higher</option><option value="2">Critical or higher</option></select></label>
   <label>Window<select name="seconds"><option value="86400">24 hours</option><option value="3600">1 hour</option><option value="900">15 minutes</option></select></label>
   <button class="primary">Search</button></form>
   <p id="event-status" role="status">Recent events</p><section id="event-results">${eventTable(sample.events || [])}</section>`);
  const form = $('event-search'),
    status = $('event-status'),
    results = $('event-results');
  form.onsubmit = async (e) => {
    e.preventDefault();
    const b = form.querySelector('button');
    b.disabled = true;
    status.textContent = 'Reading retained events…';
    try {
      const query = new URLSearchParams(new FormData(form));
      const match = await get('/edge/api/timeline?' + query);
      results.innerHTML = eventTable(match.events);
      status.textContent =
        match.events.length === 200
          ? 'Newest 200 results. Narrow the filters for older events.'
          : match.events.length + ' results';
    } catch {
      results.textContent = '';
      status.textContent = 'Could not refresh the event history.';
    } finally {
      b.disabled = false;
    }
  };
}
document.addEventListener('click', (e) => {
  if (e.target.closest('[data-event-history]')) eventDetails();
});

function incidentPanel(compact = false) {
  const j = sample.federation?.incidents;
  if (!j?.enabled)
    return compact
      ? ''
      : panel(
          'incidents',
          '<p class="empty">Continuous incident observation is unavailable on this agent.</p>',
          true,
          'Incident watch',
        );
  const receipts = j.delivery || {},
    remote = j.remote,
    active = j.active || [];
  const now = Date.now() / 1000;
  const receipt = (name, row) =>
    `<div class="delivery"><span>${esc(pretty(name))}</span>${chip(row.state, row.state === 'acknowledged' ? 'good' : 'warning')}<small>${row.state === 'acknowledged' ? 'Inventory ' + esc(row.version) + ' · ' + esc(when(row.at)) : 'No current receipt'}</small></div>`;
  const badge = chip(
    j.available ? active.length + ' open' : 'Unavailable',
    !j.available || active.length ? 'warning' : '',
  );
  let text = j.available
    ? ''
    : '<div class="alert">Incident watch is unavailable. Treat the retained evidence as historical.</div>';
  text +=
    '<div class="deliveries">' +
    Object.entries(receipts)
      .map(([k, r]) => receipt(k, r))
      .join('') +
    '</div>';
  if (
    j.available &&
    Number.isFinite(remote?.at) &&
    Number.isFinite(remote.expires) &&
    remote.at <= now + 5 &&
    now <= remote.expires &&
    remote.expires <= remote.at + 150
  ) {
    const tags = remote.conditions.map((t) => esc(t.topic) + ' · ' + esc(t.phase)).join(', ');
    const flag =
      remote.status === 'red' ? chip('Critical', 'critical') : remote.open ? chip('Review', 'warning') : '';
    text += `<p class="pad">${flag} <strong>${esc(sample.federation.device || 'Peer')} reported ${esc(remote.open)} open</strong> · ${esc(remote.uncertain)} uncertain · ${esc(when(remote.at))}${remote.current ? '' : ' · ' + chip('Incomplete', 'warning')}${tags ? ' · ' + tags : ''}</p>`;
  } else text += '<p class="pad">No current peer incident report.</p>';
  text +=
    '<p class="pad">Incident watch excludes specialist findings. Check each switch’s Risk members for security and inventory results.</p>';
  const detail = (row) =>
    `<div class="incident"><div>${chip(row.phase, row.phase === 'resolved' ? 'good' : row.severity === 'critical' ? 'critical' : 'warning')} <strong>${esc(row.title)}</strong> · ${esc(row.scope)} · ${esc(when(row.closed || row.last))}${row.stale ? ' · Historical evidence' : ''}${row.corroborated ? ' · Both switches affected' : ''}</div><p>${esc(row.detail)}</p><p>${esc(row.why)}</p><p><b>Next check</b> · ${esc(row.next)}</p></div>`;
  if (active.length)
    text += active
      .slice(0, compact ? 1 : active.length)
      .map(detail)
      .join('');
  else if (j.available) text += '<p class="pad">No local incidents are open.</p>';
  if (compact)
    text += '<div class="agent-foot">' + jump('agents', 'Review incidents and delivery') + '</div>';
  else {
    const last = j.pair;
    if (last)
      text += `<div class="agent-foot">${chip(last.stale ? 'Historical' : 'Last paired read', last.stale ? 'warning' : 'good')} ${esc(when(last.at))} · ${esc(last.counts.aligned)} aligned · ${esc(last.counts.fault)} faults · ${esc(last.counts.drift)} differences · ${esc(last.counts.unknown)} unknown</div>`;
    text += `<p class="pad">${esc(j.attempts)} of ${esc(j.limit)} automatic reads in the past day. Two distinct clean observations are required for recovery. A receipt confirms delivery to the agent. Human review and configuration changes are separate.</p>`;
    if (j.history?.length) text += subtitle('Recent recoveries') + j.history.slice(0, 6).map(detail).join('');
  }
  return panel('incidents', text, true, 'Incident watch', badge);
}
