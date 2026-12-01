"""Trusted supervisor for one private harness with a one-call provider relay."""

import contextlib
import hashlib
import http.client
import http.server
import json
import os
import platform
import secrets
import shutil
import signal
import socket
import socketserver
import ssl
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

NATIVE = Path(__file__).with_name("native.py").resolve()
LIMIT = 512 * 1024


def private(path):
    p = Path(path)
    if (
        not p.is_absolute()
        or p != p.resolve()
        or not p.is_file()
        or p.stat().st_uid != os.getuid()
        or p.stat().st_mode & 0o077
    ):
        raise ValueError("private_file_required")
    return p


def roots(config, sensitive):
    paths = [Path(x).resolve(strict=True) for x in config["runtimeReadRoots"]]
    for p in paths:
        if len(p.parts) < 4 or any(
            p == s or p in s.parents or s in p.parents for s in sensitive
        ):
            raise ValueError("unsafe_runtime_root")
    for k in [
        "python",
        *(["node", "openclaw"] if config["kind"] == "openclaw" else ["hermesSource"]),
    ]:
        p = Path(config[k])
        real = p.resolve(strict=True)
        if not p.is_absolute() or not any(
            real == r or r in real.parents for r in [*paths, *system_roots()]
        ):
            raise ValueError("runtime_dependency_not_declared")
    return paths


