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
