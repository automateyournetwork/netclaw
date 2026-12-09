# T026: VS Code extension host on a local W0 three-node group (spec 210, G12)

Run `r20a-20261209-d6c6` (W0, loopback, $0), 2026-12-09.

**Setup**
- The topology is a T2 three-node named-local group, staged with `labs/cloud/r20a/bundle.py group` and `site.py`.
- VS Code 1.150.0 ran a real extension development host, driven over CDP by `scripts/editor-r20a.mjs` with `R20A_T2_SUITE=r20b-t026`, which runs `test/editor-r20b-t026.cjs`.
- Accounts are named-local and were created by the owner with `scripts/protected-owner.py`:
  - **engineer:** Engineer role, with prepare, read and diagnose;
  - **reviewer:** Approver role, with approve. The reviewer was attested by a second manager (BDR-07).
- A workspace runtime worker (`scripts/workspace-runtime/worker.py`, mTLS, macOS sandbox) was bound for the engineer. It used a stub model with an unreachable provider, as in Fork K's recipe, because only capture and memory were under test.
- Team knowledge was provisioned with its placement digest and the pinned ONNX model.

**Privacy:** private config, passwords and the report are 0600 in the run directory. This file holds no identifiers, cookies or passwords.

## Results

| Flow | Extension host | Live through the HUD edge (same group) | Notes |
|---|---|---|---|
| connect + trust + named sign-in | **pass** | — | The trust prompt showed the anchor. The status bar shows `R20B T2 group · R20B Engineer · Operator`. |
| `scope_labels_role_hidden` | **partial** | — | Shown live in the screenshot: picker title `Private workspace (Personal; team knowledge is Shared)`, `Team knowledge · Shared`, `Personal memory · Personal`, items `Personal · <kind> · <state>`; Chat tab opened (`scope-chat.png`). The engineer, reviewer and owner account-admin comparison was not reached. Unit-tested in `scope-labels.test.mjs` (6/6). |
| `memory_save_correct_erase` | **partial** | — | Messages created through the UI were captured into personal memory (`create` 200, `read` reconciles). A correction through the UI was applied (`memory_correct` 200). **Erase in the extension host: UNQUALIFIED**, because the harness did not reach it. |
| `knowledge_publish_review` | **UNQUALIFIED (host)** | **pass** | Live: memory, then `knowledge_preview` (200), then `knowledge_confirm` (state `pending`), then the reviewer inbox, then `knowledge_decide` approve (state `approved`), then `knowledge_search` found 1. |
| `approval_decide` | **UNQUALIFIED (host)** | **pass** (knowledge review) | A live independent-reviewer approval was recorded as above. Resource/catalog approvals (`owner.ts` decide) need a member with a catalog read, which a bare W0 T2 lacks, so they were not attempted live. They are covered by the existing unit tests. |

## Defects found and fixed

1. **Border: the reviewer inbox was always empty in the HUD** (regression from 7c4bfde4, spec 209 T038–T040).
   - **Cause:** the HUD re-checks its inbox with `inspect_many`. `inspect_many` returned only approved or superseded rows, so every pending proposal was dropped (`unavailable: 1`). It also no longer wrote the reviewer's inspection receipt, which spec 208's per-row `inspect` used to write, so `knowledge_decide` returned `409 knowledge_review_required`.
   - **Fix** (`mcp-servers/protocol-mcp/bgp/federation/team_knowledge.py`):
     - `inspect_many` judges a pending row by the reviewer gate, in a per-author transaction (as `inbox` does);
     - it records the inspection receipt through a shared `record_inspection`.
   - **Regression test:** `tests/n2n/test_team_knowledge_scale_209.py::test_inspect_many_shows_a_pending_row_to_its_reviewer`, for the local and group fixtures. Knowledge and review tests: 134 passed.
   - **Live after fix:** the inbox shows the pending entries, approve succeeds, and search finds the entry.
   - The HUD unit test had mocked `inspect_many`, which is why the defect went unnoticed.
2. **Driver: false pass.** The macOS `Code` launcher can detach and exit 0 before the suite runs. Iteration 2 "passed" with no report.
   - **Fix:** `editor-r20a.mjs` now waits for the suite's own report and fails when it is missing.

## Iterations (Ralph, bound 5)

1. Connected to the :48462 login origin. The HUD admits only each node's own authority, so the result was `ingress_refused`. Fix: connect to node 0's origin, as T073 does.
2. Launcher handoff: exit 0 with no report (false pass). Fixed in the driver.
3. Message create failed. The cause was not yet visible, so the report now records statuses and codes.
4. `429 workspace_capacity`. Earlier API-smoke messages held the 4 active slots with outcome `unknown` until read, which is the designed behaviour. They were reconciled with ordinary reads.
5. Capture and correction passed in the host. The suite then stopped because the Personal memory picker returns to its list after a correction and stays open, so the next `openNamedWorkspace` was refused. The bound was reached.

**Remaining harness fix:** close the picker with Escape after a memory action before reopening. Next live run: rerun `R20A_T2_SUITE=r20b-t026` with that fix.

## Teardown

`teardown.py --apply --run r20a-20261209-d6c6 --surfaces gcp,azure,aws,local` returned `verified_zero: true` with all counts 0, using `AWS_PROFILE=NetClaw`. `scripts/r20a-run-fini.sh` then closed the ledgers and unloaded the watchdog. No run processes remain.
