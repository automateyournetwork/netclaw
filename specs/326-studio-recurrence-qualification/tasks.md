# Qualification checklist

- [x] Establish a shared due time using the gateway defaults.
- [x] Add scheduled writer isolation and repeat admission after waiting.
- [x] Cover duplicate, changed configuration, removed schedule and lateness cases.
- [x] Verify overlapping workers on live routers. Retest chat status during overlap.
- [x] Observe gateway downtime across a slot and verify the two recovered evaluations.
- [x] Verify original job IDs after restarting before the first daily slot.
- [x] Reconcile the first daily pair and verify the next due times after a second restart.
- [ ] Verify both daily slots 24 hours apart and the next retained trigger.
- [ ] Recover the first day's receipt through chat after the second day.
- [ ] Confirm resource cleanup and removal after the final observation.
