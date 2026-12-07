#!/usr/bin/env node
// Spec 209 T057: R20A lab TLS edge. NetClaw's protected HUD refuses non-loopback sockets
// (`ingress_refused`), so a cloud cell terminates TLS here (TLS 1.3 minimum, G2: TLS stays in
// NetClaw, never at the load balancer) and proxies to the loopback HUD.
//
//   - Host is preserved, so the HUD's origin checks see the public login name.
//   - X-NetClaw-Client-Address is set from the socket, after deleting any inbound copy; the HUD
//     believes it only with `trustedClientAddressHeader: true` (FR-027).
//   - Upgrades are refused (the protected HUD serves no WebSocket in named mode).
//   - A load balancer's TCP health check sees only a TLS listener: no route, no identity data.
//
// Usage: node edge.mjs --config <edge.json>
//   edge.json: {"listen":{"host":"0.0.0.0","port":443},"upstream":{"host":"127.0.0.1","port":48207},
//               "certFile":"…","keyFile":"…"}   (key file 0600; reloaded on SIGHUP)
import fs from 'node:fs';
import http from 'node:http';
import https from 'node:https';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

const HOP = ['connection', 'keep-alive', 'proxy-connection', 'transfer-encoding', 'upgrade', 'te', 'trailer',
  'proxy-authorization', 'proxy-authenticate'];
export const CLIENT_ADDRESS = 'x-netclaw-client-address';

export function readEdgeConfig(file) {
  const config = JSON.parse(fs.readFileSync(file, 'utf8'));
  const exact = (o, keys) => o && typeof o === 'object' && !Array.isArray(o) &&
    Object.keys(o).sort().join() === [...keys].sort().join();
  const port = p => Number.isSafeInteger(p) && p > 0 && p < 65536;
  if (!exact(config, ['listen', 'upstream', 'certFile', 'keyFile']) || !exact(config.listen, ['host', 'port']) ||
      !exact(config.upstream, ['host', 'port']) || !port(config.listen.port) || !port(config.upstream.port) ||
      typeof config.listen.host !== 'string' || config.upstream.host !== '127.0.0.1') throw Error('invalid_edge_config');
  if ((fs.statSync(config.keyFile).mode & 0o077) !== 0) throw Error('edge_key_not_private');
  return config;
}

// The socket address, without the IPv4-mapped IPv6 prefix.
export function clientAddress(socket) {
  const value = socket.remoteAddress || '';
  return value.startsWith('::ffff:') ? value.slice(7) : value;
}

export function upstreamHeaders(req) {
  const connection = String(req.headers.connection || '').split(',').map(v => v.trim().toLowerCase()).filter(Boolean);
  const headers = {};
  for (let i = 0; i < req.rawHeaders.length; i += 2) {
    const name = req.rawHeaders[i], lower = name.toLowerCase();
    if (HOP.includes(lower) || connection.includes(lower) || lower === CLIENT_ADDRESS) continue;
    (headers[name] ??= []).push(req.rawHeaders[i + 1]);
  }
  // Repeated headers stay repeated, so the HUD's single-header checks still see duplicates.
  for (const [k, v] of Object.entries(headers)) headers[k] = v.length === 1 ? v[0] : v;
  headers['X-NetClaw-Client-Address'] = clientAddress(req.socket);
  return headers;
}

export function createEdge(config) {
  const tls = () => ({ key: fs.readFileSync(config.keyFile), cert: fs.readFileSync(config.certFile) });
  const server = https.createServer({ ...tls(), minVersion: 'TLSv1.3', requestTimeout: 120_000 }, (req, res) => {
    const upstream = http.request({ host: config.upstream.host, port: config.upstream.port, method: req.method,
      path: req.url, headers: upstreamHeaders(req), setHost: false }, reply => {
      res.writeHead(reply.statusCode, reply.rawHeaders.filter((_, i, all) =>
        i % 2 === 1 ? !HOP.includes(all[i - 1].toLowerCase()) : !HOP.includes(all[i].toLowerCase())));
      reply.pipe(res);
    });
    upstream.on('error', () => { if (!res.headersSent) res.writeHead(502, { 'Content-Type': 'text/plain' }); res.end('upstream unavailable'); });
    req.pipe(upstream);
  });
  server.on('upgrade', (_req, socket) => socket.destroy());
  server.reload = () => server.setSecureContext(tls());
  return server;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const at = process.argv.indexOf('--config');
  if (at < 0) { console.error('usage: edge.mjs --config <edge.json>'); process.exit(2); }
  const config = readEdgeConfig(process.argv[at + 1]);
  const server = createEdge(config);
  server.listen(config.listen.port, config.listen.host);
  await once(server, 'listening');
  console.log(JSON.stringify({ edge: 'listening', port: server.address().port }));
  process.on('SIGHUP', () => server.reload());
  const stop = () => { server.closeAllConnections(); server.close(); };
  process.once('SIGTERM', stop); process.once('SIGINT', stop);
}
