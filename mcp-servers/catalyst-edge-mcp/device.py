"""Device access: read-only show, RESTCONF GET, NETCONF candidate/confirmed-commit, snapshot and restore (FR-013, FR-015)."""
from __future__ import annotations
import re, time
from abc import ABC, abstractmethod
from cli_sessions import POOL
from policy import check_show, check_diag, is_forbidden, PolicyError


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


MAX_CLI_BYTES = 4 * 1024 * 1024


def _receive(chan, buf):
    chunk = chan.recv(65535)
    if not chunk:
        raise DeviceError("channel_closed", "CLI closed before the response completed.")
    if len(buf) + len(chunk) > MAX_CLI_BYTES:
        raise DeviceError("output_limit", "CLI output exceeded 4 MiB. Result incomplete.")
    buf.extend(chunk)


class _SessionLost(Exception):
    """A kept session turned out to be unusable. The `show` command is asked again on a new one."""


class _ShowSession:
    """One interactive CLI session that answers `show` commands one after another."""
    PROMPT = re.compile(r"[\w.\-()/]+#$")

    def __init__(self, client):
        self.c, self.born, self.prompt = client, time.monotonic(), None
        self.chan = client.invoke_shell(width=250)
        self._read(6.0)
        self.chan.send("terminal length 0\n")
        last = self._last_line(self._read(3.0))
        self.prompt = last if self.PROMPT.fullmatch(last) and "(" not in last else None   # never keep a session that is in configuration mode

    @staticmethod
    def _last_line(text):
        return (text[-512:].rstrip().splitlines()[-1:] or [""])[0].strip()

    def _at_prompt(self, text):
        last = self._last_line(text)
        return last == self.prompt if self.prompt else bool(self.PROMPT.search(last))

    def _read(self, limit):
        """Read until the CLI prompt is back and the line has been quiet briefly (or `limit` seconds): a fixed sleep cost ~5 s per command."""
        out, end, quiet = bytearray(), time.time() + limit, time.time()
        while time.time() < end:
            if self.chan.recv_ready():
                _receive(self.chan, out); quiet = time.time(); continue
            if getattr(self.chan, "closed", False) is True:
                raise DeviceError("channel_closed", "CLI closed before the response completed.")
            if out and time.time() - quiet > 0.2 and self._at_prompt(out[-512:].decode(errors="replace")):
                break
            time.sleep(0.05)
        return out.decode(errors="replace")

    def alive(self):
        return getattr(self.chan, "closed", False) is not True and not self.chan.recv_ready()   # text nobody asked for: do not trust it

    def ask(self, command, limit):
        """(answer, clean). `clean` says the answer is this command's own and the session is back at its prompt, so it may be kept."""
        self.chan.send(command + "\n")
        text = self._read(limit)
        return text, bool(self.prompt) and self._at_prompt(text) and command[:60] in text

    def close(self):
        try:
            self.c.close()
        except Exception:  # noqa: BLE001
            pass


class SshNetconfTransport(Transport):
    """Real switch: SSH CLI via paramiko, NETCONF via ncclient (candidate datastore, confirmed-commit)."""
    pool = POOL   # shared by every transport in this process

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
            c.close()
            raise DeviceError("device_unreachable", f"Cannot reach the device: {type(exc).__name__}", True)
        return c

    def run(self, command):
        if is_forbidden(command):
            raise PolicyError("forbidden", "This command is not permitted.")
        if re.match(r"show\s[^\r\n]*$", command.strip()):
            return self._run_show(command.strip())
        return self._run_alone(command)

    def _run_show(self, command):
        """Reads share a few kept sessions (cli_sessions.py); a kept one that fails is replaced once, which is safe for a `show`."""
        key = (self.host, self.ssh_port, self.user, self.password)
        kept = self.pool.take(key)
        if kept:
            try:
                return self._ask(key, kept, command, kept=True)
            except _SessionLost:
                pass
        client = self._ssh()
        try:
            session = _ShowSession(client)
        except BaseException:
            client.close()
            raise
        return self._ask(key, session, command)

    def _ask(self, key, session, command, kept=False):
        whole, clean = command.startswith("show running-config"), False   # a check against half a configuration proves nothing
        try:
            text, clean = session.ask(command, 45.0 if whole else 8.0)
            if kept and command[:60] not in text:
                clean = False
                raise _SessionLost
            if whole and not re.search(r"[\w.\-()/]+#\s*$", text):
                raise DeviceError("incomplete", "The running configuration was not read completely.", True)
            return text
        except (DeviceError, OSError, EOFError) as exc:
            if kept and getattr(exc, "code", "channel_closed") == "channel_closed":
                raise _SessionLost from exc
            raise
        finally:
            if clean:
                self.pool.give(key, session)
            else:
                session.close()

    def _run_alone(self, command):
        """Anything but a `show` gets a session of its own."""
        c = self._ssh()
        try:
            chan = c.invoke_shell(width=250)
            def read(wait):
                time.sleep(wait); out = bytearray()
                while chan.recv_ready():
                    _receive(chan, out); time.sleep(0.15)
                return out.decode(errors="replace")
            def read_prompt(limit):
                """Read until the CLI prompt is back and the line has been quiet briefly (or `limit` seconds): a fixed sleep cost ~5 s per command."""
                out, end, quiet = bytearray(), time.time() + limit, time.time()
                while time.time() < end:
                    if chan.recv_ready():
                        _receive(chan, out); quiet = time.time(); continue
                    tail = out[-512:].decode(errors="replace").rstrip().splitlines()[-1:] or [""]
                    if out and time.time() - quiet > 0.2 and re.search(r"[\w.\-()/]+#$", tail[0].strip()):
                        break
                    time.sleep(0.05)
                return out.decode(errors="replace")
            read_prompt(6.0); chan.send("terminal length 0\n"); read_prompt(3.0)
            chan.send(command + "\n")
            text = read_prompt(8.0)
            # Interactive prompts such as "Destination filename [x]?" are answered with Enter.
            for _ in range(3):
                if re.search(r"(filename|confirm)\s*\[?.*\]?\?\s*$", text.strip().splitlines()[-1] if text.strip() else ""):
                    chan.send("\n"); text += read(3.0)
                else:
                    break
            return text
        finally:
            c.close()

    def run_wait(self, command, wait=15.0):
        """Like run(), but for slow read-only probes (ping, traceroute): poll until the prompt returns or `wait` seconds pass."""
        if is_forbidden(command):
            raise PolicyError("forbidden", "This command is not permitted.")
        c = self._ssh()
        try:
            chan = c.invoke_shell(width=250)
            def drain(max_s, until_prompt=False):
                end, out = time.time() + max_s, bytearray()
                while time.time() < end:
                    if chan.recv_ready():
                        _receive(chan, out)
                        if until_prompt and re.search(rb"\n\S+#\s*$", out[-512:]):
                            break
                    else:
                        time.sleep(0.2)
                return out.decode(errors="replace")
            drain(1.5); chan.send("terminal length 0\n"); drain(0.5)
            chan.send(command + "\n")
            return drain(float(wait), until_prompt=True)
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
        except DeviceError:
            raise
        except Exception as exc:
            txt = f"{type(exc).__name__} {exc}".lower()
            if any(w in txt for w in ("lock-denied", "lock denied", "in-use", "in use", "locked by")):
                raise DeviceError("locked", "Another session holds the configuration lock.", True) from exc
            if any(w in txt for w in ("operation-not-supported", "not supported", "unknown-element", "bad-element", "candidate", "invalid-value", "capabilit")):
                raise DeviceError("candidate_unavailable", "This switch has no NETCONF candidate datastore, so a NETCONF change cannot be applied. "
                                  "Enable it with 'netconf-yang feature candidate-datastore' (a switch change that needs the owner's OK).", False) from exc
            raise DeviceError("lock_failed", f"The configuration lock could not be taken ({type(exc).__name__}); the NETCONF session may have dropped.", True) from exc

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

    def shell_session(self):
        """ONE open SSH session for command-by-command work with Border-clock timestamps (the latency test). Caller must close()."""
        return _ShellSession(self._ssh())

    def _close(self):
        if self._nc is not None:
            try:
                self._nc.close_session()
            except Exception:
                pass
            self._nc = None


