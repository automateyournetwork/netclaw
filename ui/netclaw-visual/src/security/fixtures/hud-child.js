import assert from 'node:assert/strict';
import { once } from 'node:events';

// A child killed by a signal keeps a null exitCode even after 'exit' has fired.
export function assertHudRunning(child, output = '') {
  if (child.signalCode !== null || child.exitCode !== null) {
    throw new Error(`HUD exited with ${child.signalCode ?? child.exitCode}\n${output}`);
  }
}

export async function stopHud(child) {
  assertHudRunning(child);
  const exited = once(child, 'exit', { signal: AbortSignal.timeout(5000) });
  child.kill('SIGTERM');
  try {
    const [code, signal] = await exited;
    assert.ok(signal === 'SIGTERM' || code === 0, `HUD shutdown failed with ${signal ?? code}`);
  } finally {
    if (child.signalCode === null && child.exitCode === null) child.kill('SIGKILL');
  }
}

// Call immediately after spawn. 'close' also waits for the diagnostic on stderr.
export async function assertHudRefusal(child, diagnostic) {
  let stderr = '';
  child.stderr.on('data', chunk => { stderr += chunk; });
  child.stdout.resume();
  try {
    const [code, signal] = await once(child, 'close', { signal: AbortSignal.timeout(10000) });
    assert.equal(signal, null, `HUD crashed with ${signal}\n${stderr}`);
    assert.equal(code, 1, stderr);
    assert.match(stderr, diagnostic);
  } finally {
    if (child.signalCode === null && child.exitCode === null) await stopHud(child);
  }
}
