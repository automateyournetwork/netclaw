# R20A research and decisions

This page records the decisions that shape R20A. The detailed designs are in [research-authz.md](research-authz.md) (US1, US2, US5 and the MEDIUM findings), [research-retention.md](research-retention.md) (US4) and [research-cloud.md](research-cloud.md) (US3). The owner decisions recorded in [spec.md](spec.md) Clarifications are not repeated here.

| ID | Decision | Rationale | Alternatives rejected |
|---|---|---|---|
| D-1 | Open-lab stays. It is mutually exclusive with named and SSO mode (enforced on both the Python and HUD sides). Protected execution is limited to a **fixed** read-only tool set in `protected_contract.py`, and only after an explicit `protected_execution:'read-only'` opt-in. A persistent warning is shown in every client. | Keeps the owner-approved R01 lab working (G9) and stops it being mistaken for an enterprise deployment. A fixed set can't be widened through the mutable `tool_classification` table, which the daemon API could rewrite before A-03 is fixed. | Remove open-lab (breaks G9 and G8). Use `tool_classification` (mutable). |
| D-2 | The local HUD uses a per-install key file. Browsers get in through a one-time HMAC "open" URL that sets the existing `nc_hud_*` cookie (HttpOnly, SameSite=Strict). Non-browser clients send `X-NetClaw-Local-Key`. | Blocks other OS users and cross-origin forgery without adding a login to single-user mode, and existing conversations carry over. | A username and password login (adds friction to single-user mode). Loopback-only checks (what we have today). |
| D-3 | Audit lives in sealed GAIT segments, each its own repository, with checkpoints in a hash chain that is kept forever. A segment is exported, then pruned once it passes retention and the watermark. History is never rewritten, and the legacy repository becomes segment 0 with one appended commit. | Satisfies Constitution IV (immutable audit) and the owner's 90-day decision. Deleting files within a single git repository frees no disk space. | Rewriting git history. Keeping audit forever (conflicts with the owner's decision). |
| D-4 | Approved knowledge expires `knowledgeDays` after the later of its last review and its last successful freshness verification. Rejected and superseded entries expire `knowledgeDays` after review, and pending entries `knowledgeDays` after creation. | Applies the owner's 90-day knowledge decision. Entries that are still verified stay alive, which keeps their stated validity honest. | Never expiring approved entries (conflicts with the decision). Expiring from creation (drops knowledge still in use). |
| D-5 | Memories captured before the change keep the expiry they were captured with. A **shorter** configured retention applies to existing rows; a longer one applies only to new captures. | People were told 30 days when they saved a memory. Extending that without consent would break the promise. Shortening only removes data, so it is always safe for privacy. | Extending every existing memory to 90 days. |
| D-6 | Erasing a memory takes its source message, and the replies to it, out of the model context through a redaction record. The owner still sees their own message, marked "erased from memory". | Meets FR-022 without destroying the user's own conversation record. The user can delete the whole conversation, and retention removes it anyway. | Overwriting the message text. |
| D-7 | Open-lab chat with tools stays as the owner approved it under G9. No new refusal is added. | It is an explicit owner authorization. The warning (D-1) and the multi-user exclusion address the actual risk. | Refusing chat unless a second acknowledgement is given. |
| D-8 | In named mode the legacy R14 `prepare` and approve path is refused, as HA already does. Reconcile, status, revoke and deny stay available for rows that already exist. | All three R14 tools are read-only and already covered by R17 `diagnose` and `device_*`. Separation of duties isn't possible on the R14 path. | Adding R17 policy and separation into R14, which would mean a second reviewer flow. |
| D-9 | A linked password is disabled by default. A manager can enable a per-account fallback, which is audited, never available to JIT accounts, and bounded to 8 hours after the last provider admission. On a linked account the provider's group evidence is treated as **unknown**: denies apply and group allows don't. An explicit provider refusal suspends the account immediately. | This gives the bound "5 min + 30 s through SSO, immediate on refusal, at most 8 h for an opted-in fallback". | Keeping passwords alive (A-06). Deleting the account (loses audit attribution). |
| D-10 | Integration reads happen at the member, through new signed delegated reads modelled on `named_device`. The inventory read moves first, then ISE. The Border refuses to start if any credential field remains in its configuration. | Restores G4 by reusing a proven path. | Calling the Border-held secret "read-only" (still breaks G4). |
| D-11 | Cloud cells run a native protected Border behind a provider L4 passthrough load balancer, with a NetClaw TLS edge proxying to loopback. Every cell is labeled "native protected Border; the sandboxed stack is qualified separately". | Satisfies G2. The existing scripted cloud paths are hard-wired to open-lab, and the sandbox egress blocks identity providers. | Provider-terminated L7 ingress (breaks G2). Extending the R09A sandbox for SSO (stretch work, not needed for identity evidence). |
| D-12 | Live matrix scope follows the spec Clarifications, using two cloud windows and two owner sittings ([research-cloud.md](research-cloud.md)). | Every axis gets live coverage while each cloud stays at about $4 or less, against a $25 cap. | All 42 cells live, which would need too many owner sittings and too much spend. |
| D-13 | R20A does not re-run the R08 or R09 region-loss qualification. It relabels those rows truthfully (FIXTURE-ONLY, UNQUALIFIED or DEFERRED) and removes every downstream "proven" claim. | G7 requires honest labeling. R20A's own multi-region cells qualify identity propagation, not region loss. | Re-running region loss (out of scope and costly). Leaving the claims as they are (breaks G7). |
| D-14 | R20A adds regression tests (`*_209` in pytest, `*.test.js` and `*.test.mjs` in node, and Flutter tests) plus a containerized Keycloak fixture. R20B wires them into the CI isolation suite and the nightly job. | Keeps R20A focused on closing findings, while R20B owns CI (owner decision 2). | Building the full CI suite in R20A. |
| D-15 | The daemon API key lives in `<runtime.home>/netclaw-federation/daemon-api.env`. Callers send `X-NetClaw-Daemon-Key`, and any browser marker (Origin, Sec-Fetch-*, Cookie) is refused. No route is exempt. | Browsers can't send the custom header without a preflight, and the daemon has no CORS, so forged browser requests fail. The home directory follows the active runtime, so Hermes needs no migration. | A cookie, which is CSRF-prone. A bearer header, which could be confused with forwarded tokens. |

