# Tasks

- [x] T001 (FR-001) Dispatch named NX-OS sources in whole-testbed and targeted mode with strict SSH and a bounded read list. Filter configuration before caching. See analyze.py and reachability/collect.py.
- [x] T002 (FR-002) Normalize IPv4 and IPv6 per-VRF RIBs, installed next hops, attached interfaces and operational state. Surface missing or incomplete evidence. See reachability/nxos.py and reachability/routing.py.
- [x] T003 (FR-003) Model SVIs, VLANs, port-channel members, vPC health and observed HSRP ownership. See reachability/nxos.py and reachability/engine.py.
- [x] T004 (FR-004) Evaluate applied routed IPv4 and IPv6 ACLs on both paths. Unreadable or unsupported evidence cannot imply a permit. See reachability/engine.py.
- [x] T005 (FR-005) Exercise the new pathways, rejected inputs and adjacent platforms with original fixtures. See tests/reachability/test_nxos_285.py.
- [x] T006 Run the regression and release gates, update operator guidance and record verification.
