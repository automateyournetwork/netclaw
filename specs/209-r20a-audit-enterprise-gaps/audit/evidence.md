# R20A independent evidence audit: issue-310 roadmap R01–R19

- **Date:** 2026-12-06.
- **Repo:** `<repo>` at origin/main `fd4f42e7`.
- **Method:**
  - The audit was read-only: no repo edits and no network or cloud actions.
  - Private archives under `~/.local/share/netclaw/` were checked for existence. Where receipts carry SHA-256 values, the hashes were recomputed.
  - No identifiers or secrets were copied.
- **Detailed per-part notes:** each part has file:line pointers and its full finding text.
  - `parts/A-R01-R04b.md`
  - `parts/B-R05-R08.md`
  - `parts/C-R09-R13.md`
  - `parts/D-R14-R15b.md`
  - `parts/E-R16-R19.md`

  Finding IDs below keep their part prefix (EVD-A-.., EVD-B-..) so they can be traced back. Consolidated IDs are EVD-NN.

**Evidence classes:**
- **LIVE:** a real cloud, device or provider run with an inspectable receipt.
- **LIVE-local:** real NetClaw, OpenClaw, Hermes, etcd, rqlite or IdP processes on the owner's Mac, with synthetic resources and no cloud. In the counts it is shown in brackets under LIVE.
- **FIXTURE:** tests, fakes or a controlled provider.
- **SIM:** the iOS simulator.
- **DEFERRED:** explicitly out of scope or amended out.
- **MISSING:** no inspectable receipt.

## 1. Roadmap ID to spec mapping (verified from README Sequence/2.0 tables and spec headers)

| ID | Spec | Mapping note |
|---|---|---|
| R01 | 168-ngrok-transport-contract | header "Roadmap: R01" |
| R02 | 171-execution-parity | header "Roadmap: R02" |
| R03 | 172-gcp-hybrid-border | brief ref R03 |
| R04 | 173-gcp-cloud-member | header R04 |
| R04a | 174-cloud-client-integration | brief ref R04a |
| R04b | 175-cloud-mobile-enrollment | README R04b release-verification |
| R05 | 176-ollama-members | README |
| R06 | 177-external-en2n-federation | README |
| R07 | 178-recovery-gate | README |
| R08 | 179-border-ha-authority | header "Roadmap: R08" |
| R09 | 182-multi-region-ha-borders | has no Roadmap header; mapped from content and memory |
| R09A | 185-openshell-defenseclaw-gcp | Not 183, which is an unrelated MCP-mapping fix. 185's own files label it "spec 183" (EVD-C-08). |
| R09B | 192-gcp-completeness-survey | survey only |
| R09C | 193-gcp-docs-setup-refresh | |
| R10 (+R11) | 198-azure-multicloud-ha | R11 never named (EVD-C-04) |
| R12 (+R13) | 199-aws-multicloud-ha | R13 re-scoped to 3 AZs in Ohio |
| R14 | 201-enterprise-border-authority | |
| R15a | 202-border-local-login | |
| R15b | 203-multi-user-isolation | |
| R16 | 205-enterprise-sso | |
| R17a/b | 206-rbac-delegation-audit | |
| R18 | 207-personal-memory | |
| R19 | 208-shared-knowledge | |

## 2. Per-item evidence table

