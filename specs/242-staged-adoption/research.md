# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- #472 AC24 asks for gradual adoption with rollback.
- Stages observe, pilot, shared and general map to how an operator would introduce multi-user use. Each promotion requires a validating registry and recorded evidence, and from the shared stage a verified signature (AC26).
- Rollback must never guess: it restores the newest snapshot only if every recorded digest still matches.
