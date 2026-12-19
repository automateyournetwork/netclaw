# Research

- **Order of operations.** Cisco's NAT order of operations puts inside-to-outside NAT before the crypto map check. A selector written for the original private addresses does not match a translated packet, which then leaves unencrypted: the classic missing NAT exemption. The engine checks the selector with the identity after NAT, and again with the identity before it, to name this case precisely.
- **Remote prefixes without remote access.** A site-to-site VPN states what it carries: the destination side of selector permits (policy-based), or the routes pointed into the tunnel (route-based). Both are inferences, labelled as such. The remote network itself is never inspected, so the VPN device is the last verified hop.
- **A tunnel is not proof.** IKE/IPsec state shows only that the peers negotiated. The remote network may still not route or permit the traffic, so a flow into a VPN is never ALLOWED on tunnel state.
- **Key material.** IOS keeps pre-shared keys in `crypto isakmp key`, keyrings and IKEv2 profiles. Collecting only `crypto map` and `crypto ipsec` sections avoids reading them at all, which is stronger than redacting after the fact (redaction remains as a second layer).
- **Live (2026-12-19), read-only:**
  - The workshop CSR1000v (17.3.5) and the DevNet sandbox (17.15.4c) both accept the new section filter. Neither has crypto configuration, and no key material appears in the evidence.
  - The sandbox refuses `show crypto session brief` with "Line has invalid autocommand". This exposed that a refused command was being read as "no sessions"; it is now "not collected" (state `unknown`), with a test using that output.
  - Site-to-site behavior is qualified on fixtures written in real IOS syntax.
