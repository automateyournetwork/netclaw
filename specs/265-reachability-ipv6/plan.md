# Plan

1. `iosxe`: `allowed()`, `V6_COMMANDS`, `parse_ipv6_routes`, `parse_ipv6_interface_brief`, config fields.
2. `collect.collect_iosxe(ipv6=)`; `analyze.run` sets it from the request family.
3. Engine: `_ipv6_evidence`, `_ipv6_interfaces`, an IPv6-aware `_path_policy`.
4. Routing: `_link_local_owner`. Remediation: family-aware neighbors.
5. BIG-IP: `default-inet6`.
6. Tests, live run, docs, release 2.1.42.

## Tasks
- [x] Parsers and allowlist
- [x] Collection
- [x] Engine and policy
- [x] Link-local and remediation
- [x] BIG-IP
- [x] Tests, live, docs and release
