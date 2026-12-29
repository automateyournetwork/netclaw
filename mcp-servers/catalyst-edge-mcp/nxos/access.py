"""NX-OS AAA. No dashboard password database or credential fallback."""

import os
import re
import stat
from auth import AuthError
from auth_backends import make_checker, _clean_credentials


def private_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        meta = os.fstat(fd)
        if (
            not stat.S_ISREG(meta.st_mode)
            or meta.st_mode & 0o077
            or meta.st_uid not in (os.geteuid(), 0)
            or meta.st_size > 8192
        ):
            raise PermissionError("Expected a private file")
        return f.read(8192)


def endpoint(env):
    host = env.get("NXOS_HOST")
    if not host:
        raise AuthError("misconfigured", "NX-OS AAA requires a target switch.")
    return {
        "host": host,
        "port": int(env.get("NETCLAW_NXOS_HTTPS_PORT", "443")),
        "ca": env.get("NETCLAW_NXOS_CA"),
        "sha256": env.get("NETCLAW_NXOS_CERT_SHA256", ""),
    }


def level_from_switch(reply, user):
    """Never infer admin authority from successful authentication or the username."""
    if not isinstance(reply, str):
        return 1
    accounts = re.findall(r"(?mi)^\s*user:\s*(\S+)\s*$", reply)
    roles = re.findall(r"(?mi)^\s*roles:\s*([^\r\n]+)", reply)
    if accounts == [user] and len(roles) == 1 and "network-admin" in roles[0].split():
        return 15
    return 1


def checker(env):
    host = env.get("NXOS_HOST", "")
    blocked = {u.casefold() for u in env.get("NETCLAW_NXOS_SERVICE_USERS", "").replace(",", " ").split()}

    def nxapi(user, password):
        # Issue one fixed show using the person signing in. This must never use
        # the separate monitoring profile, accept a cached token, or retry as local.
        from .management import nxapi as probe, NoData, show

        try:
            cfg = dict(
                nxapi=endpoint(env), username=user, password=password, device=env.get("NETCLAW_NXOS_DEVICE")
            )
            probe(cfg)
            if re.fullmatch(r"[A-Za-z0-9_.@-]{1,64}", user):
                try:
                    return level_from_switch(show(cfg, "show user-account " + user), user)
                except (NoData, OSError, KeyError, ValueError):
                    # AAA accepted. No verified role, so no approval privileges.
                    pass
            return 1
        except NoData:
            return None
        except Exception as exc:
            raise AuthError("device_unreachable", "Cannot verify switch AAA over NX-API HTTPS.") from exc

    def ssh(user, password):
        import paramiko

        if not host or not env.get("NETCLAW_NXOS_KNOWN_HOSTS"):
            raise AuthError("device_unreachable", "NX-OS AAA is not configured.")
        try:
            with paramiko.SSHClient() as client:
                client.load_host_keys(env["NETCLAW_NXOS_KNOWN_HOSTS"])
                client.connect(
                    host,
                    port=int(env.get("NXOS_SSH_PORT", "22")),
                    username=user,
                    password=password,
                    timeout=6,
                    banner_timeout=6,
                    auth_timeout=8,
                    allow_agent=False,
                    look_for_keys=False,
                )
                if re.fullmatch(r"[A-Za-z0-9_.@-]{1,64}", user):
                    try:
                        _, stdout, _ = client.exec_command("show user-account " + user, timeout=5)
                        return level_from_switch(stdout.read(8192).decode("utf-8", "replace"), user)
                    except (paramiko.SSHException, OSError):
                        pass
                return 1
        except paramiko.AuthenticationException:
            return None
        except Exception as exc:
            raise AuthError(
                "device_unreachable", "Cannot verify the switch identity or reach AAA."
            ) from exc

    method = env.get("NETCLAW_NXOS_AAA", "ssh")
    if method not in ("ssh", "nxapi"):
        raise AuthError("misconfigured", "Choose SSH or NX-API for switch authentication.")
    check = make_checker(env, host, lambda: nxapi if method == "nxapi" else ssh)

    def viewer(user, password):
        if (
            not _clean_credentials(user, password)
            or ":" in user
            or user.strip() != user
            or user.casefold() in blocked
        ):
            return None
        level = check(user, password)
        return level if level and level >= 1 else None

    return viewer
