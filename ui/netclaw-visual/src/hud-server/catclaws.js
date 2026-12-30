// CatClaws (spec 9000): GET /api/catclaws plus the short-link handlers /api/cc, /api/cc/<name> and /api/cc/<name>/open.
// The local HUD serves only /api routes (all behind its access guard), so the public short links /cc[/<name>[/open]] reach these
// handlers through a one-line prefix rewrite (/cc -> /api/cc) in the dev proxy / the container's front end.
// Reads the daemon's /n2n/health and /n2n/peers/<id>/inventory through the HUD's existing daemon client. Read-only.
import { projectCatclaws, slugify } from './catclaws-model.js';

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