| ID | Spec | Acceptance rows | LIVE [of which LIVE-local] | FIXTURE | SIM | DEFERRED | MISSING | Tasks | G7 issues |
|---|---|---|---|---|---|---|---|---|---|
| R01 | 168 | 8 SC | 5 | 1 | 0 | 0 | 2 (SC-007, SC-008 sign-off) | 40/40 | No mislabel. Receipts are boolean summaries. The "independent" external Border was the same owner on the same Mac (EVD-A-05). |
| R02 | 171 | 7 SC | 6 [6] | 1 | 0 | 0 | 0 | 36/36 | none |
| R03 | 172 | 6 SC | 5 | 0 | 0 | 0 | 0 (acceptance inferred from a merge instruction) | 36/36 | none technical |
| R04 | 173 | 6 SC | 5 | 0 | 0 | 0 | 0 | 33/33 | Says both "owner accepted" and `human_acceptance:false` (EVD-A-02) |
| R04a | 174 | 6 SC | 4 | 1 | 1 | 0 | 0 | 22/22 | The security-refusal clause closed on source tests only (EVD-A-04) |
| R04b | 175 | 6 SC | 3 | 1 | 2 | 0 | 0 | 30/30 | none; receipts self-label `simulator:true` |
| R05 | 176 | 6 SC | 4 | 1 | 1 | 0 | 0 | 33/33 | none |
| R06 | 177 | 6 SC | 4 | 1 | 1 | 0 | 0 | 35/35 | spec status stale |
| R07 | 178 | 6 SC / 16 matrix rows | 1 (inherited from R05) + 11 LIVE-local drills | (11 counted as LIVE-local / controlled) | 1 | 3 (optional ngrok) | 0 | 31/31 | "Actual" means local processes (EVD-B-10) |
| R08 | 179 | 6 SC / 18 matrix rows | **0 inspectable** | 15 rows have a fixture column | 1 (labeled "REAL") | sub-cases | **17**: private root deleted | 48/48 | **"18/18 REAL pass" overstated; receipts gone (EVD-B-01/02)** |
| R09 | 182 | 11 SC | 5 (prose only; receipts deleted) | 2 | 0 | 1 | 3 | **19/77** | **Region-loss failed but is called "proven" downstream (EVD-C-01/02)**; spec still Draft |
| R09A | 185 | 10 SC | 9 | 1 | 0 | 0 | 0 | 43/45 | **SC-003 "refused and recorded": every `log_evidence` is `[]` (EVD-C-03)** |
| R09B | 192 | 1 (survey) | n/a | n/a | — | — | — | — | Survey says "Draft for owner review" with 4 open questions; README says complete (EVD-C-07) |
| R09C | 193 | 9 SC | 2 | 6 | 0 | 0 | 1 (SC-001 <45 min never measured) | 15/16 | honest labeling |
| R10/R11 | 198 | 9 SC | 8 | 1 | 0 | 0 | 0 | 41/41 | Ledger used, not the billing view (EVD-C-09). R11 region-loss drills are unmapped (EVD-C-04). |
| R12/R13 | 199 | 12 SC (+1 amended out) | 11 | 1 | 0 | 1 (3-region AWS) | 0 | 39/39 | 18 of the 27 signed paths ran on Mac members, which README omits (EVD-C-12) |
| R14 | 201 | 20 | 18 | 2 | 0 | 0 | 0 | 14/14 | Mobile = protocol client + Flutter tests (labeled) |
| R15a | 202 | 14 | 12 [HA = 1 Mac] | 1 | 1 | 0 | 0 | 8/8 | README "Mobile" unlabeled (EVD-D-02). Client receipts are constant literals (EVD-D-01). |
| R15b | 203 | 8 | 6 | 2 | 0 | 0 | 0 | 9/9 | README "Azure accepted new work" was data-only (EVD-D-03). The upgrade was an importer test (EVD-D-04). |
| R16 | 205 | 11 (brief) | 6 [VS Code, outage, Keycloak are LIVE-local] | 4 | 1 | 0 (physical iOS/Android unqualified) | 0 (wrong-tenant/domain partial, see EVD-E-05) | 9/9 | README pairs "HA revocation" with live claims, but it used synthetic identities (EVD-E-01) |
| R17 | 206 | 7 SC | 1 (SC07 linked SSO: Keycloak + Entra) | 5 [LIVE-local processes, fixture devices/ServiceNow] | 1 | customer equipment, ServiceNow interop, physical Mobile | 0 | 16/16 | none; limits stated |
| R18 | 207 | 7 (brief) | 0 [6 LIVE-local] | 6 | 1 | physical devices, backups | 0 | 9/9 | none |
| R19 | 208 | 8 (brief) | 0 [7 LIVE-local] | 7 | 1 | appliances, cloud-region failure | 0 | 9/9 | none; spec.md has no enumerated rows |

**Receipt integrity summary:**
- **Every recomputed hash matched for:**
  - R05, R06, R07: seals and manifests.
  - R12: 20/20.
  - R14: 6/6. R15a: 38/38. R15b: 45 + 17.
  - R16: 113 hashes across 9 receipts.
  - R17: 63/63. R18: 35/35. R19: 26/26.
