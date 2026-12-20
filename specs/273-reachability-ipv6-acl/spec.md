# Spec 273: IPv6 access lists (issue #481 milestone 21; AC24) — 2.1.50

#481 stays open. Read-only.

- **FR-1 (IOS collection):** `show ipv6 access-list` is added to the IOS allowlist, as `ACL6_COMMANDS` (V3_SHOW_COMMANDS is not changed). It is collected only when the configuration applies an `ipv6 traffic-filter`, and charged to the budget.
- **FR-2 (IOS parsing):** IPv6 lists are read from `show ipv6 access-list`, or the IPv6 sections of `show access-lists`, with sequence numbers, match counts, protocols, hosts, prefixes, ports (operators and names), `established`, ICMPv6 types and logging. Entries with other options are kept as unsupported (undecided). Remarks are skipped.
- **FR-3 (IOS evaluation):** ordered and three-valued, followed by the implicit `permit icmp any any nd-na`, `permit icmp any any nd-ns` and `deny ipv6 any any`.
  - An undefined applied list permits; an empty or remark-only list denies.
  - Outbound filters do not filter router-originated packets.
  - The check names the list, the entry, its sequence and its match count.
- **FR-4 (ASA):** unified lists are evaluated for IPv6:
  - `any` and `any6` match, while `any4`, IPv4 hosts and IPv4 masks never do;
  - IPv6 hosts and prefixes are evaluated;
  - network objects and groups resolve to their IPv6 members (nested), and objects with only IPv4 members never match;
  - `rule-id`, `ifc`, `time-range`, `trust` and `log` are handled as in IPv4, and an L7 rule is undecided;
  - the implicit deny follows; with no list, security levels decide.
- **Not evaluated:** IPv6 extension-header options (DSCP, flow label, routing headers, fragments); ASA IPv6 routing; IPv6 port object-groups on ASA (undecided).
