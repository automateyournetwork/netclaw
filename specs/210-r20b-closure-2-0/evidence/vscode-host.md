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

---

# FR-013 follow-up run (2026-12-11)

Run `r20a-20261211-1cdb` (W0, loopback, $0), on `main` after the 2.0.0 release.

**Setup** — the same T2 three-node named-local group, accounts, R17 grants, team knowledge and
engineer workspace runtime as above, restaged from scratch with the same tools
(`bundle.py group`, `site.py`, `protected-owner.py`, `workspace-runtime/worker.py`) and Node 24
(`/opt/homebrew/opt/node@24`). VS Code 1.150.0 extension development host, driven by
`scripts/editor-r20a.mjs` with `R20A_T2_SUITE=r20b-t026`. The extension and HUD were built from the
`main` sources. No launchd watchdog was loaded (`R20A_NO_LAUNCHD=1`), so the run could not reach any
cloud surface. Before each iteration the engineer's earlier test messages were read through the API,
so the 4 active workspace slots were released (`429 workspace_capacity` is the designed behaviour;
see iteration 3).

## Results (extension host, iteration 6)

| Flow | Extension host | Checks |
|---|---|---|
| `memory_save_correct_erase` | **pass** | captured from messages, corrected, **erased**, other memory kept (iterations 2, 4, 5 and 6) |
| `approval_decide` (independent knowledge review) | **pass** | reviewer sees both proposals; author cannot review own; approve recorded (`Decision recorded. Entry approved.`); reject recorded (`Entry rejected.`) |
| `knowledge_publish_review` | **partial** | both proposals `pending` through the Team knowledge webview: pass. Review decisions: pass (above). **Published search in the host: UNQUALIFIED** (see below) |
| `scope_labels_role_hidden` | **pass for the account comparison; Chat and Canvas not applicable** | Workspace title `Private workspace (Personal; team knowledge is Shared)`, `Team knowledge · Shared`, `Personal memory · Personal`: pass. Engineer: Manage Border accounts goes straight to `Your current Border password`, no `Add account`: pass. Reviewer: the same, not owner: pass. Owner: `Manage Border accounts` lists `Add account`: pass |

**Published search.** The suite searched as the reviewer. The reviewer is Approver-only (`approve`),
and published retrieval requires `read` (`team_knowledge.authorized_row`), so the reviewer's search
returns nothing by design. Search through the HUD API on the same group right after the run: the
engineer (holding `read`) finds the approved entry and does not find the rejected one; the reviewer
finds neither. The harness now searches as the engineer after the review. That change was made after
the iteration bound was reached and has **not** been exercised in the host.

**Chat and Canvas.** On a cloud Border profile the extension refuses Chat and Canvas with
`This cloud Border supports protected owner operations only. Select a local profile for these controls.`
(`Connection.bound()`). They are local-profile views, so no Personal label can be shown for them on
this topology. **Correction to the 2026-12-09 run:** the "Chat tab opened" noted there was VS Code's own
Chat view, not NetClaw Chat. The harness now asserts the refusal instead; that check has **not** been
exercised in the host. The Chat and Canvas scope labels remain covered by `scope-labels.test.mjs`.

Resource and catalog approvals (`owner.ts` decide) were again not attempted: a bare W0 T2 has no
member with a catalog read (unchanged from the run above).

## Defects

**No product defects. No extension product code changed.** Harness defects fixed in
`extensions/netclaw-vscode/test/editor-r20b-t026.cjs`:

1. The Personal memory picker returns to its list after a correction or erasure and stays open. The
   harness now waits for the list and presses Escape before reopening (the "remaining harness fix").
2. A hung step left no report: the driver killed the host at 540 s and the suite never wrote one. The
   suite now has a 450 s deadline and records the stage it stopped in, the frames and a screenshot.
3. `frameLocator` chains on the replaced Team knowledge webview document were replaced with a scan of
   the live frames (as `editor-team-knowledge.cjs` does). Each visibility probe is bounded.
