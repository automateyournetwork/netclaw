# 9002 – NetClaw Edge on Arista EOS (AristaClaw)

**Status:** draft for maintainer scope review. A working lab prototype exists; see [verification](verification.md).

## Problem

NetClaw Edge runs on IOS XE and NX-OS. An operator with Arista switches gets the off-box pyATS path only: no on-switch
dashboard, fabric view or reviewed lab change. EOS already ships a container engine and a JSON API, so most of the NX-OS
profile can serve it.

## Users

- **Operator:** opens a page on the switch, signs in with their switch account and asks what the fabric is doing.
- **Approver:** the same person at privilege 15, who may also propose, approve and apply a bounded lab change.
- **Maintainer:** wants one fabric model, dashboard and change ledger, not a third copy.

## Behavior

1. `NETCLAW_EDGE_PLATFORM=eos` selects the profile. IOS XE stays the default and NX-OS is unchanged.
2. A collector on the EOS host runs a fixed list of `show` commands over the local eAPI socket and publishes one file. The
   application gets that file read-only. It holds no switch credential.
3. Chat can use an optional AI agent in its own container. It has read tools only, answers from reads it makes itself, and is the only
   container with the AI key. The key is hidden when typed, encrypted on flash and never logged or shown.
4. The dashboard, local chat, MCP reads and change ledger are the NX-OS profile's, with EOS wording.
5. A person signs in over eAPI HTTPS. Only the switch's own answer of privilege 15 makes an approver.
6. Supported changes: loopback, interface description, VLAN, VLAN-to-VNI, VRF, OSPF cost and IS-IS metric.

## Acceptance criteria

- **A1** An unconfigured feature, a failed read and a healthy adjacency are three different states. A failed read never becomes
  an empty table.
- **A2** Losing an OSPF, EVPN or VXLAN adjacency is visible within two collection intervals.
- **A3** Privilege below 15 cannot propose, approve or apply. A listed service account cannot sign in.
- **A4** A change commits in one configuration session. A failed session leaves nothing behind. A change that loses a neighbor is
  rolled back and the rollback is verified.
- **A5** No password reaches disk, the ledger or the audit log.
- **A6** `shutdown` of the EOS daemon stops the container. `no shutdown` starts it again.
- **A8** The AI key is on flash only encrypted, and appears in no log, sample, process list or prompt.
- **A9** The agent is offered its read tools and nothing else; any other tool call is refused.
- **A7** The NX-OS test suite passes unmodified.

## Out of scope

Risk members, NCFED peering from EOS, MLAG qualification, physical platforms, production change
integration and any change outside the list above.
