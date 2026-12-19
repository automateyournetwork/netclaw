# Spec 255: adoption preview and records-preserving rollback (issue #472: AC23, AC24) — 2.1.32

#472 stays open.

- FR-1 (records are never configuration): the federation database and the GAIT repository hold audit records, security decisions, claims, approvals and uncertain operations. They are never snapshotted and never restored. A snapshot manifest naming anything under `n2n/` is refused.
- FR-2 (records head): each promotion records the records head, read-only: the analysis audit's last sequence and hash, per-table row counts, the operations whose outcome is uncertain (`reconciliation_required`, `outcome_unknown`, `audit_pending`, `dispatch_pending`) and the GAIT commit.
- FR-3 (rollback refuses lost records): rollback proceeds only if the records still extend that head:
  - the recorded audit record is present with the same hash;
  - every recorded uncertain operation still exists (resolved or not);
  - the recorded GAIT commit is an ancestor of the current one.
  Otherwise it refuses and changes nothing.
- FR-4 (rollback proves it touched no records): it restores only the snapshot's configuration and compares the record stores' bytes before and after. Uncertain operations stay uncertain, and their recovery rules apply unchanged: unknown steps stay refused and nothing is resubmitted.
- FR-5 (append-only adoption history): a rollback marks the promotion `rolled_back` and appends its own entry, with the records head at that moment. Earlier entries are never removed. Adoption can resume afterwards.
- FR-6 (preview, AC23): `enterprise-adopt.py preview --to N | --rollback` reports the plan, the records head and any problems (registry validation, stage order, records changed, snapshot missing) and changes nothing.
- FR-7: `--records-db` and `--gait` name non-default store locations.
