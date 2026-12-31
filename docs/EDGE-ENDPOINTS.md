# Endpoint explorer (CatClaw)

Where is this endpoint, what did the switch actually learn, and what changed? The `Endpoint explorer` card on `/edge` (Interfaces section) answers from the Catalyst's own tables. Nothing is sent to a model.

**Reads** (plain `show`, read-only): `show mac address-table`, `show vrf`, `show ip arp [vrf X]`, `show ipv6 neighbors [vrf X]`, `show interfaces trunk`, `show etherchannel summary`, plus the port-facts and CDP/LLDP reads other cards already make. One read is shared by every viewer for 20 seconds.

**Using it.** Type an IP, a MAC in any format (`aaaa.bbbb.cccc`, `aa-bb-cc-dd-ee-ff`, `aa:bb:cc:dd:ee:ff`, or part of one), a port or a VLAN. Pick the table: joined endpoints, the MAC table, ARP or IPv6 neighbours. Click or press Enter on a row to trace it: ARP/ND, then MAC and VLAN, then the port, its mode and neighbour. `Ask` answers: what port a MAC came from, whether an IP is on an access port or behind a trunk, what moved, which addresses are unresolved, why the tables differ. `Evidence` shows moves and duplicate-IP evidence.

**What it will not say.** A trunk, bundle or neighbour link means the device was learned *through* it, not that it is plugged in there. Incomplete, static, multicast and gateway rows are labelled, never counted as learned hosts. A row that disappears is not a move. A table that could not be read is `failed` or `unsupported`, never shown as empty.

**Privacy.** The shared card route and posture hold counts only. Addresses and MACs travel only on the signed-in routes `/edge/api/endpoints`, `/trace`, `/ask`, `/moves` (no-store), and never to a model, federation or log. Moves and duplicate-IP evidence come from an in-memory history that starts when the app starts.

## VLANs, spanning tree, error counters and route lookup (added in 2.2.9)

Signed-in routes only, same read-only rules as above:

- `/edge/api/endpoints/vlans[?vlan=N]` lists VLANs with names, member ports, SVI state and the number of learned MACs. Reads `show vlan brief` and `show ip interface brief`.
- `/edge/api/endpoints/route?ip=A&vrf=V` runs the switch's own `show ip route [vrf V] A` (or the IPv6 form) and shows its answer. The VRF must be one the switch listed. The explorer does not calculate longest-prefix matches itself.
- A trace's port facts now include non-zero interface error counters (`show interfaces counters errors`) and spanning-tree role and state (`show spanning-tree`), and each chain gets a VLAN step.

These parsers follow the documented IOS XE layouts and are covered by fixture tests. On 2026-12-31 their row counts were also checked against live read-only output from the lab switch (see the evidence file). Non-forwarding spanning-tree states and wrapped VLAN port lists have only fixture coverage.

## Chat

In the CatClaw chat, a question about where an endpoint is or what the MAC, ARP or neighbour tables say (for example "which port is aaaa.0000.0010 on?", "what moved?", "which addresses are unresolved?") is answered from the switch's own tables. The question and the answer are not sent to a model. Other messages go to the agent as before. A matching question the explorer cannot answer also goes to the agent, with the text the operator typed.


## Access control: DHCP snooping, device tracking, 802.1X / MAB (spec 9003 T14)

Signed-in route `/edge/api/endpoints/access` (optional `mac` or `port` filter) and the **Access control** button on the explorer card read, read-only:
`show ip dhcp snooping`, `show ip dhcp snooping binding`, `show device-tracking database`, `show authentication sessions`.
Each table reports its own state (ok, empty, truncated, failed, unsupported); a switch without the feature is `unsupported`, never an empty table.
Client MACs and IPs appear only on this signed-in route. The cached card carries counts and states only. Session IDs are never kept.
Port facts in a trace gain "DHCP snooping trusted port" and the number and kind of access-control sessions on that port.
Not yet checked against a live switch with clients attached (the lab has none); parsers are proven on sample output only.
