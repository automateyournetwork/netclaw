# Spec 242: Staged adoption and rollback (issue #472, part 5) — 2.1.19

#472 stays open. Nothing is enabled or enforced by this tool.
- FR-1 (AC24): `scripts/enterprise-adopt.py status|promote|rollback` records the adoption stage: 0 observe, 1 pilot, 2 shared, 3 general. Promotion is one stage at a time.
- FR-2: a promotion needs a validating registry and an existing evidence file whose sha256 is recorded. From stage 2 it also needs the registry signature to verify against the operator's pinned public key (AC26).
- FR-3: each promotion first snapshots `openclaw.json` with digests. `rollback` restores the newest snapshot and previous stage only if every digest still matches; a missing or altered snapshot is refused and nothing is restored. A corrupt state file is refused, never guessed.
- State lives in `<home>/enterprise-adoption/` (0700, files 0600). No credentials, memory or audit data are read.
- Not delivered: anything that actually turns enforcement on or off, and live pilots.
