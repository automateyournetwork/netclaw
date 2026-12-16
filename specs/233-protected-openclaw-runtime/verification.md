# Protected member qualification on 2026-12-16

[Issue #466](https://github.com/automateyournetwork/netclaw/issues/466) · [Spec 233](spec.md) · [Sanitized receipt index](qualification.json) · [Reproduction](quickstart.md) · [Migration guide](../../docs/PROTECTED-OPENCLAW.md)

**Result.** Both protected CPU calculator profiles completed an authenticated read using OpenClaw 2026.10.35 build `eff307f`. Both had a fresh enrolled member, an exact owner approval, two guarded model calls, one native read, a signed result and a durable acknowledgement. The existing installation needs no global downgrade. The qualification applies only to the combinations below.

| Linux agent | Signed profile | Synthetic request | Independently verified result |
|---|---|---|---|
| ARM64 | `ollama-cpu-ipv4` | `subnet_calculator` with `192.0.2.0/26` | 64 total addresses, 62 usable hosts |
| AMD64 under emulation | `ollama-cpu-ipv6` | `subnet_calculator_v6` with `2001:db8:1234::/48` | 1208925819614629174706176 addresses |

## What ran

1. Both pre-change family tests rejected the requested version in `ollama_family`. This reproduced the old admission restriction. The stage at which the reporter's own installation failed remains unknown.
2. The [image review](research.md) verified the two upstream manifests and Docker IDs. Both images reported the exact requested build without network access. The lab verified the public CPU artifact closure, all five Qwen3 0.6B layers, the DefenseClaw 1.0.4 binary and all 80 policy files. It used isolated model namespaces with Ollama 0.40.11 on CPU, an inspected relay and the native subnet MCP. Each member ran its reviewed CLI and isolated tool binding. No external provider calls were needed.
3. The final run froze the application code from `165facf4`, verified 174 source files and a 3,931-file Python environment, launched a control-only Border and two machine-only members and completed fresh one-use enrollments. The signed iN2N channel carried the operation. Each packet passed local binding checks. Its in-memory upgrade preview agreed with the reviewed image and revision.
4. Chrome 159 used the production HUD build on loopback HTTPS with a pinned test certificate and a secure, HttpOnly, SameSite Strict session. A fresh local owner authenticated with a one-use ticket. The browser selected each member, checked the operator, version, model, budget and exact arguments and approved each review once. Both results rendered the independently verified arithmetic. Reload retained both operation IDs with zero new submissions and zero browser errors.
5. For each original operation, the Border recorded approval, dispatch and result acceptance. The member recorded executor, effect and result. All six GAIT entries matched the initiating principal. The guard reported running in action mode. The signed evidence, local inference accounting, native tool output and containment records agreed. Each operation had one attempt and zero provider API charges.
6. The [offline verifier](../../labs/ollama/verify_read.py) ran on consistent private backups from each side. It verified the original signatures using the recorded enrollment keys and compared the result against the trusted HUD digest. Approval, result and ACK matched across both ledgers. The member acknowledged the result and the Border had no ACK pending. All four substituted digest checks failed as expected.

The [receipt index](qualification.json) contains opaque digests of the final run, the browser summary and the campaign retirement receipt. The profile revisions and artifact hashes identify this deployment. A new installation must compute its own. Private keys, raw operations, prompts, local identifiers, screenshots, ledgers and environment files remain outside the repository.

## Refusals and recovery

| Check | Observed behavior |
|---|---|
| Anonymous catalog, bad CSRF, injected principal | HTTP 401, 403 and 400 respectively |
| Stale catalog, altered argument, stale review digest or revision | HTTP 409, 403, 409 and 409 respectively |
| Owner denied a prepared review | Refused with no dispatch |
| Test guard credential withheld on a separately enrolled ARM64 member | Signed `guard_not_ready` with durable ACK, effect `not_started`, no agent start, model claim or native call |
| Wrong version, image, platform, placement, model, catalog, reviewed source, command, healthcheck or session history | Offline cases refused the incompatible selection or launch. A known 2026.10.35 image under a legacy version also failed. |
| Customized home and older packet | The fixture compared content hashes, modes and timestamps for custom files and a sentinel executable. Both packet formats passed with zero changes. The old packet remained byte-identical and usable with its matching review. Preview wrote no new authority. |

**Named-account cutover.** A separate local transition retained the original subject and invalidated its old session (401). A new Viewer could not obtain the model catalog (403). Missing or withdrawn resource grants and a different member returned 403. A missing member read grant or a changed argument returned 503 with no dispatch. With both grants the Viewer completed exactly one signed native IPv4 diagnostic. The same result was retrievable without another call. Both grants were withdrawn. This control tests named delegation separately from the owner model path. It supplies no inference permission to a Viewer.

**Earlier attempts.** Four preliminary ARM64 probes stopped before any model claim. The upstream CLI had changed timeout names, added a runtime context message and offered additional discovery. The adapter now uses the reviewed millisecond options, accepts only the exact empty context and disables discovery and Code Mode on that path. A subsequent instrumented probe showed why native evidence matters. The model described all 64 addresses as usable. The native check returned 62 usable hosts. Subsequent acceptance used the uninstrumented agent. An initial Border fixture failed identity checks before enrollment. One early browser selector timed out before a review. After correcting the lab fixtures, separate API and Chrome campaigns passed before the final run. No prior approval was replayed.

**Retirement.** The final HUD, Border and both members exited with status zero. The two test model placements were stopped using their recorded identities. Across all lab attempts, 13 execution directories contained 16 finished inference claims and no unresolved claims. The cleanup verified labels, images, ownership records, container state and empty network membership. All 41 exited containers and 14 test networks were removed by full ID and confirmed absent by ID and name. Original private evidence and public artifact caches were retained. No existing installation was stopped or modified.

## Local regression checks

| Command or surface | Outcome |
|---|---|
| `python -I -B -m pytest -q tests/n2n/test_protected*.py tests/n2n/test_ha_netbox_hosted_member_182.py tests/n2n/test_named_delegation_206.py` | 914 passed, including 73 Spec 233 cases. Older OpenClaw and Hermes combinations retained their reviewed admission rules. |
| `npm test` in `ui/netclaw-visual` with `NETCLAW_TEST_RQLITED` set to the verified 10.8.1 binary | 735 passed, zero skipped, including the real isolated three-voter test |
| `node --test ui/netclaw-visual/src/dashboard/protected-operations.test.js` and the production HUD build | 39 passed, build passed with a chunk size advisory |
| `python3 scripts/run-contract-tests.py --suite SUITE --prepare` | `setup-installer`, `installer`, `netconverter`, `unit` and `n2n` all passed |
| Spec prerequisites, release consistency, catalog, declarations, inventory, skill limits, changed Python files (Ruff F and E9) and whitespace | Passed |

The full offline runner used temporary directories under `/tmp` and a normal `022` test umask. A restrictive shell umask invalidated an intentional permissions fixture on the first run. On macOS the unit suite's minimal Bash path selected Apple's Python 3.9. A local Bash initialization restored the isolated Python 3.12 when that interpreter would otherwise be selected. The optional NetBox fixture initially lacked its ignored upstream package. For the full rerun, stage `src/netbox_mcp_server` from the [reviewed upstream commit](https://github.com/netboxlabs/netbox-mcp-server/tree/14ec2fe7fb7d1f998eb2bfc50aaa67382447cdd5/src/netbox_mcp_server) under `mcp-servers/netbox-mcp-server` in a disposable checkout. Check the client digest against `scripts/netbox-compat.py`. No credentials, live NetBox, vendored upstream source or relaxed assertions were used.

## Coexistence checks on the combined source

The separate [Spec 232 Gateway check](../232-cisco-iq-read-reliability/quickstart.md#reproduce-local-runtime-qualification) passed twice on this branch with the interactive OpenClaw 2026.10.35 package, fresh homes, a scripted loopback provider and synthetic Cisco IQ data. The same reply recovered all 11,458 skill characters and the 400-entity discovery. A new reply refused the expired reference. The Border exposed zero MCP tools. Three nested calls under a one-call allowance still made one backend call. Changing the temporary directory shortened the saved skill envelope by precisely the 44-byte path difference. Using the original path length reproduced the original 11,749-byte measurement. This exercises the independent interactive path without invoking a customer tenant.

`bash tests/cisco-iq/run-tests.sh` passed 243 cases across 15 suites. The NetAPI harness passed 66 checks, the `itential-gateway` contract passed and `node --test tests/itential-gateway/slack_ops.test.cjs` passed three cases. The Cisco IQ test header now points to its final spec number, 232. The correction changes no test logic.

## Coverage and limits

- **FR-001, FR-002, SC-001, SC-004** are covered by the image review, selection tests, two distinct enrolled members, two completed reads and matched original receipts.
- **FR-003, FR-004, SC-003** are covered by bounded diagnostics, installer metadata parity, the preserved home fixture, the packet preview and the [rollback procedure](../../docs/PROTECTED-OPENCLAW.md#troubleshooting-and-rollback).
- **FR-005, FR-006, SC-002, SC-005** are covered by the owner and Viewer controls, signed guard refusal, immutable snapshots, receipt index and retirement checks.

The final campaign used a local standalone Border, local test accounts and synthetic calculator inputs. AMD64 was emulated. No live Entra tenant, customer site, physical AMD64 host, additional architecture pairing, HA failover, general-purpose agent or hosted model is newly qualified. The default interactive package and legacy protected versions are unchanged. Updating the protected adapter source changes signed execution revisions even for existing images. Keep original evidence and review a fresh packet before cutover.
