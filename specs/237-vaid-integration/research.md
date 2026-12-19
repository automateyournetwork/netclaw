# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- Source: the VAID authors' `examples/netclaw-vaid` (Apache-2.0); the author offered to review the verification path.
- The upstream example shallow-cloned a pinned NetClaw commit. Inside this repository the in-tree `protected_contract` can be imported directly, which removes network access at test time.
- VAID's `verify_chain` authenticates the presented chain; revocation is a separate, live `RevocationCheck`. A safe server decision must therefore check revocation for every link, not just the leaf, and must deny on UNAVAILABLE or any error.
- Tested with vaid-mint 0.12.0 and vaid-pop 0.3.0; they are example-only dependencies.
