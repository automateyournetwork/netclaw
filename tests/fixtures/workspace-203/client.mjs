/** Qualification client for real protected Borders. The caller owns test configuration and TLS trust. */
import https from 'node:https';
import { verifyClusterDescriptor } from '../../../ui/netclaw-visual/src/shared/cluster-binding.js';

export function workspaceProofClient({ origin, installationId, ca, acceptedAnchor }) {
  const url = new URL(origin);
  if (url.protocol !== 'https:' || url.origin !== origin) throw Error('Expected exact TLS origin');
  let binding, cookie, csrf;
  async function request(path, method = 'GET', body = undefined, extra = {}) {
    const bytes = body === undefined ? undefined : Buffer.from(JSON.stringify(body));
    const headers = {
      Origin: origin,
      'X-NetClaw-Installation': installationId,
      ...(binding
        ? {
            'X-NetClaw-Cluster-ID': binding.cluster_id,
            'X-NetClaw-Cluster-Generation': binding.generation,
          }
        : {}),
      ...(cookie ? { Cookie: cookie, 'X-NetClaw-CSRF': csrf } : {}),
      ...extra,
    };
    if (bytes) Object.assign(headers, { 'Content-Type': 'application/json', 'Content-Length': bytes.length });
    return new Promise((resolve, reject) => {
      const call = https.request(
        new URL(path, url),
        { method, ca, headers, agent: false, signal: AbortSignal.timeout(35000) },
        (res) => {
          const chunks = [];
          let total = 0;
          res.on('data', (chunk) => {
            total += chunk.length;
            if (total > 4000000) res.destroy();
            else chunks.push(chunk);
          });
          res.on('error', reject);
          res.on('end', () => {
            try {
              resolve({
                status: res.statusCode,
                body: JSON.parse(Buffer.concat(chunks).toString('utf8')),
                setCookie: res.headers['set-cookie'],
              });
            } catch {
              reject(Error('Invalid qualification response'));
            }
          });
        }
      );
      call.on('error', reject);
      call.end(bytes);
    });
  }
  return {
    async verify() {
      const { status, body } = await request('/api/runtime');
      if (
        status !== 200 ||
        body.installationId !== installationId ||
        body.capabilities?.privateWorkspace?.schema !== 1
      )
        throw Error('Workspace capability unavailable');
      if (acceptedAnchor) {
        const verified = await verifyClusterDescriptor(body.cluster, {
          origin,
          installationId,
          acceptedAnchor,
        });
        if (verified.descriptor.manifest.manifest.identity_policy !== 'named-local-v1')
          throw Error('Unexpected identity policy');
        binding = verified.descriptor;
      } else if (body.cluster) throw Error('Expected standalone installation');
    },
    async login(username, password) {
      const reply = await request(
        '/api/hud/owner/session',
        'POST',
        { username, password },
        { 'X-NetClaw-Owner-Bootstrap': '1' }
      );
      if (reply.status !== 200 || reply.setCookie?.length !== 1 || !reply.body.authenticated)
        throw Error('Named sign-in unsuccessful');
      cookie = reply.setCookie[0].split(';')[0];
      csrf = reply.body.csrf_token;
      return reply.body.principal.subject;
    },
    workspace: (body) => request('/api/hud/workspace', body === undefined ? 'GET' : 'POST', body),
    async logout() {
      try {
        const res = await request('/api/hud/owner/session', 'DELETE', {});
        if (res.status !== 200) throw Error('Sign-out unconfirmed');
      } finally {
        cookie = undefined;
        csrf = undefined;
      }
    },
  };
}
