#!/usr/bin/env node
// Spec 209 T057: start the protected HUD for one R20A node on loopback (edge.mjs fronts it).
//
//   node hud.mjs --node <node dir> [--repo <checkout>]
//
// Reads <node>/site.json and <node>/sso.json (bundle.py), hashes the HUD build into
// <node>/assets.json and writes <node>/hud.json, the protected server configuration:
//   - standalone: the local identity authority (no `access`), SSO, the trusted client-address header;
//   - group: `access:{mode:'named-local'}`, SSO with the cohort file, and private workspaces.
import fs from 'node:fs';
import path from 'node:path';
import { once } from 'node:events';
import { fileURLToPath, pathToFileURL } from 'node:url';

const arg = name => { const i = process.argv.indexOf(name); return i < 0 ? undefined : process.argv[i + 1]; };
const node = path.resolve(arg('--node') || '.');
const repo = path.resolve(arg('--repo') || path.join(path.dirname(fileURLToPath(import.meta.url)), '../../..'));
const read = file => JSON.parse(fs.readFileSync(path.join(node, file), 'utf8'));
const put = (file, value) => { const f = path.join(node, file); fs.writeFileSync(f, JSON.stringify(value, null, 1), { mode: 0o600 }); fs.chmodSync(f, 0o600); return f; };

export function hudConfig(site, files) {
  const home = path.join(site.base || files.node, 'home');
  const config = { schemaVersion: 1, installationId: site.installationId, home, kind: 'openclaw',
    origin: site.hudOrigin || site.origin, host: '127.0.0.1', port: site.ports.hud, dist: site.dist,
    manifest: files.manifest, manifestSha256: files.manifestSha256, sso: { configFile: files.sso },
    trustedClientAddressHeader: true };
  if (site.mode === 'group') {
    const secrets = path.join(site.base || files.node, 'secrets');
    config.access = { mode: 'named-local' };
    config.privateWorkspace = { cohortFile: path.join(secrets, 'cohort.json'), runtimeFile: path.join(secrets, 'runtime.json') };
    // Optional team knowledge (spec 208): the site names the cohort, the encoder interpreter and the staged model.
    if (site.teamKnowledge) {
      const { cohortFile, embeddingPython, modelDirectory } = site.teamKnowledge;
      config.teamKnowledge = { cohortFile, embeddingPython, modelDirectory };
    }
  }
  return config;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const load = p => import(pathToFileURL(path.join(repo, 'ui/netclaw-visual/src/hud-server', p)).href);
  const { buildProtectedManifest, sha256 } = await load('protected-assets.js');
  const { readProtectedServerConfig, createProtectedServer } = await load('protected-server.js');
  const site = read('site.json');
  const manifest = put('assets.json', buildProtectedManifest(site.dist));
  const file = put('hud.json', hudConfig(site, { node, manifest, manifestSha256: sha256(fs.readFileSync(manifest)),
    sso: path.join(site.base || node, 'sso.json') }));
  const app = createProtectedServer(readProtectedServerConfig(file));
  app.listen(site.ports.hud, '127.0.0.1');
  await once(app, 'listening');
  console.log(JSON.stringify({ hud: 'listening', port: site.ports.hud }));
  const stop = () => { app.closeAllConnections?.(); app.close(); };
  process.once('SIGTERM', stop); process.once('SIGINT', stop);
}
