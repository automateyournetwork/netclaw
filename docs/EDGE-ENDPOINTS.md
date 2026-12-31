# Endpoint explorer (CatClaw)

Where is this endpoint, what did the switch actually learn, and what changed? The `Endpoint explorer` card on `/edge` (Interfaces section) answers from the Catalyst's own tables. Nothing is sent to a model.

**Reads** (plain `show`, read-only): `show mac address-table`, `show vrf`, `show ip arp [vrf X]`, `show ipv6 neighbors [vrf X]`, `show interfaces trunk`, `show etherchannel summary`, plus the port-facts and CDP/LLDP reads other cards already make. One read is shared by every viewer for 20 seconds.

**Using it.** Type an IP, a MAC in any format (`aaaa.bbbb.cccc`, `aa-bb-cc-dd-ee-ff`, `aa:bb:cc:dd:ee:ff`, or part of one), a port or a VLAN. Pick the table: joined endpoints, the MAC table, ARP or IPv6 neighbours. Click or press Enter on a row to trace it: ARP/ND, then MAC and VLAN, then the port, its mode and neighbour. `Ask` answers: what port a MAC came from, whether an IP is on an access port or behind a trunk, what moved, which addresses are unresolved, why the tables differ. `Evidence` shows moves and duplicate-IP evidence.

**What it will not say.** A trunk, bundle or neighbour link means the device was learned *through* it, not that it is plugged in there. Incomplete, static, multicast and gateway rows are labelled, never counted as learned hosts. A row that disappears is not a move. A table that could not be read is `failed` or `unsupported`, never shown as empty.

**Privacy.** The shared card route and posture hold counts only. Addresses and MACs travel only on the signed-in routes `/edge/api/endpoints`, `/trace`, `/ask`, `/moves` (no-store), and never to a model, federation or log. Moves and duplicate-IP evidence come from an in-memory history that starts when the app starts.
