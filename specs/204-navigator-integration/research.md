# Research: spec 204

## R1 Where approvals live in NetClaw today

- `mcp-servers/multivendor-cli`: `apply_config` takes `approved_by: str`; `tools/change.py` checks it is
  non-empty. The value comes from the model's tool call.
- Spec124 code gate (`docs/CHANGE-GATE-MIGRATION.md`): production writes need the exact ServiceNow CR
  approved and in Implement (gNMI, Claroty, Fortinet, multivendor). Lab writes are allowlisted.
- pyATS baseline / verify / rollback exists in skills, as procedure rather than a bound approval.

Decision: add an optional path where the approval is outside the agent entirely, without changing these.

## R2 NAVIGATOR's approval, as implemented (navigator-mcp 0.3.4)

- `change action=propose` checks lines against a deny list, refuses PRODUCTION devices, locks devices, saves
  a baseline, makes a dry-run diff, then sends devices + diff + a one-time code to the approval channel.
- The approval channel belongs to a separate bot (Hermes profile with `push-approve`, or `rudder-approve`
  for other hosts). Only hashes of the code are kept; it works once; it expires (`APPROVAL.TTL_MIN`).
- Apply re-makes the diff and refuses on drift; Arista uses a config session with a commit timer, Cisco a
  checkpoint and rollback, PAN-OS a saved config and commit; verify, then confirm or roll back.
- The front door exposes 16 tools; none approves (checked with `tools/list`, see verification.md).

## R3 Registration pattern

Options: (a) pre-seed `config/openclaw.json` with `${NAVIGATOR_MCP_CMD}`; (b) admin script writes the
runtime registration (Cisco IQ, spec 191). Chosen (b): the path exists only after NAVIGATOR's own install,
and a pre-seeded entry would fail discovery on every host without it.

## R4 Hermes

NAVIGATOR's `navigator-setup connect hermes --profile P --approvals A` edits `~/.hermes/profiles/P` (server,
plugins, SOUL kept), and makes the approval profile. Spec153 Hermes claws use an isolated `HERMES_HOME`
with `config.yaml` at its root, which that command does not address. Left as NEEDS CLARIFICATION: either
NAVIGATOR adds a `--home` option, or NetClaw's setup engine registers external stdio servers for Hermes
claws. Neither is assumed here.

## R5 Version pin

The installer function and the guide pin one NAVIGATOR version (`install.sh --version X.Y.Z`); a test keeps
the two equal. 0.3.4 is the current public release.
