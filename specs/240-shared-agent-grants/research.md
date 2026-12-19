# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- #472 AC1, AC2 and AC9-AC16, AC22 describe one owner sharing an agent with other users under narrower tools, devices and budgets, with revocation reaching in-flight work.
- Design choices: grants only from the owner; fixed tool and device universes; 24-hour cap; indistinguishable refusal for missing and foreign grants (no probing); children as strict subsets charged to the parent; depth cap 3; a hash-chained audit log that stores identifiers and codes, never arguments or output.
- Contract wiring and persistence were deferred to a reviewed contract version (spec 243 holds that design).
