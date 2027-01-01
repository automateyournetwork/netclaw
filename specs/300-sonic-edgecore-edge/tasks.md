# Tasks: SONiC EdgeCore Edge Agent

## Phase 0: Alignment (this draft)

- [ ] Maintainer reserves spec number (replace 300 if needed)
- [ ] Confirm whether this belongs in the main NetClaw repo or as an external extension
- [x] Agree on packaging approach for this lab path: plain Docker, not a feature container (see research.md)

## Phase 1: Design

- [x] Document SONiC container loading and start procedure for target EdgeCore platforms
- [x] Define minimal read-only local interface (CLI `show` plus one STATE_DB read)
- [x] Sketch resource envelope and restart behavior

## Phase 2: Implementation

- [x] Container image build (`linux/amd64` and `linux/arm64`)
- [x] Install, status, and uninstall script
- [x] Health endpoint and basic read-only tools
- [x] Docs (install, limits, recovery, lab-only status)

## Phase 3: Verification

- [ ] Lab validation on physical EdgeCore + SONiC hardware
- [ ] Artifact checklist updates if the capability is accepted into main
- [x] Explicit statement of untested boundaries

## Notes

This branch now contains the lab packaging path. Hardware validation and maintainer reservation of the spec number are still open. The agent is read-only. Writes are refused and logged.
