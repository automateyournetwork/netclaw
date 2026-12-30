// CatClaws (spec 9000): GET /api/catclaws plus the short-link handlers /api/cc, /api/cc/<name> and /api/cc/<name>/open.
// The local HUD serves only /api routes (all behind its access guard), so the public short links /cc[/<name>[/open]] reach these
// handlers through a one-line prefix rewrite (/cc -> /api/cc) in the dev proxy / the container's front end.
// Reads the daemon's /n2n/health and /n2n/peers/<id>/inventory through the HUD's existing daemon client. Read-only.
import { projectCatclaws, slugify } from './catclaws-model.js';

// Older Catalyst Borders update the local report without sending a new
// inventory. An explicit read pulls that report over the existing pinned
// channel. Polling and opening links never dispatch work to peers.
function latestReader(daemonFetch, base) {
  const recent = new Map();
  const get = async (path, init = {}) => {
    const response = await daemonFetch(base + path, { signal: AbortSignal.timeout(3500), ...init });
    if (!response.ok) throw Error('unavailable');
    return response.json();
  };
  const one = (rows, identity) => {
    const selected = rows.filter(p => p.identity === identity);
    if (selected.length !== 1) throw Error('unavailable');
    return selected[0];
  };
  const inspect = async identity => {
    const [health, certs, cache] = await Promise.all([
      get('/n2n/health'), get('/n2n/certs'), get(`/n2n/peers/${identity}/inventory`),
    ]);
    const peer = one(health.peers, identity), cred = one(certs.peers, identity), inv = cache.inventory;
    if (certs.cert_mode !== 'enforce' || peer.channel_state !== 'up' || peer.state !== 'federated'
        || cred.trust_model !== 'pinned' || cred.verify_state !== 'verified'
        || !/^[0-9a-f]{64}$/.test(cred.peer_cred_fp) || !(Date.parse(cred.peer_cred_not_after) > Date.now())
        || inv.identity !== identity || inv.nexusclaw || !inv.mcp_servers?.some(s => s.name === 'catalyst-edge')
        || !Number.isFinite(inv.catclaw?.updated_at)) throw Error('unavailable');
    return { at: inv.catclaw.updated_at, pin: cred.peer_cred_fp, stale: cache.stale, version: inv.version };
  };
  return async (req, res) => {
    res.set('Cache-Control', 'no-store');
    const identity = req.get('X-NetClaw-Report');
    if (!identity || !/^as[1-9]\d{0,9}-(?:\d{1,3}\.){3}\d{1,3}$/.test(identity)
        || (req.get('Sec-Fetch-Site') && req.get('Sec-Fetch-Site') !== 'same-origin')) return res.sendStatus(400);
    const now = Date.now();
    for (const [id, at] of recent) if (now - at >= 30000) recent.delete(id);
    if (recent.has(identity) || recent.size >= 32) return res.sendStatus(429);
    recent.set(identity, now);
    try {
      const before = await inspect(identity);
      if (before.at > now / 1000 + 5) throw Error('invalid time');
      if (before.stale === false && before.at > now / 1000 - 90) return res.json({ current: true });
      const result = await get(`/n2n/peers/${identity}/refresh`, {
        method: 'POST', body: '{}', signal: AbortSignal.timeout(16000),
      });
      if (result.pulled !== true || !Number.isInteger(result.version)) throw Error('no receipt');
      const after = await inspect(identity);
      const age = Date.now() / 1000 - after.at;
      if (after.pin !== before.pin || after.stale !== false || after.version !== result.version
          || after.at <= before.at || age < -5 || age > 300) throw Error('unverified');
      return res.json({ current: true });
    } catch {
      return res.status(503).json({ current: false });
    }
  };
}

export async function fetchCatclaws({ daemonFetch, base, now = Date.now() }) {
  try {
    const h = await daemonFetch(`${base}/n2n/health`, { signal: AbortSignal.timeout(3000) });
    if (!h.ok) return { available: false, cards: [], generatedAt: new Date(now).toISOString() };
    const health = (await h.json()).peers || [];
    const peers = await Promise.all(health.map(async p => {
      let inventory = null;
      try {
        const r = await daemonFetch(`${base}/n2n/peers/${encodeURIComponent(p.identity)}/inventory`, { signal: AbortSignal.timeout(3000) });
        if (r.ok) inventory = await r.json();
      } catch { /* a peer without a readable inventory simply has no card */ }
      return { identity: p.identity, display_name: p.display_name, channel_state: p.channel_state, inventory };
    }));
    return { available: true, cards: projectCatclaws(peers, now), generatedAt: new Date(now).toISOString() };
  } catch {
    return { available: false, cards: [], generatedAt: new Date(now).toISOString() };
  }
}

export function mountCatclaws(app, { daemonFetch, base }) {
  app.post('/api/catclaws/refresh', latestReader(daemonFetch, base));
  app.get('/api/catclaws', async (_req, res) => { res.set('Cache-Control', 'no-store').json(await fetchCatclaws({ daemonFetch, base })); });
  app.get('/api/cc', (_req, res) => res.redirect(302, '/#catclaws'));
  const slugOf = req => slugify(req.params.name);
  app.get('/api/cc/:name', (req, res) => {
    const slug = slugOf(req);
    return res.redirect(302, slug ? `/#catclaws/${slug}` : '/#catclaws');
  });
  // The target is ONLY the edge_url the peer itself advertised, validated by safeEdgeUrl. Nothing from the request reaches Location.
  app.get('/api/cc/:name/open', async (req, res) => {
    const slug = slugOf(req);
    const { cards } = await fetchCatclaws({ daemonFetch, base });
    const card = cards.find(c => c.slug === slug);
    if (!card || !card.edge_url) return res.status(404).type('text/plain').send('No such CatClaw, or it advertises no link.');
    return res.redirect(302, card.edge_url);
  });
}