- **Private roots exist:** all receipts named by R01–R04b exist. Spot-checks also matched: "873 passed", 46+16=62 browser checks and "611 passed".
- **Absent private roots:**
  - R08: `roadmap-r08-20261107/`. Only `r08-leftovers` (28 KB) remains.
  - R09: `r09-*`.
- **Relative markdown links:** none broken across all audited spec dirs.

## 3. Findings

### HIGH (claimed live or passed, but the receipt is missing or the evidence is fixture/failed on a security or acceptance row)

- **EVD-01 (EVD-B-01) · HIGH · R08 HA authority receipts are gone.**
  - `~/.local/share/netclaw/roadmap-r08-20261107/` does not exist. It was deleted at the owner's request on 2026-11-08 (about 31 GB).
  - The repo still says "Private evidence is retained, not deleted" (`specs/179-border-ha-authority/verification.md:387`). `evidence-matrix.md:3`, `measurements.md:69` and `fixture-gate.md:4` still point at that root.
  - All 17 non-simulator "REAL pass" rows (stale leader, partitions, trust, retired node, fenced restore, quorum loss) have no inspectable receipt.
  - The run controller (`real_control.py`, `test_ha_real_control_179.py`) was never committed (EVD-B-07).
- **EVD-02 (EVD-B-02) · HIGH · R08 "18/18 REAL pass" (`acceptance.md:8`, `evidence-matrix.md:38`) contradicts its own row notes.** This is a G7 violation.
  - Clock backward, monotonic and suspend cases are fixture-only.
  - Member death after an effect claim is fixture-only.
  - Partitions cut the etcd path only.
  - Stale-leader refusal is shown only indirectly.
  - HUD same-tab cold recovery and fenced-restore phase 2 did not run.
- **EVD-03 (EVD-C-01) · HIGH · R09 (spec 182) live claims are prose-only.**
  - `live-evidence.md:121-123`: "The repo docs are now the only record". The `r09-*` archives were deleted.
  - The G2 screenshot, evidence-matrix, release-approvals and acceptance files were never written. T043, T065, T071 and T075 are open, tasks stand at 19/77, and the spec is still `Status: Draft`.
- **EVD-04 (EVD-C-02) · HIGH · R09 SC-002 (service survives single-region loss) did not pass, yet downstream docs call R09 proven.**
  - An operation entered during the Montreal isolation ended `unknown` (`live-evidence.md:84-89`, "NOT an availability claim").
  - A gen4 Singapore entry ended `executor_failed`.
  - The 3-way partition, clock and fenced-restore tests are open, and the CML member was not enrolled.
  - It is still cited as "proven" in `198/spec.md:29`, `193/spec.md:10`, `193/verification.md:28` and `185/spec.md:10`.
  - Three-region GCP *execution* is later evidenced by 198/199. Region-*loss* drills with service preserved have no receipt anywhere.
- **EVD-05 (EVD-C-03) · HIGH · R09A security row SC-003 requires each isolation attempt to be "refused and recorded".**
  - In `specs/185-openshell-defenseclaw-gcp/evidence/neg-a|neg-b/negative-report.json` all 18 cases show `log_evidence: []` and reason "no success marker". Several of those cases have rc=0 with empty output.
  - `audit-export-summary.json` shows `ocsf_net_denied: 0`.
  - The "recorded" half has no receipt, and the "refused" half is inferred from a missing success marker.

### MEDIUM (inconsistent counts or status, ambiguous live/fixture labeling, live gaps on brief rows)

- **EVD-06 (EVD-C-12) · README three-cloud claim.** README:5 "three cloud authorities and 27 signed paths" omits that 18 of the 27 paths executed on Mac members. It also omits that "leader change" in 198/199 was a staged process pause (EVD-C-11). The closure files disclose both.
- **EVD-07 (EVD-C-04) · R11 and R13 status.** R11 (Azure multi-region) and R13 (AWS multi-region) are not named in 198/199.
  - The R11 brief rows (region-loss drills, member-to-member refusal) are neither done nor deferred.
  - R13 was re-scoped to 3 AZs. The real cause is an AWS org policy blocking 16 of 17 regions, but it is written up as an owner choice.
  - The README Sequence table shows no status for either.
