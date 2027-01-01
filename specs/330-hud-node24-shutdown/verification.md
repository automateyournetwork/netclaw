# Node 24 shutdown verification

## Scope

On 1 January 2027 UTC the operator used an isolated checkout from `670079a3` on the Ubuntu 26.04.1 x86-64 lab VM. The source for these changes came from branch `330-hud-node24-shutdown`. Both checkouts used a private home and temporary directory. The [previous failure record](../329-studio-hud-schedules/verification.md#full-hud-suite-and-runtime-caveat) remains intact. No gateway, SSH server policy, workflow, system package, global npm setting or dependency lockfile was changed.

## What failed

The active Node 24.24.0 executable required module ABI 137. The distribution shipped Node 22.22.1 with ABI 127. The selected distribution npm invoked its own node-gyp, which used the system headers and a Linux `-lnode` link rule. Both optional addons that ssh2 loads had a direct dependency on `libnode.so.127`. A direct import of the CPU addon reported ABI 127 versus 137. The ssh2 import itself could appear successful before the process died.

| Node 24.24.0 install | Native library evidence | Exit behavior |
|---|---|---|
| Distribution npm 9.2.0 and node-gyp 12.1.0 | Both addons depend on libnode.so.127 | Plain Node exited correctly. Each addon alone and ssh2 caused SIGSEGV on natural exit, explicit 0 and explicit 1. |
| Same tools with matching Node 24 headers | Both addons still depend on libnode.so.127 | Each addon loaded, then died on deliberate exit 1. |
| Matched npm 11.21.3 and node-gyp 12.4.0 | Both addons built and loaded. Neither depends on libnode.so.127. | Plain Node, both addons and ssh2 preserved natural exit, explicit 0 and explicit 1. |

The matched Node archive passed the distribution SHA-256 check. Its executable and the VM's existing Node executable were byte-identical by SHA-256. Only the private HUD toolchain and its clean install were needed to recover the original suite. Both install scripts ran and the ssh2 native binding reported available. The lab's mixed build tools explain this failure. These tests do not identify the exact native instruction that faulted.

The two original security fixtures could wait for an exit event after the process had already died. A signaled child retains a null `exitCode`. Cleanup now checks `signalCode` too and attaches a bounded exit observer before sending the termination request. Expected refusals wait for output to finish, require the correct diagnostic and require exit 1 without a signal.

## Controls and results

- The original #614 HUD suite passed 911/911 with the paired tools before any changes to test code. The same environment exposed the pinned `rqlited` v10.8.1 binary from [HUD CI](../../.github/workflows/hud-ci.yml). Its archive passed the pinned checksum.
- With the original broken modules temporarily restored, all four targeted regressions failed with SIGSEGV in 1.46 seconds. They covered both SSH probe modes, the unsafe key and the removed local authentication switch. The upgrade check returned 1 and withheld readiness. The repaired installation passed the same check.
- The final clean install passed **916/916 HUD tests in 88.29 seconds** with zero failures, skips or cancellations. The three-voter test ran. An earlier run before sharing the exit probe with the upgrader also passed 916/916. The branch adds five cases to the original suite. Two use the real SSH client without connecting. Three simulate child lifetime edge cases. The focused run covered 29 tests. No test filters apply to `npm test`.
- The Canvas harness passed all 34 suites including the local SSH terminal, host trust policy and topology API. The production build and bundle budget passed with a large-chunk warning. The harness also passed ten installation checks and one Genie adapter check.
- Eight workspace policy tests and three upgrade tests passed. All six pinned Hermes integration tests passed with an isolated profile, installer-patched subnet MCP and controlled provider. A mock stream logged a broken pipe during disconnect. No live model provider or CML equipment was used.

## Reproduce in a disposable Linux checkout

Follow [HUD recovery](../../docs/HUD-ACCESS.md#recover-from-a-node-shutdown-crash) to select a matched Node distribution. Use the pinned archive and SHA-256 from HUD CI to set `NETCLAW_TEST_RQLITED` to the absolute executable path. Without it the three-voter test skips. Use a separate test home for these commands. The Hermes fixture requires uv and downloads the pinned dependencies.

```sh
set -e
test -x "$NETCLAW_TEST_RQLITED"
(
  cd ui/netclaw-visual
  npm ci --no-audit --no-fund
  node scripts/check-ssh-runtime.mjs
  npm test
)
bash scripts/upgrade-hud.sh --check
python3 -m pytest -q tests/unit/test_hud_upgrade.py
python3 -m unittest discover -s tests -p test_workspace_runtime_203.py
bash tests/canvas-terminal/run-tests.sh
python3 tests/hermes-hud/run_real_fixture.py
python3 scripts/dev/verify-spec-artifacts.py
```

For Linux diagnostics, compare `node -p process.versions.modules` with any native loader error. Inspect the installed libraries with `readelf -d` on `node_modules/cpu-features/build/Release/cpufeatures.node` and `node_modules/ssh2/lib/protocol/crypto/build/Release/sshcrypto.node`. Both paths are relative to the HUD and depend on the locked package versions. The regular HUD probe checks client construction and shutdown independently of the optional implementation.

## Limits

The repair selects a private matched distribution for the lab checkout. The check reports an incompatible install. It does not reconfigure the user's shell or repair other checkouts. A clean install under the original mismatched tools can reproduce the crash. Native Windows, other Node releases, physical routers and a new multi-day schedule were outside this repair.
