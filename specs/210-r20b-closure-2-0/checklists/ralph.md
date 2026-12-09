# Ralph loop log (spec 210)

## Fork C (T025–T028, clients)

Each loop was bounded at 5 iterations.

- **T025/T027 unit loop, 1 iteration:**
  - The first role-gating regex missed `accounts.ts`; fixed.
  - Result: flutter analyze clean, flutter test 568 pass, iOS simulator build pass, scope-labels 6/6.
- **T026 live loop on W0 `r20a-20261209-d6c6`, 5 of 5 iterations used:**
  1. The login origin refused ingress, so the suite now connects to node 0's origin.
  2. The `Code` launcher detached and the run exited 0 with no report (a false pass). Fixed in the driver.
  3. A message create failed silently. Added status and code capture.
  4. `workspace_capacity`: the earlier smoke messages were unreconciled. Reconciled them with reads.
  5. Capture and correction passed. The open memory picker then blocked the next step, and the bound was reached.
  - **Side loop on the API path:** the reviewer inbox was empty, then decide returned `knowledge_review_required`. Both came from a spec 209 `inspect_many` regression, now fixed in the Border with a regression test. Live approve and search then passed.
  - **Teardown:** verified zero; fini done.
- **T028:** decisions recorded in `evidence/g12-g13.md`.
