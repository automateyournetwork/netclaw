"""Mode gate, privilege mapping, protected targets and the forbidden-command guard (FR-011, FR-017, FR-026, constitution I/III)."""
from __future__ import annotations
import re

READ_ONLY, APPROVER, REFUSED = "read-only", "approver", "refused"

_FORBIDDEN = re.compile(
    r"^\s*(reload\b|write\s+(erase|memory\s+erase)|erase\s+(startup|nvram|flash|bootflash)|format\b|"
    r"delete\s+/force|boot\s+system|license\s+smart\s+deregister|factory-reset)", re.I)
_PROTECTED = re.compile(
    r"(^\s*(no\s+)?(iox|app-hosting|aaa\b|username\b|enable\s+(secret|password)|tacacs|radius|ip\s+http|netconf-yang|restconf|line\s+vty|crypto\s+key)"
    r"|interface\s+GigabitEthernet0/0\b|Mgmt-vrf|ip\s+route\s+vrf\s+Mgmt|guestshell)", re.I | re.M)
_SHOW_OK = re.compile(r"^\s*show\s+[\w\-\./:\s]+?(\s*\|\s*(include|exclude|section|begin|count|include\s+-i)\s+[^|;&`$]+)?\s*$", re.I)


class PolicyError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def role_for_privilege(level):
    """Clarified mapping: 15 approver, 1-14 read-only, 0 refused."""
    if level is None or level < 1:
        return REFUSED
    return APPROVER if level >= 15 else READ_ONLY


# The ONE delete the Border may run: its own capture export, by exact name (nc- plus 8 hex digits). Any other delete /force stays forbidden.
_CAPTURE_FILE_DELETE = re.compile(r"^delete /force flash:nc-[0-9a-f]{8}\.pcap$")


def is_forbidden(command):
    return any(_FORBIDDEN.match(line) and not _CAPTURE_FILE_DELETE.match(line.strip()) for line in str(command).splitlines())


def is_protected(text):
    return bool(_PROTECTED.search(str(text)))


def check_show(command):
    """Allow only plain show commands, optionally filtered; never chained or redirected."""
    if is_forbidden(command):
        raise PolicyError("forbidden", "This command is not permitted.")
    if not _SHOW_OK.match(command) or any(c in command for c in ";&`$>\n\r"):
        raise PolicyError("not_allowed", "Only read-only show commands are allowed.")
    return command.strip()


def writes_allowed(mode, cr_hook=None):
    """FR-026: lab mode permits writes; production fails closed until a CR hook approves."""
    if mode == "lab":
        return True
    if mode == "production" and cr_hook is not None:
        return bool(cr_hook())
    return False


def require_write(role, mode, cr_hook=None):
    if role != APPROVER:
        raise PolicyError("privilege", "Your device privilege does not allow changes.")
    if not writes_allowed(mode, cr_hook):
        raise PolicyError("mode", "Writes are disabled in this mode until a change request is approved.")


# ---- QoS card (spec 9000 T106): the read-only show commands the collector issues; all pass check_show as well.
QOS_SHOW = ("show policy-map interface", "show class-map", "show policy-map", "show mls qos", "show interfaces status",
            "show platform hardware fed switch active qos queue stats interface")
_IFNAME = re.compile(r"^[A-Za-z][A-Za-z\-]*\d+(/\d+){0,3}(\.\d+)?$")


def qos_show(command):
    """True only for the QoS read-only commands above, with a sane interface name and no pipes or chaining."""
    c = " ".join(str(command).split())
    if is_forbidden(c) or any(ch in c for ch in ";&`$>|\n\r"):
        return False
    for base in QOS_SHOW:
        if c == base:
            return True
        if c.startswith(base + " "):
            return bool(_IFNAME.match(c[len(base) + 1:]))
    return False


