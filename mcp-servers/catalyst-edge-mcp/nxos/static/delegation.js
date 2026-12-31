'use strict';
// Only opaque fingerprints for server-authored requests cross this boundary.
let directoryData,
  directoryAt = 0,
  directoryBusy = false,
  remoteNotice = '',
  remoteTimer;
const queued = new Set();
const remoteTitles = {
  netbox: 'NetBox',
  pyats: 'pyATS & Genie',
  psirt: 'Cisco PSIRT',
  cve: 'NVD · CVE',
  'jev-status': 'Jev readiness',
};
const remoteTitle = (code) => remoteTitles[code] || pretty(code.replace(/^jev-/, '').replaceAll('-', ' '));
const remotePending = (status) => ['submitted', 'working'].includes(status);
function inspectingRemote() {
  return page === 'remote' || page === 'jev';
}
function ensureDirectory() {
  if (inspectingRemote() && !directoryBusy && Date.now() - directoryAt > 10000) readDirectory();
}
function showJobs() {
  if (inspectingRemote() && !busyContent() && !document.hidden) render();
}
function scheduleReads() {
  clearTimeout(remoteTimer);
  if (directoryData?.jobs?.some((j) => remotePending(j.state)))
    remoteTimer = setTimeout(() => {
      if (inspectingRemote() && !document.hidden) readDirectory();
    }, 2500);
}
function remoteHeaders(action) {
  return {
    method: 'POST',
    headers: { 'X-Edge-Action': 'delegate-' + action },
    signal: AbortSignal.timeout(42000),
  };
}
async function readDirectory(refresh = false) {
  if (directoryBusy) return;
  directoryBusy = true;
  if (refresh) {
    remoteNotice = 'Refreshing pinned inventories…';
    showJobs();
  }
  try {
    const path = '/edge/api/remote';
    if (refresh) {
      const r = await fetch(path, remoteHeaders('refresh'));
      if (r.status === 401) return location.assign('/');
      if (!r.ok) throw Error();
      directoryData = await r.json();
    } else directoryData = await get(path);
    remoteNotice = '';
  } catch {
    directoryData = undefined;
    remoteNotice = 'Cannot verify the current directory. Check the peer and retry the inventory read.';
  } finally {
    directoryAt = Date.now();
    directoryBusy = false;
    showJobs();
    scheduleReads();
  }
}
function specialistBadge(role, result) {
  if (role === 'pyats' && result.state === 'agrees') return chip('Parser values agree', '');
  if (role === 'pyats' && result.state === 'review') return chip('Review parser differences', 'warning');
  if (role === 'cve' && result.state === 'verified') return chip('NVD records retrieved', '');
  if (role === 'psirt' && result.state === 'advisories_found')
    return chip('Review release matches', 'warning');
  return chip(result.state);
}
function kevCoverage(kev) {
  const listed = Array.isArray(kev?.ids) ? kev.ids.length : kev?.listed;
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(kev?.date) ||
    !Number.isInteger(kev.checked) ||
    kev.checked < 1 ||
    kev.checked > 100 ||
    !Number.isInteger(listed) ||
    listed < 0 ||
    listed > kev.checked
  )
    return '<p class="pad">CISA KEV coverage unknown.</p>';
  return (
    '<p class="pad"><strong>CISA KEV · ' +
    esc(kev.date) +
    '</strong> · ' +
    esc(listed) +
    ' of ' +
    esc(kev.checked) +
    ' listed. Check applicability on this switch.</p>'
  );
}
function aetestPanel(result) {
  const resources = result.checks?.find((r) => r.key === 'resources');
  const limit = (label, value) =>
    Number.isFinite(value) && value >= 0 && value <= 100
      ? `${label} ${value}% · limit 90%`
      : `${label} at or below 90%`;
  const sections = {
    ospf: 'OSPF neighbors full',
    isis: 'IS-IS adjacencies up',
    evpn: 'EVPN sessions established',
    nve: 'NVE peers up',
    vni: 'VNIs up',
    cpu: limit('CPU', resources?.genie),
    memory: limit('Memory', resources?.memory),
  };
  const cases = result.aetest;
  if (
    !cases ||
    Object.keys(cases).length !== Object.keys(sections).length ||
    !Object.keys(sections).every((k) => ['passed', 'failed', 'unknown'].includes(cases[k]))
  )
    return '<p class="pad">No complete AEtest result.</p>';
  const rows = Object.entries(sections).map(([key, rule]) => ({ rule, outcome: cases[key] }));
  return (
    subtitle('AEtest · observed health') +
    table(
      rows,
      {
        rule: 'Condition',
        outcome: [
          'Outcome',
          ({ outcome }) =>
            chip(outcome, outcome === 'passed' ? 'good' : outcome === 'failed' ? 'critical' : 'warning'),
        ],
      },
      { all: true },
    )
  );
}
function remoteReceipt(job) {
  if (!job) return '';
  const jobState = job.state;
  const labels = {
    working: 'Awaiting a signed peer response…',
    submitted: 'Submitted. Waiting for the peer…',
    changed: 'Evidence changed. Review the new request before sending.',
    busy: 'A check is active or in its cooldown.',
    denied: 'The receiver denied this request. Check its exact read grant.',
    withdrawn: 'Current trust or inventory could not be verified. This result was withdrawn.',
    expired: 'The observation expired. Request a new check for current evidence.',
    failed: 'The peer reported a failure. Verify the member and its source.',
    unconfirmed: 'Outcome unknown. Check the Border task ledger before trying again.',
    unverified: 'No valid typed evidence was returned.',
  };
  if (jobState !== 'completed')
    return `<p class="pad" role="status">${esc(labels[jobState] || jobState)}</p>`;
  const r = job.result;
  let body = `<div class="agent-foot">${specialistBadge(r.member, r)}<span>${esc(job.ref)} · ${esc(when(r.at ?? job.received))}</span></div>`;
  if (r.advisory_only) {
    if (r.state === 'ready' || r.state === 'not_ready')
      return (
        body +
        kv({
          Enabled: r.enabled ? 'Yes' : 'No',
          'Provider ready': r.ready ? 'Yes' : 'No',
          Scope: 'Advisory only',
        })
      );
    if (r.probability != null)
      return (
        body +
        kv({
          'Probability of yes': (r.probability * 100).toFixed(1) + '%',
          Assessment: r.assessment.slice(0, 12),
        }) +
        '<p class="pad">A judgment on the stated question. No approval or action was issued.</p>'
      );
    return (
      body +
      '<p class="pad">No decision score was returned. Respect the provider’s disclosure and budget settings.</p>'
    );
  }
  body += kv({ Switch: r.device, 'NX-OS': r.version });
  if (r.checks)
    return (
      body +
      aetestPanel(r) +
      subtitle('Parser comparison') +
      table(r.checks, {
        key: 'Evidence',
        edge: 'Edge',
        genie: 'Genie',
        variant_count: 'Second parse',
        state,
      }) +
      '<p class="pad">The first parse sets the result. A parser disagreement alone cannot establish a network failure.</p>'
    );
  if (r.member === 'netbox')
    return (
      body +
      kv({ Matches: r.count, 'Observed ports': r.observed, 'Documented ports': r.documented }) +
      (r.state === 'absent'
        ? '<p class="pad">No matching entry. The member made no inventory changes.</p>'
        : '')
    );
  return (
    body +
    kv({
      [r.member === 'cve' ? 'NVD records' : 'Release matches']: r.count,
      'Provider observation': Number.isFinite(r.provider_at)
        ? new Date(r.provider_at * 1000).toLocaleString()
        : 'Unknown',
      ...(r.missing == null ? {} : { Missing: r.missing }),
    }) +
    (r.member === 'cve' ? kevCoverage(r.kev) : '') +
    (r.truncated ? '<p class="pad">The advisory or CVE list is incomplete.</p>' : '') +
    (r.state === 'no references'
      ? '<p class="pad">No Cisco references to check. Vulnerability status is unknown.</p>'
      : '') +
    '<p class="pad">' +
    r.ids.map(esc).join(' · ') +
    '</p><p class="pad">Verify platform, feature and exposure before acting. Compare common IDs across switches before counting findings.</p>'
  );
}
function directoryView(jev) {
  const items = directoryData?.rows?.filter((x) => x.code.startsWith('jev-') === jev) || [];
  const dest = jev ? directoryData?.parent : directoryData?.device;
  const refresh = `<button data-sync-directory ${directoryBusy ? 'disabled' : ''}>Refresh inventory</button>`;
  const status =
    remoteNotice ||
    (!directoryData
      ? 'Reading the on-box Border…'
      : !items.length
        ? 'No peer was configured for this role.'
        : '');
  const overview = jev
    ? 'The parent’s Jev member can review a fixed, sanitized question. It cannot approve or execute a change. Each decision can use the existing provider budget.'
    : 'The paired switch runs each check with its own scoped Risk member. Your results stay in this browser session.';
  let html = panel(
    'directory',
    `<p class="pad">${esc(overview)}</p><p class="pad" role="status">${esc(status || 'An advertised skill still requires an active grant. Only a completed task demonstrates a returned answer.')}</p>` +
      `<div class="agent-foot">${jump('agents', 'Agent federation')}${jump(jev ? 'remote' : 'jev', jev ? 'Remote members' : 'Jev decisions')}<button data-traffic-ask="${jev ? 'Explain the current Jev decisions.' : 'Explain my remote member checks.'}">Ask about results ↗</button></div>`,
    true,
    (jev ? 'Advisory parent' : 'Paired leaf') + (dest ? ' · ' + dest : ''),
    refresh,
  );
  if (jev && directoryData?.signals)
    html += panel(
      'disclosure',
      kv(Object.fromEntries(Object.entries(directoryData.signals).map(([k, v]) => [pretty(k), String(v)]))) +
        '<p class="pad">These six fields are the entire switch summary sent with an assessment. No names, IP addresses, configuration, packet data or chat history are included.</p>',
      true,
      'Current evidence for review',
    );
  for (const item of items) {
    const code = item.code,
      job = directoryData.jobs.find((j) => j.code === code),
      allowed = !jev || code === 'jev-status' || sample.role === 'approver';
    const running = queued.has(code) || remotePending(job?.state);
    const disabled = running || !item.digest || !allowed || job?.state === 'unconfirmed';
    const action = running
      ? 'Working…'
      : !allowed
        ? 'Approver only'
        : code === 'jev-status'
          ? 'Check status'
          : jev
            ? 'Review question'
            : 'Ask ' + dest;
    const badge = item.advertised
      ? 'advertised'
      : item.inventory === 'current'
        ? 'not advertised'
        : item.inventory;
    html += panel(
      'remote-' + code,
      `<p class="pad">${esc(item.question || (code === 'jev-status' ? 'Read provider readiness without requesting an assessment.' : roleHelp[code]))}</p><div class="agent-foot"><code>${esc(item.skill)}</code><button data-delegate="${esc(code)}" ${disabled ? 'disabled' : ''}>${esc(action)}</button></div>` +
        remoteReceipt(job),
      false,
      remoteTitle(code),
      chip(badge, item.advertised ? '' : 'warning'),
    );
  }
  return html;
}
async function delegate(code, digest) {
  if (queued.has(code)) return;
  queued.add(code);
  if ($('detail').open) $('detail').close();
  showJobs();
  try {
    const r = await fetch(
      '/edge/api/remote/' + encodeURIComponent(code) + '/' + encodeURIComponent(digest),
      remoteHeaders(code),
    );
    if (r.status === 401) return location.assign('/');
    if (!r.ok) throw Error();
    await readDirectory();
  } catch {
    remoteNotice =
      'Submission could not be confirmed. Refresh the inventory to reconcile the task before sending another request.';
  } finally {
    queued.delete(code);
    showJobs();
    if (directoryBusy) setTimeout(() => readDirectory(), 1600);
  }
}
document.addEventListener('click', (event) => {
  const b = event.target.closest('button');
  if (!b || b.disabled) return;
  if (b.hasAttribute('data-sync-directory')) return readDirectory(true);
  if (b.dataset.consent) return delegate(b.dataset.consent, b.dataset.digest);
  const row = directoryData?.rows?.find((x) => x.code === b.dataset.delegate);
  if (!row?.digest) return;
  if (!row.question) return delegate(row.code, row.digest);
  openDetail(
    `<h2>${esc(remoteTitle(row.code))}</h2><p>${esc(row.question)}</p>` +
      kv(Object.fromEntries(Object.entries(directoryData.signals).map(([k, v]) => [pretty(k), String(v)]))) +
      `<p>This sends the displayed evidence and question to the pinned parent’s Jev member. Existing provider charges and disclosure controls apply. No changes can be made.</p><button class="primary" data-consent="${esc(row.code)}" data-digest="${esc(row.digest)}">Request advisory</button>`,
  );
});
