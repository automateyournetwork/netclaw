"""MIB / trap catalog for the Catalyst 9300 Edge Border (spec 9000).

`MIBS` lists the modules worth knowing (name, root OID, meaning, feature). `TRAPS` maps a notification OID to a friendly name,
severity (syslog scale 0..7) and meaning. `decode_trap(oid)` returns the match or None: an unknown OID stays raw.

Matching is exact first, then by a notification-prefix for modules whose individual notification numbers are not listed here
(`exact` is False for those, so the UI never over-claims).  Verified against fixtures only: the OIDs follow the published MIB
modules (RFC 4273, RFC 4750, RFC 4444, RFC 1493/4188, Cisco MIBs) but have not been seen from a live switch.
"""
from __future__ import annotations
import threading
import time
from collections import deque

# (name, root OID, what it means, feature)
MIBS = [
    ("IF-MIB", "1.3.6.1.2.1.31", "interface table and linkUp/linkDown", "interfaces"),
    ("BGP4-MIB", "1.3.6.1.2.1.15", "BGP peers; established / backward-transition traps (RFC 4273)", "bgp"),
    ("OSPF-MIB", "1.3.6.1.2.1.14", "OSPF areas, interfaces, neighbours", "ospf"),
    ("OSPF-TRAP-MIB", "1.3.6.1.2.1.14.16", "OSPF neighbour/interface state and error traps", "ospf"),
    ("ISIS-MIB", "1.3.6.1.2.1.138", "IS-IS adjacencies and LSDB events (RFC 4444)", "isis"),
    ("CISCO-EIGRP-MIB", "1.3.6.1.4.1.9.9.449", "EIGRP neighbours, stuck-in-active, auth failure", "eigrp"),
    ("LLDP-MIB", "1.0.8802.1.1.2", "LLDP neighbours; lldpRemTablesChange", "lldp"),
    ("CISCO-CDP-MIB", "1.3.6.1.4.1.9.9.23", "CDP neighbour cache", "cdp"),
    ("BRIDGE-MIB", "1.3.6.1.2.1.17", "STP newRoot / topologyChange (RFC 4188)", "stp"),
    ("CISCO-STP-EXTENSIONS-MIB", "1.3.6.1.4.1.9.9.82", "root/loop guard inconsistencies", "stp"),
    ("CISCO-ENVMON-MIB", "1.3.6.1.4.1.9.9.13", "temperature, voltage, fan, redundant supply state", "environment"),
    ("ENTITY-SENSOR-MIB", "1.3.6.1.2.1.99", "standard sensor readings", "environment"),
    ("CISCO-ENTITY-SENSOR-MIB", "1.3.6.1.4.1.9.9.91", "sensor values and threshold notification", "environment"),
    ("CISCO-ENTITY-FRU-CONTROL-MIB", "1.3.6.1.4.1.9.9.117", "PSU / fan tray / module FRU status", "environment"),
    ("CISCO-FLASH-MIB", "1.3.6.1.4.1.9.9.10", "flash devices, partitions, file operations", "flash"),
    ("CISCO-PROCESS-MIB", "1.3.6.1.4.1.9.9.109", "CPU utilisation and threshold traps", "cpu"),
    ("CISCO-MEMORY-POOL-MIB", "1.3.6.1.4.1.9.9.48", "memory pools and low-memory notification", "memory"),
    ("CISCO-CONFIG-MAN-MIB", "1.3.6.1.4.1.9.9.43", "config change notification (who/where/when)", "config"),
]

