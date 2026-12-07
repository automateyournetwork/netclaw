# Verification: Spec 193 (R09C)

> **Amendment 2026-12-06 (spec 209 R20A audit, [A-17](../209-r20a-audit-enterprise-gaps/audit.md); EVD-04).** Where this document calls R09 "proven", read it as corrected. R09 (spec 182) ran real operations through three GCP regions, but that is a **prose record; receipts not retained**. SC-002 (single-region loss) **did not pass**: work entered during isolation ended `unknown`. The three-way partition, clock and fenced-restore rows are **UNQUALIFIED**. See the amendment in `specs/182-multi-region-ha-borders/spec.md`. The text below is unchanged.


Date: 2026-11-12. Honest scope: **fake-runner tested, plus real GCP deploy and teardown of all three infrastructure shapes (single Border with bootstrap, HA, distributed), all clean.** HA substrate (3-voter etcd election, failover, quorum loss, recovery) was exercised live; the NetClaw Border authority/Risk layer on installer-provisioned nodes was not.

| Item | Evidence | Status |
|---|---|---|
| Provisioner behavior (warning gate, no default project, prerequisites, plan/apply gates, idempotent apply, partial failure, ownership-scoped teardown with verification, topology shapes, R09B items in plan) | `tests/gcp/test_netclaw_gcp.py`, 13 tests with an in-memory fake gcloud | PASS |
| Docs/installer/extension parity, warning verbatim in README and guide, roadmap, cost table within 15% of builder | `tests/gcp/test_docs_parity.py`, 8 tests | PASS |
| VS Code command, topology ids match provisioner, hostile input quoted/refused | `extensions/netclaw-vscode/test/gcp.test.mjs`, `npm run check` (tsc) | PASS |
| Extension full suite | 224 tests, 219 pass, 2 fail (`actual managed HUD launcher`: "HUD requires Node 24.19+", this host has Node 25.3 build path / environment), rest unrelated | pre-existing, not caused by this change |
| `verify-inventory-counts.py`, `build-catalog.py --check` | PASS | PASS |
| `reconcile-mcp.py` | catalog/docs/portability/skill-limits pass; `dependencies` (humanrail pin) and `startup` (missing local Python modules) FAIL, unrelated to this spec | pre-existing |
| Read-only live prerequisite check against the real gcloud (auth, project access, required APIs) | returned no missing prerequisites | PASS |
| Interactive TUI (`gcp_deploy_menu`) in a real pseudo-terminal: decline at the warning creates nothing; full path (ack, topology, project, region, CIDR) reaches the real plan and declining at "Create exactly this plan" creates nothing | scripted pty run, real gcloud read-only calls; only the intended deployment existed afterward | PASS |
| VS Code 1.146.0 real editor host: extension loads, `netclaw.deployGcp` registered, command with unacknowledged warning opens no terminal and plans nothing | `@vscode/test-electron` run (harness kept outside the repo) | PASS (partial: the acknowledged click-through was not UI-driven) |
| **Real GCP run, 2026-11-12, project owned by the requester, `gcp-border`, northamerica-northeast1**: plan (read-only) -> apply created 8 resources + 2 IAM bindings, real `gcloud create` flags accepted; second apply `exists` x8, `0 created` (idempotent); status; state file mode 600; foreign-node ssh refused; `bootstrap` over IAP SSH to a real VM | live | PASS |
| Teardown (real): list printed, wrong hash REFUSED, correct hash deleted instance, address, 3 firewalls, subnet, network, service account and both IAM bindings; "0 owned resource(s) remain"; independent gcloud listing showed 0 `nc-f9378a` resources and 0 IAM bindings | live | PASS |
| **Real GCP run, `ha-risk` (2 Borders + witness, Cloud NAT, router, mesh firewall) and `distributed-risk` (3 Borders in northamerica-northeast1, europe-west1, asia-southeast1)**: apply created 14 and 15 resources with real flags; teardown verified 0 remaining; independent listing showed no `nc-` instances, addresses, firewalls, networks, subnets, routers, service accounts or IAM bindings | live | PASS (infrastructure only: no node software, enrollment or HA authority was started) |
| **HA substrate proof on the installer-provisioned `ha-risk` topology (real GCP, 2026-11-12)**: `bootstrap`-style host prep, Docker + a 3-voter etcd v3.6 across Border 1, Border 2 (different zones) and the witness that has **no external IP** (image and packages pulled through Cloud NAT). Results: all three members healthy over the mesh firewall rules; leader elected; write via Border 1 read back via the witness; stopped the **leader** -> a new leader elected and writes committed with 2 of 3 voters, earlier data intact; stopped a second voter (quorum lost) -> write refused (`context deadline exceeded`, key not stored); restarted both -> all healthy, data written during the outage preserved, writes succeed. Torn down: 0 resources remain | live | PASS |
| Cost of the live run | about 40 minutes of one e2-standard-2 + one static IP, well under $0.10 for the single Border; the HA and distributed runs were created and deleted within minutes (a few cents each) | recorded |