# ---- packet capture (T100): the ONLY lines a 'capture' change may run on the switch ----
_CAPTURE_CLI = re.compile(
    r"^(monitor capture nc[0-9a-f]{8} (buffer size \d{1,2} circular|interface [\w/\.\-]+ both|match ipv4 protocol [\w]+ [\w\./ ]+"
    r"|limit duration \d{1,2} packets \d{1,5}|start|export (?:location )?flash:nc-[0-9a-f]{8}\.pcap))$")


def check_capture_cli(lines):
    """A capture proposal may only carry the exact EPC lines capture.build_cli produces; anything else is refused."""
    for l in lines:
        if not _CAPTURE_CLI.match(str(l).strip()) or is_forbidden(l):
            raise PolicyError("forbidden", "Only packet-capture commands are allowed in a capture change.")
    return list(lines)


# ---- network diagnostics (spec 9000, diag.py): ping / traceroute are NOT show commands, so they have their OWN allow-list ----
# check_show is deliberately NOT widened. Only the exact lines diag.build_ping / build_trace produce pass; no pipes, no
# chaining, no extended (interactive) forms, and every number is bounded here as well as in the builder.
_DIAG_VRF = r"(?:vrf [A-Za-z0-9_-]{1,32} )?"
_DIAG_TARGET = r"(?:ipv6 )?(?!-)[A-Za-z0-9.:-]{1,253}"
_DIAG_CLI = re.compile(
    r"^(?:ping " + _DIAG_VRF + _DIAG_TARGET + r" repeat (?:[1-9]|1\d|20) size (?:3[6-9]|[4-9]\d|[1-9]\d\d|1[0-4]\d\d|1500) timeout [1-3]"
    r"|traceroute " + _DIAG_VRF + _DIAG_TARGET + r" numeric timeout [1-3] ttl 1 (?:[1-9]|[12]\d|30))$")


def check_diag(command):
    """Allow only the bounded one-line ping / traceroute the diagnostics builder emits; never chained, piped or interactive."""
    c = str(command)
    if is_forbidden(c) or is_protected(c) or any(ch in c for ch in ";&`$>|\n\r\t") or not _DIAG_CLI.match(c):
        raise PolicyError("not_allowed", "Only bounded ping and traceroute commands are allowed here.")
    return c


# ---- TDR cable test (disruptive: the link can drop for several seconds), only ever run from an approved 'tdr' change ----
_TDR_IF = r"(?:GigabitEthernet|TenGigabitEthernet|TwoGigabitEthernet|TwoFiveGigabitEthernet|FiveGigabitEthernet)\d+(?:/\d+){2,3}"
_TDR_CLI = re.compile(r"^(?:test|show) cable-diagnostics tdr interface " + _TDR_IF + r"$")


def check_tdr_cli(lines):
    """A tdr change may only carry the exact test / show cable-diagnostics lines for one physical port; anything else is refused."""
    for l in lines:
        if not _TDR_CLI.match(str(l).strip()) or is_forbidden(l):
            raise PolicyError("forbidden", "Only TDR cable-diagnostics commands are allowed in a tdr change.")
    return list(lines)


# ---- latency test (Episode 22): ONE fixed interface, ONE fixed command list; nothing free-form, never touches startup-config ----
LATENCY_IF = "Loopback210"
LATENCY_CLI_ALLOWED = (
    "configure terminal", f"interface {LATENCY_IF}", "description catclaw-latency-test", "shutdown", "no shutdown", "exit", "end",
    f"no interface {LATENCY_IF}", f"show running-config interface {LATENCY_IF}", "do show processes cpu | include CPU utilization",
)


def check_latency_cli(lines):
    """A latency change may only carry commands from the fixed list above; anything else (any other interface, write, copy, free text) is refused."""
    for l in lines:
        if str(l).strip() not in LATENCY_CLI_ALLOWED or is_forbidden(l):
            raise PolicyError("forbidden", "Only the fixed latency-test commands on Loopback210 are allowed in a latency change.")
    return list(lines)