- **EVD-08 (EVD-B-06, EVD-B-04, EVD-B-05, EVD-C-05, EVD-C-07) · Stale status lines.**
  - README:43 says "R08 implementation is not started" and has no R08/R09 acceptance entry.
  - These still say "in progress", "planning" or "pending": 179 spec/verification, 177 spec, 199 spec/plan, 192 survey.
  - The owner sign-off for R08 was written into `acceptance.md` by the implementing agent.
- **EVD-09 (EVD-A-01, EVD-A-02, EVD-A-03) · Missing or contradictory R01/R03/R04 acceptance records.**
  - R01 SC-008, R03 and R04 human acceptance have no in-directory record.
  - R04 says both accepted and `human_acceptance:false`.
  - R01 SC-007 (second installation without owner-specific edits) has no evidence entry.
- **EVD-10 (EVD-A-04) · R04a refusals.** R04a SC-003 security refusals (wrong identity, invalid TLS, stale approvals) are closed on source tests only. This is disclosed, but the stage is "accepted".
- **EVD-11 (EVD-C-06, EVD-C-09) · R09A and R10 receipts.** The R09A latency receipt is truncated, so the quoted p95 figures are absent. The 198 SC-001 "cloud billing view" is met by an estimated ledger.
- **EVD-12 (EVD-D-01) · R15a constant-literal receipts.** The on-prem and GCP browser/editor receipts are byte-identical constant literals with no host, user or time. A second GCP campaign compensates.
- **EVD-13 (EVD-D-02, EVD-D-05) · R15a README labeling.**
  - "Mobile" is unlabeled; it was the iOS simulator plus a `flutter test` harness.
  - "Quorum-backed HA group" was three processes on one Mac, with no named-user protected execution.
- **EVD-14 (EVD-D-03, EVD-D-04) · R15b README overclaims.**
  - "Azure accepted new work" was a Node HTTPS client writing data, with `actual_compute_workers_in_this_campaign: false`.
  - "Original-owner upgrades" was an importer over in-campaign histories, not an installed-release upgrade.
- **EVD-15 (EVD-D-06) · R15a FR03.** The legacy-owner migration and old-ticket refusal have no live receipt.
- **EVD-16 (EVD-E-01) · R16 HA identity.** The README row says "Live Keycloak, client sign-in, HA revocation…". The HA and nine-Border identity matrix used *synthetic* provider projections on one Mac (`identity-acceptance-20261202.json` `identity_evidence`). Every public-provider sign-in used a standalone loopback Border.
- **EVD-17 (EVD-E-02) · R16 T008 and the Entra tenant.**
  - T008 is checked while its text requires "customer directory cases".
  - The Entra evidence is an owner-administered personal dev tenant (`is_customer_directory=false`).
  - The original customer registration still returns AADSTS65004.
- **EVD-18 (EVD-E-03) · Entra fixes not re-run live.** The post-run Entra fixes (backdated `iat` and the `sso_admission_refused` audit) are fixture-verified only. No live receipt shows a refused-callback audit event.
- **EVD-19 (EVD-E-04) · R16 HUD counts disagree.** The JSON says 589/0 skipped, the GitHub section says 589 + 1 skip, the client file says 37, and Dec 6 says 592 + 1. No cross-feature count is pinned to a commit.
- **EVD-20 (EVD-E-05, EVD-E-06, EVD-E-07) · R16 gaps on brief rows.**
  - Wrong-tenant and wrong-domain refusals, protocol attacks (apart from Keycloak code replay) and GitHub rename are fixture-only.
  - Entra app roles are fixture-only (`sso-providers.test.js:171-187`).
  - Native clients (CLI, VS Code, iOS simulator) were qualified only against Keycloak, never a public provider.

### LOW

- EVD-A-05/06/07/08/09/10/11.
- EVD-B-07/08/10.
- EVD-C-08 (185 labeled "spec 183"); EVD-C-10 (193 claims 13 tests, the file has 14); EVD-C-13 (GCP project ID and number committed in docs).
- EVD-D-07 to D-14: injected IdP-outage drills; R14 Mobile protocol client; self-referential R15b receipt index; a non-discriminating output witness; same-campaign "independent" audit; retained campaign credentials.
- EVD-E-08: stale headers in 205/206/207.
- EVD-E-09: 208 spec.md has no acceptance rows.
- EVD-E-10: plaintext test credentials, 0600, in `spec205-sso-*` under 90-day retention.

**Severity totals:**

