# Spec 277: tenant isolation, secrets and untrusted text (issue #481 milestone 25; AC48, AC49, AC53) — 2.1.54

#481 stays open.

- **FR-1 (AC48, memory):** `flow_entity` adds `<tenant>/<vrf>:` when the request has them. VPN facts carry `tenant`. `memory.apply` ignores remembered VPN facts whose tenant differs from the request's, and reports that it did.
- **FR-2 (AC48, cache):** `_cache_read` refuses data collected for another tenant. The IOS-XE, ASA, BIG-IP and NetScaler collectors pass their tenant.
- **FR-3 (AC48, conclusions):** invalidation still covers every flow whose evidence changed, but the reported count of other flows includes only the requester's tenant.
- **FR-4 (AC49):** `redact_json` replaces the value of every credential-named field (password, secret, token, key, community, PSK, private key, session id, cookie and similar) at any depth. It is applied to every collected payload in `_cache_write`, whether or not a cache is used, so REST evidence is redacted before it is cached or analyzed.
- **FR-5 (AC53):** `redact` and `redact_json` remove terminal escape sequences and control characters. `instruction_like` detects text addressed to a model. The engine scans the evidence and fills `content_trust` (`device_text` notice and `instruction_like` list of device and source, never the text), with a limitation when anything is found. Decisions never depend on it.
- **Already in place and covered by the tests:** agent-supplied memory is validated (spec 263); references are tenant-scoped (spec 258); visuals escape everything (spec 275); active checks need a human authorization (spec 276); the protected path (spec 261).
