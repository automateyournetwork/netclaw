# NetClaw member: pyats (pyATS)

Answers questions about live devices in the lab testbed, reached over SSH with pyATS and Genie parsers. Reached only through the Border's delegate tool on cluster `NetClaw`,
with `member` set to `pyats`.

## Read capabilities (use these)

| Capability | What the member does with it |
|---|---|
| `pyats-asa-firewall` | Cisco ASA firewall operations via pyATS — VPN sessions, failover state, interfaces, routing, service policies, resource usage, AnyConnect monitoring. |
| `pyats-dynamic-test` | Generate and execute deterministic pyATS aetest validation scripts - interface state, OSPF neighbors, BGP paths, ping matrices, and custom compliance tests. |
| `pyats-f5-ltm` | F5 BIG-IP LTM/GTM operations via pyATS iControl REST — virtual servers, pools, nodes, monitors, profiles, iRules, persistence, GTM wide IPs, DNS, data groups. |
| `pyats-f5-platform` | F5 BIG-IP platform operations via pyATS iControl REST — system, networking, HA/CM, auth, analytics, security, APM, live-update, ADC certs, file management. |
| `pyats-health-check` | Comprehensive cross-platform network device health monitoring - CPU, memory, interfaces, hardware, NTP, logging, environment, and uptime analysis. |
| `pyats-junos-interfaces` | JunOS interface operations via pyATS — physical/logical interfaces, LACP, CoS, LLDP, ARP, BFD, IPv6 neighbors, traffic monitoring, optics diagnostics. |
| `pyats-junos-routing` | JunOS routing operations via pyATS — OSPF/OSPFv3, BGP, route table, MPLS/LDP/RSVP, TED, PFE, ping, traceroute across Juniper devices. |
| `pyats-junos-system` | JunOS system operations via pyATS — chassis health, hardware inventory, system info, NTP, SNMP, files/logs, firewall counters, DDoS protection, services accounting. |
| `pyats-linux-network` | Linux host network operations via pyATS — interface configuration, routing tables, network connections, and multi-table route inspection across fleet hosts. |
| `pyats-linux-system` | Linux host system operations via pyATS — process monitoring, filesystem inspection, Docker container stats, package/tool verification across fleet hosts. |
| `pyats-linux-vmware` | VMware ESXi host operations via pyATS — VM inventory, snapshot management, hypervisor inspection across ESXi hosts in the testbed. |
| `pyats-network` | Network device automation via pyATS - run show commands, ping, apply config, learn config/logging, list devices, run Linux commands on Cisco IOS-XE/NX-OS devices. |
| `pyats-parallel-ops` | Fleet-wide parallel device operations: concurrent health checks, config audits, routing snapshots, severity-sorted reporting, and failure-isolated multi-device automation. |
| `pyats-routing` | CCIE-level routing protocol analysis for Cisco IOS/IOS-XE/NX-OS devices - OSPF, BGP, EIGRP, IS-IS, static routes, RIB/FIB verification, redistribution audit, and convergence validation. |
| `pyats-security` | Network security audit - ACLs, AAA, control plane policing, management plane hardening, encryption, port security, and CIS benchmark checks. |
| `pyats-topology` | Network topology discovery via CDP/LLDP neighbors, ARP tables, routing peers, and interface mapping to build complete network maps. |
| `pyats-troubleshoot` | Systematic network troubleshooting - connectivity, routing, interface, protocol, and performance issues using structured OSI-layer and divide-and-conquer methodology, via direct CLI/pyATS access. |

## Write capabilities (never use)

The Border refuses these with `denied` until an approval step exists. Do not delegate them,
and do not rephrase a change as a read to get past the refusal.

- `pyats-config-mgmt`
