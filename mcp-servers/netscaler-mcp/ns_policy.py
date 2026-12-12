"""Operation classification for the NetScaler NITRO catalogue (spec 218).

The upstream `netscaler/netscaler-mcp-server` image exposes `execute_tool`, which
runs ANY of its 5,781 catalogue entries: `<resource>_get`, `<resource>_stat_get`,
`<resource>_add`, `<resource>_update`, `<resource>_delete` and twelve `ns_*`
service tools (save, clear, reboot, failover, ...). The upstream has no
read-only mode, so this module is NetClaw's enforcement point. It is pure,
stdlib-only and deny-by-default: a name that does not match a known read or
write shape is DENIED, never guessed.

Classes
-------
read         GET / stat operations that are safe to run with the read-only
             NITRO account (allowed by default).
write        add / update / delete and the few reversible ns_* service tools.
             Refused unless NETSCALER_ALLOW_WRITES=true AND the change gates
             (human approval, approved ServiceNow CR, primary node, baseline,
             verify, GAIT) all pass. Never reachable through netscaler_get.
denied       Never executed through NetClaw, whatever the configuration:
             reboot, clear config, forced failover/sync, system user / command
             policy / key management, raw file and running-config download,
             packet traces and appliance-originated probes (ping, traceroute).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

READ = "read"
WRITE = "write"
DENIED = "denied"

TOOL_NAME = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*\Z")
MAX_TOOL_NAME = 96

# ns_* service tools from the upstream catalogue, classified one by one.
SERVICE_READS = frozenset({"ns_get_features", "ns_get_modes"})
SERVICE_WRITES = frozenset({"ns_save_config", "ns_enable_features", "ns_disable_features",
                            "ns_enable_modes", "ns_disable_modes"})
SERVICE_DENIED = frozenset({"ns_reboot", "ns_clear_config", "ns_force_ha_failover",
                            "ns_force_ha_sync"})
# Upstream defect: `ns_stat_get` starts with `ns_`, so the upstream dispatches it
# to its service handler, which answers "Unknown ns_* service tool". Use
# system_stat_get / systemcpu_stat_get / systemmemory_stat_get instead.
UPSTREAM_BROKEN = {"ns_stat_get": "Upstream routes ns_stat_get to its ns_* service handler and fails. "
                                  "Use system_stat_get, systemcpu_stat_get or systemmemory_stat_get."}

# Reads that return secrets, raw files or whole configurations, or that make the
# appliance originate traffic. Denied even though they are GETs.
SENSITIVE_READ_RESOURCES = frozenset({
    # raw file content (keys, certificates, CRLs, DH params, location DBs ...)
    "systemfile", "sslkeyfile", "sslcertfile", "sslcrlfile", "ssldhfile", "locationfile",
    "dnsdsfile", "policypatsetfile", "apispecfile",
    # whole configurations (embed encrypted secrets)
    "nsrunningconfig", "nssavedconfig", "gslbrunningconfig", "nsconfigview",
    # key material and credentials
    "nsencryptionkey", "nshmackey", "sslrsakey", "sslecdsakey", "sslwrapkey", "sslfipskey",
    "sslhsmkey", "sslhpkekey", "cloudcredential", "azurekeyvault", "authenticationazurekeyvault",
    "dnskey",
    # packet capture and appliance-originated probes (GET performs an action)
    "nstrace", "ping", "ping6", "traceroute", "traceroute6",
})
# system* configuration (users, groups, command policies, KEK, SSH keys, backups,
# sessions) is denied; only the system statistics endpoints are reads.
SYSTEM_STAT_READS = frozenset({"system", "systembw", "systemcpu", "systemmemory"})
# Writes that would escalate privilege or tamper with the audit path, denied even
# with writes enabled.
DENIED_WRITE_PREFIXES = ("system", "audit", "nspartition", "nsfeature", "nsmode", "ns_",
                         "snmp", "ntp", "nsip", "route", "vlan", "interface", "hanode",
                         "hasync", "hafailover", "reboot", "shutdown", "nsconfig")


@dataclass(frozen=True)
class Access:
    kind: str           # READ | WRITE | DENIED
    resource: str       # NITRO resource ("" for ns_* service tools)
    action: str         # get | add | update | delete | service
    endpoint: str       # config | stat | service
    reason: str


def _parse(tool_name: str) -> tuple[str, str, str] | None:
    head, _, action = tool_name.rpartition("_")
    if not head or action not in ("get", "add", "update", "delete"):
        return None
    if head.endswith("_stat"):
        return head[:-5], action, "stat"
    return head, action, "config"


def classify(tool_name: object) -> Access:
    """Classify one upstream catalogue name. Anything unrecognised is DENIED."""
    if not isinstance(tool_name, str) or len(tool_name) > MAX_TOOL_NAME or not TOOL_NAME.match(tool_name):
        return Access(DENIED, "", "", "", "tool_name must be a lower-case NITRO catalogue name")
    if tool_name in UPSTREAM_BROKEN:
        return Access(DENIED, "ns", "get", "stat", UPSTREAM_BROKEN[tool_name])
    if tool_name in SERVICE_READS:
        return Access(READ, "", "service", "service", "read-only ns_* service tool")
    if tool_name in SERVICE_DENIED:
        return Access(DENIED, "", "service", "service",
                      "reboot, clear config and forced HA failover/sync are never run through NetClaw")
    if tool_name in SERVICE_WRITES:
        return Access(WRITE, "", "service", "service", "configuration-changing ns_* service tool")
    if tool_name.startswith("ns_"):
        return Access(DENIED, "", "service", "service", "unknown ns_* service tool")
    parsed = _parse(tool_name)
    if parsed is None:
        return Access(DENIED, "", "", "", "not a <resource>_{get,add,update,delete} catalogue name")
    resource, action, endpoint = parsed
    if action == "get":
        if resource in SENSITIVE_READ_RESOURCES:
            return Access(DENIED, resource, action, endpoint,
                          "returns secrets, raw files or whole configurations, or makes the appliance send traffic")
        if resource.startswith("system") and not (endpoint == "stat" and resource in SYSTEM_STAT_READS):
            return Access(DENIED, resource, action, endpoint,
                          "system users, groups, command policies, keys, backups and sessions are not read through NetClaw")
        return Access(READ, resource, action, endpoint, "NITRO GET")
    if endpoint == "stat":
        return Access(DENIED, resource, action, endpoint, "statistics endpoints are read-only")
    if resource.startswith(DENIED_WRITE_PREFIXES):
        return Access(DENIED, resource, action, endpoint,
                      "system, audit, partition, feature/mode, management-network and HA changes are never run through NetClaw")
    return Access(WRITE, resource, action, endpoint, f"NITRO {action}")


# Values are interpolated by the upstream into a NITRO URL WITHOUT encoding
# (`config/<resource>/<name>?attrs=..&filter=..&args=..`). Characters that would
# start a new query parameter, a path segment or a fragment are refused.
READ_ARG_KEYS = ("name", "attrs", "filter_expr", "args")
SAFE_VALUE = re.compile(r"[A-Za-z0-9 _.,:@=+\-*()\[\]]*\Z")
MAX_VALUE = 200


class PolicyError(ValueError):
    """A request that NetClaw refuses before anything is sent upstream."""


def read_arguments(name: str = "", attrs: str = "", filter_expr: str = "", args: str = "") -> dict:
    values = {"name": name, "attrs": attrs, "filter_expr": filter_expr, "args": args}
    out = {}
    for key in READ_ARG_KEYS:
        value = values[key]
        if value is None:
            continue
        if not isinstance(value, str):
            raise PolicyError(f"{key} must be a string")
        value = value.strip()
        if len(value) > MAX_VALUE or not SAFE_VALUE.match(value):
            raise PolicyError(f"{key} contains characters NetClaw does not forward "
                              "(no ? & # / % \\ or quotes; at most 200 characters)")
        if value:
            out[key] = value
    return out


MAX_WRITE_KEYS = 64
WRITE_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")


def write_arguments(arguments: object) -> dict:
    """Bounded, flat payload for a gated write. Values are scalars or short lists."""
    if not isinstance(arguments, dict) or not arguments or len(arguments) > MAX_WRITE_KEYS:
        raise PolicyError("arguments must be a non-empty object with at most 64 keys")
    out = {}
    for key, value in arguments.items():
        if not isinstance(key, str) or not WRITE_KEY.match(key):
            raise PolicyError("argument names must be lower-case NITRO attribute names")
        if isinstance(value, bool) or value is None:
            raise PolicyError(f"{key}: use the NITRO string/number form, not a boolean or null")
        if isinstance(value, (int, float)):
            out[key] = value
        elif isinstance(value, str):
            if len(value) > 1024 or any(c in value for c in "\r\n\0"):
                raise PolicyError(f"{key}: value too long or multi-line")
            out[key] = value
        elif isinstance(value, list) and len(value) <= 32 and all(isinstance(v, str) and len(v) <= 256 for v in value):
            out[key] = value
        else:
            raise PolicyError(f"{key}: unsupported value type")
    return out


# Reads that remain useful on an HA secondary (to diagnose the pair itself).
HA_DIAGNOSTIC_RESOURCES = frozenset({
    "hanode", "hanode_routemonitor_binding", "hanode_binding", "hasync", "hafiles",
    "nsversion", "nshostname", "nshardware", "nslicense", "system", "systemcpu",
    "systemmemory", "systembw", "interface", "nsip",
})


def ha_diagnostic(access: Access) -> bool:
    return access.kind == READ and (access.resource in HA_DIAGNOSTIC_RESOURCES
                                    or access.resource.startswith("hanode"))
