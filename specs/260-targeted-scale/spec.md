# Spec 260: targeted collection over a large inventory (issue #481 milestone 8; AC05, AC42, AC43) — 2.1.37

#481 stays open.

- **FR-1 (inventory):** device identities with the addresses they own (`addresses: ['ip/len']`), platform, optional host, port and tenant. Lookups: the owner of an address; the devices attached to an address, by longest prefix and filtered by tenant. A device that owns the address takes precedence over devices that are merely attached to it.
- **FR-2 (rounds):** query the devices attached to the source. Analyze. Then query only the inventory owners of addresses where a path leaves the evidence: an unmanaged next hop, or delivery to an attached host that is not in the evidence. Repeat until no path leaves toward an inventory device, a round adds nothing, or 32 rounds pass.
- **FR-3 (budget, AC42):** fetching charges the shared device, command and time budget. When it is exhausted, stop. The result is analyzed on the collected evidence, names the budget and the device that would have been queried next, and adds a hypothesis that the outcome beyond is unknown.
- **FR-4:** a device that cannot be collected is recorded with its error type (no detail, so no credential can leak) as a limitation, never fatal.
- **FR-5 (output):** `targeting` (inventory size, devices queried in order, failures, rounds, why it stopped).
- **FR-6 (CLI):** `analyze.py --inventory FILE`. IOS-XE credentials come from `--testbed` by device name; BIG-IP credentials from `F5_USER`/`F5_PASS`.
