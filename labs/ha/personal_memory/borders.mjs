// The driver supplies fresh signed identities, trusted TLS profiles and a named-account bridge.
import fs from 'node:fs';
import path from 'node:path';
import { once } from 'node:events';
import { pathToFileURL } from 'node:url';

const [source, evidence, selection] = process.argv.slice(2);
const index = Number(selection);
if (!Number.isInteger(index) || index < 0 || index > 8) throw new Error('Invalid Border index');
const base = path.join(source, 'ui/netclaw-visual/src/hud-server');
const production = name => import(pathToFileURL(path.join(base, name)).href);
const { createProtectedServer } = await production('protected-server.js');
const { readWorkspaceCohort } = await production('workspace-cohort.js');
const { createPrivateWorkspace } = await production('private-workspace.js');
const { ProtectedError } = await production('protected-client.js');
const read = name => JSON.parse(fs.readFileSync(path.join(evidence, name), 'utf8'));
const config = read('ingresses.json');
const now = () => read('clock.json');
const runtime = {
  async verifySubject(_subject, operation) { return { operation, route: '7'.repeat(64) }; },
  async dispatch() { return { state: 'completed', content: 'Synthetic acknowledgement' }; },
};

const row = config.nodes[index];
const cluster = row.cluster;
const installation = { installationId: row.installationId, home: evidence, kind: 'openclaw' };
const cohort = readWorkspaceCohort(row.cohortFile, installation, cluster);
let teamKnowledge;
if (row.teamKnowledge) {
  const { createTeamKnowledge } = await production('team-knowledge.js');
  const { localEncoder } = await production('team-embedding.js');
  const team = readWorkspaceCohort(row.teamKnowledge.cohortFile, installation, cluster);
  teamKnowledge = createTeamKnowledge(team, localEncoder(row.teamKnowledge.python, row.teamKnowledge.modelDirectory));
}
const workspace = createPrivateWorkspace(cohort, runtime, { now, retentionDays: 90, teamKnowledge });   // spec 209: 90-day default
const client = {
  async call(method, params) {
    const res = await fetch(config.identityURL, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + config.bridgeKey, 'Content-Type': 'application/json' },
      body: JSON.stringify({ index, method, params }),
    });
    const result = await res.json();
    if (!res.ok) throw new ProtectedError(result.code, res.status);
    return result;
  },
};
const server = createProtectedServer({
  origin: row.origin, authority: new URL(row.origin).host, installation, cluster, access: { mode: 'named-local' },
  files: new Map(), privateWorkspace: { select: () => workspace, ready: () => workspace.ready(), purgeMemories: () => workspace.purgeMemories() },
}, { client });
server.listen(0, '127.0.0.1');
await once(server, 'listening');

fs.writeFileSync(path.join(evidence, `listener-${index}.json`), JSON.stringify(server.address().port), {
  flag: 'wx', mode: 0o600,
});
process.on('SIGTERM', () => {
  server.close();
  server.closeAllConnections();
});
