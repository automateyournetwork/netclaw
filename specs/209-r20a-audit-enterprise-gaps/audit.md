# R20A Phase A — independent audit of R01–R19

**Roadmap:** R20A · **Spec:** 209 · **Audited tree:** origin/main `fd4f42e7` (R16–R19 merged as #387–#390) · **Date:** 2026-12-06

R01–R19 were written by a different model. This audit re-reads the code and evidence. It does not take that model's summaries on trust. Five independent read-only reviewers each covered one area, and the coordinator then checked every CRITICAL and HIGH finding against the code. Full reports with every file:line, failure scenario and suggested fix are annexed:

| Annex | Scope |
|---|---|
| [audit/hud.md](audit/hud.md) | HUD server (Node): every route and WebSocket, SSO lifecycle, private workspace, memory, knowledge, open-lab and local modes. Includes the full route inventory and the security-review pass over the HUD part of the five diffs |
| [audit/border.md](audit/border.md) | Border authority (Python): authorization per method, delegation, approvals, SSO identity, HA, knowledge, G4. Includes the method inventory and the security-review pass over the Python part of the diffs |
| [audit/clients.md](audit/clients.md) | VS Code 1.6.2, Mobile 1.0.4, the CLI SSO client: token storage, TLS, SSO flows, journey coverage |
| [audit/optimality.md](audit/optimality.md) | Duplication, unbounded growth, N+1 calls, timing margins, retention, identity-lifecycle bounds, dead code |
| [audit/evidence.md](audit/evidence.md) and [audit/evidence-parts/](audit/evidence-parts/) | R01–R19 evidence against acceptance claims (G7), receipt existence and hashes, existing identity × topology × authorization matrix |

The security-review pass covered the R15–R19 diffs: `56058ee4` (R14–R15b), `b95d22af` (R16), `431eb790` (R17), `e2bc0f54` (R18) and `fd4f42e7` (R19).

## Functionality: suites rerun on current main

| Suite | Command (from repo root) | Result 2026-12-06 |
|---|---|---|
| Federation (`tests/n2n`, `labs/cloud/aws/spec199`) | `python3 scripts/run-contract-tests.py --suite n2n --prepare`, then pytest in `.contract-test-envs/n2n` with `PYTHONPATH=$PWD:$PWD/mcp-servers/protocol-mcp` | **3212 passed, 14 skipped** (316 s) |
| HUD | `npm test` in `ui/netclaw-visual`, Node 24.19.0 | **613 passed, 1 skipped**, 0 failed (614) |
| VS Code | `npm run check && node --test test/*.test.mjs`, Node 24.19.0 | **238 passed, 3 skipped**, 0 failed (241). This matches R19's claim |
| Mobile | `flutter analyze && flutter test` | analyze clean, **550 passed** |

Note (LOW, environment): the first VS Code run had 11 failures. All of them came from `scripts/lib/claw-files.mjs:67` refusing a Node binary that the npx cache had hardlinked (`nlink=2`). The check is correct. The test environment needs a Node binary that is not hardlinked, and CI already has one.

All functional claims that rest on these suites still hold on main. The per-roadmap-item classification of evidence (live, fixture, deferred or missing) is in [audit/evidence.md](audit/evidence.md). Receipt hashes recomputed for R05–R07, R12, R14, R15a, R15b and R16–R19 all match.

## Severity summary

| Area | CRITICAL | HIGH | MEDIUM | LOW |
|---|---|---|---|---|
| HUD server | 1 | 1 | 10 | 5 |
| Border authority | 0 | 5 | 13 | 12 |
| Clients | 0 | 0 | 6 | 15 |
| Optimality / lifecycle | 1 | 7 | 7 | 6 |
| Evidence (G7) | 0 | 5 | 15 | ~30 |

The same finding sometimes appears in two areas. Duplicates are merged below under one R20A ID, and the highest severity wins.

## CRITICAL and HIGH findings (become R20A tasks; all must close before release)

The coordinator checked each finding below against the code. "Verified" means the coordinator read the cited lines and confirmed the behavior.

| R20A ID | Sev | Source IDs | #310 §11 / byrn-baker item | Finding | Code | Coordinator check |
|---|---|---|---|---|---|---|
| A-01 | CRITICAL | OPT-01, BDR-12 | Concurrency / availability | Every identity-lock acquisition reads the whole standalone identity database. Anything over 64 MiB is refused with 503. `identity_event`, sessions, reviews, approvals and recovery grants are never pruned, and failed logins add rows without authentication. The result is eventual total lockout of every user, and an anonymous caller can speed it up. | `protected_owner.py:92` (`private_file(self.db_path, 64*1024*1024)`) and `:33-40` | Verified |
| A-02 | CRITICAL (configuration-dependent) | HUD-01 | Endpoint authz, unauthorized MCP execution | Open-lab mode gives anonymous visitors the shared agent and its MCP tools, all chats, RAG upload, logs and mobile enrollment. It may also let them prepare and approve operations, as far as the open-lab policy allows. The owner approved this for the R01 lab (G9), but nothing stops it running alongside, or being mistaken for, an enterprise deployment. | `protected-server.js:27-34,187-190`, `protected-operations.js:200`, `remote-hud.js:58-87`, `open-lab-bindings.js:10-13` | Verified that there is no authentication. Approval reach is PLAUSIBLE (to be settled by test in R20A) |
| A-03 | HIGH | BDR-01 | Endpoint authz, Border access ≠ admin | The daemon's HTTP API (`127.0.0.1:8179`) has no authentication, no Origin check and no Content-Type check, and its JSON parser accepts `text/plain` bodies. A web page open in any browser on the Border host can make the browser send requests that create grants, reclassify tools, approve peer requests, add members and issue enrollment tokens. It also has a DNS-rebinding risk. This predates R14. | `bgp-daemon-v2.py:1397-1450,1832`, routes in `bgp/federation/*` handlers (`/n2n/grants`, `/n2n/classifications`, `/n2n/members/add`, `/n2n/enroll/token`, …) | Verified |
| A-04 | HIGH | BDR-02 | Approvals, RBAC enforcement | The legacy R14 protected path, `prepare`/`decision`, uses only the owner session. On a named-local Border, any admin account can prepare, approve and dispatch its own operation. The R17 resource policy (grants and denies) is never consulted, and requester and approver are never separated. | `protected_service.py:215-312`, `protected_owner.py:213-231` | Verified that admin is required (`roles == ['owner']`). Policy and separation are bypassed |
| A-05 | HIGH | BDR-03 | Border access ≠ admin, delegation | An enrolled phone (device-key principal) has owner-equivalent authority. It skips named accounts, person attestation, R17 policy and approval separation. A device enrolled before the switch to named-local keeps that authority. | `service.py:2112`, `protected_service.py:115-120,274,578`, `ha/border.py:76-81` | Verified by reading the code. The live path needs a device enrolled before or outside named mode |
| A-06 | HIGH | BDR-04, OPT-09 | SSO session lifecycle | An account linked to SSO can still sign in with its local password after the person or group is removed at the IdP. Group-based denies never apply to password sessions. Accounts provisioned by SSO are never retired. | `local_accounts.py:169-199`, `ha/identity.py:221-256`, `resource_policy.py:122-141` | Verified |
| A-07 | HIGH | BDR-05 | Credentials (G4), indirect tool access | The Border reads and uses the ISE Basic credential and the NetBox token for team-knowledge freshness and the resource catalog. Any reader can trigger these calls through `verify`, which has no rate limit. | `team_knowledge_facts.py:142-155`, `resource_catalog.py:176-191` | Verified |
| A-08 | HIGH | HUD-02 | Endpoint authz, temp files/terminals, credentials | The local single-user HUD (`server.js`) checks only that the request comes from loopback with an allowed Host and Origin. A client that sends no Origin passes. Any local process or other OS user can write `.env` (`PUT /api/env`), change the MCP config and testbed, open SSH terminals with stored device credentials over `/ws`, and drive the agent. | `server.js:1245` and the inventory in [audit/hud.md §B](audit/hud.md) | Verified that the only gate is loopback plus Origin |
| A-09 | HIGH | OPT-02 | Availability (HA) | HA review, receipt and team-knowledge keys in etcd grow forever. The DR snapshot export fails beyond 16,384 keys or a 4 MiB response. The etcd quota then makes the group read-only. Every HUD request is an etcd write. | `ha/recovery.py:18,72-88`, `ha/identity.py:441,552` | Accepted from the annex, with spot checks |
| A-10 | HIGH | OPT-03, BDR-10 | Availability, audit | The HA identity audit ring holds 4,096 events, and its sinks are never removed. A removed or broken sink, a stalled GAIT drain or a flood of failed logins makes every session check return 503, and no admin action can repair it. | `ha/identity.py:82-87,242,817` | Accepted from the annex |
| A-11 | HIGH | OPT-04 | Audit, availability | GAIT appends cost O(N) and the workspace audit greps the full history for every event. Latency grows until the 15 s git timeout fails audit, which blocks named effects and feeds A-10. | `gait.py:119-133`, `scripts/workspace-audit.py:32` | Accepted from the annex |
| A-12 | HIGH | OPT-05 | Availability | Team-knowledge list and search make one call per entry: per-entry etcd transactions and TLS connections, plus a fresh Python model load on every search. This will exceed the 30 s request limit at realistic sizes. | `team_knowledge.py:354-425`, `team-knowledge.js:204-230`, `workspace-cohort.js:126-175`, `team-embedding.js:11-38` | Accepted from the annex |
| A-13 | HIGH | OPT-06, BDR-19 | Credentials and tokens | Standalone recovery accepts a reason text that contains the still-valid custodian factor and writes it to audit, SIEM and GAIT. HA refuses the same input. A security-relevant divergence. | `local_accounts.py:553,568` vs `ha/identity.py:728` | Accepted. The two reviewers rated it LOW and HIGH; HIGH applies because a live secret reaches the audit log |
| A-14 | HIGH | OPT-07, BDR-14, HUD-06 | Retention and deletion | Team knowledge has a hard limit of 1,024 entries. Rejected and superseded entries still count, there is no delete or purge and no per-author quota, and the HUD writes to the shared store before the authority confirms. The feature fills up permanently. | `team_knowledge.py:270`, `team-knowledge.js:79-82,299` | Accepted |
| A-15 | HIGH | OPT-08, HUD-03, BDR-13 | Retention and deletion | No retention or delete exists for conversations, workspace files, canvas, terminal items, audit or shared knowledge. Personal memory defaults to 30 days, and erasing a memory leaves the source conversation text, which is still fed back to the model. The owner's 2.0 decision is 90 days, configurable. | `private-workspace.js:112`, `personal-memory.js:68-88`, `protected-server.js:76` and the change list in [audit/optimality.md §5](audit/optimality.md) | Verified the 30-day default |
| A-16 | HIGH | EVD-01, EVD-02 | Evidence (G7) | R08: the private receipts were deleted at the owner's request, but `specs/179-border-ha-authority/verification.md:387` still says they are retained. "18/18 REAL" includes rows whose notes say fixture-only (clocks, member death). Partitions cut only etcd, and HUD cold recovery and fenced restore phase 2 never ran. | `specs/179-border-ha-authority/{verification,acceptance,evidence-matrix}.md` | Verified that the archive path is absent |
| A-17 | HIGH | EVD-03, EVD-04 | Evidence (G7) | R09 (spec 182): the live claims exist only as prose. Region loss (SC-002) did not pass: work entered during isolation ended `unknown`, and 3-way partition, clock and fenced restore are open. Specs 185, 193 and 198 still call R09 "proven". | `specs/182-multi-region-ha-borders/live-evidence.md:123` and the downstream references | Accepted |
| A-18 | HIGH | EVD-05 | Evidence (G7) | R09A (spec 185) SC-003 requires each isolation attempt to be "refused and recorded". All 18 negative cases have empty `log_evidence`; refusal is inferred from a missing success marker, with `ocsf_net_denied: 0`. | `specs/185-openshell-defenseclaw-gcp/evidence/neg-a`, `neg-b` | Accepted |

### Disposition rules for R20A

- **Code findings A-01 to A-15** become implementation tasks with regression tests in the deterministic isolation suite.
- **Evidence findings A-16 to A-18** are corrected by relabeling the rows truthfully as FIXTURE-ONLY, UNQUALIFIED or DEFERRED in the affected specs and README, without rewriting history. A row is re-run live only where R20A's matrix or a pillar needs it. R20A must not claim R08/R09 region-loss qualification it does not re-run.
- A **G4 fix (A-07)** moves the integration reads behind a member. A Border-held secret relabeled "read-only" does not count as a fix.

## MEDIUM and LOW findings

These are recorded in the annexes. They are not release-blocking by the driver's rule. R20A takes these MEDIUM items because they overlap required gap work or the five pillars:

| Source | Why R20A takes it |
|---|---|
| HUD-05, BDR-16 (global login/SSO throttles let anyone lock everyone out) | Same code as A-01 and A-06, and the matrix runs concurrent sign-ins |
| HUD-07, CLI-05 (device-code phishing: no initiator shown and no approval step) | The VS Code SSO device flow is a 2.0 pillar journey |
| HUD-08, BDR-15 (approved knowledge injected as `role:user` into another user's tool-capable turn) | #310 "indirect access through agent tools". Relabel as untrusted reference content |
| HUD-11, BDR-24 (raw session cookie in the replicated SSO grant store) | Credentials and tokens. Small fix |
| BDR-06 (deny on an unfilled dimension silently does nothing) | R17 correctness. Covered by matrix authorization cells |
| BDR-07 (one policy manager creates sock-puppet persons) | Approval separation, R17 |
| BDR-08 (a delegate's grants survive loss of the delegate's role) | Lifecycle, gap 3 |
| CLI-01 (VS Code drops the session on any transient error) | VS Code reconnection journey |
| CLI-03, CLI-06, CLI-19 (inconsistent biometric labeling and gating on Mobile) | Physical-iPhone approvals with biometrics (gap 6) |
| CLI-04, CLI-08, CLI-09 (sign-out and remove do not revoke the server session) | Lifecycle, gap 3 |
| OPT-11 (sequential IdP directory calls, no backoff, 429 becomes 503) | Live provider matrix |
| OPT-12 (5-minute SSO sessions renewed by full redirect) | Lifecycle decision recorded in clarify |

Every other MEDIUM and LOW item is listed in the annexes with a suggested fix. It is carried to the R20B backlog or a later maintenance spec, and the decision for each is recorded in `tasks.md`.

## What held up (positive findings)

- **Named-local HUD:** the principal comes only from the server-side session cookie. Login and CSRF are enforced on every data route, and every WebSocket upgrade is refused. Workspace and memory queries are scoped to the user, and no cross-user read path was found. Account, link and access changes are re-checked by the Python authority, and SSO-created users are never admin.
- **SSO protocol:** state, nonce, PKCE, issuer and audience are validated, and there is no open redirect.
- **SSO lifecycle on the SSO path:** access ends at most 5 minutes (+30 s token tolerance) after an IdP removal. Renewal is a full IdP round trip that repeats the group checks. Back-channel logout revokes standalone sessions immediately. HA keeps a logout marker for about 6 minutes, longer than the 5-minute session bound. Microsoft Graph, Google Cloud Identity and GitHub are called per login or renewal, never per request.
- **Approvals (R17 path):** requester and approver must differ. Approvals expire, are used once and are bound to the exact plan and digest. Grants are re-checked before execution, and a stale HA leader cannot write.
- **Federation:** an eN2N or external peer cannot act as a local user. It appears only under a per-peer alias, bounded by its peer grant.
- **Clients:** no TLS bypass anywhere. Sessions are kept only in VS Code SecretStorage or Flutter secure storage, and no client sends a server-trusted principal. G4 holds in both clients.

## Existing identity × topology × authorization evidence (input to the R20A matrix)

From [audit/evidence.md](audit/evidence.md). L = live; Ll = live processes on one Mac (no cloud); L\* = live with a caveat; F = fixture or synthetic; S = simulator; — = none.

| Topology | Local accounts | Entra | Google | GitHub | Apple | Keycloak/OIDC |
|---|---|---|---|---|---|---|
| Standalone local | Ll (202, 203, 206), iOS S | L, dev tenant (205) | L (205) | L (205) | L, web only, prelinked (205) | Ll (205, 206) |
| HA group (one host) | L\* (202, 206) | F | F | F | F | Ll sign-in; nine-Border matrix F |
| GCP single region | L (202) | — | — | — | — | — |
| Azure single region | — | — | — | — | — | — |
| AWS single region (3 AZs) | — | — | — | — | — | — |
| Multi-region | — | — | — | — | — | — |
| Multi-cloud | L\*, data-only (203) | — | — | — | — | — |

| Authorization source | Standalone | HA | Cloud |
|---|---|---|---|
| Entra groups claim | L (sign-in + R17 grant) | F | — |
| Graph overage | L (sign-in + R17 grant) | F | — |
| Entra app roles | F | — | — |
| Google groups | L, sign-in only (no R17 grant) | F | — |
| GitHub org / team | L, sign-in only (no R17 grant) | F | — |
| OIDC groups | Ll (sign-in + R17 grant) | F | — |
| Apple prelink | L | F | — |

Every SSO provider and group source has live evidence only on a standalone local Border. No cloud, HA, multi-region or multi-cloud Border has run with SSO or R17 RBAC. This confirms gaps 1, 2 and 9.

## Invariants at risk on main

- **G4:** broken by A-07.
- **G7:** broken by A-16, A-17 and A-18.
- **"Border access never implies admin":** at risk from A-03 (a local browser can drive the admin API) and A-05 (a device key is owner-equivalent).
- **#310 "authorization on every protected endpoint":** broken in the open-lab (A-02) and local single-user (A-08) modes. It holds in named mode.