4. **The hang itself:** `openKnowledge` was an `async` function that returned the
   `openNamedWorkspace` command promise. Awaiting it therefore waited for the panel to close, and
   the panel only closes after the steps that were waiting. It now returns `{ running }`.
5. The reviewer searched published knowledge without `read`. It now searches as the engineer (not exercised).
6. The Chat and Canvas checks assumed views that a cloud profile refuses by design (not exercised).

## Iterations (bound 6)

1. Memory capture, correction and erasure all ran (`memory-after-erase.txt`), then the host hung in the knowledge step and the driver timed out with no report. Fix: suite deadline and stage (2).
2. `memory_save_correct_erase` **pass**. Deadline at `propose a`; the webview showed its home view. Fix: frame scan (3).
3. `429 workspace_capacity`: the 4 messages from iterations 1 and 2 held the active slots (designed). They were reconciled with ordinary reads before each later iteration.
4. Memory pass; deadline at `propose a` again, with no webview step started. Fix: bounded probes, step tracking.
5. Memory pass; deadline at `propose a`, before any webview click, so the wait came before the clicks. Diagnosis: the async return (4).
6. **Complete** (`complete: true`): memory pass, approval_decide pass, knowledge proposals and decisions pass; published search and Chat/Canvas failed for the reasons above. The bound was reached.

## Teardown

`teardown.py --apply --run r20a-20261211-1cdb --surfaces local` returned `verified_zero: true`
(processes 0, containers 0, watchdogs 0). No etcd, store, Border, HUD, edge, load balancer, workspace
worker or VS Code test host remains, and no listener remains on :48462. The leftover temporary VS Code
profile from iteration 1 was removed.

A read-only inventory across all surfaces showed GCP 0 and Azure 0 in every class. AWS was **not
checked** because the local AWS credentials have expired. This run made no AWS call, reserved nothing
in any ledger and loaded no watchdog. For the same reason, `scripts/r20a-run-fini.sh` refused, since
it requires every surface to verify zero. It has nothing to release for this run: there are no
ledger entries and no watchdog.

## Final host run (2026-12-11, run `r20a-20261211-2534`)

One run, at the coordinator's request, with the merged harness (fixes 5 and 6), on a freshly staged
group (same recipe, W0 loopback, $0).

- `memory_save_correct_erase`: **pass** again (captured, corrected, erased, other memory kept).
- The suite then stopped at the first Team knowledge click (`propose a`, `click Choose personal memory`).
  - Playwright resolved the button, visible and enabled, but its actionability check waited 15 s for the element to be "stable" and timed out.
  - That check needs animation frames from the webview's out-of-process frame, which stopped painting. The screenshot shows the home view with the button.
  - The same click passed in iteration 6. This is a harness timing defect, not a product defect.
- **Published search as the engineer (fix 5) and the Chat/Canvas refusal (fix 6) were not reached.** They remain **UNQUALIFIED in the host.**
- As asked, there was one run only and no retry.

**Harness change after this run (not yet exercised):** webview clicks now dispatch the click event on
the visible button. The page handles clicks with one delegated document listener, so Playwright's
stability wait is no longer needed.

**Teardown:** `teardown.py --apply --run r20a-20261211-2534 --surfaces local` returned `verified_zero: true`
(processes 0, containers 0, watchdogs 0). No listener remains on :48462, no run process remains,
there are no ledger entries and no watchdog was loaded. The AWS close-out was skipped (expired local
credentials), as for the previous run.

## Qualification runs (2026-12-11, run `r20a-20261211-6e77`, 2 runs allowed)

These runs used the dispatch-click harness on a freshly staged group (W0 loopback, $0). Both runs used
the same group; between them, the earlier test messages were reconciled with reads.

