import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { PassThrough } from 'node:stream';
import { assertHudRefusal, stopHud } from './hud-child.js';

test('HUD cleanup fails promptly when the child already died by signal', async () => {
  const child = { exitCode: null, signalCode: 'SIGSEGV', kill: () => assert.fail('already exited') };
  await assert.rejects(stopHud(child), /SIGSEGV/);
});

test('HUD cleanup observes an immediate exit during termination', async () => {
  const child = Object.assign(new EventEmitter(), {
    exitCode: null, signalCode: null,
    kill(signal) {
      assert.equal(signal, 'SIGTERM');
      this.signalCode = signal;
      this.emit('exit', null, signal);
    },
  });
  await stopHud(child);
});

test('a refusal diagnostic cannot hide a crash during shutdown', async () => {
  const child = Object.assign(new EventEmitter(), {
    exitCode: null, signalCode: null, stdout: new PassThrough(), stderr: new PassThrough(),
  });
  const check = assertHudRefusal(child, /legacy_local_removed/);
  child.stderr.end('legacy_local_removed');
  child.signalCode = 'SIGSEGV';
  child.emit('close', null, child.signalCode);
  await assert.rejects(check, /SIGSEGV/);
});
