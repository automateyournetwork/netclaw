# Research

- **IOS behaviors encoded:**
  - the implicit deny at the end of a list;
  - an applied undefined or empty list permits all traffic;
  - outbound lists do not filter router-originated traffic;
  - on inside-to-outside traffic, inbound lists on the inside interface run before NAT, and outbound lists on the outside interface run after it (and the reverse for outside-to-inside).
  Because NAT is not evaluated yet, lists on NAT-role interfaces with NAT rules stay undecided instead of guessing which identity they see.
- **Three-valued matching.** A request rarely fixes every field: the client port is usually unknown, and a port range or network endpoint may be partly covered. Treating "unknown" as "no match" would turn a possible deny into a false ALLOWED. Treating it as "match" would invent blocks. The evaluator carries unknown through, and decides only when the possible matches agree with the certain one.
- **Return traffic.** IOS access lists are stateless. The reply is evaluated as its own packet with ACK set, so `established` entries permit it. A forward path that is allowed while its return is denied is a BLOCKED communication with a return-path root cause.
- **Live evidence (2026-12-19).** The DevNet always-on IOS XE sandbox (17.15.4c) was used read-only with Cisco's published shared credentials, kept in a 0600 file outside the repository. It has two lists, `MGMT` and `meraki-fqdn-dns`, both defined with no entries and applied nowhere. This showed the empty-list rule was missing (it would have applied the implicit deny), and it was added with a test. No reachable device that may be configured has an applied list, so live deny decisions remain to be qualified (for example on a reservable DevNet Catalyst 8000v when the owner reserves one).
