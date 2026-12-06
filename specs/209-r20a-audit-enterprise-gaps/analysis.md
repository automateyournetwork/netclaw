# Specification analysis: R20A (spec 209)

## Pass 1: 2026-12-06, independent reviewer, read-only

**Result: CRITICAL 2 · HIGH 3 · MEDIUM 10 · LOW 14.** No R20A driver requirement lacked a task. More than 110 paths and symbols were spot-checked and all were valid; there were two minor path notes.

| ID | Sev | Finding | Resolution |
|---|---|---|---|
| C1 | CRITICAL | Constitution IV: by default, GAIT segments were deleted with no exported copy | Default changed to `audit.export:"directory"` with `requireWatermark:true`. NetClaw never deletes archive bundles, and with `export:none` local audit is never pruned. Updated in spec Clarifications, D-3, research-retention §0, contracts/retention.md, data-model.md and the plan's Constitution Check. |
| C2 | CRITICAL | Constitution XVII: no R20A blog-draft task | Added T077 (draft, present to the owner, log the milestone). |
| H1 | HIGH | "Every session type ≤ 5 min 30 s" was not met by fallback passwords or bound phones | FR-006, SC-003, US2 and contracts/identity-lifecycle.md now state a bound per session type. Bound phones on SSO-linked accounts expire 8 h after the last admission (`device_reauth_required`). Tests added in T022 and T056. |
| H2 | HIGH | The VS Code production client was not tasked for the local HUD key | Added T009a (`hud.ts` key header and a minted open URL for the native-UI command, with tests). |
| H3 | HIGH | SC-002 had no route-inventory test | Added T009b (runtime enumeration of daemon, Express and WebSocket routes; fails on any unclassified route). |
| M1 | MED | XIII rationale | Plan's Constitution Check updated. |
| M2 | MED | No canonical cell list | Added T055a (canonical list in contracts/matrix-cell.md; `matrix.py` fails on gaps). |
| M3 | MED | No local-account cells on cloud topologies | Named in T062 and T064. |
| M4 | MED | Edge cases had no tests | Mapped in T022, T031 and T062, and to T074. |
| M5 | MED | Google Workspace prerequisite; GitHub org-only case | Added T059a, and the org-only case in T056. |
| M6 | MED | iPhone targeted T2 | Retargeted to T3b in quickstart.md and T065. |
| M7 | MED | IdP secrets in bundles (G4/G9) | Deviation recorded in the plan's Complexity Tracking. |
| M8 | MED | Terminology | Entity split into the daemon API key and the local HUD key. Task groups renamed TG1 to TG7. |
| M9 | MED | Delegate-grant review was underspecified | FR-031 now says the grants become inactive and wait in a review queue until a root manager re-confirms them. |
| M10 | MED | No G10 rows | Added to T074. |
| L1–L14 | LOW | Various | L1 (T071, T072), L2 (CLI-08 cited), L3 (rate-limit marked new), L4 (both MemoryStore doubles), L5 (fixture path aligned), L6 (SC-005 wording), L7 (FR-016 limits), L8 (Apple ID placeholder), L10 (the $20 stop is enforced by `campaign.py`), L11 (full paths), L12 (SC-001 scope), L13 (T059 dependency), L14 (device-write wording) all applied. L9 (grep-based caller test) is covered by T009b's route sweep plus T007. |

## Pass 2

See below.

**Result: CRITICAL 0 · HIGH 2 · MEDIUM 7 · LOW 6.** Every pass-1 resolution was verified. C2, H2, H3, M2–M5, M7, M9, M10 and L1–L14 were applied consistently.

