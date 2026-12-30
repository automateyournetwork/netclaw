'use strict';
/* All fields below come from the authenticated, device-bound projection.
   The export and the capture share a sample, never sum them as two sources. */
function byteSize(value) {
  if (!Number.isFinite(value)) return '—';
  const i = Math.max(0, Math.min(3, Math.floor(Math.log(Math.max(1, value)) / Math.log(1024))));
  return (
    (value / 1024 ** i).toLocaleString(undefined, { maximumFractionDigits: 1 }) +
    ' ' +
    ['B', 'KiB', 'MiB', 'GiB'][i]
  );
}
function observedWindow(v) {
  return v.finished && Number.isFinite(v.started) && v.finished >= v.started
    ? when(v.finished) + ' · ' + (v.finished - v.started).toFixed(1) + 's window'
    : 'No window';
}
function sourceButton(kind, question) {
  return `<button data-observation="${kind}">Why?</button><button data-traffic-ask="${esc(question)}">Ask ↗</button>`;
}
function trafficPulse() {
  const v = sample.traffic || { state: 'off' };
  const ports = (v.ports || [])
    .filter((p) => ['observed', 'quiet'].includes(p.state))
    .map((p) => (p.state === 'quiet' ? { ...p, records: 0, frames: 0 } : p));
  const sum = (rows, field) =>
    rows.length && rows.every((p) => Number.isFinite(p[field]))
      ? rows.reduce((n, p) => n + p[field], 0)
      : null;
  const tile = (target, name, value, note) =>
    `<a href="/edge#${target}"><span>${esc(name)} ↗</span><strong>${esc(value)}</strong><small>${esc(note)}</small></a>`;
  const formats = ['IPFIX', 'NetFlow v9']
    .map((format) => {
      const measured = ports.filter((p) => p.format === format);
      return tile('traffic', format, sum(measured, 'records'), 'sampled records');
    })
    .join('');
  const total = sum(ports, 'frames');
  const drops = sum(t.queue_counts || [], 'dropped');
  const history = (v.history || []).slice(-16);
  const max = Math.max(1, ...history.map((w) => w.flows));
  const bars = history
    .map((w, i) => {
      const height = Math.max(1, Math.round((w.flows / max) * 30));
      return `<rect x="${i * 8}" y="${31 - height}" width="5" height="${height}" rx="1"><title>${esc(when(w.at))} · ${esc(w.flows)} records · ${esc(w.state)}</title></rect>`;
    })
    .join('');
  const spark = history.length
    ? `<a class="pulse-plot" href="/viz#volume"><span>Window history ↗</span><svg role="img" aria-label="Sampled flow records by window" viewBox="0 0 128 32" preserveAspectRatio="none">${bars}</svg><small>${history.length} ${history.length === 1 ? 'window' : 'windows'} · peak ${esc(Math.max(...history.map((w) => w.flows)))}</small></a>`
    : '';
  const links = `<div class="pulse">${formats}${tile('capture', 'Capture', total, 'IPv4 headers')}${tile('qos', 'QoS', t.queuing?.length, drops == null ? 'classes · drops unknown' : 'classes · ' + drops + ' drops')}${spark}</div>`;
  const detail = v.ports ? observedWindow(v) : 'No active window';
  return panel(
    'signal',
    links +
      '<div class="agent-foot"><span>' +
      esc(v.source || 'Fabric collector') +
      ' · ' +
      esc(detail) +
      '</span>' +
      jump('remote', 'Remote members') +
      jump('jev', 'Jev decisions') +
      jump('diagnostics', 'Diagnostics') +
      '</div>',
    true,
    'Fabric traffic',
    chip(v.state),
  );
}
function signalBars(list, label, value, format) {
  if (!list?.length) return '<p class="empty">No measurements in this interval.</p>';
  const max = Math.max(1, ...list.map(value));
  return `<ol class="signal-bars">${list.map((r) => `<li><span>${esc(label(r))}</span><meter min="0" max="${max}" value="${value(r)}" aria-label="${esc(label(r))}"></meter><b>${esc(format(value(r)))}</b></li>`).join('')}</ol>`;
}
function trafficWindow(v, kind) {
  const caption = kind === 'capture' ? 'Header observation' : 'Flow observation';
  const ask = sourceButton(
    kind,
    kind === 'capture' ? 'What did the packet capture see?' : 'Which NetFlow and IPFIX records arrived?',
  );
  if (!v.ports) {
    const why = {
      off: 'The on-box observer is not enabled.',
      unavailable: 'The observer or identity could not be verified.',
      stale: 'The last observation expired.',
    };
    return panel(
      'window',
      `<p class="pad">${esc(why[v.state] || 'No validated observation.')} There are no current traffic totals.</p>`,
      true,
      caption,
      chip(v.state) + ask,
    );
  }
  return panel(
    'window',
    `<div class="obs-note"><div><strong>${esc(observedWindow(v))}</strong><p>Software export on ${esc(t.host)} · Up to ${v.limit} IPv4 headers per selected port · ${v.snaplen} bytes each</p></div><a href="/edge#${kind === 'capture' ? 'traffic' : 'capture'}">${kind === 'capture' ? 'Inspect flows' : 'Inspect headers'} ↗</a></div>` +
      table(v.ports, {
        interface: 'Port',
        format: 'Local export',
        state,
        frames: ['Headers', (r) => esc(r.frames ?? (r.state === 'quiet' ? 0 : null))],
        records: ['Records', (r) => esc(r.records ?? (r.state === 'quiet' ? 0 : null))],
        bytes: ['IP bytes', (r) => byteSize(r.bytes ?? (r.state === 'quiet' ? 0 : null))],
        limit: ['Limit reached', (r) => (r.limit ? 'Yes' : r.state === 'observed' ? 'No' : '—')],
      }) +
      '<p class="pad">A quiet port had no matching frames during this window. A packet can be seen on multiple ports. Counts describe sampled observations and cannot measure line rate.</p>',
    true,
    caption,
    chip(v.state) + ask,
  );
}
function traffic() {
  const v = sample.traffic || { state: 'off' },
    sum = v.summary;
  let html = trafficWindow(v, 'traffic');
  if (!sum) return html;
  const detail = {
    interface: 'Port',
    format: 'Format',
    src: ['Source', (r) => linkLookup(r.src)],
    sport: 'Src port',
    dst: ['Destination', (r) => linkLookup(r.dst)],
    dport: 'Dst port',
    proto: 'Protocol',
    dscp: 'DSCP',
    packets: 'Packets',
    bytes: ['IP bytes', (r) => byteSize(r.bytes)],
  };
  if (v.records)
    html += panel(
      'records',
      table(v.records, detail, { empty: 'No matching records in this window.' }) +
        (v.records.length < v.count
          ? `<p class="pad">Largest ${v.records.length} of ${v.count} records in this sample.</p>`
          : ''),
      true,
      'Latest flow records',
    );
  else
    html += panel(
      'records',
      '<p class="pad">Sign in with an approver role to inspect addresses. Aggregate measurements are available below.</p>',
      true,
      'Record access',
    );
  html += panel(
    'flow-history',
    `<p class="pad">${v.history.length} retained windows · ${sum.flows} flow records · ${sum.packets} packets · ${byteSize(sum.bytes)} IP bytes</p>` +
      signalBars(
        v.history.slice(-10),
        (r) => when(r.at) + ' · ' + r.flows + ' records',
        (r) => r.bytes,
        byteSize,
      ),
    false,
    'Observed windows · last 15 min',
  );
  html += panel(
    'services',
    signalBars(
      sum.ports,
      (r) => r.key,
      (r) => r.bytes,
      byteSize,
    ),
    false,
    'Protocols & destination ports · 15 min',
  );
  if (sum.talkers)
    html += panel(
      'talkers',
      signalBars(
        sum.talkers,
        (r) => r.key,
        (r) => r.bytes,
        byteSize,
      ),
      false,
      'Top sources · 15 min',
    );
  html += dscpPanel();
  if (sum.conversations)
    html += panel(
      'conversations',
      table(sum.conversations, {
        key: ['Source → destination', (r) => esc(r.key.replace('>', ' → '))],
        packets: 'Packets',
        flows: 'Records',
        bytes: ['IP bytes', (r) => byteSize(r.bytes)],
      }),
      true,
      'Top conversations · 15 min',
    );
  return html;
}
function capture() {
  const v = sample.traffic || { state: 'off' };
  let html = trafficWindow(v, 'capture');
  if (!v.ports) return html;
  if (!v.headers)
    return (
      html +
      panel(
        'headers',
        '<p class="pad">Header details are restricted to an authenticated approver.</p>',
        true,
        'Packet access',
      )
    );
  const choices = v.ports
    .filter((p) => p.frames)
    .map((p) => `<button data-port-focus="${esc(p.interface)}">${esc(p.interface)} · ${p.frames}</button>`)
    .join('');
  return (
    html +
    panel(
      'headers',
      `<div class="obs-note"><p>First eight headers per observed port. Select a row for details. The raw capture stays on this switch.</p><div>${choices}<button data-port-focus="">All</button></div></div>` +
        table(
          v.headers,
          {
            at: [
              'Time',
              (r) =>
                `<button class="plain" data-header="${v.headers.indexOf(r)}">${when(r.at)}.${String(Math.floor(r.at * 1000) % 1000).padStart(3, '0')} ↗</button>`,
            ],
            interface: 'Port',
            protocol: 'Protocol',
            src: 'Source',
            src_port: 'Src port',
            dst: 'Destination',
            dst_port: 'Dst port',
            wire: 'Wire bytes',
            ip_bytes: 'IP bytes',
          },
          { empty: 'No matching packet headers in this window.' },
        ),
      true,
      'Packet headers',
    )
  );
}
function dscpPanel() {
  const v = sample.traffic || {};
  const rows = v.summary?.dscp;
  return panel(
    'dscp',
    signalBars(
      rows,
      (r) => 'DSCP ' + r.dscp,
      (r) => r.packets,
      (v) => v.toLocaleString() + ' packets',
    ) +
      '<p class="pad">Observed markings across the retained windows. A DSCP value alone does not identify the egress queue.</p>',
    false,
    'Traffic markings · 15 min',
  );
}
function qosPolicy() {
  return panel(
    'qos',
    table(
      t.qos || [],
      { policy: 'Policy', name: 'Class', group: 'Group', mtu: 'MTU' },
      { empty: 'No class bindings reported.' },
    ) +
      '<p class="pad">Network QoS assigns the class MTU. <a href="/edge#qos">Inspect scheduling & counters ↗</a></p>',
  );
}
function quality() {
  const policy = panel(
    'scheduling',
    table(
      t.queuing || [],
      {
        policy: 'Policy',
        name: 'Class',
        direction: 'Direction',
        priority: 'Priority',
        remaining: ['Remaining bandwidth', (r) => pct(r.remaining)],
        statistics: 'Statistics',
      },
      { empty: 'No queuing policy was verified.' },
    ) +
      '<p class="pad">Remaining bandwidth is the configured share after priority service. A zero share is an explicit policy value.</p>',
    true,
    'Queuing policy',
    sourceButton('qos', 'Explain QoS, queue scheduling and drops.'),
  );
  const counts = t.queue_counts;
  const measured = counts?.length > 0;
  const status = measured ? 'observed' : Array.isArray(counts) ? 'no counters' : 'unavailable';
  const text = Array.isArray(counts)
    ? 'The switch returned slot headings without queue counters. Transmits, drops and utilization remain unknown.'
    : 'No verified counter response. Check Evidence for this read.';
  const queues = panel(
    'queues',
    measured
      ? table(counts, {
          interface: 'Egress port',
          group: 'Group',
          sent: 'Transmitted packets',
          dropped: 'Dropped packets',
        })
      : `<p class="pad">${esc(text)}</p>`,
    false,
    'Hardware queue counters',
    chip(status),
  );
  return (
    policy +
    qosPolicy() +
    queues +
    panel(
      'queue-bindings',
      table(
        t.queue_ports || [],
        { interface: 'Port', direction: 'Direction', policy: 'Service policy' },
        { empty: 'No port bindings were returned.' },
      ),
      false,
      'Applied service policies',
    ) +
    dscpPanel()
  );
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b || b.disabled) return;
  const data = b.dataset;
  if (data.trafficAsk) askInChat(data.trafficAsk);
  if (Object.hasOwn(data, 'portFocus')) {
    $('filter').value = data.portFocus;
    $('filter').dispatchEvent(new Event('input'));
  }
  if (data.observation) {
    if (data.observation === 'qos')
      return showWhy(
        sample.cards.find((c) => c.id === 'qos'),
        'qos',
      );
    openDetail(
      '<h2>How the switch measures traffic</h2><p>The local observer samples selected fabric ports. Only IPv4 TCP, UDP, ICMP echo and OSPF headers in the configured scope are eligible. Management interfaces, fragmented traffic and application payloads are excluded.</p><p>Each port produces IPFIX or NetFlow v9 in software. Edge validates the template and records against the matching headers before counting them. The local handoff uses no external flow collector or hardware export.</p><p>Samples expire after 150 seconds. An unavailable or rejected observation cannot establish zero traffic.</p>',
    );
  }
  if (Object.hasOwn(data, 'header')) {
    const row = sample.traffic?.headers?.[Number(data.header)];
    if (!row) return;
    openDetail(
      `<h2>${esc(row.protocol)} header · ${esc(row.interface)}</h2>` +
        kv({
          'Capture time': new Date(row.at * 1000).toISOString(),
          Source: row.src,
          'Source port': row.src_port || '—',
          Destination: row.dst,
          'Destination port': row.dst_port || '—',
          'IP bytes': row.ip_bytes,
          'Wire bytes': row.wire,
          'Captured bytes': sample.traffic.snaplen,
        }) +
        '<p>The data displayed here was decoded from the current local packet window. No payload was retained.</p>',
    );
  }
});
