#!/usr/bin/env python3
"""Single-subject mTLS worker. The Border alone receives its client credential."""

import argparse
import concurrent.futures
import contextlib
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import ssl
import threading
from sandbox import Sandbox, private
from diagnostics import COMMANDS, Diagnostics

KINDS = ("message", "terminal", "job")
STATES = ("running", "completed", "failed", "unknown", "cancelled")


def uid(value):
    return isinstance(value, str) and re.fullmatch(
        "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value
    )


def text(value, n):
    return isinstance(value, str) and len(value.encode()) <= n


REFERENCE_KINDS = ("memory", "team_knowledge")


def references_valid(refs):
    """Untrusted reference material: at most 16 items and 64 KiB (FR-029)."""
    return (
        isinstance(refs, list)
        and len(refs) <= 16
        and len(json.dumps(refs, ensure_ascii=False).encode()) <= 67000
        and len({(r.get("kind"), r.get("id")) for r in refs if type(r) == dict})
        == len(refs)
        and all(
            type(r) == dict
            and set(r) - {"author"} == {"kind", "id", "digest", "text"}
            and r["kind"] in REFERENCE_KINDS
            and uid(r["id"])
            and isinstance(r["digest"], str)
            and re.fullmatch("[0-9a-f]{64}", r["digest"])
            and text(r.get("author", ""), 200)
            and text(r["text"], 32768)
            for r in refs
        )
    )


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate")
        obj[k] = v
    return obj


class Refusal(Exception):
    def __init__(self, code):
        self.code = code


