# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- #472 asks for an operator-signed qualification registry (AC26) and enforced budgets (AC8, AC9, AC14, AC21).
- Signing: ECDSA P-256/SHA-256 over canonical JSON with a detached signature uses the `cryptography` package already in the repository; the public key is pinned by the operator, never taken from the signature file.
- Budgets: the protected contract fixes two inference calls and one tool call; a general tracker (calls, tokens, time, bytes, devices) with latching breaches and parent-capped children is needed before any contract change. Wiring it into the contract needs a reviewed contract version and was deferred.
