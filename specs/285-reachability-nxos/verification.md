# Verification and remaining acceptance

The local reachability contract suite passed 427 tests, including 62 original cases in `tests/reachability/test_nxos_285.py`. The synthetic two-router case followed a Nexus to IOS-XE and back, collected two registered devices and ignored an unrelated third entry. Separate cases covered IPv4 and IPv6, overlapping routing domains, recursive leaks, ECMP, discard routes, incomplete RIBs, VLAN state, HSRP, member flags, vPC inconsistency, ingress and egress denies, return-only policy, hidden entries and budget exhaustion. A non-Nexus version stopped collection before any configuration read.

An additional isolated check used Genie parser 25.2 on the same generated inputs with no device connection. `ShowIpRoute`, `ShowIpv6Route` and `ShowIpInterfaceBriefVrfAll` produced dictionaries that normalized identically to the text. Replacing those three inputs preserved the verdict, both paths and topology for both flows. No external fixture or vendor binary is bundled.

The 19 protected reachability tests passed. Both catalog generators agreed on 254 skills. Metadata, coverage and 21 setup catalog checks passed. The signed tool and show-command contract are unchanged. The engine pin must be reviewed again after upgrading.

## Independent qualification

On an approved read-only Nexus with a private testbed and verified host key, follow the [operator procedure](../../docs/REACHABILITY.md#nx-os-routed-paths). Compare both paths to an existing approved application test. Include one customer VRF with IPv4 and IPv6, a known routed denial, a port channel and an unavailable observation. Verify that the test accounts cannot read unrelated tenants. Share only reviewed anonymized outcomes and safe parser errors. No live Nexus, overlay forwarding, customer traffic or protected configuration collection is claimed.

Roll back by restoring the preceding engine, source settings and matching reviewed pin. Preserve the audit and start with an empty private cache.
