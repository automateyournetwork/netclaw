# Enterprise compatibility

Which parts of an existing NetClaw installation have an enterprise (named-account, protected) execution path, and which do not. Added in 2.1.13 for [issue #472](https://github.com/automateyournetwork/netclaw/issues/472); the issue stays open.

## Tools

```bash
python3 scripts/enterprise-compat.py validate              # registry and budget policy
python3 scripts/enterprise-compat.py matrix                # table of every MCP server, skill and capability
python3 scripts/enterprise-compat.py matrix --format json  # same, machine-readable
python3 scripts/enterprise-compat.py preview               # read-only look at ~/.openclaw
```

States: `SUPPORTED`, `PARTIALLY_SUPPORTED`, `NOT_IMPLEMENTED`, `NOT_QUALIFIED`, `NOT_VERIFIED`, `NOT_APPLICABLE`. An MCP server or skill that is not in `config/enterprise-qualifications.json` is `NOT_QUALIFIED`. The registry records qualification; it does not grant access, and enforcement stays in the signed protected contract. `preview` writes nothing, re-signs nothing and does not read credentials, memory or audit data.

## Signing the registry (operator key)

The registry can be signed with the operator's own P-256 key, so a deployment accepts only rows it reviewed. Needs the `cryptography` package.

```bash
python3 scripts/enterprise-compat.py keygen --out ~/.netclaw-qualification   # private key stays with the operator
python3 scripts/enterprise-compat.py sign --key ~/.netclaw-qualification/enterprise-qualifications.key.pem
python3 scripts/enterprise-compat.py validate --require-signed --pubkey ~/.netclaw-qualification/enterprise-qualifications.pub.pem
```

`validate --require-signed` checks the detached signature (`config/enterprise-qualifications.sig.json`) against the public key you pin, never a key taken from the signature file. A changed registry, a different key or an unsupported algorithm fails. The shipped registry is unsigned: NetClaw holds no operator key.

## Adding a qualified combination

Add a row to `config/enterprise-qualifications.json` with the state, the execution path, restrictions and evidence files that exist in the repository, then run `validate`. A row cannot make something work; the execution path must already exist and be reviewed.

## Budgets

`config/enterprise-budgets.json` defines the target per-operation budgets (model calls, tokens, tool calls, seconds, output bytes, devices) and hard ceilings. `bgp/federation/enterprise_budget.py` is the tested accounting core: the first breach latches the budget and later charges are refused, refusals carry fixed codes, an unknown outcome blocks replay, and a sub-agent budget is carved from the parent so it cannot spend more than the initiator has left. Contract v1/v2 still allow two inference calls and one tool call. **Contract v3** (spec 249, 2.1.26) enforces it: one approved analysis gets a budget carved from the user's grant and capped by these ceilings. The Border authorizes every tool step and every model call, charges real token usage, and latches on the first breach. See `protected_analysis.py`.

## Shared agents

`bgp/federation/enterprise_shared.py` (spec 240) is the tested core: owner-only grants, grantee-only sessions, tool/device/budget scope, expiry, cascading revocation to sub-agents and a hash-chained audit log. Contract v3 (spec 249) binds each analysis to a live grant and checks it on every step, so revoking the grant stops a running analysis at its next step or model call. Since 2.1.27 (spec 250) the Border runs this as a service: grants, budgets and the audit chain are durable (`protected_analysis_service.py`, SQLite beside the operations store), the owner issues and revokes grants in the HUD, and named users prepare, approve and follow their analyses there. Principals are named local accounts; Entra-backed principals are not yet admitted to v3.

## Per-user namespaces

`bgp/federation/enterprise_namespace.py` (spec 241): private per-user memory (0700/0600, no symlinks, size caps), session-bound so the namespace is the grantee, scoped discovery, and `purge` for offboarding. Since 2.1.29 (spec 252) contract v3 analyses use it: `memory_get` and `memory_put` run on the Border, on the analysing user's own namespace, only for a step the Border authorized and only when the owner's grant names the tool (writes need `memory_put` explicitly). The analysis catalog a non-owner sees is filtered to their grants. The existing memory-mcp store is not migrated into these namespaces.

## Staged adoption

```bash
python3 scripts/enterprise-adopt.py status
python3 scripts/enterprise-adopt.py promote --to 1 --evidence pilot-acceptance.md
python3 scripts/enterprise-adopt.py promote --to 2 --evidence shared-acceptance.md --pubkey operator.pub.pem
python3 scripts/enterprise-adopt.py rollback
```

Stages: 0 observe, 1 pilot, 2 shared, 3 general. One step at a time; evidence digest recorded; stage 2 and up need a registry signature that verifies against your pinned key. `rollback` restores the pre-promotion `openclaw.json` only if its snapshot digest still matches.

## Issue #472 status

Start with [the supported Foundry pilot](FOUNDRY-QUALIFICATION.md). It covers separate service enrollment, deployment-specific probes, private credential mounts and rollback. See the [live scope and limitations](../specs/281-foundry-protected-services/verification.md).

| Area | Status |
|---|---|
| Coverage matrix, registry, read-only migration preview, budget schema (7.8, 9, 10; AC5, AC23 preview) | 2.1.13 |
| Operator-signed registry; qualification without editing security-critical code (7.8; AC26) | 2.1.16 |
| Device-centric and cross-integration analyses (AC28) | 2.1.28: contract v3 reads an IOS-XE device (fixed read-only show commands) alone or with the summary calculator. Live on x86_64 with Foundry: two concurrent named operators against a real CSR1000v, isolated; revocation mid-run. Other vendors, multi-device testbeds and NetBox in v3 not yet |
| Foundry Responses API, Model Router (7.2; AC3, AC28) | guard (2.1.21), guard runner behind DefenseClaw (2.1.22) and the hosted `microsoft-foundry` profile (2.1.25) qualified live on x86_64; the new 2.1.58 clean probe passed on a direct deployment. Model Router needs independent evidence after a quota denial |
| Current OpenClaw enterprise path for hosted models on x86_64 (7.3; AC4) | 2.1.25: OpenClaw 2026.12.16 runs the hosted Foundry profile as a protected member, live on x86_64 (subnet-summary read); Anthropic stays on 2026.7.1-2 |
| Shared-agent execution for non-owner HUD users (7.1; AC1, AC2, AC9-16, AC22) | tested core (2.1.17). 2.1.26 (contract v3): a named non-owner's analysis is bound to their grant; dynamically chosen tools and resources are checked server-side before each runs (AC2); audit links user, grant, session, step and resource (AC22). 2.1.27: Border service, durable grant store and HUD screen; live, two named operators ran concurrent analyses through the Border and member services (AC10). Entra principals (AC1) not yet |
| Enforced multi-step budgets (7.5; AC8) | 2.1.26: contract v3 enforces per-analysis budgets at every step. Live on x86_64 with Foundry: 5 dependent tool calls in one analysis, and a token budget latched mid-run. 2.1.27: enforced by the Border service from a durable budget that survives restart |
| Revocation during an analysis; unknown outcomes (AC15, AC21) | 2.1.26: live. Revoking the grant after step 2 refused the next model call (`grant_revoked`); a lost step result stopped the analysis, and a restarted member's retry was refused (`prior_step_outcome_unknown`) |
| Sub-agents, Code Mode, background tasks (7.6; AC9, AC14) | see "Sub-agents and background work" (2.1.30) and "Negative sweep" (2.1.31) below |
| Memory and discovery namespaces (7.7; AC17-19) | tested core (2.1.18); wired into the Border for v3 analyses in 2.1.29 (see below); memory-mcp's own store is not migrated |
| Negative sweep and workspace skills (AC16, AC18) | 2.1.31: `tests/n2n/test_protected_negative_254.py` shows, against real Border and member services, that injected prompts, direct API calls without the HUD, MCP annotations or catalog claims, Code Mode and agent sessions, sub-agents, and a compromised member's step requests cannot widen authorization. Hosted runtimes may pin up to four existing workspace `SKILL.md` files for v3 analyses; the signed binding digest covers their bytes and a changed skill refuses the run. Live with Foundry: two pinned skills in a completed analysis; a changed skill refused in 3 s; an injected task kept to its approved call |
| Sub-agents and background work (AC9, AC14) | 2.1.30: `delegate_task` starts a Border-signed child analysis as the same user, grant, member, model and tools, on a subset of the parent's resources, spending the parent's budget in the same transaction; no nesting. A sub-agent stops when its parent stops (user cancel, grant revoke/change, budget); any analysis stops when its user's account is disabled; late results are withheld. Live on x86_64 with Foundry: delegation, and cancellation while the sub-agent ran. OpenClaw-native sub-agent sessions and Code Mode remain disabled inside protected execution (they would bypass per-step checks) |
| Private memory, discovery and reauthorization (AC12, AC13, AC17, AC19, AC20) | 2.1.29: per-user memory in analyses (explicit write permission), grant-filtered discovery, owner grant amendment stops running analyses (`grant_changed`), and results arriving after their scope ended are withheld (receipt kept). Live on x86_64 with Foundry: a note written in one analysis was read in a later one by the same user and not found by another; an amendment mid-run stopped the analysis and withheld its result. memory-mcp itself not migrated |
| Concurrent-user isolation, revocation, audit linkage (AC10-13, 15, 16, 22) | 2.1.27: two named operators concurrently, live; each other's operations and grants are invisible (`operation_not_found`, `unknown_grant`); several conversations per user, resumed by nonce (tests); owner revocation through the service stops the run with a signed partial receipt; one hash-chained audit. Reauthorization on context change (AC13) and memory/files isolation (AC12 beyond operations) not yet |
| Staged adoption, preview, rollback (AC23, AC24) | `enterprise-adopt.py` (2.1.19). 2.1.32: `preview` changes nothing; each promotion records the records head (audit sequence and hash, uncertain operations, GAIT commit); rollback restores configuration only, refuses if records were lost or rewritten since the promotion, proves the record stores are byte-identical afterwards, and keeps an append-only adoption history. Tested on real stores (uncertain operations stay uncertain, nothing replayed) and run on the lab VM against a live-run database |
| Live Entra qualification (AC1, AC25) | 2.1.58 verified a development tenant, mapped operator, granted analysis, unmapped denial and rollback. Customer-tenant validation remains open. |
