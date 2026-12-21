# Efficient and bounded pyATS collection

**Feature branch** `289-pyats-performance` · **Created** 2026-12-21 · [NetClaw #536](https://github.com/automateyournetwork/netclaw/issues/536)

## User scenarios and testing

### US1 · Read once (P1)

An engineer receives the cleaned response when a supported show parser rejects a successful read. A missing parser also needs one read. A transport failure cannot become a second command. Independently count actual device executions for a good response, malformed text, absent parser, extra parser commands and error. Compare parsing the captured bytes with existing successful responses. Cover ordinary, multi, snapshot and diagnostic readers. Keep managed route evidence private and separate.

### US2 · Resolve one device quickly (P1)

A large static inventory can serve a single question without instantiating every connection. Compare list, search, alias and device semantics with the native loader, including inherited settings and credentials. Replace the inventory between calls, then replace it with invalid input. No request may unknowingly use another inventory or obsolete authorization. Validate each independent deployment mode and preserve the default.

### US3 · Bound operations (P1)

An operator sets deadlines, parallel worker and abandoned work limits. Return completed values and identified timeouts for a mixed batch. Cancellation stops new commands, isolates running work and frees resources on exit. A blocked worker remains explicitly accounted for. A second independent request can finish before a slower one without mixing responses.

### US4 · Budget every execution (P1)

An operator limits distinct resources and actual CLI executions, including implicit parser work, reattempts, delegated workers and batches. Refuse over-budget work before opening additional connections. Show spent and reserved amounts only when enabled. Trusted deployment scope survives caller-provided identifiers, concurrent reservations and process boundaries. Initialization work remains separately visible.

### US5 · Reuse safely (P2)

A request can reuse a single explicitly scoped connection for a device, then release it. Verify expiry, release, shutdown, a timed-out command, identical device names across separate requests and inventory changes. Never hand out a quarantined connection. A user who chooses no reuse retains the fresh-connection behavior.

### US6 · Reduce result size (P2)

A client can request compact structured answers with the same logical values as the existing JSON text. Demonstrate compatibility and measure byte counts using the same synthetic inputs. No extra raw disclosure and no unsolicited output format changes.

## Requirements

- **FR-001** Execute each supported read once, use its own captured response for parsing and fallback, retain success semantics and expose bounded safe failure information. Never repeat an uncertain dispatch to obtain raw text.
- **FR-002** Offer selective loading and change-based invalidation for supported static inventories. Keep a safe native path for unsupported structures, alias semantics, external resource dependencies and dynamic activation. Preserve the previous complete generation on failure without granting stale device access.
- **FR-003** Bound read execution, scheduling, cancellation and concurrency with explicit outcomes and a hard limit on outstanding work. Keep configuration and inventory activation exclusive.
- **FR-004** Reserve before connection and actual execution, handle fan-out atomically and enforce a trusted shared scope for delegated work. Do not allow caller-supplied MCP arguments to select or reset accounting.
- **FR-005** Tie reuse to an authorized lifetime, serializing each connection through release. Expire and disconnect idle sessions. A timeout fences the affected resource until cleanup. No cached session for a private managed operation.
- **FR-006** Offer opt-in compact text and native structured results. Preserve unselected clients, protocol framing, trust controls, task behavior and secret handling. Measure actual payloads.
- **FR-007** Document controls, defaults, combination rules, installation pin, failure recovery, unsupported cases and real versus simulated qualification across both repositories.

## Success criteria

- **SC-001** Count one execution for each supported parser fallback and no new dispatch following transport failure. Verify equivalent successful outputs and failed capture handling.
- **SC-002** Target a median below one second for a single supported device in 300 synthetic entries over five warm-import loads. Compare the same host and inputs, all inventory names and a changed generation.
- **SC-003** Under deterministic worker stalls, deadlines return partial results within the configured margin, concurrent active jobs stay bounded, no new commands run after cancellation and cleanup follows confirmed exit.
- **SC-004** A fourth resource against three and an eleventh execution against ten are refused before connection. Two independent workers cannot overdraw one shared scope.
- **SC-005** A second read within a valid reuse scope opens no new connection, a different scope never borrows it and lifetime termination has explicit evidence.
- **SC-006** Compare decoded values, compatibility and byte counts. Validate through the real managed bridge with synthetic device access. Keep device-side live release evidence separate.

### Edge cases and assumptions

The reporter's deployment measurements are indicative. Parser misses may precede execution. Counting every miss as two commands is incorrect. Local proof uses offline fixtures with the installed real parser. No generic proxy, testbed bypass, live credentials, payment or deployment is required. No change to network configuration or existing protected grants.
