import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ui = fileURLToPath(new URL('../', import.meta.url));

// ssh2 can handle a failed optional import yet leave Node unable to exit safely.
// Exercise the actual installed client in a disposable child, without connecting.
export function checkSshExit(expected = 0) {
  const script = `
    const { Client } = require('ssh2');
    new Client();
    require('node:fs').writeSync(1, 'client ready');
    ${expected === 1 ? 'process.exit(1);' : ''}
  `;
  const child = spawnSync(process.execPath, ['--input-type=commonjs', '-e', script], {
    cwd: ui, env: {}, encoding: 'utf8', timeout: 10000, killSignal: 'SIGKILL', windowsHide: true,
  });
  if (child.error) throw child.error;
  if (child.signal) throw new Error(`SSH probe received ${child.signal}`);
  // A failed import can also exit 1. Require proof that the client was constructed.
  if (child.stdout !== 'client ready') throw new Error('SSH client failed to initialize');
  if (child.status !== expected) throw new Error(`SSH probe exited ${child.status}, expected ${expected}`);
}

if (import.meta.main) {
  try {
    checkSshExit();
    checkSshExit(1);
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
