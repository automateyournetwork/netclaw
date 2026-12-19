# Verification

## Offline
- `tests/reachability/test_reachability_nat_257.py` (9 tests):
  - rule parsing, including unsupported forms;
  - PAT translated after routing, with identity on the next hop and the reply reversed, plus the private-to-private hypothesis;
  - access lists seeing the translated identity, both permit and implicit deny;
  - an exemption from a list deny;
  - a static port forward translated before routing and back, including the port;
  - a pool address nobody routes back to (return-path root cause);
  - inbound traffic admitted by an existing translation, with dynamic rules alone flagged;
  - an undefined NAT list leaving the source unknown (CONDITIONAL, no return path);
  - no translation for traffic that does not cross inside to outside.
- `tests/reachability`: 67 passed. The spec 256 NAT-interface test now uses an unsupported route-map rule, since list, pool, interface and static NAT are evaluated.

## Live replay (2026-12-19)
- **Workshop CSR1KV_01 capture (IOS-XE 17.3.5, read-only):** NAT evidence parsed as "0 NAT statement(s); 0 active translation(s); roles: VirtualPortGroup0 inside, GigabitEthernet1 outside". A router-originated udp/53 analysis has no translations, as IOS behaves. Live translations await a device with NAT rules.
