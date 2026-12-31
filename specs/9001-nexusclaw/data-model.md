# NexusClaw domain model

| Entity | Identity and fields | Invariants and relationships |
|---|---|---|
| Installation | Private installation UUID, platform, expected device, AAA mode | A user receives an opaque account scope. A second switch sharing the hostname has a separate cookie. |
| Observation | Device, start, finish, source keys, parsed tables, missing, disabled, trimmed | A bound identity and valid finite capture time are required. Never infer agreement from an error, partial read or clock anomaly. Re-reading one sample gives one observation. |
| Attachment | VRF, IP, MAC, VLAN, VNI, port or next hop | One IP can belong to many tenants. Select an explicit tenant or report ambiguity. Resolve remote paths only from the selected route table. |
| Comparison | Identities, times, scalar evidence pairs, checks, count by outcome, expiry | Each participant is unique. Both must be fresh and within the skew limit. An absent optional check cannot resolve a previous fault. |
| Incident | Scope, stable entity key, topic, phase, first and last sample, supporting sources, impact and next read | One or more observations support a condition. A monitoring failure cannot silently resolve it. Persist bounded recent history. |
| Health projection | Subject, destination, revision, sample time, validity, active counts, allowlisted statuses and topics | Derived solely from sanitized observations and the incident ledger. The receiver's grant is reevaluated at send time. No CLI text, log strings, user details or addresses in the health fields. |
| Receipt | Recipient identity, inventory version, revision, time, outcome | Acknowledged only on the current channel with an exact matching positive response. It establishes cache acceptance only. Expired data and prior revisions remain historical. |
| Specialist result | Leaf, member, role, authenticated task, time, status and typed result | Only the matching scoped role may supply the result. Refresh failures or loss of trust invalidate current status. |
| Change | Device, user, role, proposal, fingerprint, approval, actions, rollback, observed result | Human authority is separate from read-only collection, specialist and federation identities. Unknown outcomes stay fenced until a new read resolves them. |
| Preferences | Account scope, installation, view, order, widths, visibility, lock | Store bounded keys and numbers only. Drop unknown card IDs. Protected notices and change controls cannot be suppressed. |
| Builder evidence | Independent observations, expectations, questions, actual replies, grading, provenance | Kept outside the switch images and release files. Only redacted totals and methods are published. |

## Observation boundaries

- Queuing policy classes have an attached policy, direction, name, priority and bandwidth allocation. Hardware statistics require a separately parsed counter observation.
- A traffic observation binds device, source, interval, scope and record counts. No traffic can be inferred outside that scope. Capture access and expiry are independent from aggregate flow history.
- A remote advisory binds issuing session, local installation, pinned peer, skill, task identity and status. A later failed authority check invalidates access. A lost reply cannot silently cause resubmission.
- Member heartbeat age belongs to the currently trusted channel. An absent timestamp is unknown. It cannot inherit the age of a previous connection or the time of an inventory refresh.
- A chat counter describes replies in one signed-in session. It is independent of model token consumption. A dashboard read time measures one client request. Snapshot age and sign-in time have separate origins.
- SNMPv3 engine time advances by elapsed time within a running listener. Wall-clock correction must not reset the replay window. Event timestamps and inter-switch comparisons still require synchronized wall clocks.

## Transitions

- Observations move between current, partial, stale and unavailable. Feature presence is evaluated separately.
- Incidents begin with an observation. Fresh corroboration may increase confidence. Missing data leaves uncertainty. Two distinct clean readings resolve an incident. A recurrence starts a new episode.
- Publication moves from pending to acknowledged or failed. Changes coalesce. Reconnection cannot reuse a pre-revocation payload.
- A change progresses from review through explicit approval, apply and verification. Rejection, expiry, changed baseline, rollback and uncertain send each require a distinct result.
