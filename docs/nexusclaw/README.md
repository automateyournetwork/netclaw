# NexusClaw

**NetClaw Edge for Cisco NX-OS · 2.2.8 · virtual lab qualification**

Start with a question the switch can answer. Where was this IP learned, in which tenant, and what would have to be true for a packet to reach it? NexusClaw connects the local MAC/IP binding to the access port or remote tunnel, the anycast gateway and the selected route. When a second leaf has granted permission, compare what it learned at the other end.

[Open a dashboard](#operate-a-leaf) · [Read a real incident](#what-happens-when-a-leaf-is-in-trouble) · [Build and install](#install-in-a-private-lab) · [Recover](#operations-and-recovery) · [Qualification](../../specs/9001-nexusclaw/verification.md) · [CatClaw comparison](../../specs/9001-nexusclaw/parity.md) · [Every card and Viz panel](../../specs/9001-nexusclaw/card-parity.md)

## What runs where

Each Nexus hosts six containers and a local NX-OS collector. One container runs the Edge dashboard, chat, Canvas, visualization and seven local MCP reads. A second runs the native Border and its incident journal. Four more are members of that Border's Risk, a group of agents with separate identities and one delegated check each.

```mermaid
flowchart TB
  U["Operator · switch AAA"] -->|Private HTTPS| A
  U -->|Private HTTPS| B
  subgraph A["Nexus leaf A"]
    SA["NX-OS and collector"] --> EA["Edge · dashboard and chat"]
    SA --> BA["Border · observation and incidents"]
    EA --> BA
    BA --> MA["NetBox · pyATS · PSIRT · CVE"]
  end
  subgraph B["Nexus leaf B"]
    SB["NX-OS and collector"] --> EB["Edge · dashboard and chat"]
    SB --> BB["Border · observation and incidents"]
    EB --> BB
    BB --> MB["NetBox · pyATS · PSIRT · CVE"]
  end
  BA <-->|Pinned peer observations| BB
  BA -->|Health inventory| G["Existing Itential Gateway"]
  BB -->|Health inventory| G
  MA -->|mTLS| P["Private provider host · APIs and Genie"]
  MB -->|mTLS| P
```

The switches form their own routing adjacencies. The agents have separate identities, channels, permissions and heartbeats. One plane can be healthy while the other has a problem. Loss of a management session alone cannot establish a forwarding outage.

The reference lab had an IOS core, two virtual Nexus 9300v switches, and two Linux nodes hosting four isolated application endpoints. Two parallel OSPF links supplied equal-cost paths between tunnel endpoints. IS-IS reached the core. A tenant eBGP handoff carried a campus route. The overlay used EVPN, two Layer 2 VNIs, one Layer 3 VNI, ingress replication and distributed anycast gateways. Both CDP and LLDP supplied neighbor evidence.

The private management host terminated browser HTTPS and carried restricted return traffic. It also held the external API credentials and the Python environment for full Genie parsing. Each device kept its own operator login, evidence, Risk identities, incident history and peer authority. There is no separate incident receiver to install.

## Operate a leaf

Open the trusted HTTPS name assigned to the leaf. Use a **switch account**. The lab used NX-API HTTPS and local NX-OS AAA. External RADIUS and TACACS+ behavior depends on the switch and the selected management transport. A successful login without a verified matching `network-admin` role gives a viewer session. Service accounts can be excluded from interactive login. There is no separate NexusClaw password.

| Path or view | First action |
|---|---|
| `/edge` | Confirm the switch identity, sample age, findings and active tenant. Use **Layout** to change order or width, hide a card, or restore the defaults. Arrow keys on the movement handle work without a mouse. |
| **Fabric map** and **Routing** | Follow the two ends of a discovered link. Compare adjacency, area, cost and MTU. Check IS-IS, tenant BGP and selected routes independently. |
| **EVPN & VXLAN**, **Tenants**, **Endpoints** | Select a VRF before searching for a reused IP. Open a binding to see the port or next hop, segment, advertised MAC/IP and matching host route. |
| **NetFlow & IPFIX**, **Packet capture**, **QoS & queues** | Confirm the on-box source and window under `/edge#traffic`. Compare decoded records with the sampled headers and DSCP distribution. Hardware queue counters require their own measurement. |
| `/viz` | Select a faceplate port or follow the traffic river at `/viz#volume`. Inspect gNMI rates, protocol mix, queue policy, spanning tree, federation, Risk heartbeats, resources and event history. Pause to inspect a sample. |
| **Operations**, **Telemetry**, **Evidence** | Check source commands, clock, CoPP, resources and last verified reads. A quiet event source can be working with no recent messages. |
| **Agents** | Verify channel state and pinning, then compare recent leaf observations. Review impact, uncertainty, next checks and each recipient's acknowledgement. |
| **Risk members** and **Security** | Verify live identity and scope, run the four checks and inspect the task receipts. |
| **Remote members** | Confirm the paired leaf and its advertised skill under `/edge#remote`. Request a read and check the responding device, timestamp and outcome. |
| **Jev decisions** | Open `/edge#jev`, check readiness and inspect the proposed disclosure before requesting advice. The six advertised decision types share the parent’s provider controls. |
| **Diagnostics** and **Chat & clients** | Measure three reads, review clocks and feature states, then check reply counts for this sign-in. A manual handover can be copied after review. No Slack message is sent. |
| `/chat` and `/chat/canvas` | Ask a local question or follow a card's **Ask** button. The handoff fills a draft. Review and send it yourself. |
| **Changes** | Inspect the current value and the proposed change. Approval and apply are separate actions. |

The lab exposed **22 dashboard views**, **86 distinct dashboard cards** and **27 Viz sections** to an approver. Of these cards, 31 have a structured source and explanation contract. Counts depend on privileges, feed configuration and inventory. Use [the complete comparison](../../specs/9001-nexusclaw/card-parity.md) to understand the coverage.

### Questions to try

- “What does this switch see in the last IPFIX and NetFlow window?”
- “What are the egress queue priorities? Can we prove there were drops?”

- “Compare the OSPF costs on both leaves. Do both paths reach the VTEP?”
- “Which gateway and VNI does 192.0.2.42 use in VRF BLUE?” Substitute a real tenant address and VRF.
- “What about its return path?” A follow-up uses the current branch and a new observation.
- “What incidents are still open? Did the parent acknowledge them?”
- “Explain the latest pyATS result.” Refresh the member first if its evidence is stale.

Local lookup is deterministic and uses no model tokens. It draws from bounded switch observations. The application explicitly identifies unverified HTTP service, host routing, ARP, packet delivery, path MTU and remote return-path claims. For delivery evidence, run an independent check from the actual source. A configured model gateway is a separate deployment choice with its own data handling requirements.

## What happens when a leaf is in trouble

During qualification one virtual switch reported **98% CPU**. Its neighbor compared the two leaves and identified a capacity problem on the far side. The existing Itential Gateway received two red reports with different sources. The application and routing probes still passed. That distinction let the operator investigate resource pressure without claiming an outage.

In **Routing**, compare the neighbor table with the per-interface counts. NX-OS may return a blank neighbor table when the last neighbor disappears. NexusClaw keeps that read incomplete. When a unique, up point-to-point interface in the intended OSPF path list explicitly reports zero neighbors, the agent identifies that link in the card, chat and local incident record. Loopbacks and interfaces outside that list do not trigger this check.

Use **Compare switches** to check recovery. The on-box Border evaluates a fresh, verified read of both switches for its incident record. Two clean observations must advance both switch timestamps. Reopening a result, repeating the same timestamps or getting a partial answer cannot clear a fault. The **Time** card distinguishes a polled NTP server (`=`) from the selected source (`*`).

1. **Observe.** Each leaf keeps a local incident record with a subject, evidence, state, impact and next read. A current agent channel and a current fabric sample have separate freshness checks.
2. **Corroborate.** A change in the peer's local summary can prompt a bounded follow-up read. A received report cannot count as an independent observation. Missing or stale data leaves uncertainty visible.
3. **Inform.** A pinned, authorized peer or parent can receive a small health summary through the existing NCFED inventory. The agent checks recipient, channel, version and revision. Acknowledgement means the recipient accepted the inventory. It says nothing about a human reading it.
4. **Recover.** The agent retries eligible reads and reconnects after a transport interruption. Clearing an observed incident takes two distinct clean samples. The same sample read twice cannot close it. Switch repair and quarantine require separate authorization.

The lab used 15-second agent heartbeats with a six-missed-heartbeat window. Regular and accelerated comparisons have separate minimum intervals of 900 and 75 seconds and rolling daily budgets of 96 and 24 attempts. Operator reads have their own limits. The paired reader rejects observations older than 150 seconds or more than 90 seconds apart. Short spikes between samples can go unseen. Correct clock drift before relying on cross-system timing.

### Open a leaf from the parent HUD

The default health inventory contains counts and bounded condition summaries. To let an operator open a switch from its parent, set `NETCLAW_NXOS_HUD_ORIGIN=https://leaf-a.example.org:9443` in that switch's private `peer.env`. Use a trusted HTTPS origin reachable from the operator's browser. Omit paths, credentials, query strings and fragments. A second leaf can use a different port. The example leaf opens at `/edge/nexus/leaf-a` and still requires its own switch session.

With this setting, the pinned parent can see the configured switch name, the observed NX-OS release when recognized, and checks for OSPF, IS-IS, IPv4 BGP, EVPN, VXLAN tunnel peers and VXLAN segments. Each uses the same sample as the health report. Unknown means the sample could not establish the state. Open the corresponding local card for the affected endpoints. The six checks omit row text, addresses, counts of individual peers and interface names. Other recipients retain their existing scope.

### Interpret the 40 checks

The parent separates **open incidents** from **checks needing review**. A healthy routing session and an active PSIRT member can coexist with a release advisory. A confirmed critical check or active critical incident turns the card red. Warnings, missing evidence and unresolved conditions prevent green. An expired report cannot establish current health.

| Checks | Evidence |
| --- | --- |
| 6 fabric | OSPF, IS-IS, IPv4 BGP, EVPN, VXLAN peers and segments |
| 16 switch | CPU, memory, sensors, modules, interfaces, counters, time, CoPP, SSH, AAA, CDP, LLDP, gateways, EVPN routes, MAC and ARP |
| 10 feeds | Both NX-API paths, NETCONF, RESTCONF, gNMI, syslog, SNMPv3, on-box software IPFIX and NetFlow v9, local log |
| 4 member heartbeats | Is the expected scoped member available? |
| 4 member results | Cisco PSIRT release candidates, NVD references with CISA KEV coverage, NetBox inventory and pyATS Genie comparisons with AEtest health results |

To include feed and specialist evidence, provision the following **new** directory under the existing private Edge data directory, on a filesystem supporting Linux ownership and the setgid bit. Set `NETCLAW_NXOS_HUD_DETAIL=1` in the same private `peer.env` before starting the peer. Keep the existing origin setting.

```sh
install -d -m 2750 -o 10001 -g 10002 "$NEXUS_HOME/data/nexus-hud"
```

The Edge process writes up to 4 KiB of typed summaries here. Only this directory is mounted into the peer, read-only. The peer checks ownership, mode, age, device and release. Missing evidence remains unknown. The dashboard never invents a temperature for a virtual switch with no reported sensor. A quiet event receiver cannot prove delivery.

Use each switch’s member actions for new checks. Opening the HUD does not call providers. An available member may have no recent result. The card uses the provider observation time when present, labels previous findings and drops results after 24 hours or earlier on loss of authority, failed reads or app restart. Cisco release matches require an applicability review. The NVD count covers records referred to by the Cisco advisories and can overlap them. Never add the two counts or treat zero references as a clean scan.

The parent labels older six-check reports as limited. A disconnected channel, expired observation or unavailable Gateway changes the badge to **Stale**. The previous evidence remains readable. A Nexus observation expires after at most 150 seconds. For older Catalyst agents whose report ages past five minutes on an otherwise connected channel, choose **Read latest report**. The HUD asks the previously verified, pinned Catalyst peer for its current inventory. It verifies the peer again and checks the version and timestamp before refreshing the page. This action never runs a switch command or a specialist check.

### Interpret security results

**NVD records retrieved** means the CVE member obtained records for Cisco's references. The member also checks the same identifiers against the [CISA Known Exploited Vulnerabilities catalog](https://github.com/cisagov/kev-data). A result such as “0 of 18 listed” applies to that dated catalog and those 18 references. It leaves platform applicability and exposure unresolved. Review the Cisco advisory, exact model, enabled features and applicable fixes before making a change.

The leaf shows listed identifiers even when NVD is missing a record. The parent sees a date and counts. If the catalog is missing or invalid, coverage is unknown. If only part of a reference list is available, the card labels the lookup incomplete. Older providers supply no KEV evidence.

The provider preserves the age of a Cisco disk cache hit across restarts. A CVE result uses the oldest observation among its inputs. Running a member again can return earlier evidence. A previous warning still needs review, and an old clean result cannot pass a current check.

### Read the two pyATS results

Run **pyATS** under **Risk members** and ask “What failed in AEtest?” The provider uses the nine existing read-only command outputs. It makes no connection to the switch. A single request gives two independent results.

| Result | What it measures |
| --- | --- |
| **AEtest** | Whether the observed OSPF neighbors are full, IS-IS adjacencies are up, EVPN sessions are established, NVE peers and VNIs are up, and CPU and memory are each at or below 90%. |
| **Parser comparison** | Whether Genie and Edge return the same values for nine readings. A diagnostic second parse can explain how a row was lost. Only the original parse determines agreement. |

The seven health sections assess the reported sample. They cannot establish the expected topology, account policy or security posture. A missing observation remains unknown. A parser disagreement still needs review if all seven sections pass. Matching CPU readings can both exceed the limit.

The paired leaf can return the seven outcomes through its existing pyATS grant. The parent card receives counts. Old providers and previous receipts can lack AEtest results. The new section appears after you update the private provider and run the check.

### Reconcile a green fabric with unresolved findings

1. Check which leaf you opened and when it last reported. The six protocol rows cover observed OSPF, IS-IS, BGP, EVPN, NVE peers and VNIs. The incident counter tracks the fabric monitor's open conditions.
2. Read **Specialist results** on Overview. Select **PSIRT and CVE** to inspect the release matches and references, or **All results** to include NetBox and the original parser comparisons. In Viz, select **Specialists**. A connected member can have an old warning or no verified assessment.
3. Compare the switch sample, the specialist observation and the agent heartbeat. For Cisco and NVD, a provider may return a cached result. For NetBox, the number of observed interfaces describes coverage. The timestamp comes from the bound switch sample.
4. Ask “Are we really green?” in local chat to review all four results on this switch. For new evidence, explicitly run the authorized checks under **Risk members**.
5. Use **Incident watch** on Overview or Agents to read the other switch’s incident count and observation time. An acknowledgement confirms delivery. A peer can report zero open incidents while its security findings still need review. For the other switch’s results, open its own **Risk members** or use an authorized read in **Remote members**.

These checks cover the selected NX-OS signals. They do not certify the complete configuration, all access controls or an absence of exploitable issues.

## Install in a private lab

These steps cover the application kit. The network operator supplies the NX-OS image and license, Docker support, working fabric, approved management services, trust anchors and private network attachment. The kit does not configure forwarding, create switch users, enable features or publish ports.

### 1. Check platform and allocate resources

Verify time on the switch, private management host and parent. On NX-OS, compare `show clock` and `show ntp peer-status`. Verify that the intended peer is selected and that the offset stays bounded over multiple polls. A configured server alone is insufficient. Use an approved time source reachable from the management VRF. The virtual lab needed a private time source because the clocks drifted again after manual correction. Preserve the event freshness window and SNMPv3 replay protection.

The tested five-node lab used CML Free with a **49,152 MiB** Hyper-V VM and two 12 GiB Nexus 9300v guests. This describes one working allocation. Allow memory for the Windows host as well. The [Cisco NX-OS Docker guide](https://www.cisco.com/c/en/us/td/docs/dcn/nx-os/nexus9000/106x/programmability/cisco-nexus-9000-series-nx-os-programmability-guide-106x/m-using-docker-with-cisco-nx-os.html) lists a 16 GB hardware requirement. Validate the exact model, release and entitlement with Cisco before using physical equipment.

Use a licensed NX-OS image from Cisco. This repository distributes neither a switch image nor a preconfigured CML VM. Check `show version`, `show system resources`, the eligible Docker data root and the filesystem holding the archives. Establish private operator access before introducing federation. Record a baseline and recovery plan for each switch.

### 2. Build from reviewed source

Use a trusted builder with Python 3.10 or newer, Git and a Docker Buildx builder that can build Linux amd64. From the source root, select the reviewed commit and a new private output path.

```sh
umask 077
SOURCE=$(git rev-parse --verify HEAD)
KIT="$HOME/nexusclaw-kit-$SOURCE"
python3 scripts/catalyst-edge/nexusclaw_kit.py \
  --source "$SOURCE" --builder default --out "$KIT"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```

Inspect `manifest.json` and verify the source, version, image IDs, sizes and file hashes. The [builder](../../scripts/catalyst-edge/nexusclaw_kit.py) stages regular files from the selected Git objects. It checks the assembled image layers. Base image tags and package resolution can change between builds. Pin the verified archive and manifest for the deployment. Keep the trusted manifest or its hash separately from the transferred bundle.

The kit contains `netclaw-edge.tar`, `nexusclaw-peer.tar`, `collector.py`, `preflight.py`, `start.sh`, two environment examples, the manifest, checksums and `provider.tar`. Extract the provider on the private management host. Keep provider code, service credentials and the full Genie environment out of member volumes.

### 3. Prepare one leaf

Transfer the verified kit through your approved private channel. On the NX-OS Linux application host, work in the kit directory with the required Docker and filesystem permissions. These paths are examples for a new installation. Choose actual, absolute, private directories and separate state for each switch.

```sh
umask 077
export NEXUS_HOME=/bootflash/nexusclaw/leaf-a
export NEXUS_SAMPLES=/dev/shm/nexusclaw/leaf-a
export NEXUS_VERSION=2.2.8
sha256sum -c SHA256SUMS
python3 preflight.py manifest.json --installed-gib 12 --cml
```

Use the actual installed memory. The `--cml` flag applies only to a virtual proof. Preflight checks architecture, Docker storage and available memory. It reserves at least 2 GiB of free memory before startup. A complete initial install needs room for the expanded layers plus 512 MiB on the Docker volume. Budget separate archive storage. For a rolling update, check one image at a time with `--edge-update` or `--peer-update` and recheck after loading each. The update check credits only matching layers with identical ancestors.

```sh
docker load -i netclaw-edge.tar
docker load -i nexusclaw-peer.tar
docker image inspect -f '{{.Id}}' netclaw-edge:2.2.8
docker image inspect -f '{{.Id}}' nexusclaw-peer:2.2.8
```

Compare the IDs with the trusted manifest. The launcher makes the same check and runs by ID. It cannot silently pull a replacement. On a **new** leaf create the following private structure. Do not overwrite a populated installation.

| Location | Required contents and ownership |
|---|---|
| `$NEXUS_HOME` | Operator-controlled directory, mode 0700. Put the reviewed `manifest.json`, `start.sh` and separate `edge.env` and `peer.env` here. Use Docker env-file syntax without shell interpolation. |
| `data/` | Writable by UID 10001. Install `tls/privkey.pem`, `tls/fullchain.pem`, the switch's `switch-ca.pem` and `intent.json`. Protect private material with mode 0600. The Edge certificate and the switch management CA serve different purposes. |
| `peer/`, `members/` | Empty, mode 0700 and owned by UID 10002 for first enrollment. Preserve them as a unit on update. Keep one unique set per installation. |
| `$NEXUS_SAMPLES` | Owned by the NX-OS account that runs the collector. No group or public write access. The containers need read and directory traversal access through the read-only mount. Keep the parent directory private on the host. Install the same `intent.json` here. |

Start with an empty JSON object for intent if no design assertions have been reviewed. Add expectations only after confirming the design. For example, an operator expecting two underlay paths and specific VNIs could use the following values.

```json
{
  "min_ecmp": 2,
  "underlay_mtu": 9216,
  "vni": ["10100", "10200", "50100"],
  "ospf": ["Eth1/1", "Eth1/2"]
}
```

The intent supplies expectations for comparison. It never configures the switch. Edit the [Edge example](../../deploy/catalyst-edge/nexus/edge.env.example) for the exact device, switch management address, public name, private CA and denied service identities. Use `NETCLAW_NXOS_AAA=nxapi` for the tested login path. SSH requires a verified `NETCLAW_NXOS_KNOWN_HOSTS` file. Keep changes disabled during initial verification. Use `NETCLAW_NXOS_FEDERATION=0` until the private peer is ready if starting with one isolated dashboard.

Run the [collector](../../mcp-servers/catalyst-edge-mcp/nxos/collector.py) as the approved read account on the switch host. It invokes a bounded list of local `vsh` queries and publishes `snapshot.json` atomically. Run once and examine the reported errors and disabled features first. Then arrange for a single supervised instance. The second invocation below stays in the foreground.

```sh
python3 collector.py "$NEXUS_SAMPLES"
python3 collector.py "$NEXUS_SAMPLES" --interval 45
```

The interval is the wait **after** collection. A complete sample can take longer than 45 seconds. The lock prevents two collectors from writing the same directory. The collector receives no configuration grant.

### Optional on-switch IPFIX, NetFlow v9 and header capture

The tested virtual switches rejected the native flow exporter commands. This lab uses the [software exporter](../../mcp-servers/catalyst-edge-mcp/nxos/fabric_export.py) bundled alongside `collector.py`. It is **off by default**. The example below uses documentation networks. Substitute only explicitly authorized front-panel interfaces and their corresponding isolated fabric prefixes. Omit management interfaces and management subnets.

Before starting the collector, verify that its existing read account can use the installed `/usr/bin/dumpcap` on the selected `phyEth` devices. Use the host's approved provisioning path to create a new `traffic` subdirectory. It must be owned by that account and have GID 10001 and mode 2750. Confirm that Edge can read it and that the peer and Risk accounts cannot. Keep the container mount read-only. Grant no additional container capabilities.

```sh
# Run once under the approved directory provisioning account.
install -d -o "$COLLECTOR_UID" -g 10001 -m 2750 "$NEXUS_SAMPLES/traffic"

# Run as the collector account, in place of the unscoped collector command.
python3 collector.py "$NEXUS_SAMPLES" --interval 45 \
  --fabric-port 1/1 --fabric-port 1/2 \
  --fabric-prefix 192.0.2.0/24 --fabric-prefix 198.51.100.0/24
```

Select one to eight unique Ethernet ports and one to twelve source networks of /16 or narrower. The selected ports alternate IPFIX and v9 by list position. Each collection samples at most 96 matching headers per port over 12 seconds. The 42-byte snapshot includes Ethernet, fixed IPv4 and eight further header bytes. The filter admits scoped TCP, UDP, ICMP echo and OSPF traffic, including the two OSPF multicast destinations. Fragments and IP options are excluded. A packet crossing multiple observed interfaces can be counted more than once.

The local writer replaces `traffic/latest.json` atomically at mode 0640. Edge validates each datagram against its window. Approvers can inspect bounded header and record detail. The peer, chat context, public reports and Gateway receive no packet captures. Do not copy the observation directory into a support bundle.

On **NetFlow & IPFIX**, check the source, end time, port state and format. Compare the header totals with **Packet capture**. A successful quiet window contributes zero. Missing or rejected input stays unavailable. Use **QoS & queues** for the configured policy, DSCP distribution and independently measured queue counters. Missing counters leave drops unknown. These samples cannot establish line rate or uniquely identify end-to-end traffic. To stop observing headers, return to the collector command without either fabric option and check that the previous window expires.

### 4. Set up management reads

The minimum local view uses the collector. To add protocol evidence, install `data/management.json` as a private regular file readable by UID 10001 only, with mode 0600. Set `NETCLAW_NXOS_MANAGEMENT=/var/lib/netclaw/management.json` in `edge.env`. The top-level `username` and `password` belong to a dedicated read-only identity. Generate this file from your secrets manager. Do not put it in the kit or source control.

| Optional JSON key | Required trust and target information |
|---|---|
| `nxapi`, `dme`, `restconf` | Each has its own object containing `host`, `ca` and optional `port` (443 by default). Use a verified switch certificate. |
| `netconf` | Supply `host`, `known_hosts` and optional `port` (830). Verify the switch host key independently first. |
| `gnmi` | Supply `host`, `ca`, optional `server_name` for the authenticated service and optional `port` (50051). |

All file paths here refer to the container. Omit unsupported readers. For an operator-only fixed read, set `NETCLAW_NXOS_NETCONF=operator` or `NETCLAW_NXOS_RESTCONF=operator`. The NETCONF check still needs the SSH target and keys. The interactive RESTCONF read uses the verified NX-API HTTPS endpoint. Confirm the reported hostname and time of the last check. An on-demand result can age without indicating a broken subscription.

For events, configure the switch under its own change record. Use a dedicated SNMPv3 authPriv identity and `data/snmpv3-users.json` as documented in [load_users](../../mcp-servers/catalyst-edge-mcp/snmpv3.py). Protect it with mode 0600. Set `SNMPTRAP_PORT` to an available unprivileged port such as 1162. The NX-OS profile defaults to loopback for event listeners, with syslog on 5514.

The reference setup used a private relay for secure syslog and the original authenticated SNMPv3 datagram. The optional [HTTPS receiver](../../mcp-servers/catalyst-edge-mcp/nxos/ingress.py) requires the exact relay source in `NETCLAW_NXOS_RELAY_PEER` and a private per-device key file in `NETCLAW_NXOS_RELAY_KEY`. A valid relay signature alone cannot authenticate a trap. Keep time synchronized. The receiver rejects replay and timestamps beyond 45 seconds. This host-side transport is site-specific. Validate a marked event at both ends and compare the engine, type and arrival time before relying on it.

For secure event forwarding, test receipt after a fresh connection as well as after initial provisioning. In the virtual lab a 30-second TLS handshake allowance expired before the client greeting. The same listener accepted a new mutual-TLS session with a 150-second allowance. Restrict the listener to the expected source, retain certificate and client identity verification and compare actual switch log timestamps with receipt times. Treat a TCP connection without an authenticated event as unverified. Maintain a reliable time source. The event verifier rejects timestamps more than 45 seconds away.

### 5. Prepare the Risk and provider

Start with the [peer example](../../deploy/catalyst-edge/nexus/peer.env.example). Choose a unique agent ASN in 64512–65534 and a unicast router ID. Set `NETCLAW_NXOS_DEVICE` to the switch name in both files. Enter the actual adjacent agent identity, its device and the parent identity. The agent ASN is independent of the EVPN control plane. Leave notifications disabled until the recipients and their grants are reviewed.

For **first enrollment only**, initialize the Border and four machine identities offline. This command requires empty `peer/` and `members/` directories.

```sh
bash "$NEXUS_HOME/start.sh" enroll
```

On the **private management host**, unpack `provider.tar` into a new private directory. Keep its relative directories intact. Use one provider process and trust set per switch. From the extracted root prepare the runtime and a separate parser environment. The example assumes `RELAY_IP` is the approved private IPv4 address visible to the members, `LEAF` is the exact switch name and `TRUST` is an unused absolute path in private storage.

```sh
umask 077
ROLE=deploy/catalyst-edge/nexus
python3.12 -m venv provider-env
python3.12 -m venv genie-env
provider-env/bin/python -m pip install cryptography -r mcp-servers/cisco-psirt-mcp/requirements.txt
genie-env/bin/python -m pip install -r "$ROLE/requirements-genie.txt"
provider-env/bin/python "$ROLE/provider_tls.py" "$TRUST" "$RELAY_IP" "$LEAF"
```

The helper issues device-specific certificates for 180 days. Plan replacement before expiry. Transfer only `ca.pem`, `member.pem` and `member.key` from each role's directory to the corresponding `members/<role>/` on that leaf. Maintain UID 10002 ownership and private modes. Keep `provider/` and its key on the management host. Never copy a member's `home/` between switches.

Supply `NETBOX_URL` and a read token in `NETBOX_TOKEN`, Cisco openVuln credentials in `CISCO_CLIENT_ID` and `CISCO_CLIENT_SECRET`, a private `CISCO_PSIRT_CACHE_DIR` and optionally `NVD_API_KEY` through a protected service environment. Set a separate loopback `NEXUS_PROVIDER_PORT` for each instance. Start and supervise the [provider](../../deploy/catalyst-edge/nexus/provider.py) with those settings.

For KEV coverage, allow the provider host to read the [public CISA catalog](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json) over HTTPS. On an explicit CVE request with Cisco references, the provider downloads the catalog without credentials or query parameters and compares the IDs locally. NVD receives CVE identifiers. Cisco receives the release. The switch needs no new internet access. Update the provider from the matching kit to get the cache timing correction and KEV support.

```sh
export NETCLAW_NXOS_DEVICE="$LEAF"
export NEXUS_PYATS_PYTHON="$PWD/genie-env/bin/python"
export NEXUS_PROVIDER_TLS="$TRUST/provider"
provider-env/bin/python "$ROLE/provider.py"
```

Route only the member's TLS connection for `NETCLAW_NXOS_RELAY_HOST` port 28182 to the correct loopback provider. Use the relay address in the server certificate. Set `NETCLAW_NXOS_MEMBERS=1` in `peer.env`. The member certificate binds the role and device. A failed provider or an absent inventory record must remain visible. Never substitute the other leaf's response.

### 6. Start, attach and verify

On the switch, with the three shell variables from step 3 still set, start the dashboard first.

```sh
bash "$NEXUS_HOME/start.sh" edge
```

The [launcher](../../deploy/catalyst-edge/nexus/start.sh) intentionally starts `nexusclaw` with `--network none`. Verify its local HTTPS service on port 8443 using the certificate's DNS name. Before continuing, connect **only** the approved private management interface to that namespace. Use a site-managed attachment with explicit return routes and no default route. Permit the selected switch services, operator HTTPS and intended peer and provider connections only. The kit does not move interfaces or install a tunnel.

For direct peering on the isolated interface, set `BGP_LISTEN_HOST=0.0.0.0` with `NETCLAW_NXOS_ISOLATED=1` in `peer.env`. The peer checks for a default route and refuses this listener if it finds one. The default loopback listener needs a private forwarding path for external peers. Keep the daemon API (8179), observation broker (8182) and member listener (1180) private to the namespace. Restrict the agent listener (1179) to the selected peer and parent. Keep certificate enforcement enabled.

```sh
bash "$NEXUS_HOME/start.sh" peer
for role in netbox pyats psirt cve; do
  bash "$NEXUS_HOME/start.sh" "$role" || break
done
docker ps --format '{{.Names}}  {{.Image}}  {{.Status}}'
```

1. Confirm the six roles, exact image IDs and private routes. Edge runs as 10001. The Border and members run as 10002 and share the Edge network namespace. No role needs privileged mode or a Docker socket.
2. Verify the public HTTPS name and trusted chain from the management LAN. Route each origin to its own leaf and preserve the origin and cookies. Sign in with a switch account and verify the observed device, time, interfaces, management feeds and local [MCP reads](../../mcp-servers/catalyst-edge-mcp/README.md).
3. Repeat with separate credentials, names, directories, certificates and agent IDs on the other device. Check that both sessions can coexist and signing out of one leaves the other active.
4. Use existing NCFED administration to check each remote identity and certificate fingerprint out of band, consent to that exact peer and grant only `nexus-fabric/observe` for the intended direction. The two leaves need reciprocal observation grants. The parent must be individually authorized. A routing adjacency never confers consent.
5. Once approved, enable `NETCLAW_NXOS_FEDERATION=1` on Edge and `NETCLAW_NXOS_INCIDENTS=1` on the Border. Apply environment changes by recreating the affected roles with preserved state under the replacement procedure below. Verify a current comparison, all four specialist receipts and the parent’s current version and revision on its authenticated channel. A cached prior receipt is insufficient.
6. Keep `NETCLAW_NXOS_CLIENTS=0` unless separate client enrollment and installation identity checks are in place. The browser was the primary qualified client.

### 7. Verify remote members and advisory scope

Grant observation and individual specialist reads independently in each required direction. Match the remote identity, local device scope, exact skill and live inventory before submission. A peer can be connected while a particular request is denied. A NetBox response with no matching object is a valid read. A differing parser count requires a closer look at command coverage and parser output. CVE and PSIRT matches require product review.

The existing parent can advertise Jev readiness and six advisory skills for evidence, changes, triage, specialists, diagnostics and answers. Review the bounded disclosure and provider controls before submitting a paid request. Keep packet details, configurations and credentials local. A readiness response does not verify a decision. No score authorizes a switch write. Log out and confirm the next session cannot retrieve the previous replies.

## Review a change

Enable this path only for an explicitly authorized device. Set `NETCLAW_NXOS_CHANGE_DEVICE` to the exact `NETCLAW_NXOS_DEVICE` and select the approved `NETCLAW_EDGE_MODE`. Permission to read a switch, receive an incident or run a member task confers no configuration authority.

The [resource planner](../../mcp-servers/catalyst-edge-mcp/nxos/resources.py) supports create, read, update and removal for bounded resources. It handles a loopback, an interface description, a VLAN, a VLAN-to-VNI mapping, a VRF, an OSPF cost or an IS-IS metric. Each has its own allowed values, dependency checks and rollback. The application cannot apply arbitrary CLI from chat.

1. Use **Changes** with a named switch administrator. Select one object. Inspect the live state, proposed difference, routing checks and rollback. Resolve any unexpected dependencies first.
2. Review the exact proposal and hash. The 15-minute lifetime starts at proposal creation. Production also requires a separate approver and the configured change-record check. The lab authorization covered a specific unused loopback.
3. The named approver must explicitly apply it and reauthenticate. The application reads the object and guards again. Changed state or an expired plan requires a new review.
4. Inspect the audit result and independently verify the object and affected paths. A confirmed edit that regresses a routing guard may be reverted only if the exact owned change is still present. An ambiguous result or failed verification blocks subsequent changes. Use **Reconcile** to read again. A later observation cannot establish the outcome of an earlier ambiguous send.

## Operations and recovery

**After a cold CML start**, check the saved configuration and the Docker data root separately. In the [two-leaf run](../../specs/9001-nexusclaw/verification.md#live-parent-verification-on-december-31) the volatile store was empty even though both switches had restored their configurations. Keep the verified kit, protected identity and state backups outside the lab. Restore one leaf at a time, then confirm the six roles, collector, private HTTPS path and fresh parent receipt before moving to the other.

| What you see | What to check next |
|---|---|
| Login succeeds as viewer | Check the role reported for the same switch username. Verify the configured AAA method and management certificate. |
| An endpoint appears on both leaves | Check the VRF, local port, remote MAC/IP route and tunnel next hop. Two views of one endpoint are expected. |
| A peer is up but the comparison is unknown | Verify directional grants, device identity, certificate, time, required source commands and snapshot skew. Check the agent channel separately from BGP EVPN. |
| The dashboard looks old | Check the leaf and sample age. Use Refresh for the latest stored sample and Diagnostics for read timings. A fresh HTTP response can contain a prior observation. Look at the traffic window and Border clocks separately. |
| The event view is quiet | Check for a new authenticated receipt since worker start. Inspect the local NX-OS log separately. Preserve event signing and SNMPv3 engine checks when repairing the path. |
| A traffic chart is empty | Verify the opt-in port and prefix allowlist, collector ownership, capture utility, window age and port state. A quiet port can coexist with active neighbors. |
| The sign-in page works but Chat is missing features | In an authenticated session open Chat and Canvas. Check that `/chat/ext.js` and `/edge/nexus/chat.js` return JavaScript with no-store. Verify the complete image against the manifest, including the two shared JavaScript helpers alongside `chat_app.py`. |
| A parent receipt is pending | Compare the recipient, active channel, inventory version, revision and age at the parent. The peer receives incident counts. The parent also receives the assessment, which can change its revision independently. Allow the current update to arrive. A pending receipt does not establish an outage. |
| A specialist is unavailable | Check its role, local hub connection, grant, client certificate, provider reachability and upstream authorization. Keep the error distinct from a successful empty lookup. |
| A Cisco advisory matches | Verify the exact platform, release, affected features and mitigations with Cisco. A release candidate match alone cannot establish exposure. |
| An event is quiet | Check listener status, last delivery, relay source and switch export. Test a marked event under change control. |
| The virtual host is busy | Check CPU, free memory, storage and collection duration. Stagger expensive reads and avoid simultaneous replacements. Confirm independent forwarding before declaring an outage. |

### Upgrade or roll back one leaf

Use the complete verified package. The two shared helpers `chat_ext.js` and `chat_wake.js` live outside `nxos/`. The lab's incremental replacement initially missed those siblings even though both were present in the kit. A working dashboard and an HTTP 200 on the Chat page did not detect that mistake. Sign in, ask an endpoint question and open the same result in Canvas. Check the browser for failed script requests and verify that the active leaf and user are correct before moving on.

During a maintenance window, check each stopped container's exit code and database integrity before copying state. The first 2.2.8 lab build ran the Python specialist as PID 1 and could time out on Docker's normal stop signal. The corrected member handles both SIGTERM and SIGINT. For the earlier build only, Docker API 1.42 in the lab supported `docker stop --signal SIGINT -t 35 nexus-pyats`. That intentional interrupt returned 130. Use the verified name of the selected role, verify it has stopped and review its state. An unexpected exit or code 137 requires investigation. The updated member returned zero on ordinary stop.

- Capture identity fingerprints, role grants, verified image IDs, service status, configuration hashes, incident receipts, current routing and a host probe. Resolve any pending change. Keep the last trusted version and its private, consistent backups available.
- Stop the members and Border before replacing the network namespace. Quiesce Edge while taking a consistent copy of its state. Retain the prior containers stopped and preserve `data/`, `peer/`, `members/` and collector settings together. Never run duplicate agents with the same identity.
- Run preflight, verify the new archives, start the new Edge privately and verify HTTPS before switching the private attachment. Start the Border and members, confirm the same identity pins, then repeat the baseline. Check that the other leaf and parent have current receipts before moving to the second switch.
- If a check fails, isolate the replacement and preserve its audit and uncertainty records. Restore the previous verified images, matching state and private connection on that leaf. Recheck routing, identity, HTTPS and both agent directions. Keep the change open for unresolved differences. Never replay an ambiguous operation.
- Volatile samples and Docker storage can be lost on reboot. Retain trusted images and protected persistent state outside volatile storage. The lab did not qualify restart after a switch reload, physical Nexus hardware, external AAA servers, native client enrollment or production change integration.

## Reproduce the checks

Follow the [builder walkthrough](../../specs/9001-nexusclaw/quickstart.md) and the [measured results](../../specs/9001-nexusclaw/verification.md). Qualification used 40 reciprocal observations, 60 direct network checks, 100 ordinary questions and a separate set of 100 offline fault and uncertainty cases. The probes and graders live under [tests](../../tests/nexus_edge/). They are excluded from the application images. Store real captures, keys and responses privately.

The [CatClaw comparison](../../specs/9001-nexusclaw/parity.md) distinguishes native NX-OS equivalents, missing platform data and unqualified workflows. An unused protocol can be absent by design. For example, a distributed anycast gateway can be healthy with neither HSRP nor VRRP configured.
