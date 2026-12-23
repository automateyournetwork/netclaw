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


def is_forbidden(command):
    return any(_FORBIDDEN.match(line) for line in str(command).splitlines())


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
