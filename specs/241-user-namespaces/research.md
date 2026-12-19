# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- #472 AC17-AC19 require per-user memory and discovery that cannot leak between users.
- The existing memory-mcp is a single-user store; changing it without a reviewed wiring plan would affect every installation, so a separate, stdlib module was built first.
- Filesystem namespaces keyed by principal (0700 directories, 0600 files, symlinks refused, atomic writes) and discovery that returns only granted items with no counts of hidden ones.
