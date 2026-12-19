# Spec 259: IOS and IOS-XE site-to-site IPsec (issue #481 milestone 7; AC65, AC68-AC76) — 2.1.36

#481 stays open.

- **FR-1 (collection):**
  - The configuration section adds `^crypto map|^crypto ipsec`. Keyrings, `crypto isakmp`, `crypto ikev2` and PKI are never collected. Redaction still applies.
  - `show crypto session brief` (already allowlisted) is collected.
  - A refused command (`invalid autocommand`, `% Invalid`) means "not collected", never "no sessions".
- **FR-2 (parse):**
  - Crypto map entries: map, sequence, kind, peers, `match address`, dynamic.
  - Crypto maps applied to interfaces.
  - Protected tunnels: source, destination, mode, profile, VRF, tunnel VRF and address. A tunnel counts only if it uses `tunnel mode ipsec` or `tunnel protection`.
  - Session state codes.
- **FR-3 (inventory: AC68, AC69, AC70, AC73, AC74):** every VPN on every device in scope is listed in `result.vpn`:
  - kind, interface, VRF and peers;
  - remote prefixes: selector permit destinations for crypto maps; for tunnels, routes whose egress or next hop is the tunnel;
  - state: from sessions and interface state, `unknown` if not collected;
  - per-field classification.
- **FR-4 (correlation, AC72, AC71):** for each forward path, at a hop whose egress carries a VPN, the flow's identity after NAT is matched against the selectors in sequence order. A match, or a route-based tunnel, records a `remote-destination` relation with route, selector, NAT kinds, state and classification. A source inside exactly one VPN's remote prefixes enters at that VPN's device and interface (`remote-source`); several are a clarification.
- **FR-5 (AC65):** if the untranslated identity matches a selector but the translated one does not, the path is blocked with a NAT-related selector mismatch root cause and exemption remediation. If the destination is in a VPN's remote prefixes but matches no selector, it is blocked as sent unencrypted.
- **FR-6 (AC75, AC76):** an encrypted flow ends at the VPN device as the last verified hop. A route to a tunnel interface does not make the remote host "attached" (decision `vpn`, INDETERMINATE). Every VPN on a path adds the limitation that an established tunnel is not proof of delivery. A non-established state adds a negotiation hypothesis.
