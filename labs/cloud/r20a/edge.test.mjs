import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import https from 'node:https';
import tls from 'node:tls';
import { once } from 'node:events';
import { execFileSync } from 'node:child_process';
import { createEdge, readEdgeConfig } from './edge.mjs';

function material(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'r20a-edge-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  execFileSync('openssl', ['req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes', '-days', '1',
    '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1',
    '-keyout', path.join(dir, 'edge.key'), '-out', path.join(dir, 'edge.pem')], { stdio: 'ignore' });
  fs.chmodSync(path.join(dir, 'edge.key'), 0o600);
  return dir;
}

async function setup(t, upstreamHandler) {
  const dir = material(t);
  const upstream = http.createServer(upstreamHandler || ((req, res) => {
    res.setHeader('Content-Type', 'application/json');
    res.end(JSON.stringify({ host: req.headers.host, address: req.headers['x-netclaw-client-address'],
      raw: req.rawHeaders, url: req.url, method: req.method }));
  }));
  upstream.listen(0, '127.0.0.1'); await once(upstream, 'listening');
  t.after(() => { upstream.closeAllConnections(); upstream.close(); });
  const file = path.join(dir, 'edge.json');
  fs.writeFileSync(file, JSON.stringify({ listen: { host: '127.0.0.1', port: 443 },
    upstream: { host: '127.0.0.1', port: upstream.address().port },
    certFile: path.join(dir, 'edge.pem'), keyFile: path.join(dir, 'edge.key') }));
  const config = readEdgeConfig(file);
  const edge = createEdge(config);
  edge.listen(0, '127.0.0.1'); await once(edge, 'listening');
  t.after(() => { edge.closeAllConnections(); edge.close(); });
  const ca = fs.readFileSync(config.certFile);
  const request = (headers = {}, extra = {}) => new Promise((resolve, reject) => {
    const req = https.request({ agent: false, host: '127.0.0.1', port: edge.address().port, path: '/api/hud/owner/session?x=1',
      servername: 'localhost', ca, headers, ...extra }, res => {
      let body = ''; res.setEncoding('utf8').on('data', c => body += c).on('end', () => resolve({ status: res.statusCode, body, headers: res.headers }));
    });
    req.on('error', reject); req.end();
  });
  return { dir, edge, upstream, request, ca, file };
}

test('edge preserves Host and path, and sets the client address from the socket only', async t => {
  const { request } = await setup(t);
  const reply = await request({ Host: 'r20a-local.example.test', 'X-NetClaw-Client-Address': '203.0.113.9',
    'x-netclaw-client-address': '198.51.100.7' });
  const seen = JSON.parse(reply.body);
  assert.equal(reply.status, 200);
  assert.equal(seen.host, 'r20a-local.example.test');
  assert.equal(seen.url, '/api/hud/owner/session?x=1');
  assert.equal(seen.address, '127.0.0.1');
  const names = seen.raw.filter((_, i) => i % 2 === 0).map(n => n.toLowerCase());
  assert.equal(names.filter(n => n === 'x-netclaw-client-address').length, 1);
});

test('edge keeps repeated headers repeated so the HUD can refuse duplicates', async t => {
  const { request } = await setup(t);
  const reply = await request({ 'X-NetClaw-Installation': ['a', 'b'] });
  const raw = JSON.parse(reply.body).raw;
  assert.equal(raw.filter((v, i) => i % 2 === 0 && v.toLowerCase() === 'x-netclaw-installation').length, 2);
});

test('edge refuses TLS below 1.3 and upgrades, and answers 502 without an upstream', async t => {
  const { edge, upstream, request, ca } = await setup(t);
  await assert.rejects(new Promise((resolve, reject) => {
    const s = tls.connect({ host: '127.0.0.1', port: edge.address().port, servername: 'localhost', ca,
      maxVersion: 'TLSv1.2' }, () => { s.end(); resolve(); });
    s.on('error', reject);
  }));
  // An upgrade request gets no response at all: the edge destroys the socket.
  await assert.rejects(request({ Connection: 'Upgrade', Upgrade: 'websocket' }, { agent: false }), /socket hang up|ECONNRESET/);
  upstream.closeAllConnections(); upstream.close(); await once(upstream, 'close');
  assert.equal((await request()).status, 502);
});

test('edge configuration requires a loopback upstream, exact keys and a private key file', async t => {
  const { file, dir } = await setup(t);
  const good = JSON.parse(fs.readFileSync(file));
  const write = value => { fs.writeFileSync(file, JSON.stringify(value)); return file; };
  assert.throws(() => readEdgeConfig(write({ ...good, upstream: { host: '10.0.0.5', port: 1 } })), /invalid_edge_config/);
  assert.throws(() => readEdgeConfig(write({ ...good, extra: 1 })), /invalid_edge_config/);
  fs.chmodSync(path.join(dir, 'edge.key'), 0o644);
  assert.throws(() => readEdgeConfig(write(good)), /edge_key_not_private/);
});
