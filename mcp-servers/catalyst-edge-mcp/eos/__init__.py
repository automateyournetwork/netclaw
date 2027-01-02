"""Arista EOS Edge profile. It feeds the NX-OS profile's fabric model, dashboard, chat, change ledger and peer view.

Only what differs on EOS lives here: the host collector, the JSON parser, sign-in, the change driver and the wording.
"""

PREFIX = "NETCLAW_EOS_"
SHARED = "NETCLAW_NXOS_"
# Settings of the shared code that mean the same thing on EOS. Anything else under the prefix is refused, not ignored.
KNOWN = {
    "AAA", "CA", "CERT_SHA256", "CHANGE_DEVICE", "CHAT", "DEVICE", "DIR", "HTTPS_PORT", "INTENT", "MAX_AGE", "SERVICE_USERS",
}
# Interface wording. The shared page is written for NX-OS.
WORDS = (
    ("NexusClaw", "AristaClaw"),
    ("NX-API", "eAPI"),
    ("NX-OS", "EOS"),
    ("vPC", "MLAG"),
    ("current L2RIB", "current EVPN table"),
    ("include L2RIB, SVIs, NVE", "include the EVPN table, SVIs, VXLAN"),
    ("- NVE ", "- VXLAN tunnel "),
    ("L2RIB", "The EVPN table"),
    ("HSRP and VRRP elect", "VRRP elects"),
    ("HSRP or VRRP", "VRRP"),
    ("CDP and LLDP", "LLDP"),
    ("Nexus", "Arista"),
)


def environment(env):
    """Shared settings from the EOS names. Returns a new mapping."""
    if any(k.startswith(SHARED) for k in env) or env.get("NXOS_HOST"):
        raise ValueError("Use the NETCLAW_EOS_ settings with the EOS profile")
    ours = {k[len(PREFIX) :]: v for k, v in env.items() if k.startswith(PREFIX)}
    if set(ours) - KNOWN:
        raise ValueError("Unsupported EOS setting: " + ", ".join(sorted(set(ours) - KNOWN)))
    out = dict(env)
    out.update({SHARED + k: v for k, v in ours.items()})
    out.setdefault(SHARED + "DIR", "/run/eos-edge")
    out["NXOS_HOST"] = env.get("EOS_HOST", "")
    return out


def localize(text):
    for old, new in WORDS:
        text = text.replace(old, new)
    return text


class Wording:
    """Registers the shared read tools under names and descriptions that fit EOS."""

    def __init__(self, mcp):
        self.mcp = mcp

    def tool(self, function):
        function.__doc__ = localize(function.__doc__ or "")
        return self.mcp.tool(function, name=function.__name__.replace("nexus_", "fabric_"))