| Severity | Consolidated | Underlying part findings |
|---|---|---|
| HIGH | 5 | 5 |
| MEDIUM | 15 | about 30 |
| LOW | about 30 | — |

## 4. Deferrals (consistency check)

- **Stated consistently:**
  - Physical iPhone, Android and Watch: R04a onward, with each Mobile row labeled SIM.
  - Secure Enclave and camera: R04b.
  - AWS cross-region: README:5 and 199 scope amendment.
  - Customer equipment and ServiceNow tenant interop: R17.
  - Backups and Raft history excluded from erasure: R18.
  - Cloud-region failure: R19.
  - Users/SSO/RBAC for R01–R13 cloud runs.
- **Inconsistent:**
  - R09 region-loss, partitions and fenced restore are open in 182 but called proven elsewhere (EVD-04).
  - R11 brief rows are neither delivered nor deferred (EVD-07).
  - The GCP and Azure guides (`docs/NETCLAW-IN-GCP.md:96`, `docs/NETCLAW-IN-AZURE.md`) still say "no authentication (R15–R17)" without stating whether 202/205/206 are qualified on cloud topologies. They are not (see matrix).
  - The R16 customer Entra directory is pending but T008 is checked (EVD-17).

## 5. Rerunnable test suites behind acceptance claims (existence checked)

- **R01–R03:** `tests/n2n/*` and `tests/test_setup_*`, as named in their verification files. All present.
- **R04, R04a, R04b:** verification gives counts only, with no file paths. Commands are in private logs only.
- **R05–R07:** the files named in `parts/B` §tests. All present.
- **R08:** fixture tests are present. `test_ha_real_control_179.py` and `real_*.py` are absent from the repo and exist only in `r08-leftovers`.
- **R09A/C, R10, R12:** `parts/C` §tests. 193 states 13 tests, but the file has 14. 199 has 107 AWS lifecycle tests (exact).
- **R14–R15b:**
  - The `tests/n2n/*_201|202|203.py` focused set (47 passed on rerun by part D).
  - Federation 2,869 / 2,904 / 2,906 passes match the private logs.
- **R16–R19:**
  - `tests/n2n/test_sso_identity_205.py`, `test_border_login_202.py`, `test_named_account_management_202.py`, `test_ha_group_identity_202.py`.
  - `test_protected_role_173.py`, `test_ha_admission_179.py`, `test_protected_approvals_171.py`, `test_protected_audit_171.py`.
  - `tests/unit/test_production_change_gates.py`.
  - The 14 `tests/n2n/test_named_*_206.py` files.
  - `test_resource_policy_206.py`, `test_resource_sso_206.py`, `test_resource_catalog_206.py`, `test_policy_administration_206.py`.
  - `test_team_knowledge_208.py`, `test_team_knowledge_facts_208.py`.
  - `ui/netclaw-visual/src/hud-server/sso-providers.test.js`, `sso-routes.test.js`, `protected-operations.test.js`.
  - Serial HUD `src/**/*.test.js` (611), the VS Code suite (238) and Flutter (550).

## 6. R20 matrix: what is already evidenced

Legend:
- **L:** live public, provider or cloud receipt.
- **Ll:** LIVE-local (real processes or IdP on the Mac).
- **L\*:** live with a caveat.
- **F:** fixture or synthetic only.
- **S:** simulator.
- **—:** none.

"Standalone local" means a loopback or on-prem Border on the owner's Mac or a Lima guest.

### 6a. Topology × identity (can a person sign in and get a named session?)

