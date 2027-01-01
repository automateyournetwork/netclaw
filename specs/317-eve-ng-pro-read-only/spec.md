# Feature Specification: EVE-NG Pro support and a read-only mode

**Feature Branch**: `317-eve-ng-pro-read-only`
**Created**: 2026-12-31
**Status**: Implemented, pending review
**Input**: Running the EVE-NG MCP server against an EVE-NG Professional 6.5 server for the first time.

These artifacts were written after the code. The faults were found while testing, and fixed and tested on a local branch before this spec was drafted.

## Background

The server's README lists Professional as supported but records testing on Community only. On Professional 6.5:

- Console tools guessed port `32768 + node id`. Professional assigns ports dynamically, so the guess was wrong for every running node, and for one node it was a different node's live console.
- A repeated read within the cache time failed with a decompression error.
- Running labs were listed twice, the second time under a path that can't be opened.
- Config summaries failed, because Professional keeps startup configs in sets.

Separately, no tool said whether it changes anything, and an operator who only wants an agent to look at labs had no way to say so. The tested Professional server offers only the Administrator role, so the login can't be limited there.

## User Scenarios & Testing

### User Story 1 - Reach the right console (Priority: P1)

An operator asks for a command on a node, and it runs on that node or not at all.

**Acceptance**: Given a Professional server, when a console tool is used, then it connects to the port EVE-NG reports for that node. Given a stopped node or one with a VNC console, then the tool returns an error and opens no connection.

### User Story 2 - Read labs on Professional (Priority: P1)

**Acceptance**: Repeated reads succeed, each lab is listed once by its real path, and config summaries come from the set each node boots from without including config text.

### User Story 3 - Let an agent look without touching (Priority: P2)

**Acceptance**: Given `EVE_READ_ONLY=true`, then only read tools are offered and any request that isn't a known read is refused before it is sent.

## Requirements

- **FR-001**: Console tools MUST use the port EVE-NG reports. The `32768 + id` formula MUST be used only for a telnet node with no reported port on a server whose version is known and isn't Professional.
- **FR-002**: Cached responses MUST be readable regardless of the encoding they arrived in.
- **FR-003**: Lab lists MUST contain each lab once, by its real path when EVE-NG supplies one.
- **FR-004**: Startup config reads MUST work on Community and Professional. Summaries MUST NOT contain config text.
- **FR-005**: `EVE_READ_ONLY` MUST default to off. Any value other than empty, `false`, `0` or `no` MUST turn it on.
- **FR-006**: Read-only mode MUST offer only the 13 listed read tools, and the API client MUST independently refuse other requests. Tools that return config text are excluded, because configs hold credentials.
- **FR-007**: Every tool MUST carry a `readOnlyHint`; tools that change something MUST also carry a `destructiveHint`.
- **FR-008**: Lab and folder paths MUST NOT be able to redirect a call to another endpoint. EVE-NG uses GET to start, stop and wipe nodes.
- **FR-009**: Node details MUST NOT include password fields.

## Out of scope

- Config writes on Professional. They still use the Community call and its local-file fallback.
- Limiting tools to chosen labs or folders, and confirmation steps for destructive tools.

## Success Criteria

- **SC-001**: Every reported port on a live Professional server matches the port EVE-NG gives.
- **SC-002**: The new regression tests fail on the previous code where they cover a fault, and pass now.
- **SC-003**: With `EVE_READ_ONLY` unset, all 39 tools are still offered.
