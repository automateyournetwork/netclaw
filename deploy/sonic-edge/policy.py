"""Read-only command policy for the SONiC EdgeCore edge agent.

The collector and the HTTP tools share this allow list. Anything that is not an
exact match is refused. Write verbs stay refused in this release, including when
an operator sets lab mode: a later change can add an approval path, and until
then the switch is observe-only.
"""
from __future__ import annotations

# Keys are the snapshot field names. Values are the argv passed to the SONiC CLI.
READ_COMMANDS = {
    "version": ("show", "version"),
    "platform": ("show", "platform", "summary"),
    "interfaces": ("show", "interfaces", "status"),
    "bgp": ("show", "ip", "bgp", "summary"),
}

# STATE_DB keys the collector may read. No other Redis command is issued.
READ_REDIS = (
    ("STATE_DB", 6, "DEVICE_METADATA|localhost"),
)

WRITE_MARKERS = (
    "config ",
    "configure",
    "reload",
    "reboot",
    "shutdown",
    "sonic-clear",
    "write erase",
    "factory",
    "rm -",
    "docker ",
    "systemctl",
)


def command_key(argv):
    """Return the snapshot key if argv is an allowed read, else None."""
    wanted = tuple(argv)
    for key, allowed in READ_COMMANDS.items():
        if wanted == allowed:
            return key
    return None


def allow_read(argv):
    return command_key(argv) is not None


def looks_like_write(text):
    lowered = " ".join(str(text).lower().split())
    return any(marker in lowered for marker in WRITE_MARKERS)


def refuse_write(reason="writes are disabled: this edge agent is read-only"):
    return {"ok": False, "error": reason, "mode": "read-only"}
