---
name: pyats-packet-capture
description: "Small packet capture on a Cisco IOS XE switch or router - see whether packets arrive on a port, leave it, or reach the CPU, and save them as a pcap. The capture has a time and packet limit and is removed from the device afterwards. Use when asked to capture traffic on a real Catalyst port or its control plane, or to prove whether traffic reaches the device. For captures inside CML or GNS3 labs use cml-packet-capture or gns3-packet-capture; to analyze an existing pcap use packet-analysis."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Packet Capture on a Device

**Get explicit approval first**: the device, the port, the reason and who may see the packets. Packets can
hold personal data and passwords, also when only the first bytes are kept.

Static mode uses the commands below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Choose the place and the filter

| Question | Setting |
|---|---|
| Does traffic arrive on or leave this port? | `interface`: one physical port, such as `Gi1/0/1` |
| Does traffic reach the CPU (routing protocols, SSH, SNMP on front ports)? | `interface`: `control-plane` |
| Only one direction? | `direction`: `in` or `out` |

- **Always filter on a busy port.** Without a filter, the packet limit is reached within milliseconds.
- The filter is one-way: `source` to `destination`, IPv4 only. For the replies, run a second capture with the
  addresses swapped.
- Port-channels and VLAN interfaces are not supported. Capture on each member port.
- On a Catalyst 9300, `control-plane` does not show traffic of the management port.

Keep `packet_bytes` at 128 unless the question needs the payload and the approval covers it.

## 2. Capture

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_packet_capture '{"device_name":"SW1","interface":"Gi1/0/1","seconds":10,"max_packets":50}'
```

With a filter:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_packet_capture '{"device_name":"SW1","interface":"Gi1/0/1","direction":"in","protocol":"tcp","source":"192.0.2.10","destination":"198.51.100.20","seconds":30}'
```

The capture is defined on the device while it runs, and is removed at the end. It writes no configuration
and no file on the device. If the call fails or times out, check with `show monitor capture` that nothing named
`MCP...` is left, and report it. Do not remove a capture with another name: it belongs to someone else.

## 3. Read the result

- `summary` has one line per packet, for the first 50. Often this already answers the question.
- **No packets is not proof that none were sent.** Check the port, direction, filter and time, and send known
  test traffic during a second capture.
- `stopped_by: packet limit` means that later traffic was not seen.
- Packets that the switch forwards in hardware can be seen on the port but never on the control plane.
- Start time is approximate. The spacing between packets is exact, unless `timestamps` says otherwise.

For more detail, give the `pcap` path to `packet-analysis`, which accepts an absolute path. It needs `tshark`.
If the pyATS MCP runs on another host, the file is on that host.

## 4. Report

State the place, filter, time, packet count, why it stopped, and what the packets show. Leave out payload.
Record it in GAIT without packet contents:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, port, filter, approval, packet count, conclusion, pcap path.","artifacts":[]}'
```

The pcap stays in a private directory until someone deletes it. Say where it is, and ask whether to delete it.

## Limits

Live-tested on a Catalyst 9300-48T with IOS XE 26.02.01. At most 60 seconds, 500 packets and 1518 bytes
per packet. Other platforms are refused, or not tested.
