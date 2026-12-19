# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- Source: the VAID author's review of PR #478, which confirmed the gate fails closed, verifies the whole chain and stops descendants of revoked links, and suggested a three-hop test, a README correction and pinned versions.
- The author also clarified that VAID's `RevocationCheck` seam is pluggable and only its default in-memory list is non-durable; the example's wording was changed to match.
- `MintService(max_delegation_depth=2)` allows root, child and grandchild, which is enough for the three-hop test without changing the fixture.
