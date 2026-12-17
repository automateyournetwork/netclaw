# Spec 241: Per-user memory and discovery namespaces (issue #472, part 4) — 2.1.18

#472 stays open. The signed protected contract is untouched.
- FR-1 (7.7, AC17, AC18): `bgp/federation/enterprise_namespace.py` `NamespacedMemory` keeps one private directory per principal key (0700, files 0600, symlinks refused, size and key caps, atomic writes). `SessionMemory` binds memory to a session, so the namespace is the grantee and no argument can change it. Keys that could escape (`..`, `/`, leading dot, over-long) are refused. A user cannot tell another user's key from a missing one.
- FR-2 (AC19): `discover(session, catalog)` returns copies of only the tools and devices the session's grant allows, with no count or hint of what is hidden. A revoked, expired or closed session discovers nothing.
- FR-3: a revoked session cannot read or write memory. `purge(principal)` erases one user's namespace and nothing else, for offboarding.
- `enterprise_shared.Session.is_live()` is added so other modules do not reach into private state.
- Not delivered: wiring into memory-mcp or the discovery path of a running Border, encryption at rest, and live qualification.
