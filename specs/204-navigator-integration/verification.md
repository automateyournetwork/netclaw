# Verification: 204 NAVIGATOR integration

Spec renumbered from 201 to 204 on 2026-11-30 (201 went to the NerdGram skill; 202 and 203 are used by an open PR).

Run on 2026-11-26 and 2026-11-27 against NetClaw `main` at 6892e6bb (VERSION 1.26.0) and navigator-mcp 0.3.3.
Live device steps used one lab switch (Arista EOS, eAPI) in a test inventory; no production device was touched.

## Re-run on 2026-11-30

Rebased onto NetClaw `main` at bd2cb2f3 (VERSION 1.27.0). The public navigator-mcp 0.3.4 from PyPI was installed in a
throwaway venv and registered in a throwaway `OPENCLAW_HOME`: `enable --dry-run`, `enable` (backup written), `status`,
`diagnose --live` (16 tools including change, device, inventory; no tool can approve) and `disable` (only the `navigator`
entry removed) all passed. The offline checks below were run again on the rebased branch.

## Offline checks

| Check | Result |
|---|---|
| `tests/navigator/run-tests.sh` (27 tests: registration, diagnose, docs, installer prints only) | pass |
| `verify-spec-artifacts` | pass |
| `verify-catalog-coverage` | pass |
| `verify-inventory-counts` (184 MCP integrations, 244 skills) | pass |
| `check-catalog-metadata` | pass |
| `build-catalog.py --check` | pass |
| `check-catalog-links` | 0 dead links |
| `reconcile-mcp` | same result as `main` (only server startup fails, from Python modules missing on the test host) |
| `tests/unit/test_plan_steps_routing.py`, `tests/test_setup_*.py` | 240 pass, 16 fail; all 16 also fail on a clean `main` checkout on the same host (folder permissions, package versions); none is new |
| `run-contract-tests` | refuses on `main` too (`tests/azure` has no manifest entry); the navigator suite was run directly |

## Registration

- OpenClaw: `scripts/navigator-enable.sh enable` in a throwaway `OPENCLAW_HOME` wrote the `navigator` entry
  (command and settings path only) after a backup; `diagnose --live` listed 16 tools and found no tool that can approve.
- Hermes: `scripts/navigator-enable.sh hermes --profile <chat> --approvals <approval bot>` in an isolated home created
  both profiles; `diagnose --hermes-profile ... --approvals ...` passed. The host's real profiles and settings were
  unchanged (checksums before and after).

## End to end: agent proposes, a person approves in Slack, NAVIGATOR applies

Driven through the registration above, with the approval answered in the Slack approval channel by a test user.

| Step | Add a loopback | Remove it |
|---|---|---|
| Propose (dry-run diff + Batfish) | pass | pass |
| Apply before approval | refused (`waiting_approval`) | refused |
| Approval request posted by the approval bot | yes | yes |
| Approval code in any reply the agent saw | no | no |
| `!pushok <code>` in Slack | accepted | accepted |
| Commit with rollback timer, verify, confirm | applied and verified | applied and verified |
| Device check afterwards | loopback present | loopback gone |

Note for anyone repeating this with a script: Slack marks every message posted through an app's token as coming
from that app, even with a user token, and the Hermes Slack adapter ignores such messages by default. The test
turned on `SLACK_ALLOW_BOTS=all` on the approval profile for the run only and set it back afterwards. A person
answering in the Slack app needs none of this.

## Follow-up on 2026-12-21: navigator-mcp 0.4.1

On NetClaw `main` at 2c29cd7b (VERSION 2.4.0).

- navigator-mcp 0.4.1 from PyPI in a throwaway home: `enable` (backup written), `diagnose --live` (16 tools including
  `change`, `device` and `inventory`; none can approve) and `disable` (other entries kept) all passed.
- The navigator suite, spec artifacts, counts, catalog coverage, metadata, links, build parity and effects hashes pass.
- `tests/test_setup_*.py` and `tests/unit/test_plan_steps_routing.py`: 264 pass, 33 skipped, the same as clean `main`.
- Not run: a device change, and the chat-user commands in the guide (they come from NAVIGATOR's documentation).

## Not verified

- NetClaw claws that use their own isolated `HERMES_HOME` (spec 153): not registered automatically, by design (see spec clarifications).
- The NetClaw gateway itself was not run; the registration was exercised with a stdio MCP client the way the gateway calls it.
- A per-change approval wait (`wait_min`, navigator-mcp 0.3.4 or later) was not exercised through NetClaw; the skill uses it only if the server advertises it.
