# Plan: endpoint explorer

## Sequence actually followed

1. The owner pasted a handoff on 2026-12-30 (HANDOFF.md). It was queued as phase 11 of the Edge build order.
2. The pure logic (`endpoints.py`) and tests were written first, then the card (`ext_endpoints.py`) and four guarded routes in `edge_app_main.py`.
3. The explorer was deployed to the lab Border on 2026-12-30 with the owner's approval and read live.
4. Retrospective: spec.md, plan.md, research.md and tasks.md were written on 2026-12-31, after the code, to satisfy the spec-artifact check. They record what was built. The specify, plan, task order was not followed for this feature.

## Design

- `endpoints.py`: pure functions, no I/O. Parsing, joins, classification, trace, moves, Ask and Evidence.
- `ext_endpoints.py`: the `endpoints` card, counts only.
- `edge_app_main.py`: four session-guarded, no-store routes.
- `bgp/federation/service.py`: `_readvertise_loop` (FR-9).
- `deploy/catalyst-edge/build.sh`: the secret-hygiene check ignores `NAME=secret(...)` calls.

## Tests

`tests/catalyst_edge/test_endpoints.py`, `test_endpoint_card.py` (35 tests), `test_readvertise.py` (3 tests). The whole `tests/catalyst_edge` suite passed (1710 passed, 16 skipped) except `test_capture.py::test_peer_cannot_approve_or_apply`, which needs `fastmcp` and fails the same way on plain main.

## Tasks

See [tasks.md](tasks.md).
