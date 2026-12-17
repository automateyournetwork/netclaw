# Spec 240: Shared-agent grants, sessions, revocation and audit (issue #472, part 3) — 2.1.17

#472 stays open. The signed protected contract and its enforcement code are untouched.
- FR-1 (7.1, AC1, AC2): `bgp/federation/enterprise_shared.py`. Only the owner issues or revokes a grant. A grant names one grantee, one agent, tools and devices drawn from fixed universes, a validated budget and an expiry capped at 24 hours. The owner cannot grant to themselves.
- FR-2 (AC10, AC11, AC12): a session belongs to the grantee only. A wrong user gets the same `unknown_grant` as a missing id, so grant ids cannot be probed. Tool, device and budget are checked on every call. Concurrent users share nothing.
- FR-3 (AC13, AC15, AC16): revoking a grant stops its sessions and every descendant, including in-flight work, and blocks new sessions. Expiry does the same.
- FR-4 (AC9, AC14): a child session's tools, devices and budget are subsets of its parent's. Child spend is charged to the parent. Depth is capped at 3. Closing a session closes its children.
- FR-5 (AC22): a hash-chained audit log records every allow and deny with principal, grant, agent, session and parent session. It holds identifiers and fixed codes, never arguments or output. Edits, reordering and dropped records fail verification.
- Not delivered: wiring into the signed contract (needs a new reviewed contract version and live qualification), HUD UI for granting, persistence across restarts, and live multi-user acceptance (AC28).
