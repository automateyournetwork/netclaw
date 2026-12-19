# Verification

## Offline
- `tests/n2n/test_protected_analysis_service_250.py`: 14 passed, through real Border and member `ProtectedOperations` with named accounts (owner, two operators): five-step analysis end to end; owner-only grants; cross-user isolation; concurrent users; several conversations and nonce resume; grant revoked mid-run; operation revoked mid-run; token budget latched and kept across a restart; missing usage; tool and scope budgets; unknown step without replay; a changed binding gives `reconciliation_required`; deny and expiry; v1 refused in named mode; open-lab refused.
- `tests/n2n/test_protected_analysis_249.py`: 40 passed (one new: partial evidence only for ledger-finished steps with matching digests).
- `tests/n2n/test_protected_foundry.py`: 64 passed (one new: null-only tool-call text is dropped, ordinary text kept).
- Protected, HA, named-access and enterprise suites: see the release notes for the totals. `test_contract_v3.py::test_module_is_used_only_by_the_v3_contract` now lists both v3 modules.
- HUD: `npm test` 738 passed (3 new route tests: one bridge method per route with the session auth context; malformed input refused before the bridge as `not_submitted`; Border codes passed through and CSRF required). `analyses-view.test.js`: per-user identifier store. `vite build` passes.

## Live, 2026-12-19, GCP e2-standard-4, Ubuntu 24.04, x86_64

`labs/foundry/qualify_service.py`: real Border and member `ProtectedOperations` (named accounts, sessions, signatures, SQLite stores, grant store and audit), the production `DockerExecutor` with real containers, Foundry `gpt-oss-120b-dz`. The iN2N link is the in-process channel of `tests/n2n/protected_support_171.py` (TLS qualified elsewhere); the HUD was not driven in a browser.

Containers: OpenClaw 2026.12.16 `sha256:2a724937…`, relay `sha256:c110bf1c…`, guard rebuilt with this branch's `protected_foundry.py` `sha256:200fed16…`, policy manifest `855b71de…`.

| Scenario | Operations | Observed |
|---|---|---|
| concurrent | alice `d604cda4-…`, bob `40b9f2c6-…` | Two named operators, each with an owner-issued grant, prepared and approved at the same time. Both **completed**: 5 dependent calls each (10.20.0.0/24 → 10.20.4.0/24; 172.16.0.0/25 → 172.16.2.0/25), 6 model calls each, signed receipts verified and durably acknowledged. Bob reading Alice's operation: `operation_not_found`; Bob preparing with Alice's grant: `unknown_grant`. Audit: 39 records, valid chain. 115 s. |
| revoke | alice `b882097d-…` | The owner revoked the grant after step 2 (39 s). The run stopped: `refused`/`grant_revoked`, `effect_status: partial`, the two finished steps with their verified evidence in the signed receipt. Audit: 10 records, valid chain. |
| concurrent, before the guard fix | alice `29382152-…`, bob `b29e033b-…` | Completed, but Alice's answer began `nullnull…` (see research.md). Rerun above. |

Evidence is kept privately under `~/.local/share/netclaw/spec250-20261219/`; a scan found no Foundry key and no account password.