### Defects found by the real run and fixed
1. `bootstrap` assumed the VM already had Node, npm and uv, so the installer preflight blocked. It now installs git/python/pipx/uv and a **checksum-verified** Node 24.x tarball (`scripts/lib/gcp-bootstrap.sh`).
2. `openclaw onboard` needs a TTY and the user's provider choices, so an unattended `install.sh` cannot succeed. `bootstrap` now stops at a prepared host and prints the exact interactive `gcloud compute ssh -t ... ./scripts/install.sh` line. Docs corrected.
3. SSH failure output showed only IAP/NumPy noise. Output is now filtered to the real error lines.

### Not exercised
- **NetClaw Border authority and a running Risk** (leader lease, stale-leader refusal, member handoff, iN2N enrollment) on installer-provisioned nodes. The HA proof above covers the infrastructure and the etcd coordination substrate only; it used plain-HTTP etcd inside the VPC for speed, whereas the Border authority requires TLS etcd with RBAC and signed manifests produced by the R09 prepare pipeline, which is still operator tooling (`labs/ha/r09_*`, hardcoded names, DNS/cert flow). Generalizing that pipeline into the installer is the recommended follow-on (suggest a spec between R09C and R10 only if the owner wants GCP HA Risk self-service before Azure). R03-R09/R09A already proved that stack in GCP with the operator tooling.
- Distributed (multi-region) etcd latency behavior: only the single-region HA substrate was exercised.
- The acknowledged VS Code click-through and the `install.sh` entry prompt in a full installer run (the menu function itself was driven in a pty).
- Member roles and HA/etcd bootstrap on a real node.

## Known limits
- `bootstrap` prepares the host over IAP SSH (Node, uv, checkout); `install.sh` stays interactive; Risk enrollment is the existing Member/Border flow; HA bootstrap (etcd/authority) and the OpenShell/DefenseClaw stack from R09A are not generalized into `bootstrap`. HA and distributed topologies therefore provision the infrastructure correctly but are not claimed to produce a running HA Risk without the manual enrollment/HA steps.
- Cloud provisioning is outside the Spec153 effect engine (research D1); it uses its own plan hash and cost/list gates.
- No authentication exists; this spec only warns.

## Azure counterpart (spec 198, added later)

R10 delivered the Azure side as an operator path, not an interactive deployer: see [NetClaw in Azure](../../docs/NETCLAW-IN-AZURE.md), the read-only Azure
step in `scripts/install.sh` (`scripts/lib/azure-menu.sh`), and `tests/azure/test_docs_parity.py` (the Azure analogue of this spec's parity test).
The GCP sandboxed-Border and three-region HA behavior that this spec left unexercised ("Not exercised" above) was later qualified by R09A (spec 185) and
repeated on GCP in spec 198's six-Border run; see `../198-azure-multicloud-ha/verification.md`. This file's own claims are unchanged.