## Evidence-correction design (A-16 to A-18, FR-025, FR-026)

| Where | Correction |
|---|---|
| `specs/179-border-ha-authority/{verification,acceptance,evidence-matrix}.md` | Replace "private evidence retained" with "private evidence deleted at the owner's request on <date>; rows not inspectable". Relabel the rows that their own notes call fixture-only (clocks, member death) as FIXTURE-ONLY. State that partitions cut only etcd, and mark HUD cold recovery and fenced restore phase 2 UNQUALIFIED. |
| `specs/182-multi-region-ha-borders/*` | Mark SC-002 (region loss) **not passed**, with work entered during isolation ending `unknown`. Mark 3-way partition, clock and fenced restore UNQUALIFIED. Label the live claims "prose record; receipts not retained". |
| `specs/185-*`, `specs/193-*`, `specs/198-*` and the README | Replace "R09 proven" wording with the corrected status. |
| `specs/185-openshell-defenseclaw-gcp/*` (SC-003) | Mark it "refusal inferred from absent success marker; refusal records empty (`ocsf_net_denied: 0`)", which is UNQUALIFIED as recorded. |
| README roadmap rows | Apply the README items from [audit/evidence.md](audit/evidence.md): 18 of the 27 signed paths ran on Mac members; leader changes were staged process pauses; R15b's Azure resume was data-only; R15a's Mobile was the iOS simulator and its HA was one Mac; R16's HA revocation used synthetic identities; R08 status line; R09B survey status; R11 and R13 status; the GCP and Azure guides' "no authentication" text. |

History is never rewritten. Each correction is a dated amendment note in the affected document, linked to [audit.md](audit.md).

## Client impact research (G12, G13)

**VS Code:**
- `src/client/owner.ts` (session check; CLI-01 keep-on-transient; pending revocation; `named_review_required` mapping)
- `src/views/owner.ts` (current user and role indicator, CLI-10)
- `src/client/hud.ts` and `src/setup/connections.ts` (local key header; Remove connection clears secrets, CLI-09)
- `scripts/lib/sso-device.mjs` (start-time display for FR-028)

**Mobile:**
- `lib/cloud/owner_client.dart` (logout with pending revocation; legacy operations hidden in named mode)
- `lib/ncfed/protected_device_client.dart` and the new binding flow (FR-003)
- `approval_confirmation.dart` and the edge approval path (actual confirmation method, CLI-03, with consistent gating for CLI-06 and CLI-19)
- `device_deep_link.dart` (confirm before acting, CLI-02)
- `main.dart:1153` (Remove this device revokes on the server, CLI-04)

**Physical iPhone:** the affected journeys run on the owner's tethered phone during sitting B, using `flutter run` or Xcode against the T2 or T3b Border. Device writes beyond installing the debug build need the owner's approval in that sitting.