| Flow | Run 1 | Run 2 |
|---|---|---|
| `memory_save_correct_erase` | **pass** | **pass** |
| `approval_decide` (reviewer sees both, author cannot review own, approve and reject recorded) | **pass** | **pass** |
| `knowledge_publish_review` (proposals pending; **published search as the engineer finds the approved entry**; rejected entry not published) | **pass** | **pass** |
| `scope_labels_role_hidden`: workspace title and labels, engineer/reviewer/owner account administration | **pass** | **pass** |
| `scope_labels_role_hidden`: `chat_canvas_local_only` | fail | fail |

Both runs completed (`complete: true`). With the dispatch-click fix there was no webview stall.

**Why `chat_canvas_local_only` failed** (harness, not product):
- **The product behaviour held in both runs:** on the cloud Border profile, no NetClaw Chat tab, no Chat scope badge and no Canvas tab opened (`chat_tab`, `chat_badge` and `canvas_tab` were all false).
- **The text assertion failed for two harness reasons:**
  1. **Run 1:** the harness expected `protected owner operations only`, which is the wording of `Connection.bound()`. These commands are refused earlier, by `assertCloudCommand` (`views/owner.ts`): `This cloud Border supports protected owner operations. Select a local profile for workspace, lifecycle, Chat, MCP and setup controls.` The harness now matches the shared phrase, `supports protected owner operations`.
  2. **Run 2:** the refusal was not in the visible toast area. The extension reports it with `showErrorMessage`, but the two VS Code startup toasts (shell environment, extensions disabled) were already showing. The screenshots show no refusal toast and a notification dot on the bell. The harness read only `.notifications-toasts`. It now opens the notification centre and reads it too. **This fix has not been exercised** (run bound reached).
- **Status:** Chat and Canvas not opening on a cloud profile was observed in the host. The refusal *message* is **UNQUALIFIED in the host**. The Chat and Canvas Personal labels (local profile) remain unit-tested in `scope-labels.test.mjs`.

**Resource and catalog approvals** (`owner.ts` decide) are **unit-tested only**. The bare W0 T2 group has no member with a catalog read, so they cannot be exercised live on this topology.

**Teardown:**
- `teardown.py --apply --run r20a-20261211-6e77 --surfaces local` returned `verified_zero: true` (processes 0, containers 0, watchdogs 0).
- No listener remains on :48462, there are no ledger entries and no watchdog was loaded.
- The AWS close-out was skipped (expired local credentials).

## Qualifying run (2026-12-11, run `r20a-20261211-6400`): FR-013 QUALIFIED

One run with the notification-centre fix, on a freshly staged group (W0 loopback, $0). The driver
exited 0, the report has `complete: true` and every flow passed:

| Flow | Extension host | Checks |
|---|---|---|
| `memory_save_correct_erase` | **pass** | captured from messages, corrected, erased, other memory kept |
| `approval_decide` | **pass** | reviewer sees both; author cannot review own; approve recorded; reject recorded |
| `knowledge_publish_review` | **pass** | proposals pending; published search as the engineer finds the approved entry; rejected entry not published |
| `scope_labels_role_hidden` | **pass** | workspace title and Personal/Shared labels; engineer and reviewer see no account administration; owner sees `Add account`; **Chat/Canvas on the cloud profile:** no Chat tab, no Chat badge, no Canvas tab, and the `assertCloudCommand` refusal ("supports protected owner operations") recorded in VS Code's notification list |

**How the refusal is checked:**
- The assertion requires all four parts: no Chat tab, no Chat badge, no Canvas tab, and the refusal text present. It fails if any part is missing, as it did in the two earlier runs.
- The extension's `NetClaw` output channel does not log command refusals; `register()` only calls `showErrorMessage`. So no output-channel check was added, and no product code changed.

**Explicit limit:** resource and catalog approvals (`owner.ts` decide) are **unit-tested only**. The
bare W0 T2 group has no member with a catalog read, so they cannot be exercised live on this topology.

**Teardown:**
- `teardown.py --apply --run r20a-20261211-6400 --surfaces local` returned `verified_zero: true` (processes 0, containers 0, watchdogs 0).
- No listener remains on :48462, there are no ledger entries and no watchdog was loaded.
- The AWS close-out was skipped (expired local credentials).
