# Verification

## Offline
- `tests/n2n/test_protected_analysis_249.py`: 39 passed. Coverage:
  - Contract: valid v3 approval; signature domain separation from v1; 12 refused reviews; named principals only; hosted models only; expiry within the wall limit; result outcome consistency; v1 still rejects a v3 payload.
  - Border: the grant binding; refusal of anything wider than the grant or the ceilings; other users and wrong agents refused; per-step budget with latch; revocation of the next step and model call; expiry; token budget; missing usage; audit linkage with a valid hash chain.
  - Member: the ledger never replays an unknown step, including after reopen; scope and policy are checked before any claim; a refused step is not unknown; a lost effect halts; resource scope; the reported stop reason.
  - Fences: the N-call fence bound to answered tool calls (v1 two-call rule unchanged); the relay authorizes before dispatch and charges after, refuses before dispatch, and withholds a response over budget; provider fence limits 2–65.
  - Executor: agent tools, prompt and relay check follow the analysis; bindings refuse any change of tool, schema, revision, timeout or cluster; v3 is refused without the model gate.
- `tests/n2n/test_protected*.py tests/n2n/test_ha_*.py tests/enterprise-compat`: 1,824 passed. That is the 1,729 protected and HA tests from before this change, all unchanged, plus 39 new and 56 enterprise. `test_contract_v3.py::test_module_is_inert` became `test_module_is_used_only_by_the_v3_contract`.
- `scripts/enterprise-compat.py validate` and `scripts/verify-spec-artifacts.py`: pass.

## Live, 2026-12-19, GCP e2-standard-4, Ubuntu 24.04, x86_64, Docker 29.1.3

Driven by `labs/foundry/qualify_member.py analysis`, which calls the production `DockerExecutor.run`. An in-process `AnalysisAuthority` acts as the Border: grant, child session, per-step gate and model gate. The approval is validated as `netclaw.execution.approval.v3`. Signature, enrollment and HUD are not exercised (spec 250).

The containers are the spec 246 set except the guard:

| Component | Pin |
|---|---|
| Agent | OpenClaw 2026.12.16 `sha256:2a724937…` (amd64) |
| Relay | `sha256:c110bf1c…` |
| Guard | `labs/foundry/Dockerfile.guard` with this branch's `protected-guard.py` and `protected_provider.py`, `sha256:9cf1466c…`; DefenseClaw 1.0.4; policy manifest `855b71de…` |
| Tool | subnet calculator `subnet_summary` binding (as in spec 246), invoked in policy mode |
| Model | Foundry `gpt-oss-120b` on DataZoneStandard deployment `gpt-oss-120b-dz` |
| User | a named local account, role `operator` (not the owner), holding an owner-issued grant: tool `subnet_calculator`, resource `calculator`, 10 model / 8 tool calls, 1 h |

| Scenario | Operation | Limits (tools/model calls) | Observed |
|---|---|---|---|
| chain | `71c7ea0d-…` | 6 / 7 | **Completed.** 5 dependent `subnet_calculator` calls (10.20.0.0/24 → 10.20.4.0/24, each from the previous `last_address`). Each was authorized by the Border before it ran, and each had `independent_verification: true`. 6 model calls; the guard's own fence was started with `maximum_calls: 7` and saw 6 requests. The answer matched the evidence. Audit: 14 records, valid chain. 83 s. |
| revoke | `399f2a29-…` | 6 / 7 | The owner revoked the grant after step 2. The next model call was refused before dispatch. Outcome `grant_revoked`, ledger: 2 finished, nothing after. |
| tokens | `dab05634-…` | 6 / 7, 600 output tokens | After the second model call the Border's charge exceeded the output-token budget. The budget latched (`output_tokens_exceeded`) and that response was withheld from the agent. Ledger: 1 finished step. |
| unknown | `027e376c-…` | 6 / 7 | Step 3's read ran, then its result was lost (injected after the effect). The ledger marked it unknown; the next model call was refused by the fence. Outcome `step_outcome_unknown`. A restarted member's claim on the same analysis was refused: `prior_step_outcome_unknown`. |
| budget | `02189e93-…` | 3 / 4 | The task asked for 10 calls; the prompt states the limit of 3. The model made exactly 3 calls, which were authorized, then answered. A 4th was never attempted, so tool-count enforcement was not exercised live (it is covered by tests). |

Containment as spec 246: read-only root, all capabilities dropped, no-new-privileges, isolated network. No container left running.

Secrets: the Foundry key is in no evidence file; no authorization header appears in any output. Private evidence: `~/.local/share/netclaw/spec249-20261219/`.

Spend: about 40 model calls of 3K–15K tokens each across all runs, well under $0.10 on gpt-oss-120b.

### Finding: the answer text is not evidence
- In the first chain attempt (`d3b2f2b8-…`, task stated with /26 arithmetic), the model made 4 calls. It skipped 192.0.2.192/26 and wrote a fifth row (192.0.3.64/26) for which no call was made.
- In the `budget` run it listed 7 subnets beyond its 3 evidenced ones, from its own arithmetic.
- In both cases the step ledger and receipts showed exactly what ran. A receipt's steps and per-step evidence are the record; the model answer is a summary.
- Follow-up: a later spec should mark answer claims that no step supports.

## Not verified
- The Border service path: signed approval over the wire, `decision`, receipts and ACK for v3, and persistence of grants and sessions (spec 250).
- Live tool-count refusal (tests only; see budget above).
- Entra principals, the HUD, concurrent users and conversations (spec 250).
- MCP kinds other than `subnet_summary`; pyATS; the HA cluster path; arm64.
