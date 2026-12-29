# Research: spec 306, community security hardening

> **Written after the fact** on 2026-12-28, from `spec.md`, `tasks.md` and the Git history. No separate Phase 0
> research was recorded for this umbrella spec at the time, and none is claimed here. The security research is
> in the `research.md` of each child spec (307–313), linked from [plan.md](plan.md).

## Facts the integration relied on

- The fork branched from `bcacf0f1`. Main was at `a83b13b1` when the work was integrated.
- None of the fork's changes were on main (first item in `tasks.md`).
- The fork's spec numbers 288–294 were already used on main by unrelated specs.
- `a83b13b1..c92ed96f` holds 18 commits with a `cherry picked from` line: 15 authored by Bobby G Roberts and 3 by
  the "Cursor Agent" he used. The other two commits, `419744f7` and `c92ed96f`, are the maintainer's.

## Decisions visible in the history

| Decision | Evidence |
|---|---|
| Cherry-pick with `-x`, not a squash | Author and origin are kept on all 18 commits |
| Renumber the specs, not the commit messages | `spec.md`, "Renumbering" |
| Regenerate the catalog, not hand-merge it | `spec.md`, "Conflict resolution on integration" |
| Land fork PR #5 (spec 313) separately | It is in `c92ed96f`, after `419744f7` |

The history does not record which alternatives were considered, so none are listed.