| ID | Sev | Finding | Resolution |
|---|---|---|---|
| H-1 | HIGH | `requireWatermark:false` still allowed an audit prune without an export | The setting is removed. The watermark is now mandatory for every audit prune, and a config that asks for a prune without an export is `retention_config_invalid`. FR-018 and US4 scenario 4 are restated. Tests are in T035. |
| H-2 | HIGH | The iPhone journeys on T3b needed the edge WebSocket, which isn't provisioned, and no phone can edge-enroll on a protected named Border | The journeys now use the HTTPS named-session path on 443 (owner client). Device binding is qualified by tests only, and the physical-device result is recorded as UNQUALIFIED with the reason. T3b stays up until T065 is done, and the phone's network must be the owner's /32. |
| M-1 | MED | Plan performance line used one bound for every session type | Changed to per-type bounds. |
| M-2 | MED | Plan XVII row | T077 for R20A; the 2.0 post is R20B. |
| M-3 | MED | Leftover G-group names | Renamed to TG in plan.md and the three research headers. |
| M-4 | MED | research.md iPhone target and device-write wording | T3b only; every device write needs approval. |
| M-5 | MED | Local HUD key breaks released VS Code 1.6.2 | Third XV migration recorded. The key requirement ships with the R20B release, with a time-limited `NETCLAW_HUD_LEGACY_LOCAL=1` deprecation path (T008). |
| M-6 | MED | No regression test for C1 | Added in T035. |
| M-7 | MED | Route sweep left out the edge WebSocket and RPC methods | T009b now covers the edge upgrade and every edge RPC method, including bind. |
| L-1 | LOW | The TLS edge is lab tooling | Added to the cell label, with TLS 1.3 minimum in T057. |
| L-2 | LOW | US4 scenario 4 wording | Aligned. |
| L-3 | LOW | XIII file-based keys | Recorded in Complexity Tracking. |
| L-4 | LOW | Admin path to Azure and AWS VMs | Identity-aware paths named (IAP, `az ssh`/run-command, SSM; no public 22). |
| L-5 | LOW | T1 and T2 Entra cells in W2 | Re-staged in T063. |
| L-6 | LOW | T065 ordering and network | Ordering added to the dependencies, and the /32 requirement noted. |

## Pass 3

See below.

**Result: CRITICAL 0 · HIGH 1 · MEDIUM 3 · LOW 4.** All 15 pass-2 resolutions are applied consistently, and the leftover sweep is clean.

| ID | Sev | Finding | Resolution |
|---|---|---|---|
| H-A | HIGH | The HTTPS named-session path sends no confirmation method, so iPhone journey 3 couldn't be observed | Option (b): T024 adds `confirmation_method` to the HTTPS decide calls, and the new T024a has the Border record it as a client-asserted attestation in the decision audit. Quickstart journey 3 is updated. |
| M-A | MED | The `NETCLAW_HUD_LEGACY_LOCAL` exception wasn't in FR-004 or the contract | Added as a dated exception (removed in R20B before 2.0). SC-002 is measured with the flag off, and the T009b sweep covers both states. |
| M-B | MED | `export:none` could be read as an invalid config, which would stop every prune | `none` is valid and turns off only audit pruning. Invalid means schema or bounds failure, or an unsafe export directory. |
| M-C | MED | G13 overclaimed physical qualification of the edge-only paths | spec.md, quickstart and T074 name device binding, edge method recording and edge Remove-device revocation as physical-UNQUALIFIED and open. |
| L-A to L-D | LOW | Quickstart order, §5 test list, location of `forward`, T077 owner note | Applied. |

## Pass 4

Independent confirmation pass. **CRITICAL 0 · HIGH 0 · MEDIUM 2 · LOW 3.** All pass-3 resolutions (H-A, M-A, M-B, M-C) were confirmed consistent across the artifacts.

| ID | Sev | Finding | Resolution |
|---|---|---|---|
| M-1 | MEDIUM | T024a named only the `protected-operations.js` pass-through. The `team-knowledge.js` `knowledge_decide` strict schema and the legacy operations decision would refuse `confirmation_method`. | T024a now lists all three HTTPS decide routes, the Mobile panel sender and a HUD test per route. |
| M-2 | MEDIUM | T035 kept pre-M-B wording ("asks for prune without export"). | Reworded: unsafe export directory or schema/bounds failure → `retention_config_invalid`; `export:none` plus an audit retention value is accepted. |
| L-1 | LOW | T065 did not depend on T024a. | Dependency added. |
| L-2 | LOW | US7 priority text overclaimed physical qualification. | Edge-only exception added. |
| L-3 | LOW | FR-009 vs FR-034 citation mismatch. | Both cited in spec and quickstart. |

**Gate:** passed. No CRITICAL or HIGH remain, so implementation may start (driver step 4).