# exact notification OIDs: oid -> (name, severity, meaning, mib)
TRAPS = {
    "1.3.6.1.6.3.1.1.5.1": ("coldStart", 4, "device restarted (cold start)", "SNMPv2-MIB"),
    "1.3.6.1.6.3.1.1.5.2": ("warmStart", 5, "agent re-initialised (warm start)", "SNMPv2-MIB"),
    "1.3.6.1.6.3.1.1.5.3": ("linkDown", 3, "an interface went down", "IF-MIB"),
    "1.3.6.1.6.3.1.1.5.4": ("linkUp", 5, "an interface came up", "IF-MIB"),
    "1.3.6.1.6.3.1.1.5.5": ("authenticationFailure", 4, "SNMP authentication failure", "SNMPv2-MIB"),
    "1.3.6.1.2.1.15.0.1": ("bgpEstablishedNotification", 5, "a BGP session reached Established", "BGP4-MIB"),
    "1.3.6.1.2.1.15.0.2": ("bgpBackwardTransNotification", 3, "a BGP session left Established", "BGP4-MIB"),
    "1.3.6.1.2.1.14.16.2.1": ("ospfVirtIfStateChange", 4, "OSPF virtual interface state changed", "OSPF-TRAP-MIB"),
    "1.3.6.1.2.1.14.16.2.2": ("ospfNbrStateChange", 4, "an OSPF neighbour changed state", "OSPF-TRAP-MIB"),
    "1.3.6.1.2.1.14.16.2.4": ("ospfIfConfigError", 3, "OSPF interface configuration mismatch with a neighbour", "OSPF-TRAP-MIB"),
    "1.3.6.1.2.1.14.16.2.6": ("ospfIfAuthFailure", 3, "OSPF packet failed authentication", "OSPF-TRAP-MIB"),
    "1.3.6.1.2.1.14.16.2.8": ("ospfIfRxBadPacket", 4, "OSPF bad packet received", "OSPF-TRAP-MIB"),
    "1.3.6.1.2.1.14.16.2.14": ("ospfLsdbOverflow", 3, "OSPF LSDB overflow", "OSPF-TRAP-MIB"),
    "1.3.6.1.2.1.14.16.2.16": ("ospfIfStateChange", 4, "an OSPF interface changed state", "OSPF-TRAP-MIB"),
    "1.3.6.1.2.1.138.0.1": ("isisDatabaseOverload", 3, "IS-IS database overload", "ISIS-MIB"),
    "1.3.6.1.2.1.138.0.10": ("isisAuthenticationFailure", 3, "IS-IS PDU failed authentication", "ISIS-MIB"),
    "1.3.6.1.2.1.138.0.13": ("isisRejectedAdjacency", 4, "an IS-IS adjacency was rejected", "ISIS-MIB"),
    "1.3.6.1.2.1.138.0.17": ("isisAdjacencyChange", 4, "an IS-IS adjacency changed state", "ISIS-MIB"),
    "1.0.8802.1.1.2.0.0.1": ("lldpRemTablesChange", 6, "the LLDP neighbour table changed", "LLDP-MIB"),
    "1.3.6.1.2.1.17.0.1": ("newRoot", 4, "this bridge became the spanning-tree root", "BRIDGE-MIB"),
    "1.3.6.1.2.1.17.0.2": ("topologyChange", 4, "spanning-tree topology change", "BRIDGE-MIB"),
    "1.3.6.1.4.1.9.9.82.2.0.1": ("stpxInconsistencyUpdate", 3, "STP port inconsistency (type/PVID)", "CISCO-STP-EXTENSIONS-MIB"),
    "1.3.6.1.4.1.9.9.82.2.0.2": ("stpxRootInconsistencyUpdate", 3, "root guard blocked a port", "CISCO-STP-EXTENSIONS-MIB"),
    "1.3.6.1.4.1.9.9.82.2.0.3": ("stpxLoopInconsistencyUpdate", 3, "loop guard blocked a port", "CISCO-STP-EXTENSIONS-MIB"),
    "1.3.6.1.4.1.9.9.13.3.0.1": ("ciscoEnvMonShutdownNotification", 1, "environmental monitor is shutting the device down", "CISCO-ENVMON-MIB"),
    "1.3.6.1.4.1.9.9.13.3.0.2": ("ciscoEnvMonVoltageNotification", 3, "voltage outside its threshold", "CISCO-ENVMON-MIB"),
    "1.3.6.1.4.1.9.9.13.3.0.3": ("ciscoEnvMonTemperatureNotification", 3, "temperature outside its threshold", "CISCO-ENVMON-MIB"),
    "1.3.6.1.4.1.9.9.13.3.0.4": ("ciscoEnvMonFanNotification", 3, "a fan failed", "CISCO-ENVMON-MIB"),
    "1.3.6.1.4.1.9.9.13.3.0.5": ("ciscoEnvMonRedundantSupplyNotification", 3, "redundant power supply failed", "CISCO-ENVMON-MIB"),
    "1.3.6.1.4.1.9.9.91.2.0.1": ("entSensorThresholdNotification", 3, "a sensor crossed its threshold", "CISCO-ENTITY-SENSOR-MIB"),
    "1.3.6.1.4.1.9.9.117.2.0.1": ("cefcModuleStatusChange", 4, "a module changed status", "CISCO-ENTITY-FRU-CONTROL-MIB"),
    "1.3.6.1.4.1.9.9.117.2.0.2": ("cefcPowerStatusChange", 3, "a power supply changed status", "CISCO-ENTITY-FRU-CONTROL-MIB"),
    "1.3.6.1.4.1.9.9.117.2.0.3": ("cefcFRUInserted", 5, "a FRU (PSU/fan/module) was inserted", "CISCO-ENTITY-FRU-CONTROL-MIB"),
    "1.3.6.1.4.1.9.9.117.2.0.4": ("cefcFRURemoved", 4, "a FRU (PSU/fan/module) was removed", "CISCO-ENTITY-FRU-CONTROL-MIB"),
    "1.3.6.1.4.1.9.9.117.2.0.6": ("cefcFanTrayStatusChange", 3, "a fan tray changed status", "CISCO-ENTITY-FRU-CONTROL-MIB"),
    "1.3.6.1.4.1.9.9.109.2.0.1": ("cpmCPURisingThreshold", 4, "CPU utilisation rose above its threshold", "CISCO-PROCESS-MIB"),
    "1.3.6.1.4.1.9.9.109.2.0.2": ("cpmCPUFallingThreshold", 5, "CPU utilisation fell below its threshold", "CISCO-PROCESS-MIB"),
    "1.3.6.1.4.1.9.9.43.2.0.1": ("ciscoConfigManEvent", 5, "the configuration changed (see ccmHistoryEvent varbinds)", "CISCO-CONFIG-MAN-MIB"),
}

