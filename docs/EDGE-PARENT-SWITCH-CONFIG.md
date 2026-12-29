# The parent switch: reference configuration and things to try

Status: **under development** (spec 9000, NetClaw 2.2 candidate). Tested on a Catalyst 9300 (C9300-48T), IOS XE 26.02.01, the DevNet
always-on sandbox, in **lab mode**. Nothing here is a production recommendation.

The file [`deploy/catalyst-edge/parent-switch-reference.cfg`](../deploy/catalyst-edge/parent-switch-reference.cfg) is the whole
parent-switch configuration the Edge Border needs, section by section, each with a commented **REMOVE** block. It is generated from the
installer's own manifest (`python3 scripts/catalyst-edge/catalyst_edge_refconfig.py`), and a test fails if the two ever differ, so what you paste is
what the installer applies. Placeholders only: no passwords, no real site addresses.

Paste it section by section, or let `scripts/catalyst_edge_rebuild.py` do it. Nothing in it needs a reload, and NetClaw never issues
`reload`, `write erase` or `format`.

## What each section gives the Border

| Section | Switch feature | What lights up in `/edge` |
|---|---|---|
| iox, app, link | Application Hosting, AppGig trunk, VLAN 3999 private /29 | the Border container card, everything below |
| scp, vtp | image delivery, VLAN creation prerequisite | install only |
| logging | syslog to the Border | feeds, events, the Timeline |
| ntp | the Border's **time bridge** answers SNTP on the private link | Time and NTP card, correct log times |
| cdp | CDP neighbours | CDP card, viz neighbours |
| netflow | Flexible NetFlow v9 to the Border collector | NetFlow card, talkers, DSCP mix, viz panel |
| qos | observe-only `NC-OBSERVE` policy (counts EF, AF, default; takes no action) | Quality of service card, queue statistics |
| frr (optional) | a second app: an FRR router on the same /29 | BGP, OSPF and IS-IS neighbours to watch |
| snmpv3 (optional) | SNMPv3 authPriv traps | trap feed (SNMPv2c is rejected by the sandbox policy) |

Things the platform refuses, learned the hard way: SNMPv2c, HTTP/TFTP image copy, and the management VRF or `Gi0/0` as a flow-exporter
destination or source (use the private link, as the file does).

## Things to try (all read-only unless marked)

1. **Watch a counter move.** `show policy-map interface AppGigabitEthernet1/0/1`, then open the QoS card: the same class counters.
2. **Break a link on purpose in your own lab** (`shutdown` a spare port, then `no shutdown`): the Timeline shows an episode with the
   interface going down, any routing change and the recovery, and the Why? drawer explains the verdict. *(Changes config: only on a lab.)*
3. **See NetFlow arrive.** `show flow exporter NC-EXPORTER statistics` (packets sent) against the NetFlow card (flows per minute).
4. **Skew the clock and fix it.** `show ntp associations`, then compare with the Time and NTP card and its time-bridge block.
5. **Change a DSCP match.** Add `match dscp cs3` to a copy of the class map and watch which class takes the packets. *(Config.)*
6. **Propose the same change through NetClaw instead**: use the change workflow (propose, approve, apply, verify, rollback) and read the
   audit trail. This is the safe way to do 2 and 5.
7. **Ask the chat** (`/chat`): "What changed in the last hour?", "Where does the switch get its time?", "Is anything wrong at layer 2?"
8. **Turn a feature off** with its REMOVE block, watch the card say so honestly ("CDP is not running"), then put it back.

## Honest limits

- Optics and PoE cards say "none" on a switch without transceivers or PoE loads. That is the right answer, not a fault.
- The time bridge is accurate to about one second (HTTPS `Date` headers). It is for sane logs and certificates, not for anything that
  needs sub-second time. If your switch can reach real NTP, use that instead.
- Baselines and trends say "learning" for the first day.
- Queue counters on 26.02 are bytes, not packets; the card labels them so.
- After a reload the sandbox may reset the switch configuration. That is the sandbox, not NetClaw, but it means *survives a reload* is
  not claimed.

See also: [EDGE-HOST-NETWORKING.md](EDGE-HOST-NETWORKING.md) (DNS and proxy), [EDGE-MEMBERS.md](EDGE-MEMBERS.md) (members and memory).
