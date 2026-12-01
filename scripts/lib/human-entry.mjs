// All NetClaw launchers use the same persisted Risk role and conflict rules.
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const guard = fileURLToPath(new URL('../../mcp-servers/protocol-mcp/bgp/federation/human_entry.py', import.meta.url));
export function requireHumanEntry(home, env = process.env) {
  try {
    execFileSync('python3', ['-I', guard, home], { env, stdio: 'ignore', timeout: 5000 });
  } catch {
    throw Error('NetClaw human entry refused for this installation.');
  }
}
