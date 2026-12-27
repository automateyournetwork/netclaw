"""On-box commands through Guest Shell (FR-018). Reads run directly; configuration goes through the change engine."""
from __future__ import annotations
import re, shlex
from policy import PolicyError, is_forbidden

_CLI_WRITE = re.compile(r"\b(cli\.configure|cli\.configurep|configure\s+terminal|write\s+memory|copy\s+.*running)", re.I)


class GuestShell:
    def __init__(self, transport, engine=None):
        self.t, self.engine = transport, engine

    def available(self):
        out = self.t.run("show app-hosting list")
        return bool(re.search(r"^guestshell\s+RUNNING", out, re.M))

    def run_read(self, command):
        if is_forbidden(command) or _CLI_WRITE.search(command):
            raise PolicyError("not_read_only", "This on-box command is not read-only.")
        if not self.available():
            raise PolicyError("guestshell_unavailable", "Guest Shell is not running; use the network path instead.")
        return self.t.run("guestshell run " + shlex.join(shlex.split(command)))

    def is_write(self, command):
        return bool(_CLI_WRITE.search(command))
