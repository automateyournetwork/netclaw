# Spec 258: reference flows (issue #481 milestone 6; AC55, AC56, AC57, AC58, AC66, AC78) — 2.1.35

#481 stays open.

- FR-1 (AC55): `reference.compare(request, snapshot, reference=None)` and the CLI's `--reference JSON` accept a known-working flow. Missing fields (tenant, VRF, protocol) default to the failing flow's. The reference is analyzed on the same evidence and becomes the baseline only if its verdict is ALLOWED; otherwise it is listed as not usable, with the reason.
- FR-2 (AC56): without a supplied reference (`--compare`), candidates come from authorized evidence of the request's tenant only. They keep the same source and destination, with a protocol and port the evidence shows permitted toward that destination: exact-port access-list permits, and BIG-IP port lockdown lists for that self IP. Same-protocol candidates come first, nearest port first. The first candidate that works is the baseline.
- FR-3 (AC57, AC66): the failing and reference analyses are aligned path by path and hop by hop. The comparison covers:
  - routing (device, VRF, egress, path length);
  - the hop decision, where an access-list or port-lockdown drop is a security difference;
  - access-list decisions at the same position (naming both entries);
  - translation at each hop;
  - NAT rule kinds per device;
  - load-balancing leg status.
- FR-4 (AC58): differences are ordered forward before return, then by hop.
  - The first is the earliest divergence. It is `confirmed` when the failing verdict is BLOCKED, a root cause is on the same device, and no evidence is stale.
  - Every other difference becomes a contributing factor.
  - The explanation names the reference and the earliest divergence.
- FR-5 (AC61): an advisory remediation names the divergence and states that the reference's configuration is not to be copied.
- FR-6 (AC78): a reference-analysis budget (`max_references`, default 4, CLI `--max-references`) is enforced and reported as `reference_budget`. Reference analyses reuse the collected evidence, so they spend no device or command budget.
- FR-7: if the failing flow actually works, the result says so; if no working reference is found, it says there is nothing to compare.
