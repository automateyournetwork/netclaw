# Spec 271: FTD and FMC, configured versus deployed policy (issue #481 milestone 19; AC28, AC24) — 2.1.48

#481 stays open. Fixture-qualified: the DevNet FMC sandbox did not answer (2026-12-20) and no FTD is available.

- **FR-1 (deployed policy):** an FTD is collected like an ASA (testbed `os: ftd`), because its LINA data plane is ASA code. In `access-list NAME advanced` entries:
  - `rule-id N` is linked to the FMC rule name from its remarks;
  - `ifc X` limits the entry to packets entering X;
  - `trust` is a permit that bypasses Snort;
  - `event-log` is ignored;
  - entries of L7 rules are undecided, because Snort decides them.
- **FR-2 (configured policy):** from the FMC REST API:
  - the token (POST `auth/generatetoken`), then allowlisted GETs only, with only `expanded`, `offset` and `limit`;
  - device records and the assigned access policy, and interfaces with their security zones;
  - the access policy, its rules and the objects they use (networks, hosts, ranges, network groups, port objects, port groups, ICMP objects);
  - deployable devices.
  - Paging is capped, and a capped list is reported as truncated.
- **FR-3 (configured evaluation):** first match. Zones, networks and ports are evaluated. Disabled rules are skipped; MONITOR rules do not decide. L7, SGT, VLAN and dynamic-object conditions are undecided. The default action applies last. An unresolvable object or unknown zone is undecided.
- **FR-4 (comparison, AC28):** `policy_deployment` gives, per FTD hop and path, the configured decision and rule, the deployed decision and rule, the deployment state (pending, deployed or unknown) and a status (same, differs or undecided).
  - **Differs, deployment pending:** the pending deployment explains it. A configured permit gets advice to review and deploy; a configured deny gets a hypothesis that the flow will be denied after deployment.
  - **Differs, nothing pending or state unknown:** a conflict (inconsistent evidence), and the result is CONDITIONAL.
  - The deployed policy always decides the verdict.
- **FR-5:** an FTD allow (not trust) adds a limitation that Snort inspection is not evaluated.
- **FR-6:** CLI `--fmc` (FMC_USER/FMC_PASS); server `REACHABILITY_FMC`, `REACHABILITY_FMC_USER`, `REACHABILITY_FMC_PASSWORD`.
