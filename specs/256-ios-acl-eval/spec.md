# Spec 256: IOS and IOS-XE access-list evaluation (issue #481 milestone 4, part 1; AC24, AC25, AC31) — 2.1.33

#481 stays open.

- **FR-1 (parse):** standard, extended and numbered IPv4 access lists, from `show ip access-lists` (preferred: operational, with sequence numbers and hit counts) or from running configuration.
  - Handled: network and service object-groups (nested); `host`, `any` and wildcard addresses (including non-contiguous); `eq`, `neq`, `lt`, `gt` and `range` with IOS port names; `established`; `log`.
  - An entry that cannot be parsed (for example `time-range` or `reflect`) is kept as unsupported, never dropped.
- **FR-2 (ordered, three-valued evaluation):** the first entry that certainly matches decides; otherwise the implicit deny applies. If an earlier entry with a different action might match (unknown client port, partial port range, unsupported entry, undefined object-group), the decision is `unknown` and names those entries.
- **FR-3 (IOS platform rules):**
  - an applied list that is undefined or has no entries permits everything, and this is reported as a contributing factor;
  - outbound lists do not filter router-originated packets;
  - standard lists match the source only.
- **FR-4 (positions, AC31):** lists are checked where IOS applies them: ingress at the first hop for an attached source, egress at each device, and ingress at the next device. The return path is checked with the reply identity: source and destination swapped, the server port as source port, and `established` true for TCP. On an interface with an `ip nat` role and NAT rules, a permit or deny becomes `unknown` until NAT is evaluated.
- **FR-5 (results):**
  - **A certain deny** truncates the path at that hop, makes the path BLOCKED and becomes a root cause citing the list evidence. A forward-path deny yields a BLOCKED verdict; a return-path deny is a return-path root cause. Advisory remediation names the list, interface, direction and the sequence the permit must precede, plus hit counts when known.
  - **An unknown decision** makes the path CONDITIONAL and adds a hypothesis listing the undecided entries.
  - Each path carries its `policy` checks.
- **FR-6:** collection adds `show ip access-lists` (already allowlisted) and `^object-group` to the configuration section. Running configuration lists missing from the operational output are reported as a conflict.
