import { readFileSync } from 'node:fs';

const fixture = name => JSON.parse(readFileSync(new URL(name, import.meta.url), 'utf8'));
const golden = fixture('cluster-golden.json');
const named = fixture('named-group-202.json');

// The named test group signs the same public node list under a separate fixture anchor.
export function namedGroupRuntime(index = 0) {
  const descriptor = structuredClone(golden.descriptors[index]);
  descriptor.manifest.manifest.identity_policy = named.identity_policy;
  descriptor.manifest.signature = structuredClone(named.signature);
  descriptor.anchor_certificate = named.anchor_certificate;
  descriptor.anchor_key_id = named.anchor_key_id;
  return {
    cluster: descriptor, access: { mode: 'named-local' }, role: 'border', kind: 'openclaw',
    installationId: descriptor.installation_id,
    capabilities: { protectedProfile: true, protectedProduction: true, protectedOperations: false },
  };
}
