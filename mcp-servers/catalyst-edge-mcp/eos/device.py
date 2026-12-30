"""eAPI over HTTPS as the person at the keyboard: sign-in and the change driver. Nothing here stores a password."""

import re
import secrets

from auth import AuthError
from auth_backends import _clean_credentials, make_checker
from nxos.access import endpoint
from nxos.management import Denied, NoData, basic, https

from .collector import COMMANDS
from .parse import parse_one
from .resources import refuse

USER = r"[A-Za-z0-9_.@-]{1,64}"
GUARD = ("vrf", "interface", "ip", "address", "router", "peer", "vni")


def run(cfg, commands, text=False):
    """Fixed or server-compiled commands only. `enable` is never sent: it would hide the person's own level."""
    body = {
        "jsonrpc": "2.0",
        "method": "runCmds",
        "id": 1,
        "params": {"version": 1, "cmds": commands, "format": "text" if text else "json"},
    }
    reply = https(cfg, "nxapi", "/command-api", body, basic(cfg))
    result = reply.get("result")
    if "error" in reply or not isinstance(result, list) or len(result) != len(commands):
        raise NoData
    return result


def level(cfg):
    """The switch's own answer for this login. A successful password alone never means approver."""
    name, privilege = run(cfg, ["show hostname", "show privilege"])
    if not name.get("hostname") or (cfg["device"] and name["hostname"].casefold() != cfg["device"].casefold()):
        raise AuthError("device_unreachable", "The switch identity does not match.")
    return 15 if privilege.get("privilegeLevel") == 15 else 1


def settings(env, user, password):
    return dict(nxapi=endpoint(env), username=user, password=password, device=env.get("NETCLAW_NXOS_DEVICE", ""))


def checker(env):
    host = env.get("NXOS_HOST", "")
    blocked = {u.casefold() for u in env.get("NETCLAW_NXOS_SERVICE_USERS", "").replace(",", " ").split()}
    if env.get("NETCLAW_NXOS_AAA", "eapi") != "eapi":
        raise AuthError("misconfigured", "EOS sign-in uses eAPI.")

    def eapi(user, password):
        try:
            return level(settings(env, user, password))
        except Denied:
            return None
        except AuthError:
            raise
        except Exception as exc:
            raise AuthError("device_unreachable", "Cannot verify the switch account over eAPI HTTPS.") from exc

    check = make_checker(env, host, lambda: eapi)

    def viewer(user, password):
        if not _clean_credentials(user, password) or not re.fullmatch(USER, user) or user.casefold() in blocked:
            return None
        found = check(user, password)
        return found if found and found >= 1 else None

    return viewer


class Switch:
    """Ephemeral operator connection. Only a server-compiled plan reaches configure()."""

    def __init__(self, env, user, password):
        if not _clean_credentials(user, password) or not re.fullmatch(USER, user):
            refuse("credentials", "Re-enter your switch password.")
        self.cfg = settings(env, user, password)
        if level(self.cfg) != 15:
            refuse("privilege", "Current switch authority does not permit configuration.")

    def show(self, command):
        return run(self.cfg, [command], text=True)[0]["output"]

    def configure(self, commands):
        """One configuration session: all lines commit together, or none do."""
        name = "edge-" + secrets.token_hex(6)
        try:
            run(self.cfg, ["configure session " + name, *commands, "commit"])
            return True
        except NoData:
            try:
                run(self.cfg, [f"configure session {name} abort"])
            except (NoData, OSError):
                pass  # already completed or never opened: the caller re-reads the switch either way
            return False

    def guards(self, keys):
        """Established neighbors only, never counters, uptime or prefix counts.

        The VNI list is left out: on EOS mapping a VLAN adds a row to it, so every valid VNI change would look like harm.
        """
        out = {}
        for key in keys:
            if key == "vni":
                continue
            reply = run(self.cfg, [COMMANDS[key]])[0]
            rows = parse_one(key, reply)
            out[key] = sorted(
                "|".join(str(r.get(k, "")) for k in GUARD)
                for r in rows
                if r["state"].lower() in ("full", "up", "established")
            )
        return out
