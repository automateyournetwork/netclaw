# Research: endpoint explorer

Written after the first implementation, from what the build actually found.

- **Data sources.** IOS XE show commands for the MAC table, ARP, IPv6 neighbours and VRFs, read through the same bounded read path the other Edge cards use. Live lab read: 26 MAC rows, 7 then 5 ARP rows, empty IPv6 neighbours (reported as empty, not unsupported).
- **Decision: join key.** MAC plus VLAN for layer 2, IP plus VRF for layer 3. Joining on MAC or IP alone is wrong with repeated MACs across VLANs or the same IP in two VRFs; both have tests.
- **Decision: moves.** Require a second sample with the same MAC and VLAN on another port. Disappearance and cross-VLAN differences are not moves.
- **Decision: privacy.** The existing card route is cached and shared with the posture view, so it carries counts only. Rows come from four separate guarded routes (`/edge/api/endpoints`, `/trace`, `/ask`, `/moves`).
- **Timing.** About 68 s cold over the lab VPN console (17 sequential reads). On the box: 3.3 s cold, 0.3 s warm.
- **Lab limit.** The lab switch has no other endpoints, so DHCP snooping, device tracking and 802.1X could not be exercised with real rows.
- **Federation side finding.** A parent HUD showed a 71-minute-old Catalyst card because the Border only pushed its inventory at connect. The 90 s loop (FR-9) fixes that. A federated read was also refused because the tool had no read classification; fixed with an operator override on two tools, outside this spec's code.
