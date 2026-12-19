# Spec 257: IOS and IOS-XE NAT (issue #481 milestone 5; AC62, AC63, AC64, AC67) — 2.1.34

#481 stays open.

- **FR-1 (identity):** `routing.walk` carries the packet identity hop by hop (`packet_in`, `packet_out`, ingress interface, NAT records) through an optional NAT hook. Without the hook, its behavior is unchanged.
- **FR-2 (IOS order, AC63):**
  - entering an outside interface: translate, then route. Inside source static and network static translate the destination, as does an existing translation or the reply to a translation this flow created. Outside source static translates the source.
  - leaving an outside interface after entering an inside one: route, then translate. Inside source static, network static and dynamic list rules (pool or interface overload) translate the source; outside source static translates the destination.
  - router-originated packets and packets that do not cross inside to outside are not translated.
- **FR-3 (rules):** parse `ip nat pool`, `inside source static [tcp|udp]` (including `interface` globals, `extendable` and `vrf`), `inside source static network`, `inside source list … pool|interface … [overload]` and `outside source static`. Route-map, NVI (`ip nat source`) and `inside destination` rules are kept as unsupported: an access list on that interface stays undecided, and the rule is listed as not evaluated.
- **FR-4 (aliases):** a static inside global on an outside interface's network is an address the device answers for, so upstream devices forward to it.
- **FR-5 (exemption, AC64):** a dynamic rule translates only what its list permits. A deny is recorded as an exemption, naming the entry. A dynamic translation from a private source to a private destination adds a hypothesis that an exemption may be missing.
- **FR-6 (uncertainty):** an undefined list, a list that may or may not permit, or an undefined pool leaves the source unknown. Downstream lists are then undecided and the return path is not computed (CONDITIONAL). A pool of several addresses is carried as a range.
- **FR-7 (replies, AC67):** the return path starts from the translated identity the server saw and is reverse-translated by the forward translation. If the reply cannot route to the translated address, or arrives with a different source than the client used, that is a return-path root cause naming the translating device.
- **FR-8 (output, AC62):** each hop carries `packet.in`, `packet.out` and `ingress`. `transformations` lists each translation with its path, hop, rule, kind, order, original and translated identity, certainty and evidence. Access-list checks show the identity they evaluated. The explanation lists translations.
