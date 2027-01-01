# Verification

2027-01-01, disposable Linux container (x86_64), base `78f2987`. An AI agent (Claude) ran every check below. No person has run or tested this change.

The branch was then rebased onto `6db4396c`, which conflicted only in the generated hash in `scripts/lib/catalog.sh`. The repository checks and the contract suites below were run again after the rebase, except `hermes-hud` and `n2n`. The installer comparison was not repeated; the rebase changed none of the installer scripts.

## Installer on a throwaway Hermes home: PASS

Hermes was installed from the pinned revision `818c13be` with Python 3.14. The first `python3` on PATH was 3.12 without PyYAML, to match the report. `hermes` came from a local checkout of that revision instead of the installer's own Hermes step.

1. The unmodified installer ran `--runtime hermes --add "subnet-calc"`. A comment was then added at the end of `config.yaml`, and the home was copied.
2. Each version ran `--runtime hermes --add "markmap nvd-cve"` on its own copy.

| | Before | After |
| --- | --- | --- |
| Servers in `hermes mcp list` | 1 | 3 |
| New servers | sidecar only | added to `config.yaml` |
| Diff of `config.yaml` | none | 24 added lines, none changed or removed |
| Readiness | "no readiness claim made" | `markmap` DISCOVERY_VERIFIED, `nvd-cve` CONFIGURATION_REQUIRED |
| Exit code | 1 | 0 |

The pinned Hermes interpreter cannot `import yaml`; it can import `ruamel.yaml`.

## Regression tests: PASS

`tests/unit/test_hermes_rerun_registration.py` has 33 cases. 26 failed on the base code; the other 7 cover behavior that had to stay the same. All pass now.

`tests/unit/test_hermes_private_config.py` expected an identical re-run to write the sidecar. It now edits the entry first, because only a differing entry goes there.

## Repository checks: PASS

`verify-spec-artifacts.py`, `reconcile-mcp.py` (the six surfaces in CONTRIBUTING), `build-catalog.py --check`, `check-catalog-metadata.py`, `verify-catalog-coverage.py`.

## Contract suites

| Suite | Result |
| --- | --- |
| `installer`, `reconcile`, `workflow-studio` | PASS |
| `unit` | FAIL. This change added one failure; see the follow-up below |
| `setup-installer` | FAIL: 3 tests, the same 3 that fail on the base commit here |
| `hermes-hud` | ERROR: this container's Node is older than the suite requires |
| `n2n` | Affected test files only: 231 passed, 9 skipped. The full suite was stopped after about 10 minutes and has no result |

Seen failing before and after the change: `test_installer_tui` (2), `test_mcp_environment_isolation[cisco-psirt]`, `test_rag_url` (2), `test_store_gait_audit` (1), and three `PythonSelect` tests in `test_setup_entrypoints`. The cause of each was not investigated.

## Not tested

- macOS, WSL2, Ubuntu 26.04 and Hermes 0.19.0, the version in the report.
- A Hermes gateway or agent turn using a newly added server.
- `nvd-cve` with a real key: NEEDS_LIVE_CREDENTIALS.
- No GAIT session was recorded for this work.

## Follow-up: the failure this change added (T011)

The merged change (#616) added `python3 -c "$check"` to `install-steps.sh`. `test_f023_scripts_never_paste_paths_into_python_source` forbids `$` in such a command, so it began to fail in CI. The text was fixed, not a pasted path, so this broke the rule without the unsafe behavior it guards against.

The result first recorded here for `unit`, "the same 6 that fail on the base commit", was wrong. The runner prints only the end of a long log, which cut off the first group of tests, including this failure.

The code now sits in single quotes in `_has_yaml`. Behavior is the same.

Two clean checkouts, `6db4396c` (before #616) and this fix, ran side by side in the same container with Node 24 and no outside network. Complete logs were kept and every failing test name was compared.

| Suite | Before #616 | With this fix |
| --- | --- | --- |
| `hermes-hud` | PASS | PASS |
| `setup-installer` | 3 failures | the same 3 |
| `unit` | 10 failures | the same 10; `test_f023...` passes |
| `n2n` | 27 failures, 102 errors | the same 129 |

`n2n` cannot fully run in this container: NetClaw's CI shows 3 failures, the same 3 before and after #616. `installer` and `reconcile` PASS, and the repository checks listed above pass again.

The installer run at the top of this file was repeated with this fix on a new throwaway home, with the same result: 3 servers, 24 lines added and none changed or removed, `markmap` DISCOVERY_VERIFIED, `nvd-cve` CONFIGURATION_REQUIRED, exit code 0. `_has_yaml` also rejects an interpreter that has neither library.