class _ShellSession:
    """One interactive CLI session. send() returns the Border monotonic time just before the command was written (t0), the time the prompt came
    back (t1; no extra quiet wait, so it is the first moment the prompt is seen), and the text. One command at a time."""
    PROMPT = re.compile(r"[\w.\-()/]+#\s*$")

    def __init__(self, client):
        self.c = client
        self.chan = client.invoke_shell(width=250)
        self.chan.settimeout(0.01)
        self._read_until_prompt(8.0)
        self.chan.send("terminal length 0\n")
        self._read_until_prompt(4.0)

    def _read_until_prompt(self, limit):
        out, end = bytearray(), time.monotonic() + limit
        while time.monotonic() < end:
            try:
                chunk = self.chan.recv(65535)
            except Exception:  # noqa: BLE001  read timeout (10 ms): look again
                chunk = None
            if chunk == b"":
                raise DeviceError("channel_closed", "CLI closed before the response completed.")
            if chunk:
                if len(out) + len(chunk) > MAX_CLI_BYTES:
                    raise DeviceError("output_limit", "CLI output exceeded 4 MiB. Result incomplete.")
                out.extend(chunk)
            tail = out[-256:].decode(errors="replace").rstrip("\r\n ").splitlines()[-1:] or [""]
            if out and self.PROMPT.search(tail[0].strip() + "") and (chunk is None or not chunk.endswith(b"\n")):
                return time.monotonic(), out.decode(errors="replace")
        raise DeviceError("timeout", "The prompt did not come back in time.", True)

    def send(self, command):
        if is_forbidden(command):
            raise PolicyError("forbidden", "This command is not permitted.")
        t0 = time.monotonic()
        self.chan.send(command + "\n")
        t1, text = self._read_until_prompt(10.0)
        return {"t0": t0, "t1": t1, "text": text}

    def close(self):
        try:
            self.c.close()
        except Exception:  # noqa: BLE001
            pass


class Device:
    """Read-side helper used by tools and the HUD."""
    def __init__(self, transport: Transport, restconf=None):
        self.t, self.restconf = transport, restconf

    def show(self, command):
        return self.t.run(check_show(command))

    def diag(self, command, wait=15.0):
        """Run one bounded ping/traceroute line (policy.check_diag). Uses run_wait when the transport offers it."""
        cmd = check_diag(command)
        rw = getattr(self.t, "run_wait", None)
        return rw(cmd, wait) if callable(rw) else self.t.run(cmd)

    def privilege(self):
        m = re.search(r"privilege level is (\d+)", self.t.run("show privilege"))
        return int(m.group(1)) if m else None

    def state(self):
        """Fresh facts used before acting (FR-025): never assume the device is as we left it."""
        iox = self.t.run("show iox-service")
        apps = self.t.run("show app-hosting list")
        return {"iox_running": "CAF" in iox and re.search(r"CAF\)\s*:\s*Running", iox) is not None,
                "apps": re.findall(r"^(\S+)\s+(DEPLOYED|ACTIVATED|RUNNING|STOPPED)\s*$", apps, re.M)}
