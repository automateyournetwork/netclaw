# RESTCONF and YANG on Catalyst switches

**Feature branch** `297-restconf` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Read structured state without a parser (P1)

An engineer needs data that Genie cannot parse, or only one field from many ports. NetClaw finds a suitable YANG model on the device, reads just what is needed and names the source.

1. **Given** a device with RESTCONF, **when** a model is needed, **then** NetClaw checks the device's own model list before guessing a path.
2. **Given** a path that returns 404 or an empty body, **when** NetClaw reports, **then** it does not present that as a healthy or empty state without checking the path.

### US2 · Make one small approved change (P2)

NetClaw shows the current value and the exact request. After approval it changes one leaf, reads it back and gives the request that undoes it.

### US3 · Get the connection working safely (P2)

A device uses a self-signed certificate. NetClaw explains the failure and how to trust the certificate properly, and does not turn verification off by itself.

## Requirements

- **FR-001** Add a `pyats-restconf` skill that uses the existing `pyats_rest_request` tool. No new tool.
- **FR-002** Reads use `GET`, with `fields` or a list key to keep results small.
- **FR-003** Changes need approval, target the smallest resource and are read back. `PUT` and `DELETE` on containers or whole lists are forbidden.
- **FR-004** Never disable certificate checks without the engineer's explicit decision.
- **FR-005** `pyats_rest_request` accepts a JSON body sent by an MCP client. Pin the commit merged to upstream `main`.
- **FR-006** Update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** On a live Catalyst 9300, the skill's read commands return data through the NetClaw bridge.
- **SC-002** On the same switch, one leaf is set, read back and removed, leaving the interface as it was.

## Out of scope

NETCONF transactions and confirmed commit (spec 298), telemetry (spec 302), and controller APIs.