# notification-prefix fallbacks (individual numbers not catalogued): prefix -> (label, severity, meaning, mib)
PREFIXES = [
    ("1.3.6.1.4.1.9.9.449.0", ("ciscoEigrpNotification", 4, "an EIGRP notification (neighbour, stuck-in-active or auth)", "CISCO-EIGRP-MIB")),
    ("1.3.6.1.4.1.9.9.23.2", ("ciscoCdpNotification", 5, "a CDP notification", "CISCO-CDP-MIB")),
    ("1.3.6.1.4.1.9.9.10.1.3.0", ("ciscoFlashNotification", 4, "a flash file operation or device event", "CISCO-FLASH-MIB")),
    ("1.3.6.1.4.1.9.9.48.2.0", ("ciscoMemoryPoolNotification", 4, "memory pool event (low memory)", "CISCO-MEMORY-POOL-MIB")),
    ("1.3.6.1.2.1.14.16.2", ("ospfTrap", 4, "an OSPF notification", "OSPF-TRAP-MIB")),
    ("1.3.6.1.2.1.138.0", ("isisNotification", 4, "an IS-IS notification", "ISIS-MIB")),
    ("1.3.6.1.4.1.9.9.117.2.0", ("cefcNotification", 4, "a FRU control notification", "CISCO-ENTITY-FRU-CONTROL-MIB")),
    ("1.3.6.1.4.1.9.9.13.3.0", ("ciscoEnvMonNotification", 3, "an environmental monitor notification", "CISCO-ENVMON-MIB")),
]


def _feature(mib):
    return next((m[3] for m in MIBS if m[0] == mib), "snmp")


def decode_trap(oid):
    """-> {'name','severity','meaning','mib','feature','exact'} or None for an unknown OID (caller keeps it raw)."""
    oid = (oid or "").strip().lstrip(".")
    if oid in TRAPS:
        name, sev, meaning, mib = TRAPS[oid]
        return {"name": name, "severity": sev, "meaning": meaning, "mib": mib, "feature": _feature(mib), "exact": True, "oid": oid}
    for pre, (name, sev, meaning, mib) in PREFIXES:
        if oid.startswith(pre + "."):
            return {"name": f"{name} ({oid.rsplit('.', 1)[-1]})", "severity": sev, "meaning": meaning, "mib": mib,
                    "feature": _feature(mib), "exact": False, "oid": oid}
    return None


_RECENT: deque = deque(maxlen=50)
_LOCK = threading.Lock()


def remember(oid, decoded, source_ip, at=None):
    with _LOCK:
        _RECENT.append({"at": at or time.time(), "oid": oid, "source": source_ip,
                        "name": decoded["name"] if decoded else None, "mib": decoded["mib"] if decoded else None,
                        "severity": decoded["severity"] if decoded else None})


def recent(n=20):
    with _LOCK:
        return list(_RECENT)[-n:][::-1]


def reset_recent():
    with _LOCK:
        _RECENT.clear()
