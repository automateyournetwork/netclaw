"""Device access: read-only show, RESTCONF GET, NETCONF candidate/confirmed-commit, snapshot and restore (FR-013, FR-015)."""
from __future__ import annotations
import re, time
from abc import ABC, abstractmethod
from policy import check_show, is_forbidden, PolicyError


class DeviceError(Exception):
    def __init__(self, code, message, retryable=False):
        super().__init__(message)
        self.code, self.message, self.retryable = code, message, retryable


class Transport(ABC):
    """What the change engine needs from a switch. The fake in tests implements the same surface."""
    @abstractmethod
    def run(self, command: str) -> str: ...
    @abstractmethod
    def lock(self) -> None: ...
    @abstractmethod
    def unlock(self) -> None: ...
    @abstractmethod
    def edit_candidate(self, payload: str) -> None: ...
    @abstractmethod
    def commit_confirmed(self, timeout_s: int) -> None: ...
    @abstractmethod
    def confirm(self) -> None: ...
    @abstractmethod
    def discard(self) -> None: ...
    @abstractmethod
    def cancel_commit(self) -> None: ...
    @abstractmethod
    def snapshot(self, path: str) -> None: ...
    @abstractmethod
    def restore(self, path: str) -> None: ...
    @abstractmethod
    def apply_cli(self, lines: list) -> str: ...


class SshNetconfTransport(Transport):
    """Real switch: SSH CLI via paramiko, NETCONF via ncclient (candidate datastore, confirmed-commit)."""
    def __init__(self, host, username, password, ssh_port=22, netconf_port=830, timeout=30):
        self.host, self.user, self.password = host, username, password
        self.ssh_port, self.nc_port, self.timeout = ssh_port, netconf_port, timeout
        self._nc = None

    def _ssh(self):
        import paramiko
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(self.host, port=self.ssh_port, username=self.user, password=self.password,
                      look_for_keys=False, allow_agent=False, timeout=self.timeout)
        except Exception as exc:  # network, auth
            raise DeviceError("device_unreachable", f"Cannot reach the device: {type(exc).__name__}", True)
        return c

    def run(self, command):
        if is_forbidden(command):
            raise PolicyError("forbidden", "This command is not permitted.")
        c = self._ssh()
        try:
            chan = c.invoke_shell(width=250)
            def read(wait):
                time.sleep(wait); out = b""
                while chan.recv_ready():
                    out += chan.recv(65535); time.sleep(0.15)
                return out.decode(errors="replace")
            read(1.5); chan.send("terminal length 0\n"); read(0.5)
            chan.send(command + "\n")
            text = read(3.0)
            # Interactive prompts such as "Destination filename [x]?" are answered with Enter.
            for _ in range(3):
                if re.search(r"(filename|confirm)\s*\[?.*\]?\?\s*$", text.strip().splitlines()[-1] if text.strip() else ""):
                    chan.send("\n"); text += read(3.0)
                else:
                    break
            return text
        finally:
            c.close()

    def _manager(self):
        if self._nc is None:
            from ncclient import manager
            try:
                self._nc = manager.connect(host=self.host, port=self.nc_port, username=self.user, password=self.password,
                                           hostkey_verify=False, look_for_keys=False, allow_agent=False,
                                           device_params={"name": "iosxe"}, timeout=self.timeout)
            except Exception as exc:
                raise DeviceError("device_unreachable", f"NETCONF unavailable: {type(exc).__name__}", True)
        return self._nc

    def lock(self):
        try:
            self._manager().lock("candidate")
        except Exception as exc:
            raise DeviceError("locked", "Another session holds the configuration lock.", True) from exc

    def unlock(self):
        try:
            self._manager().unlock("candidate")
        finally:
            self._close()

    def edit_candidate(self, payload):
        self._manager().edit_config(target="candidate", config=payload)

    def commit_confirmed(self, timeout_s):
        self._manager().commit(confirmed=True, timeout=str(timeout_s))

    def confirm(self):
        self._manager().commit()

    def discard(self):
        self._manager().discard_changes()

    def cancel_commit(self):
        self._manager().cancel_commit()

    def snapshot(self, path):
        self.run(f"copy running-config {path}")

    def restore(self, path):
        self.run(f"configure replace {path} force")

    def apply_cli(self, lines):
        return self.run("configure terminal\n" + "\n".join(lines) + "\nend")

    def _close(self):
        if self._nc is not None:
            try:
                self._nc.close_session()
            except Exception:
                pass
            self._nc = None


class Device:
    """Read-side helper used by tools and the HUD."""
    def __init__(self, transport: Transport, restconf=None):
        self.t, self.restconf = transport, restconf

    def show(self, command):
        return self.t.run(check_show(command))

    def privilege(self):
        m = re.search(r"privilege level is (\d+)", self.t.run("show privilege"))
        return int(m.group(1)) if m else None

    def state(self):
        """Fresh facts used before acting (FR-025): never assume the device is as we left it."""
        iox = self.t.run("show iox-service")
        apps = self.t.run("show app-hosting list")
        return {"iox_running": "CAF" in iox and re.search(r"CAF\)\s*:\s*Running", iox) is not None,
                "apps": re.findall(r"^(\S+)\s+(DEPLOYED|ACTIVATED|RUNNING|STOPPED)\s*$", apps, re.M)}
