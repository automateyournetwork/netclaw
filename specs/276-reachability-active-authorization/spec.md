# Spec 276: independent authorization for active verification (issue #481 milestone 24; AC51) — 2.1.53

#481 stays open. No device configuration. The analysis stays passive. Active checks only send probes, and only under authorization.

- **FR-1 (plan):** `active.plan(result, platforms)` proposes ICMP echo (`ping [vrf V] DST source IFACE repeat 5 timeout 2`) and `traceroute ... probe 1 timeout 2 ttl 1 15` from the first managed IOS/IOS-XE hop of each forward path, sourced from its client-facing interface.
  - The address, VRF and interface are validated; an unsafe token means no plan. `command_allowed` accepts only these two shapes.
  - The plan hash is SHA-256 over the flow, the devices and the exact commands. A live result always carries `active_verification` (`proposed` or `not_applicable`).
- **FR-2 (approve):** `approve_active.py` is run by the approver. It shows the commands, requires typing `approve`, and mints an authorization:
  - contents: base64url JSON (version, plan hash, requester, approver, issued and expiry times, 128-bit nonce, command count) plus an HMAC-SHA256 signature under the approval key;
  - it refuses an approver who is the requester (case-insensitive) and any lifetime over 60 minutes;
  - `--new-key` writes a 32-byte random key with mode 0600.
- **FR-3 (verify):** `active.verify` refuses an authorization that:
  - is badly formed or wrongly signed;
  - is for another plan, command count or requester;
  - names the requester as approver;
  - has an unacceptable lifetime or issue time, or has expired;
  - has a nonce already used.

  The nonce is recorded (0600 ledger) before any command runs. The key file must be 0600 and at least 32 bytes.
- **FR-4 (run):** only with live device access (a testbed). The runner for each planned device allows exactly the plan's commands. Each command is charged to the budget, and its output is redacted. Snapshot or inventory mode, a missing key, or a device without a live connection is refused and reported as a limitation.
- **FR-5 (compare):** each check becomes `active-verification` evidence (class operational):
  - echo replies with an ALLOWED or CONDITIONAL analysis agree, and so do no replies with a BLOCKED analysis;
  - any other combination disagrees and is an `active_verification_disagrees` conflict, while the verdict stays the passive one;
  - a truncated ping is `incomplete`, and unparseable output is `unreadable`;
  - traceroute hops are recorded.
- **FR-6 (MCP):** `reachability_analyze(active_authorization=...)`. The key is `REACHABILITY_ACTIVE_KEY_FILE` and the requester is `REACHABILITY_REQUESTER` (default `netclaw-agent`), both server-side only. The tool text tells the agent never to mint, guess or reuse an authorization.
- **FR-7 (fix):** `ssh_runner` reads until the device closes the channel (bounded), because IOS ping output was cut at the first probe timeout.
