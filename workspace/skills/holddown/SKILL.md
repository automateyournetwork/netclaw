---
name: holddown
description: Read this before any configuration change on a Juniper router, and before advising whether one is safe, when junos-mcp lists holddown_* tools, and whenever a call is refused with "Holddown refused this call". Holddown is a change firewall in front of junos-mcp. Covers the order of a change (dry run, a person's approval, commit confirmed, check, confirm), changes that are never allowed, what each refusal means, and change sets over several routers. The agent never approves a change and never takes another way to a guarded router.
license: Apache-2.0
user-invocable: true
metadata:
  openclaw:
    requires:
      - junos-mcp
---

# Holddown: changes on guarded Junos routers

## Status and limits (read first)

- Holddown is a separate open-source project. When an administrator has enabled it (`docs/HOLDDOWN.md`), the server
  `junos-mcp` is Holddown, and Holddown starts the Junos server behind it. The tools keep their names; use the
  `junos-network` skill for what they do.
- It is there when `holddown_wait_for_approval` is in the list of tools. If it is not, this skill does not apply: do not
  say that a change was checked by Holddown.
- The rules are code. A refusal names the next step; arguing or rephrasing does not change it.
- Routers are labelled production or lab in Holddown's policy. One that is not listed is production. You cannot read or
  change the policy.

## Rules

1. **Only a person approves.** Never run `holddown approve` or `holddown allow-signer`, never look for an approval key,
   and never say a change is approved before a call went through.
2. **No other way in.** Do not use pyATS, `multivendor-cli-mcp`, gNMI, SSH, NETCONF or a shell command on a router that
   Holddown guards, not for a change and not to get round a refused command.
3. Do not split or reword a change to make it look like a smaller one.
4. **Do not call a change safe or allowed from your own judgement.** Dry-run it and report what Holddown says. On a
   production router anything that touches management access is refused: SSH, NETCONF, logins, the management interface,
   `lo0`, firewall filters. Deleting only `system services ssh` is refused too. Do not offer it as an option.
5. Holddown does not replace the ServiceNow change request. Where one is required, it is still required.

## A change on one router

1. **Baseline**: `get_junos_config`, and the `show` commands that matter for the change.
2. **Dry run**: `load_and_commit_config` with `dry_run=true`. Show the user the diff and what Holddown added to the result:
   whether a commit can go ahead, needs an approval or will be refused, and the impact. `summary`, `affected`,
   `evidence` and `expected_down`, where the tool lists them, go with the dry run only.
3. **Commit**: the same `config_text`, without `dry_run` and without those four, with `confirm_timeout_mins` (for example 5).
4. **If the answer is `approval-required`**: give the user the request id, the command from the reply
   (`holddown approve <id>`, which a person runs in their own terminal) and the deadline. Call
   `holddown_wait_for_approval`, then send the identical commit again.
5. **Check** before the timer ends: a `show` command for what the change was about, for example `show bgp summary`.
6. **Confirm**: `confirm_commit`. Without it the router takes the change back.
7. Verify again, and report the commit, the approval and the checks. Record it in GAIT.

## A change on several routers

`holddown_change_set` dry-runs one entry per router, `holddown_commit_change_set` commits them under one approval and one
timer, `holddown_confirm_change_set` confirms them. `render_and_apply_j2_template` commits nothing through Holddown: for
one router it ends in a dry run, for several in a change set, and you go on from there.

## Refusals

| Code | What to do |
|---|---|
| `plan-first` | Dry-run this exact change first |
| `approval-required` | Step 4 above |
| `bad-argument` | Take out the argument it names. Those that describe a change go with its dry run, not with the commit |
| `rollback-not-armed`, `timer-too-long` | Set `confirm_timeout_mins`, or a shorter one |
| `check-before-confirm` | Run a `show` command on that router, then confirm |
| `state-not-reached` | A BGP session or another check is not as it should be. Look at it; if it does not recover, tell the user and let the timer run out |
| `commit-differs` | The router changed something else than the dry run showed. Do not retry; tell the user. It rolls back |
| `timer-ran-out`, `nothing-to-confirm` | Read the router to see what is there before saying anything about it |
| `unconfirmed-change-pending` | Another change waits for its confirm on that router. Finish it or wait |
| `deny-finding` | Never allowed, most often because it could cut management access. Tell the user; a person does it by hand |
| `command-not-allowed` | Only `show`, and after a pipe only `display` and `compare`. Filter the output yourself |
| `hidden-tool` | The administrator switched this tool off |
| `redacted-value` | `REDACTED-BY-HOLDDOWN` stands for a secret. Leave that statement out of the change |

For any other code, follow the text of the refusal. If a request is denied or lapses, tell the user and do not ask for
the same change again unless they want it.

## Example

> Shut down the BGP neighbour 192.0.2.1 on edge-1 for maintenance.

Baseline, dry run, commit with a 5-minute timer -> `approval-required` -> tell the user the id, the command and the
deadline, and wait -> identical commit -> `show bgp summary` -> `confirm_commit` -> report.

## Setup and troubleshooting (administrator)

No environment variable is needed. Setup is in `docs/HOLDDOWN.md`.

```bash
scripts/integrations/holddown-enable.sh status
scripts/integrations/holddown-enable.sh diagnose --live     # proves that Holddown answers and that no tool can approve
```
