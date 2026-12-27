// Runs the REAL extension code (discoverCloudBorder, OwnerClient) against a LIVE Edge app over loopback http.
// argv: <port> <extension dir> <username> <password>. https://edge.test is mapped to 127.0.0.1:<port> with Host/Origin edge.test.
import http from 'node:http';
import { pathToFileURL } from 'node:url';
const [, , port, ext, user, pass] = process.argv;
const { load } = await import(pathToFileURL(ext + '/test/load.mjs').href);
process.chdir(ext);
globalThis.fetch = (url, init = {}) => new Promise((resolve, reject) => {
  const u = new URL(url);
  // Node http.request does not infer framing for DELETE. Match fetch for JSON bodies.
  const framing = init.body == null ? {} : { 'content-length': Buffer.byteLength(init.body) };
  const req = http.request({ host: '127.0.0.1', port: Number(port), path: u.pathname + u.search, method: init.method || 'GET', headers: { ...(init.headers || {}), ...framing, host: 'edge.test' } }, res => {
    const chunks = []; res.on('data', c => chunks.push(c)); res.on('end', () => {
      const h = new Headers(); for (const [k, v] of Object.entries(res.headers)) for (const x of [].concat(v)) h.append(k, x);
      resolve(new Response(res.statusCode === 204 ? null : Buffer.concat(chunks), { status: res.statusCode, headers: h }));
    });
  });
  req.on('error', reject); if (init.body) req.write(init.body); req.end();
});
const owner = await load(ext + '/src/client/owner.ts');
const edge = await load(ext + '/src/client/edge.ts');
const out = {};
const rt = await owner.discoverCloudBorder('https://edge.test');
out.discovered = { id: rt.installationId, role: rt.role, access: owner.cloudAccessMode(rt), exec: owner.cloudExecutionMode(rt), edge: !!edge.edgeProfile(rt) };
const c = new owner.OwnerClient('https://edge.test', rt.installationId);
await c.connect();
try { await c.login('wrong', user); out.badLogin = 'accepted'; } catch (e) { out.badLogin = String(e.message).slice(0, 80); }
const c2 = new owner.OwnerClient('https://edge.test', rt.installationId); await c2.connect();
const s = await c2.login(pass, user);
out.session = { subject: s.principal.subject, role: s.principal.roles[0], hasCsrf: !!c2.csrf };
out.reread = (await c2.inspectSession()).principal.subject;
out.status = Object.keys(await c2.edgeRequest('/api/hud/edge/status'));
out.findings = Array.isArray((await c2.edgeRequest('/api/hud/edge/findings')).findings);
out.cards = (await c2.edgeRequest('/api/hud/edge/cards')).cards.length;
out.chatThread = !!(await c2.edgeRequest('/api/chat/conversations', 'POST', {})).thread;
try { await c2.edgeRequest('/api/hud/operations/catalog'); out.refused = 'allowed'; } catch (e) { out.refused = String(e.message).slice(0, 60); }
const lo = await c2.logout(); out.logout = lo.revoked;
try { await c2.edgeRequest('/api/hud/edge/status'); out.afterLogout = 'ok'; } catch (e) { out.afterLogout = 'refused'; }
console.log(JSON.stringify(out));
