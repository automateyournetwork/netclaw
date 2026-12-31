// CatClaws (spec 9000): pure model for the CatClaws page. A card per federated CatClaw peer whose inventory carries `catclaw`.
// Everything here is peer-supplied data: it is re-shaped field by field, bounded, and the only link a card can carry is a
// validated https edge_url that the peer advertised itself. No server or browser API is used, so the page and the server share it.
export const STALE_AFTER_MS = 5 * 60 * 1000;
const STATUSES = new Set(['green', 'yellow', 'red']);
const CHECK = new Set(['ok', 'warn', 'critical', 'unknown']);
const NEXUS_CHECKS = [
  'underlay', 'isis', 'bgp', 'evpn', 'tunnels', 'segments', 'cpu', 'memory', 'temperature', 'modules',
  'interfaces', 'errors', 'time', 'copp', 'ssh', 'aaa', 'cdp', 'lldp', 'gateway', 'evpn-routes', 'mac', 'arp',
  ...['cli', 'dme', 'netconf', 'restconf', 'gnmi', 'syslog', 'traps', 'ipfix', 'netflow', 'log'].map(k => 'feed-' + k),
  ...['psirt', 'cve', 'netbox', 'pyats'].flatMap(k => ['member-' + k, 'result-' + k]),
];
const text = (v, n = 160) => String(v ?? '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, n);
const num = v => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const bounded = (v, low, high) => num(v) != null && v >= low && v <= high ? v : null;

export function slugify(name) {
  return String(name ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
}

// The only URL shapes a claw may advertise: https://<host>[:port]/edge (a CatClaw) or /edge/nexus/<name> (a NexusClaw) — no credentials,
// query or fragment. Anything else is null.
export function safeEdgeUrl(value) {
  if (typeof value !== 'string' || value.length > 300) return null;
  let u;
  try { u = new URL(value); } catch { return null; }
  if (u.protocol !== 'https:' || u.username || u.password || u.search || u.hash || u.href !== value) return null;
  if (u.hostname.length > 253 || u.port === '0' || !u.hostname.split('.').every(s => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(s))) return null;
  if (u.pathname === '/edge') return u.href;
  const alias = /^\/edge\/nexus\/([a-zA-Z0-9][a-zA-Z0-9._-]{0,63})$/.exec(u.pathname)?.[1];
  return alias && !alias.includes('..') && !/(?:\.|\.(?:css|js|svg))$/i.test(alias) ? u.href : null;
}

export function projectCard(peer, now = Date.now()) {
  const raw = peer?.inventory?.inventory?.catclaw;
  if (!raw || typeof raw !== 'object' || !STATUSES.has(raw.status)) return null;
  const channel = typeof peer.channel_state === 'string' ? peer.channel_state : null;
  const at = num(raw.updated_at);
  const updatedMs = at == null ? null : at * 1000;
  const ageS = updatedMs == null ? null : Math.max(0, Math.round((now - updatedMs) / 1000));
  const channelDown = channel !== null && channel !== 'up';
  // Check the signed Nexus projection against the compatibility card's time.
  // A peer cannot extend its own 150-second observation window.
  const nx = peer?.inventory?.inventory?.nexusclaw;
  const nexus = nx && typeof nx.current === 'boolean' && Number.isInteger(nx.open) && Number.isInteger(nx.uncertain)
    && nx.open <= 256 && nx.uncertain >= 0 && nx.uncertain <= nx.open
    ? { open: nx.open, uncertain: nx.uncertain, current: nx.current } : null;
  const expired = nx != null && (!nexus || at == null || nx.at !== at || num(nx.expires) == null
    || nx.expires <= at || now < (at - 5) * 1000 || now > Math.min(at + 150, nx.expires) * 1000);
  const old = ageS == null || now - updatedMs > STALE_AFTER_MS || updatedMs > now + 5000;
  const stale = channelDown || expired || old || peer.inventory.stale === true;
  let name = text(raw.name, 60) || text(peer.identity, 60) || 'catclaw';
  if (nexus && /^nexusclaw$/i.test(name) && text(peer.display_name, 60)) name = text(peer.display_name, 60);
  const g = raw.gauges && typeof raw.gauges === 'object' ? raw.gauges : {};
  // CatClaw stores each check's age when it compiles the report. Include
  // time spent in inventory so old checks never look as if they just ran.
  const checkAge = c => {
    if (ageS == null) return null;
    if (nexus) return bounded(c.observed_at, now / 1000 - 86400, now / 1000 + 5) == null
      ? ageS : Math.max(0, Math.round(now / 1000 - c.observed_at));
    const offset = bounded(c.ran_ago_s, 0, 365 * 86400);
    return offset == null ? null : Math.round(offset + ageS);
  };
  const checks = (Array.isArray(raw.checks) ? raw.checks : []).slice(0, 40).filter(c => c && CHECK.has(c.status)).map(c => ({
    id: text(c.id, 60), status: c.status, headline: text(c.headline, 120), evidence: text(c.evidence), ran_ago_s: checkAge(c) }));
  let status = raw.status, reason = text(raw.reason, 320);
  let assessed = false;
  if (nexus) {
    // Earlier agents reported fabric incident counts only. A zero count
    // does not constitute an overall health or security assessment.
    const ids = new Set(checks.map(c => c.id)), a = nx.assessment;
    const count = s => checks.filter(c => c.status === s).length;
    assessed = a?.total === NEXUS_CHECKS.length && NEXUS_CHECKS.every(id => ids.has(id))
      && a.critical === count('critical') && a.review === count('warn') && a.unknown === count('unknown');
    if (count('critical') || nx.status === 'red' || a?.critical > 0) status = 'red';
    if (status === 'green' && (!assessed || !nexus.current || nexus.open || nx.status !== 'green'
        || checks.some(c => c.status !== 'ok'))) {
      status = 'yellow';
      reason = assessed ? 'Review the latest checks and open incidents on this switch.'
        : 'Limited report. The full set of switch, feed and specialist checks is unavailable.';
    }
    if (status === 'red' && raw.status !== 'red') reason = 'A critical finding needs review on this switch.';
  }
  return {
    name, identity: text(peer.identity, 80), status, reason, assessed, checks,
    gauges: { cpu_pct: bounded(g.cpu_pct, 0, 100), mem_pct: bounded(g.mem_pct, 0, 100), temp_c: bounded(g.temp_c, -100, 250) },
    updated_at: at, age_s: ageS, stale, expires_at: at == null || expired ? null
      : nexus ? Math.min(at + 150, nx.expires) : at + STALE_AFTER_MS / 1000,
    stale_reason: channelDown ? `channel ${text(channel, 20)}` : expired ? 'Nexus observation expired or invalid'
      : old ? (updatedMs == null || updatedMs > now ? 'missing or invalid observation time' : 'last update over 5 minutes ago')
      : stale ? 'inventory marked stale' : null,
    channel_state: channel, edge_url: safeEdgeUrl(raw.edge_url), nexus,
    device: { hostname: text(raw.device?.hostname, 60), release: text(raw.device?.release, 40) },
  };
}

// An old page or a failed fetch must not freeze a current badge. This only
// advances the age of the displayed copy. It never contacts a peer.
export function displayedCard(card, generatedAt, available, now = Date.now()) {
  const elapsed = Math.max(0, Math.floor((now - Date.parse(generatedAt)) / 1000)) || 0;
  const expired = num(card.expires_at) == null || now > card.expires_at * 1000;
  const stale = card.stale || !available || expired;
  const age = seconds => num(seconds) == null ? null : seconds + elapsed;
  return { ...card, stale, age_s: age(card.age_s),
    stale_reason: card.stale_reason || (!available ? 'Gateway unavailable' : expired ? 'observation expired' : null),
    checks: card.checks.map(c => ({ ...c, ran_ago_s: age(c.ran_ago_s) })) };
}

// Cards sorted worst first (red, yellow, green; stale last within a colour), each with a unique URL-safe slug.
export function projectCatclaws(peers, now = Date.now()) {
  const order = { red: 0, yellow: 1, green: 2 };
  const used = new Map();
  return (Array.isArray(peers) ? peers : []).map(p => projectCard(p, now)).filter(Boolean)
    .sort((a, b) => order[a.status] - order[b.status] || Number(a.stale) - Number(b.stale) || a.name.localeCompare(b.name))
    .map(c => {
      const base = slugify(c.name) || 'catclaw', n = (used.get(base) || 0) + 1;
      used.set(base, n);
      return { ...c, slug: n === 1 ? base : `${base}-${n}` };
    });
}
