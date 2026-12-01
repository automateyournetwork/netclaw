"""Typed SSH reads against one administrator-provisioned subject endpoint."""

import base64
import contextlib
import ipaddress
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import tempfile
import time
from sandbox import private

COMMANDS = frozenset(("show version", "show interfaces status"))


class Diagnostics:
    def __init__(self, profile):
        if set(profile) != {"address", "port", "user", "hostKey", "identityFile"}:
            raise ValueError("invalid_diagnostic_profile")
        self.address = str(ipaddress.ip_address(profile["address"]))
        self.port = profile["port"]
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("invalid_diagnostic_port")
        self.user = profile["user"]
        if not isinstance(self.user, str) or not re.fullmatch(
            "[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}", self.user
        ):
            raise ValueError("invalid_diagnostic_user")
        self.identity = private(profile["identityFile"])
        key = profile["hostKey"].split()
        if (
            len(key) != 2
            or key[0] not in ("ssh-ed25519", "ecdsa-sha2-nistp256")
            or len(key[1]) > 1024
        ):
            raise ValueError("invalid_diagnostic_host_key")
        blob = base64.b64decode(key[1], validate=True)
        n = int.from_bytes(blob[:4], "big")
        if blob[4 : 4 + n].decode("ascii") != key[0]:
            raise ValueError("invalid_diagnostic_host_key")
        self.host_key = " ".join(key)

    def run(self, command, admit, observe):
        if command not in COMMANDS:
            raise ValueError("invalid_diagnostic_command")
        with tempfile.TemporaryDirectory(prefix="nc-diagnostic-") as tmp:
            known = Path(tmp) / "known_hosts"
            host = self.address if self.port == 22 else f"[{self.address}]:{self.port}"
            known.write_text(f"{host} {self.host_key}\n")
            os.chmod(known, 0o600)
            # No client input goes into connection policy, authentication or options.
            args = [
                "/usr/bin/ssh",
                "-F",
                "/dev/null",
                "-T",
                "-o",
                "BatchMode=yes",
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                f"UserKnownHostsFile={known}",
                "-o",
                "GlobalKnownHostsFile=/dev/null",
                "-o",
                "UpdateHostKeys=no",
                "-o",
                "IdentityAgent=none",
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "ForwardAgent=no",
                "-o",
                "ClearAllForwardings=yes",
                "-o",
                "ControlMaster=no",
                "-o",
                "ControlPath=none",
                "-o",
                "PreferredAuthentications=publickey",
                "-o",
                "ConnectTimeout=5",
                "-o",
                "LogLevel=ERROR",
                "-i",
                str(private(self.identity)),
                "-p",
                str(self.port),
                "-l",
                self.user,
                "--",
                self.address,
                command,
            ]
            if not admit():
                raise RuntimeError("diagnostic_admission_refused")
            with subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=tmp,
                env={"HOME": tmp, "LANG": "C", "PATH": "/usr/bin:/bin"},
                start_new_session=True,
            ) as child:
                observe(child)
                try:
                    result = bytearray()
                    deadline = time.monotonic() + 12
                    with selectors.DefaultSelector() as events:
                        events.register(child.stdout, selectors.EVENT_READ)
                        while True:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0 or not events.select(remaining):
                                raise TimeoutError()
                            part = os.read(child.stdout.fileno(), 4096)
                            if not part:
                                break
                            result.extend(part)
                            if len(result) > 16384:
                                raise ValueError("diagnostic_output_limit")
                    if child.wait(timeout=max(0.1, deadline - time.monotonic())):
                        raise RuntimeError("diagnostic_unconfirmed")
                    return result.decode("utf-8")
                finally:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
