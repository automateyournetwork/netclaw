# R17 verification · kickoff on 2026-12-03

**Status** Two of sixteen tasks complete. T001 covers the standalone specification. T002 covers onboarding documentation and inherited behavior. New R17 policy enforcement, credential independence, delegated execution, audit query and native acceptance remain pending.

## Observations at the pinned parent

| Exercise | Observed result | Scope |
| --- | --- | --- |
| Separate worktree and Spec Kit discovery | Branch `206-rbac-delegation-audit` started at `b0d24fc650f443abede1842d7ad1299e8e831497`. Prerequisite checks resolved only Spec206, then found research, data model, contracts, quickstart and tasks. | R16 primary worktree retained its branch and source. Its T008 is open. |
| First-admin management CLI | On a disposable standalone protected Border role/profile/SQLite fixture two simultaneous `bootstrap-local` processes yielded one winner and one `already_initialized` refusal. The winner added a second administrator and an ordinary user through the CLI. Three local password sessions had distinct subjects. The second administrator listed exactly two administrators and one user. The ordinary user's directory read returned `administrator_required`. | Actual trusted CLI and account authority. Local fixture, zero device effects. This run used password sign-in. The R16 provider evidence remains in its own ledger. |
| Existing identity, authorization and audit tests | 104 passed across nine Python suites for local bootstrap, user administration, SSO, group identity, member role, HA admission, owner approval, audit loss and production change gates. | Python 3.10.14 test environment, supported Node 24.19.0 for member-launch subprocesses. Identity, HA and ServiceNow cases here are fixtures. |
| Existing HUD protected ingress | 15 passed, zero skips or failures in `protected-operations.test.js` on Node 24.19.0. | HTTP route regression, no native R17 approval flow. |

The first account-management test run passed 22 cases and failed five member-launch cases before the role guard loaded. The clean worktree lacked the HUD dependency tree and the shell selected Node 25.3.0. Verified the HUD lockfile matched the pinned checkout, copied its installed dependencies into the new worktree and selected Node 24.19.0. The complete rerun passed. The earlier 77-test subset is part of the 104 total.

### Repeat the baseline from the R17 worktree

Use a test environment with the existing federation dependencies and pytest, the checkout's HUD dependencies from its lockfile, and the repository-supported Node on PATH.

```sh
python -m pytest -q tests/n2n/test_border_login_202.py \
  tests/n2n/test_named_account_management_202.py tests/n2n/test_sso_identity_205.py \
  tests/n2n/test_ha_group_identity_202.py tests/n2n/test_protected_role_173.py \
  tests/n2n/test_ha_admission_179.py tests/n2n/test_protected_approvals_171.py \
  tests/n2n/test_protected_audit_171.py tests/unit/test_production_change_gates.py
node --test ui/netclaw-visual/src/hud-server/protected-operations.test.js
```

## Local receipt index

Private directory `~/.local/share/netclaw/spec206-r17-design-20261203/`. Hashes cover the original local files.

| File | SHA-256 |
| --- | --- |
| `first-admin-cli.json` | `162fc4477a17ee15a8aa59f522679a8a03df0f5f0d648d12af0a555a3463f401` |
| `combined-baseline.txt` | `7f945df63a8b4134f5cf77353f3545642324988e697a80e3cfc94bb0fb026c81` |
| `hud-ingress-baseline.txt` | `0e5f80422e55b1acf7380c3b9a0811a5f47c3ea662133eb936682c2afaace87a` |
| `pass-3-stop.txt` | `eeafe36c2ae657ded4c5c9121f44b84c0daf7bb18fb673408eec66606ec92b44` |

## Open acceptance

| Milestone | Missing original evidence |
| --- | --- |
| R17a | Selected engine and reviewed policy, both independent enforcement points, current identity projection, full role/action/scope matrix, iN2N/eN2N and per-step member veto/withdrawal. |
| R17b | Scoped reviewer inbox, two independent people, exact CR-controlled change, original outcome, private/tamper-evident audit reconstruction and native VS Code/Mobile witnesses. |
| Onboarding | Fresh installer discoverability and first policy-authority activation, scoped grant/revocation after local or SSO sign-in, signed HA bootstrap race and upgrade. R15a has prior standalone/group account evidence. |
| Release | R16 is eight of nine with Microsoft interactive consent/sign-in pending, plus managed Microsoft/Google directory cases and positive GitHub organization/team admission. R17 remains a feature branch. Coordinated 2.0 release and multi-user default remain held. |

[Source baseline](../205-enterprise-sso/verification.md) · [Task ledger](tasks.md) · [Bounded review passes](checklists/ralph.md)
