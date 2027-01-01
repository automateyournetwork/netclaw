# 330 · Reliable HUD shutdown on Node 24

A Linux operator can install the HUD with lifecycle scripts enabled, start a local session and stop it normally. Refusing an unsafe key or a removed authentication switch must produce the existing diagnostic and a deliberate nonzero exit. A signal is a test failure even when a refusal was expected. A terminal must still connect to an approved loopback fixture and enforce the existing host trust policy.

## Acceptance

- Reproduce the Node 24.24.0 failure in isolation. Distinguish a failed native load, a later process crash and a test waiting on an event that already happened.
- Demonstrate a repeatable clean installation with the same Node executable, the locked dependencies and ordinary install scripts. Leave system tooling, unrelated applications and SSH behavior intact.
- Make a native shutdown failure visible and bounded. Record exit codes and signals separately. Cover clean exit, explicit refusal and unexpected signal.
- Run the entire HUD suite with the CI-pinned three-voter fixture and exercise the local terminal tests. Keep fixtures separate from the live gateway, workflow registry, credential stores and qualification timers.
- Document the affected environment, a safe recovery path for existing installations, verification and rollback. Preserve the earlier test record.

Changes to scheduled workflows, approval, device access and gateway operation are outside scope.
