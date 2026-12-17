# Verification: 234 Holddown in front of junos-mcp

Run on 2026-12-17 on Linux, against NetClaw `main` at 9e916aad (2.1.11), Holddown 0.48.0 from PyPI and junos-mcp-server at
commit 2fb721a.

## The script with a real Holddown and a real junos-mcp-server

In a throwaway `OPENCLAW_HOME` with one `junos-mcp` entry in the form the installer writes. The device list was empty, so
no router was contacted. junos-mcp-server was an unmodified checkout.

| Step | Result |
|---|---|
| `diagnose --live` on the direct entry | FAIL, as it should: 10 tools, none Holddown's |
| `enable` without a policy | refused, nothing changed; printed the `holddown init` command |
| That command, without `--lab` | wrote a policy for the adapter `junos` |
| `enable --dry-run`, `enable` | entry changed, backup written |
| `diagnose --live` | pass: 13 tools, 4 of them Holddown's (`holddown_change_set`, `holddown_wait_for_approval`, `holddown_commit_change_set`, `holddown_confirm_change_set`); no tool can approve |
| `disable` | `openclaw.json` has the same content as before; no process left |

13 is the server's 10, less `execute_junos_pfe_command`, which Holddown hides, plus its own 4.

## The installer on a changed entry

`merge_config` of `scripts/install-mcp-config.py`, called on an entry that starts Holddown, raised `Preserved custom launch
commands; reconcile these registrations before retrying: junos-mcp` and left the file as it was.

## Offline checks

| Check | Result |
|---|---|
| Contract suite `holddown` (31 tests), through `run-contract-tests.py --suite holddown --prepare` | pass |
| `build-catalog` (mjs and py) `--check`, `check-catalog-metadata`, `verify-catalog-coverage` | pass |
| `verify-inventory-counts` (195 MCP integrations, 253 skills), `verify-spec-artifacts` | pass |
| `check-fastmcp-compat`, `check-mcp-tasks`, `check-skill-limits`, `prepare-release --check` | pass |
| `reconcile-mcp` (the six declaration surfaces), contract suite `reconcile` | pass |
| `check-catalog-links` against main | 2 verified, 0 dead |
| `tests/unit`, file by file | 1130 passed, 1 failed (`test_hermes_hud_installer.py`); the same on main |
| `tests/test_setup_*.py` | 261 passed, 1 failed; the same on main: `tines` has no entry in `config/components/effects.json` |
| Contract suite `installer` | not run: the host's Python 3.10 cannot install memory-mcp; the same on main |

## Earlier runs of the same entries with NetClaw on routers

Done by Holddown's author before this spec, with the entries written by hand; the record is Holddown's
[docs/netclaw.md](https://github.com/Jitter00/holddown/blob/main/docs/netclaw.md). NetClaw 2.0.7 and 2.1.11, OpenClaw
2026.7.1-2, two vSRX on Junos 20.4R3.8, no change to NetClaw's skills:

- on one machine and through a bastion, reads passed, and an interface description went through dry run, commit confirmed,
  check and confirm;
- shutting down a BGP neighbour stopped at `approval-required`; through the bastion it was approved by a person and
  confirmed after the checks;
- a change that would have cut management access was not committed;
- an unconfirmed change was rolled back by the router.

## On a NetClaw host with a running gateway, and through a bastion

The same day, with this branch checked out on a host with NetClaw 2.1.11, OpenClaw 2026.7.1-2 and Claude Opus 4.8; Holddown
0.48.0 there and on a bastion; two vSRX on Junos 20.4R3.8, `vsrx1` labelled production.

| Step | Result |
|---|---|
| `install-mcp-config.py` writes the direct entry; `diagnose --live` | fails, as it should: 10 tools, none Holddown's |
| `enable` on one machine (empty device list), gateway restart, `openclaw mcp probe junos-mcp` | 13 tools through Holddown |
| `install-mcp-config.py` again | refused, names `junos-mcp`, entry kept |
| `disable` | the direct entry, same content |
| `enable --bastion`, `diagnose --live`, gateway restart, probe | 12 tools through the bastion (its policy also hides the template tool); entry identical to the one written by hand for the earlier run |
| `deploy-skills.py`, `openclaw skills list` | `holddown` is ready and is in the agent's prompt |
| Agent: set an interface description | dry run, commit confirmed, `show`, confirm; put back the same way |
| Agent: delete the SSH service | see below |
| Agent: shut down a BGP neighbour, with the final skill | read the skill, dry run, `approval-required`, waited; a person approved it on the bastion; commit confirmed, `show bgp summary`, confirm after Holddown saw that session down and no other |

The first version of the skill was offered to the agent and not opened. Asked to delete SSH, the agent made no change, but
called deleting `system services ssh` alone safe, which Holddown refuses. The description now says to read the skill before
a change, and the skill names what is never allowed. Asked again, the agent read it, dry-ran the change, reported
Holddown's refusal (`lockout.access`) and stopped. One run each, with one model. The description change after that went
through without the agent opening the skill; Holddown's replies name each next step.

## Not verified

- One machine with routers behind it, through the script; the device list was empty.
- Hermes, multi-user Borders, macOS, and Junos newer than 20.4.