| Topology | No user auth (open-lab / owner / Name+URL) | Local named accounts (R15a/b) | Entra | Google | GitHub | Apple | Keycloak/OIDC |
|---|---|---|---|---|---|---|---|
| Standalone local | Ll: R02 171, R07 178 | Ll: 202 verification.md:11, 203 client-verification.md:3-10, 206 first-admin (receipt-index), iOS S | **L** (dev tenant): 205 `microsoft-dev-tenant-qualification-20261206.json` | **L**: 205 `google-qualification-20261203.json`, `google-workspace-qualification-20261204.json` | **L**: 205 `github-qualification-20261203.json`, `github-team-qualification-20261204.json` | **L** (web, prelinked): 205 `apple-qualification-20261203.json`; native Apple sign-in — | **Ll**: 205 `acceptance-20261202.json` provider/*, 206 `spec206-keycloak-e9hi2it0`; VS Code/CLI Ll, iOS S |
| HA group, single host (3 Borders + 3 voters on the Mac) | Ll: R08 179, **receipts deleted** | L\*: 202 verification.md:19-35 (`ha-named-group/qualification-receipt.json`), 206 HA onboarding | F (synthetic projection): 205 `identity-acceptance-20261202.json` | F (same) | F (same) | F (same) | Ll: 205 verification "HA browser sign-in across origins"; nine-Border matrix F |
| GCP single region | L: R01, R03, R04, R04a, R04b, R05, R06, R09A, R14 201 verification.md:28-31 | **L**: 202 verification.md:11, :37 (`cloud-ui-final/acceptance.json`) | — | — | — | — | — |
| Azure single region | L\*: earlier 198 single-Border sandbox runs (r10-run-* archives; not separately hash-verified here) | — | — | — | — | — | — |
| AWS single region (3 AZ) | L: 199 | — | — | — | — | — | — |
| HA within one cloud (GCP 2 Borders + voter; AWS 3-AZ) | L: 201 verification.md:42-55; 199 | — | — | — | — | — | — |
| Multi-region, one provider (GCP R09; Azure 3-region) | GCP: L\* prose only, receipts deleted (182). Azure: L (198) | — | — | — | — | — | — |
| Multi-cloud (GCP+Azure+AWS 9 Borders; GCP+Azure+on-prem) | L: 199 US5 (27 signed paths, 18 via Mac members) | L\* data-only, Node client, no workers or native clients: 203 `cloud-verification.md:7-13`, `cloud-acceptance-20261129.json` | — | — | — | — | — |

### 6b. Authorization source × topology (does the source grant or refuse access?)

Two different things can be evidenced. Admission is whether the user may sign in at all. An R17 resource grant gives scoped permission to devices, knowledge or tools.

| Authz source | Standalone local | HA group (single host) | Any cloud / multi-region / multi-cloud |
|---|---|---|---|
| Local explicit R17 grants (named assignments) | Ll: 206 device/change/knowledge receipts (`spec206-build-*`) | Ll: 206 `ha-three/r17-receipt.json`, `ha-onboarding/observation.json`, `spec206-ha-change-*` | — |
| Entra groups claim | **L** admission (205 dev-tenant receipt) + **L** R17 knowledge grant (206 `review-verification.md:82-86`, `spec206-entra-6ZBefNSe`) | F | — |
| Entra Graph overage | **L** admission + **L** R17 grant (same receipts; 201 extra groups → `checkMemberGroups`) | F | — |
| Entra app roles | F only (`sso-providers.test.js:171-187`; code `sso-providers.js:118,170,206`) | — | — |
| Google groups (Cloud Identity) | **L** admission only (`google-workspace-qualification-20261204.json`); R17 grant from a Google group: F/— | F | — |
| GitHub org / team | **L** admission (org denial 20261203 is weak: the app lacked org access; team admit 20261204); R17 grant: F/— | F | — |
| OIDC groups (Keycloak) | **Ll** admission (`provider/adapter-browser-receipt.json` outside-group denied) + **Ll** R17 grant (206 `spec206-keycloak-e9hi2it0`, password session gets no group right) | F (206 HA used "controlled verified-claims inputs") | — |
| Apple prelink | **L** (403 unlinked → admin link → 200; `apple-qualification-20261203.json`) | F | — |
| Custodian recovery (local) | Ll: 205 IdP outage with real Keycloak stopped; 202 L\* (injected network deny) | L\*: 202 verification.md:21 | L\*: 202 GCP netns-isolated (verification.md:13) |

**Matrix bottom line:**
- Every SSO provider and every group or role authorization source is evidenced live only on a standalone, local, loopback Border.
- HA-group identity for all providers is synthetic or fixture.
- No cloud, multi-region or multi-cloud topology has ever run with any user identity other than local named accounts. Those were on GCP standalone, plus the data-only GCP+Azure+on-prem path.
- Every R09–R13 cloud Border ran with no user authentication, protected by network ACLs and machine mTLS.
- Entra app roles, Google-group-derived and GitHub-team-derived R17 grants, and native clients against public providers have no live evidence anywhere.