class UnixHTTP(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def completed_text(payload, content_type):
    if content_type.split(";", 1)[0].strip() == "text/event-stream":
        events = [
            line[5:].strip()
            for line in payload.splitlines()
            if line.startswith(b"data:")
        ]
        if not events or events[-1] != b"[DONE]":
            return None
        chunks = [json.loads(event) for event in events[:-1]]
    else:
        chunks = [json.loads(payload)]
    finished = False
    parts = []
    for chunk in chunks:
        if not isinstance(chunk, dict) or chunk.get("error"):
            return None
        for choice in chunk.get("choices", []):
            msg = choice.get("delta", choice.get("message", {}))
            if (
                choice.get("index", 0) != 0
                or msg.get("tool_calls")
                or msg.get("function_call")
            ):
                return None
            if isinstance(msg.get("content"), str):
                parts.append(msg["content"])
            if choice.get("finish_reason") == "stop":
                finished = True
            elif choice.get("finish_reason") is not None:
                return None
    visible = "".join(parts).strip()
    return visible if finished and visible and len(visible.encode()) <= 16384 else None


class Provider(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        attempt = self.server.attempt
        try:
            count = int(self.headers.get("Content-Length", "-1"))
            if self.path != "/v1/chat/completions" or not 0 < count <= LIMIT:
                raise ValueError()
            body = json.loads(self.rfile.read(count))
            if (
                body["model"] != attempt.config["model"]
                or body.get("tools")
                or body.get("functions")
                or not isinstance(body["messages"], list)
            ):
                raise ValueError()
            for message in body["messages"]:
                if message.get("role") not in (
                    "system",
                    "developer",
                    "user",
                    "assistant",
                ) or message.get("tool_calls"):
                    raise ValueError()
            if not attempt.reserve_provider():
                return self.send_error(409)
            url = urlsplit(attempt.config["providerUrl"])
            if url.scheme == "https":
                conn = http.client.HTTPSConnection(
                    url.hostname,
                    url.port,
                    timeout=attempt.provider_timeout,
                    context=ssl.create_default_context(
                        cafile=attempt.config.get("providerCA")
                    ),
                )
            elif url.scheme == "http" and url.hostname == "127.0.0.1":
                conn = http.client.HTTPConnection(
                    url.hostname, url.port, timeout=attempt.provider_timeout
                )
            else:
                raise ValueError()
            headers = {"Content-Type": "application/json"}
            if attempt.config.get("providerKeyFile"):
                headers["Authorization"] = (
                    "Bearer "
                    + private(attempt.config["providerKeyFile"]).read_text().strip()
                )
            # Enforce max reply size/tokens independent of the request or harness defaults.
            body.pop("max_completion_tokens", None)
            body["max_tokens"] = min(2048, max(1, int(body.get("max_tokens", 2048))))
            try:
                conn.request("POST", url.path, json.dumps(body).encode(), headers)
                reply = conn.getresponse()
                result = reply.read(LIMIT + 1)
                if reply.status != 200 or len(result) > LIMIT:
                    raise ValueError()
                visible = completed_text(result, reply.getheader("Content-Type", ""))
                if not visible:
                    raise ValueError("provider_completion_invalid")
                attempt.confirm_provider(visible)
                self.send_response(200)
                self.send_header(
                    "Content-Type", reply.getheader("Content-Type", "application/json")
                )
                self.send_header("Content-Length", str(len(result)))
                self.end_headers()
                self.wfile.write(result)
            finally:
                conn.close()
        except Exception:
            self.send_error(502)


def system_roots():
    if platform.system() == "Darwin":
        return [
            Path(s)
            for s in [
                "/System",
                "/usr/lib",
                "/usr/bin",
                "/usr/share",
                "/Library/Apple/System",
                "/private/var/db/dyld",
            ]
            if Path(s).exists()
        ]
    return [
        Path(s)
        for s in [
            "/usr/bin",
            "/usr/lib",
            "/usr/lib64",
            "/usr/share",
            "/usr/local/lib",
            "/bin",
            "/lib",
            "/lib64",
            "/etc/ld.so.cache",
        ]
        if Path(s).exists()
    ]


def launch_args(config, read, run, uds, env):
    python = config["python"]
    native = run / "native.py"
    command = [python, "-I", str(native)]
    if platform.system() == "Darwin":

        def sub(p):
            return "(subpath " + json.dumps(str(p)) + ")"

        policy = [
            "(version 1)",
            "(deny default)",
            '(import "dyld-support.sb")',
            "(allow process-fork process-exec sysctl-read)",
            "(allow signal (target self))",
            '(allow file-read-metadata (subpath "/opt/homebrew") (subpath "/usr/local"))',
            "(allow file-read-metadata "
            + " ".join(
                "(literal " + json.dumps(str(parent)) + ")"
                for parent in sorted(
                    {
                        parent
                        for path in [*system_roots(), *read, run, uds]
                        for parent in path.parents
                    }
                )
            )
            + ")",
            "(allow file-read* file-map-executable "
            + " ".join(sub(p) for p in [*system_roots(), *read, run])
            + ")",
            "(allow file-read* file-write* "
            + sub(run)
            + ' (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random"))',
            '(allow network-bind network-inbound (local ip "localhost:'
            + env["WORKSPACE_RELAY_PORT"]
            + '"))',
            '(allow network-outbound (remote ip "localhost:'
            + env["WORKSPACE_RELAY_PORT"]
            + '") (remote unix-socket (path '
            + json.dumps(str(uds))
            + ")))",
        ]
        return ["/usr/bin/sandbox-exec", "-p", "\n".join(policy), *command]
    bwrap = Path("/usr/libexec/netclaw-workspace/bwrap")
    if not bwrap.exists():
        bwrap = Path("/usr/bin/bwrap")
    if (
        platform.system() != "Linux"
        or not bwrap.is_file()
        or bwrap.is_symlink()
        or bwrap.stat().st_uid != 0
        or bwrap.stat().st_mode & 0o022
    ):
        raise RuntimeError("workspace_sandbox_unavailable")
    args = [
        str(bwrap),
        "--die-with-parent",
        "--new-session",
        "--unshare-all",
        "--unshare-user",
        "--disable-userns",
        "--cap-drop",
        "ALL",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
    ]
    for p in [*system_roots(), *read]:
        args += ["--ro-bind", str(p), str(p)]
    args += [
        "--bind",
        str(run),
        str(run),
        "--ro-bind",
        str(uds.parent),
        str(uds.parent),
        "--chdir",
        str(run),
        "--",
        *command,
    ]
    return args


class Sandbox:
    def __init__(self, config, sensitive):
        self.config = config
        self.provider_timeout = config.get("providerTimeoutSeconds", 90)
        if (
            type(self.provider_timeout) is not int
            or not 1 <= self.provider_timeout <= 180
        ):
            raise ValueError("invalid_provider_timeout")
        url = urlsplit(config["providerUrl"])
        if (
            not url.hostname
            or (
                url.scheme != "https"
                and (url.scheme, url.hostname) != ("http", "127.0.0.1")
            )
            or url.username is not None
            or url.password is not None
            or url.query
            or url.fragment
            or not url.path.startswith("/")
            or url.path.startswith("//")
            or url.port == 0
        ):
            raise ValueError("invalid_provider_endpoint")
        if config.get("providerCA"):
            ssl.create_default_context(cafile=private(config["providerCA"]))
        self.read = roots(config, sensitive)
        self.canary = private(config["privateCanary"])
        state = Path(config["stateDir"]).resolve(strict=True)
        short = hashlib.sha256(os.fsencode(state)).hexdigest()[:32]
        temporary = Path("/private/tmp" if platform.system() == "Darwin" else "/tmp")
        self.work_root = state / "attempts"
        self.relay_root = temporary / ("netclaw-workspace-" + short)
        # Worker holds the ledger's service lock before discarding abandoned scratch.
        for root in (self.work_root, self.relay_root):
            root.mkdir(mode=0o700, exist_ok=True)
            if (
                root.is_symlink()
                or root.stat().st_uid != os.getuid()
                or root.stat().st_mode & 0o077
            ):
                raise ValueError("private_scratch_required")
            for entry in root.iterdir():
                if (
                    entry.is_symlink()
                    or not entry.is_dir()
                    or not entry.name.startswith("attempt-")
                    or entry.stat().st_uid != os.getuid()
                ):
                    raise ValueError("unrecognized_worker_scratch")
                shutil.rmtree(entry)
        dependencies = [Path(config["python"]).resolve(), NATIVE, self.canary]
        if config["kind"] == "openclaw":
            dependencies += [
                Path(config["node"]).resolve(),
                Path(config["openclaw"]).resolve(),
            ]
        else:
            dependencies.append(Path(config["hermesSource"]) / "run_agent.py")
        self.dependencies = {
            path: (
                path.stat().st_dev,
                path.stat().st_ino,
                path.stat().st_size,
                path.stat().st_mtime_ns,
            )
            for path in dependencies
        }

    def check(self):
        for path, expected in self.dependencies.items():
            stat = path.stat()
            if (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns) != expected:
                raise RuntimeError("workspace_runtime_changed")

    def run(self, data, reserve_provider, observe, confirm_provider=lambda _: None):
        self.check()
        with (
            tempfile.TemporaryDirectory(prefix="attempt-", dir=self.work_root) as work,
            tempfile.TemporaryDirectory(
                prefix="attempt-", dir=self.relay_root
            ) as relay,
        ):
            run = Path(work)
            sock = Path(relay) / "provider.sock"
            shutil.copyfile(NATIVE, run / "native.py")
            with socket.socket() as temp:
                temp.bind(("127.0.0.1", 0))
                port = str(temp.getsockname()[1])
            env = {
                "HOME": work,
                "TMPDIR": work,
                "TMP": work,
                "TEMP": work,
                "LANG": "en_US.UTF-8",
                "PATH": str(Path(self.config["python"]).parent) + ":/usr/bin:/bin",
                "PYTHONNOUSERSITE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHON_DOTENV_DISABLED": "1",
                "WORKSPACE_HARNESS": self.config["kind"],
                "WORKSPACE_RELAY_PORT": port,
                "WORKSPACE_RELAY_KEY": secrets.token_hex(32),
                "WORKSPACE_PROVIDER_SOCKET": str(sock),
                "WORKSPACE_PRIVATE_CANARY": str(self.canary),
                "WORKSPACE_MODEL": self.config["model"],
                "WORKSPACE_PROVIDER_TIMEOUT": str(self.provider_timeout),
            }
            if self.config["kind"] == "openclaw":
                env.update(
                    WORKSPACE_NODE=self.config["node"],
                    WORKSPACE_OPENCLAW=self.config["openclaw"],
                )
            else:
                env["WORKSPACE_HERMES_SOURCE"] = self.config["hermesSource"]
            with UnixHTTP(str(sock), Provider) as server:
                server.attempt = type(
                    "Attempt",
                    (),
                    {
                        "config": self.config,
                        "provider_timeout": self.provider_timeout,
                        "reserve_provider": staticmethod(reserve_provider),
                        "confirm_provider": staticmethod(confirm_provider),
                    },
                )()
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    args = launch_args(self.config, self.read, run, sock, env)
                    with tempfile.TemporaryFile() as log:
                        child = subprocess.Popen(
                            args,
                            cwd=work,
                            env=env,
                            stdin=subprocess.PIPE,
                            stdout=log,
                            stderr=log,
                            start_new_session=True,
                        )
                        observe(child)
                        try:
                            child.communicate(
                                json.dumps(data).encode(),
                                timeout=self.provider_timeout + 25,
                            )
                        finally:
                            with contextlib.suppress(ProcessLookupError):
                                os.killpg(child.pid, signal.SIGKILL)
                            child.wait()
                        log.seek(0, 2)
                        size = log.tell()
                        log.seek(max(0, size - 65536))
                        output = log.read()
                        if child.returncode or size > 4 * 1024 * 1024:
                            raise RuntimeError("native_runtime_failed")
                        if data["kind"] == "probe":
                            return json.loads(output)["result"]
                        row = next(
                            (
                                l
                                for l in reversed(output.splitlines())
                                if l.startswith(b"WORKSPACE_RESULT ")
                            ),
                            None,
                        )
                        if not row:
                            raise RuntimeError("native_runtime_failed")
                        return json.loads(row.split(b" ", 1)[1])["result"]
                finally:
                    server.shutdown()
