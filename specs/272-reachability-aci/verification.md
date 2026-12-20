# Verification

## Offline
`tests/reachability/test_reachability_aci_272.py` has 10 tests on a synthetic fixture with the live class shapes:
- a common-tenant contract;
- implicit denies (no filter, no contract), with advice;
- a provider-initiated flow denied, and the exact-source-port case;
- a reply dropped without reverse filter ports;
- an unenforced VRF, the preferred group (and without vzAny enabled);
- intra-EPG isolation and an intra-EPG contract;
- a deny subject, a taboo, and scope;
- an external EPG and bridge-domain subnet candidates;
- unclassified addresses and missing classes;
- collection: class allowlist and budget.

Results: reachability, protected and setup tests, 241 passed. The venv without paramiko: 217 passed, 1 skipped.

## Live (2026-12-20), DevNet always-on APIC 6.1(4h), read-only

One login, then 34 class queries (reruns from cache: 0 queries).

| Flow | Result | Reason |
|---|---|---|
| TN1 EPG1 10.193.101.36 to EPG2 10.193.102.7, tcp/443 | BLOCKED | no contract between the EPGs (implicit deny) |
| TN1 EPG3 10.193.101.7 to 10.193.102.8, tcp/22 | ALLOWED | same EPG, no isolation |
| external 198.51.100.10 to Heroes bridge-domain subnet 10.1.120.20, tcp/443 | CONDITIONAL | the subnet holds EPGs app, db and web; the `common/web` contract permits only web (reply included) |
| the same, tcp/1433 | BLOCKED | no candidate EPG permits it |

The password does not appear in any result or cache file (checked). The DevNet always-on IOS-XE regression is unchanged (ALLOWED, 7 commands, no fabric). Evidence is in `~/.local/share/netclaw/spec272-20261220/` (0600). The APIC credentials are the published DevNet sandbox ones, kept only in a 0600 file outside the repository.
