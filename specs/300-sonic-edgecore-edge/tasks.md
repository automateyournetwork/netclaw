# Tasks: SONiC EdgeCore Edge Agent

## Phase 0 — Alignment (this draft)

- [ ] Maintainer reserves spec number (replace 300 if needed)
- [ ] Confirm whether this belongs in the main NetClaw repo or as an external extension
- [ ] Agree on packaging approach (Docker feature container vs. plain container)

## Phase 1 — Design

- [ ] Document SONiC container loading and start procedure for target EdgeCore platforms
- [ ] Define minimal read-only local interface (CLI or state DB)
- [ ] Sketch resource envelope and restart behavior

## Phase 2 — Implementation (after alignment)

- [ ] Container image build
- [ ] Install script or documented procedure
- [ ] Health endpoint and basic read-only tool
- [ ] Docs (install, limits, recovery, lab-only status)

## Phase 3 — Verification

- [ ] Lab validation on physical EdgeCore + SONiC hardware
- [ ] Artifact checklist updates if the capability is accepted into main
- [ ] Explicit statement of untested boundaries

## Notes

This draft contains no implementation. Implementation should wait for maintainer alignment on scope and spec number.
