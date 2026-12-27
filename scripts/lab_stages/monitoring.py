"""Monitoring stage (order 10): point the PARENT SWITCH at the Border (the CatClaw) for syslog, SNMPv3 traps, NETCONF/RESTCONF/gNMI.

Target: the Border's link address 172.31.254.2 on VLAN 3999 (override C9K_MONITOR_TARGET). The Border listens on 0.0.0.0, syslog on
SYSLOG_PORT (the base phase uses 5514: C9K_SYSLOG_PORT), SNMP on SNMPTRAP_PORT 162 (v3 authPriv only; the managed policy rejects v2c, so
this stage never configures a v2c community). The base phase (catalyst_edge.py manifest) already sends syslog to the Border's management
address (10.10.20.182, Mgmt-vrf); this stage ADDS the Vlan3999 path and does not remove that one (see report: duplicates are an owner call).
SNMPv3 secrets only from C9K_SNMPV3_AUTH_PASSWORD / C9K_SNMPV3_PRIV_PASSWORD (8+ chars, no spaces); absent => SNMP is skipped and said so.
NTP only when C9K_NTP_SERVER is set. Rollback never removes netconf/restconf/lldp/cdp/ntp (the base phase and NetClaw depend on them).
Trap keywords not confirmed on IOS XE 26.02 are best-effort: a switch rejection is reported as a warning, never assumed accepted.
"""
import re

NAME = "monitoring"
CORE_TRAPS = ["snmp linkdown linkup", "bgp", "ospf", "config", "envmon"]          # expected on IOS XE; a rejection fails the stage
BEST_TRAPS = ["isis", "eigrp", "stpx", "entity", "flash", "cpu threshold", "lldp", "cdp"]   # UNCONFIRMED keywords on 26.02: best-effort
HOST = re.compile(r"^[A-Za-z0-9.\-]{1,253}$")


def _ok_secret(v):
    return bool(v) and len(v) >= 8 and not any(c.isspace() for c in v)