class Worker:
    def __init__(self, cfg):
        self.cfg = cfg
        state = Path(cfg["stateDir"])
        if (
            state != state.resolve()
            or state.stat().st_uid != os.getuid()
            or state.stat().st_mode & 0o077
        ):
            raise ValueError("private_state_required")
        with contextlib.suppress(FileExistsError):
            fd = os.open(
                state / "claims.db",
                os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                0o600,
            )
            os.close(fd)
        for name in ("claims.db", "claims.db-wal", "claims.db-shm"):
            file = state / name
            if os.path.lexists(file):
                private(file)
        self.db = sqlite3.connect(
            state / "claims.db", check_same_thread=False, isolation_level=None
        )
        self.lock = threading.RLock()
        self.children = {}
        self.active = set()
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS binding (id INTEGER PRIMARY KEY CHECK(id=1), identity TEXT NOT NULL)"
        )
        identity = json.dumps(
            [cfg["authority"], cfg["subject"], cfg["kind"], cfg["location"]],
            separators=(",", ":"),
        )
        self.db.execute("INSERT OR IGNORE INTO binding VALUES (1,?)", (identity,))
        if self.db.execute("SELECT identity FROM binding").fetchone()[0] != identity:
            raise ValueError("workspace_binding_changed")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS claims (nonce TEXT PRIMARY KEY,id TEXT UNIQUE NOT NULL,digest TEXT NOT NULL,state TEXT NOT NULL,content TEXT NOT NULL,provider INTEGER NOT NULL DEFAULT 0)"
        )
        self.db.execute("UPDATE claims SET state='unknown' WHERE state='running'")
        sensitive = [state, private(cfg["keyFile"]), private(cfg["privateCanary"])]
        if cfg.get("providerKeyFile"):
            sensitive.append(private(cfg["providerKeyFile"]))
        self.diagnostics = (
            Diagnostics(cfg["diagnostics"]) if "diagnostics" in cfg else None
        )
        if self.diagnostics:
            sensitive.append(self.diagnostics.identity)
        self.sandbox = Sandbox(cfg, sensitive)
        if (
            self.sandbox.run({"kind": "probe"}, lambda: False, lambda _: None)
            != "confined"
        ):
            raise ValueError("confinement_failed")

    def result(self, data):
        row = self.db.execute(
            "SELECT state,content FROM claims WHERE nonce=? AND id=?",
            (data["nonce"], data["id"]),
        ).fetchone()
        if row is None:
            raise Refusal(404)
        return {"state": row[0], "content": row[1]}

    def execute(self, data):
        nonce = data["nonce"]

        def provider():
            with self.lock:
                return (
                    self.db.execute(
                        "UPDATE claims SET provider=1 WHERE nonce=? AND state='running' AND provider=0",
                        (nonce,),
                    ).rowcount
                    == 1
                )

        confirmed_output = None

        def confirmed(visible):
            nonlocal confirmed_output
            confirmed_output = visible
            with self.lock:
                self.db.execute(
                    "UPDATE claims SET provider=2 WHERE nonce=? AND provider=1",
                    (nonce,),
                )

        def observe(child):
            with self.lock:
                self.children[nonce] = child
                if self.result(data)["state"] != "running":
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)

        try:
            if data["kind"] == "terminal" and data["content"] in COMMANDS:
                if not self.diagnostics:
                    raise ValueError("diagnostic_endpoint_unconfigured")
                output = self.diagnostics.run(data["content"], provider, observe)
                confirmed(output)
            else:
                output = self.sandbox.run(data, provider, observe, confirmed)
            if not text(output, 16384) or (data["kind"] != "terminal" and not output):
                raise ValueError("invalid_output")
            with self.lock:
                used = self.db.execute(
                    "SELECT provider FROM claims WHERE nonce=?", (nonce,)
                ).fetchone()[0]
                if data["kind"] != "terminal" and (
                    used != 2
                    or not confirmed_output
                    or not output.strip().endswith(confirmed_output)
                ):
                    raise ValueError("provider_unconfirmed")
                if data["kind"] != "terminal":
                    output = confirmed_output
                self.db.execute(
                    "UPDATE claims SET state='completed',content=? WHERE nonce=? AND state='running'",
                    (output, nonce),
                )
        except Exception:
            with self.lock:
                self.db.execute(
                    "UPDATE claims SET state=CASE provider WHEN 0 THEN 'failed' ELSE 'unknown' END WHERE nonce=? AND state='running'",
                    (nonce,),
                )
        finally:
            with self.lock:
                self.children.pop(nonce, None)
                self.active.discard(nonce)

    def call(self, action, data):
        if type(data) != dict:
            raise Refusal(400)
        if action == "verify":
            self.sandbox.check()
            if set(data) != {"operation"} or data["operation"] not in KINDS:
                raise Refusal(400)
            return {"ready": True, "operation": data["operation"]}
        if not uid(data.get("nonce")) or not uid(data.get("id")):
            raise Refusal(400)
        with self.lock:
            if action in ("status", "cancel"):
                if set(data) != {"nonce", "id"}:
                    raise Refusal(400)
                state = self.result(data)
                if action == "cancel" and state["state"] == "running":
                    self.db.execute(
                        "UPDATE claims SET state=CASE provider WHEN 0 THEN 'cancelled' ELSE 'unknown' END WHERE nonce=?",
                        (data["nonce"],),
                    )
                    child = self.children.get(data["nonce"])
                    if child is not None:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(child.pid, signal.SIGKILL)
                return self.result(data)
            if action == "dispatch" and type(data) == dict:
                # Spec 209 T053 (FR-029): reviewed findings and recalled notes arrive as
                # references, never as caller turns. Older Borders omit the key.
                data.setdefault("references", [])
            if (
                action != "dispatch"
                or set(data)
                != {
                    "id",
                    "nonce",
                    "kind",
                    "parent",
                    "content",
                    "history",
                    "files",
                    "references",
                }
                or data["kind"] not in KINDS
                or not uid(data["parent"])
                or not text(data["content"], 16384)
            ):
                raise Refusal(400)
            history, files = data["history"], data["files"]
            if (
                not isinstance(history, list)
                or len(history) > 24
                or len(json.dumps(history, ensure_ascii=False).encode()) > 67000
                or not all(
                    type(h) == dict
                    and set(h) == {"role", "content"}
                    and h["role"] in ("assistant", "user")
                    and text(h["content"], 65536)
                    for h in history
                )
            ):
                raise Refusal(400)
            if (
                not isinstance(files, list)
                or len(files) > 16
                or len(json.dumps(files, ensure_ascii=False).encode()) > 33500
                or not all(
                    type(f) == dict
                    and set(f) == {"name", "content"}
                    and re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,99}", f["name"])
                    and text(f["content"], 32768)
                    for f in files
                )
            ):
                raise Refusal(400)
            if len({f["name"] for f in files}) != len(files):
                raise Refusal(400)
            if not references_valid(data["references"]) or (
                data["references"] and data["kind"] != "message"
            ):
                raise Refusal(400)
            # An empty list hashes as before, so a claim from before T053 still matches.
            claimed = {k: v for k, v in data.items() if k != "references" or v}
            digest = hashlib.sha256(
                json.dumps(claimed, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            prior = self.db.execute(
                "SELECT id,digest FROM claims WHERE nonce=?", (data["nonce"],)
            ).fetchone()
            if prior:
                if prior != (data["id"], digest):
                    raise Refusal(409)
                return self.result(data)
            if len(self.active) >= 2:
                raise Refusal(429)
            try:
                self.db.execute(
                    "INSERT INTO claims(nonce,id,digest,state,content) VALUES (?,?,?,'running','')",
                    (data["nonce"], data["id"], digest),
                )
            except sqlite3.IntegrityError:
                raise Refusal(409)
            self.active.add(data["nonce"])
            self.pool.submit(self.execute, data)
            return self.result(data)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        cfg = self.server.worker.cfg
        try:
            self.connection.settimeout(8)
            fp = hashlib.sha256(
                self.connection.getpeercert(binary_form=True)
            ).hexdigest()
            if fp not in cfg["clientFingerprints"]:
                raise Refusal(403)
            size = int(self.headers.get("Content-Length", "-1"))
            if (
                self.path != "/runtime"
                or self.headers.get("Transfer-Encoding")
                or not 0 < size <= 131072
            ):
                raise Refusal(400)
            req = json.loads(self.rfile.read(size), object_pairs_hook=unique)
            if (
                set(req)
                != {
                    "schema",
                    "subject",
                    "authority",
                    "kind",
                    "location",
                    "action",
                    "data",
                }
                or req["schema"] != 1
                or any(
                    req[k] != cfg[k]
                    for k in ("subject", "authority", "kind", "location")
                )
            ):
                raise Refusal(403)
            data = req["data"]
            result = self.server.worker.call(req["action"], data)
            body = {
                k: req[k]
                for k in (
                    "schema",
                    "subject",
                    "authority",
                    "kind",
                    "location",
                    "action",
                )
            }
            body.update(result=result, id=data.get("id"), nonce=data.get("nonce"))
            status = 200
        except Refusal as err:
            body = {}
            status = err.code
        except (ValueError, KeyError, TypeError):
            body = {}
            status = 400
        except Exception:
            body = {}
            status = 503
        raw = json.dumps(body, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    cfg = json.loads(private(args.config).read_text(), object_pairs_hook=unique)
    if (
        cfg["schema"] != 1
        or cfg["kind"] not in ("openclaw", "hermes")
        or not cfg["clientFingerprints"]
        or not all(re.fullmatch("[0-9a-f]{64}", k) for k in cfg["clientFingerprints"])
    ):
        raise ValueError("worker_config_invalid")
    # One service owns the ledger and may recover abandoned operation records.
    import fcntl

    state = Path(cfg["stateDir"])
    if (
        state != state.resolve(strict=True)
        or not state.is_dir()
        or state.stat().st_uid != os.getuid()
        or state.stat().st_mode & 0o077
    ):
        raise ValueError("private_state_required")
    lock_fd = os.open(
        state / "worker.lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(lock_fd, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        worker = Worker(cfg)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(private(cfg["certFile"]), private(cfg["keyFile"]))
        tls.load_verify_locations(private(cfg["caFile"]))
        tls.verify_mode = ssl.CERT_REQUIRED
        with http.server.ThreadingHTTPServer(
            (cfg["listen"], cfg["port"]), Handler
        ) as server:
            server.socket = tls.wrap_socket(server.socket, server_side=True)
            server.worker = worker
            print("workspace-worker-ready", flush=True)

            def stop(_signal, _frame):
                threading.Thread(target=server.shutdown, daemon=True).start()

            signal.signal(signal.SIGTERM, stop)
            try:
                server.serve_forever()
            finally:
                worker.pool.shutdown()
                worker.db.close()
                with contextlib.suppress(OSError):
                    worker.sandbox.relay_root.rmdir()


if __name__ == "__main__":
    main()
