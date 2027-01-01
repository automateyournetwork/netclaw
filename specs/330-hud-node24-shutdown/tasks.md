# Qualification tasks

- [x] Reproduce and isolate the shutdown signal on Node 24.
- [x] Establish reversible, project-scoped Linux installation steps.
- [x] Verify clean and failed exits, signal handling, and the security fixture cleanup.
- [x] Run all HUD tests with the three-voter fixture and local terminal coverage.
- [x] Compare the gateway, job, timer and earlier branch state with the baseline.

The [verification report](verification.md) records the matched toolchain and failure controls. The original gateway retained its process ID, both daily jobs retained their next slots and all five qualification timers stayed active. The existing workflow history count and all four prerequisite PR heads were unchanged.