def build(env):
    tgt = env.get("C9K_MONITOR_TARGET", "172.31.254.2")
    port = env.get("C9K_SYSLOG_PORT", "5514")
    snmp_port = env.get("C9K_SNMP_TRAP_PORT", "162")
    user = env.get("C9K_SNMPV3_USER", "netclaw")
    for label, v in (("C9K_MONITOR_TARGET", tgt), ("C9K_SYSLOG_PORT", port), ("C9K_SNMP_TRAP_PORT", snmp_port), ("C9K_SNMPV3_USER", user)):
        if not HOST.match(v):
            raise ValueError(f"{label} has an unusable value")
    esc = re.escape(tgt)
    notes = []
    config = [
        f"logging host {tgt} transport udp port {port}", "logging trap informational",
        "logging source-interface Vlan3999", "logging origin-id hostname",
        "lldp run", "cdp run",
        "netconf-yang", "netconf-yang feature candidate-datastore",
        "ip http secure-server", "restconf",
    ]
    best = ["gnxi"]
    checks = [
        ("show running-config | include ^logging host", rf"logging host {esc}\b.*\b{port}\b", "syslog host is the Border on the configured port"),
        ("show logging | include Trap logging", r"level informational", "syslog trap level informational"),
        ("show running-config | include ^logging source-interface", r"logging source-interface Vlan3999", "syslog sourced from Vlan3999"),
        ("show running-config | include ^logging origin-id", r"logging origin-id hostname", "syslog origin-id is the hostname"),
        ("show lldp", r"Tx state|Rx state|Status:\s*ACTIVE", "LLDP running"),
        ("show cdp", r"Sending CDP packets", "CDP running"),
        ("show running-config | include ^netconf-yang", r"netconf-yang feature candidate-datastore", "NETCONF candidate datastore enabled"),
        ("show running-config | include ^netconf-yang$", r"^netconf-yang\s*$", "NETCONF-YANG enabled"),
        ("show running-config | include ^ip http secure-server", r"ip http secure-server", "HTTPS server on (RESTCONF transport)"),
        ("show running-config | include ^restconf", r"^restconf", "RESTCONF enabled"),
    ]
    soft = [("show running-config | include ^gnxi", r"^gnxi", "gNMI (gnxi) dial-in configured (best-effort: base phase reported 'not provisioned')")]
    rollback = [f"no logging host {tgt} transport udp port {port}", "no logging source-interface Vlan3999", "no logging origin-id"]
    rb_checks = [("show running-config | include ^logging host", rf"logging host {esc}\b", "Border syslog host removed"),
                 ("show running-config | include ^logging source-interface", r"Vlan3999", "syslog source-interface removed")]
    # SNMP: rollback lines are always present (removal needs no secret)
    rollback = ([f"no snmp-server host {tgt} traps version 3 priv {user} udp-port {snmp_port}", "no snmp-server trap-source Vlan3999"]
                + [f"no snmp-server enable traps {t}" for t in CORE_TRAPS + BEST_TRAPS]
                + [f"no snmp-server user {user} NETCLAW-V3 v3", "no snmp-server group NETCLAW-V3 v3 priv"] + rollback)
    rb_checks += [("show snmp host", esc, "SNMP trap host removed"), ("show snmp user", rf"User name: {re.escape(user)}\b", "SNMPv3 user removed")]
    a, p = env.get("C9K_SNMPV3_AUTH_PASSWORD", ""), env.get("C9K_SNMPV3_PRIV_PASSWORD", "")
    if _ok_secret(a) and _ok_secret(p):
        config += ["snmp-server group NETCLAW-V3 v3 priv",
                   f"snmp-server user {user} NETCLAW-V3 v3 auth sha256 <C9K_SNMPV3_AUTH_PASSWORD> priv aes 128 <C9K_SNMPV3_PRIV_PASSWORD>",
                   f"snmp-server trap-source Vlan3999"]
        config += [f"snmp-server enable traps {t}" for t in CORE_TRAPS]
        config += [f"snmp-server host {tgt} traps version 3 priv {user} udp-port {snmp_port}"]
        best += [f"snmp-server enable traps {t}" for t in BEST_TRAPS]
        checks += [("show snmp host", rf"Notification host: {esc}\s+udp-port: {snmp_port}\b", "SNMP trap host is the Border (v3 priv)"),
                   ("show snmp user", rf"User name: {re.escape(user)}\b", "SNMPv3 user exists"),
                   ("show snmp host", r"security model: v3 priv", "traps use SNMPv3 authPriv")]
        checks += [(f"show running-config | include ^snmp-server enable traps {t.split()[0]}", rf"snmp-server enable traps {re.escape(t.split()[0])}",
                    f"trap family '{t}' accepted") for t in CORE_TRAPS]
        soft += [(f"show running-config | include ^snmp-server enable traps {t.split()[0]}", rf"snmp-server enable traps {re.escape(t.split()[0])}",
                  f"trap family '{t}' accepted (best-effort keyword)") for t in BEST_TRAPS]
    else:
        notes.append("SNMP skipped: set C9K_SNMPV3_AUTH_PASSWORD and C9K_SNMPV3_PRIV_PASSWORD (8+ chars, no spaces) in the private env; "
                     "SNMPv2c is never configured")
    ntp = env.get("C9K_NTP_SERVER", "").strip()
    if ntp:
        if not HOST.match(ntp):
            raise ValueError("C9K_NTP_SERVER has an unusable value")
        config.append(f"ntp server {ntp}")
        checks.append(("show running-config | include ^ntp server", rf"ntp server {re.escape(ntp)}\b", "NTP server configured"))
        rollback.append(f"no ntp server {ntp}")
        rb_checks.append(("show running-config | include ^ntp server", rf"ntp server {re.escape(ntp)}\b", "NTP server removed"))
    else:
        notes.append("NTP skipped: C9K_NTP_SERVER is not set (the owner chooses the server)")
    return {"name": NAME, "order": 10, "wait": 10, "config": config, "best_effort": best, "checks": checks, "soft_checks": soft,
            "rollback": rollback, "rollback_checks": rb_checks, "needs": [], "notes": notes,
            "audit": ["show running-config | include ^logging", "show running-config | include ^snmp-server|^netconf|^restconf|^gnxi|^ntp|^lldp|^cdp"]}


STAGE = build({})
