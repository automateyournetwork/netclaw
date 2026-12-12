# Specification Quality Checklist: NetAPI threat check (spec 217)

**Purpose**: Validate specification completeness before and after implementation
**Created**: 2026-12-11
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] Focused on operator value (which sources are known attackers right now; look-alike domains)
- [x] Provider relationship stated plainly and neutrally
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable (each FR maps to an offline assertion in `tests/netapi/run-tests.sh`)
- [x] Success criteria are measurable
- [x] Edge cases identified (empty/all-private input, rate limit, injected text, mapped IPv6, revoked token)
- [x] Scope bounded: read-only; no `get_download_url`; no scheduled monitoring
- [x] Assumptions identified (shared NAT budget; header substitution; token mode mock-tested)

## Safety

- [x] Read-only by default and by policy
- [x] Internal addresses never sent; operator decides on own/customer public addresses
- [x] "Not listed" is never "all clear"
- [x] Tool output treated as untrusted data
- [x] Secrets only via stdin to the private `.env`
- [x] CC BY 4.0 attribution

## Feature Readiness

- [x] Live verification limited to benign public inputs and recorded with a redacted transcript
- [x] Untested paths labelled "mock-tested, not live-validated"
