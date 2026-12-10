"""Run the R18 nine-Border synthetic acceptance exercise. See replica-verification.md."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from contextlib import ExitStack, contextmanager
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--etcd", type=Path, required=True)
    parser.add_argument("--rqlited", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True)
    parser.add_argument("--evidence-parent", type=Path, required=True)
    return parser.parse_args()


def record(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")
    path.chmod(0o600)


def capture(client, border, session, kind, content="", parent=None):
    command = {
        "action": "create",
        "nonce": str(uuid.uuid4()),
        "kind": kind,
        "content": content,
        "parent": parent,
        "title": "Synthetic optics investigation",
    }
    return client(border, session, command), command


@contextmanager
def bridge(groups, token, root):
    from bgp.federation.protected_contract import ProtectedError

    lock = threading.Lock()
    ending = threading.Event()

    def record_identity_error(group, method, code):
        with (root / "identity-errors.jsonl").open("a") as journal:
            journal.write(json.dumps({"group": group, "method": method, "code": code}) + "\n")

    def renew():
        while not ending.is_set():
            for group_index, group in enumerate(groups):
                try:
                    with lock:
                        group.renew()
                except ProtectedError as error:
                    record_identity_error(group_index, "renew", error.code)
            ending.wait(1)

    heartbeat = threading.Thread(target=renew, daemon=True)
    heartbeat.start()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Sessions are private.

        def do_POST(self):
            if self.path != "/identity" or self.headers.get("Authorization") != "Bearer " + token:
                self.send_error(403)
                return
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384:
                self.send_error(400)
                return
            data = json.loads(self.rfile.read(size))
            g, i = divmod(data["index"], 3)
            try:
                with lock:
                    result = groups[g].rpc(i, data["method"], data["params"])
                status = 200
            except ProtectedError as error:
                status, result = error.status, {"code": error.code}
                record_identity_error(g, data["method"], error.code)
            raw = json.dumps(result).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        ending.set()
        heartbeat.join()
        server.shutdown()
        server.server_close()
        thread.join()


class Exercise:
    def __init__(self, stack, root, args):
        from cluster import Cohort, Identity, read, spawn, until

        self.root, self.args = root, args
        self.start = int(time.time() * 1000)
        self.observations = {}
        self.checkpoint = 0
        self.groups, self.cohorts, self.rows = [], [], []
        self.all_ports = []
        self.clock(self.start)
        for g in range(3):
            group = Identity(stack, root / f"identity{g}", args.etcd, f"r18-qualification-{g}")
            self.groups.append(group)
            self.all_ports.extend(group.ports)
            cohort = Cohort(stack, root / f"sql{g}", args.rqlited, group)
            self.cohorts.append(cohort)
            self.all_ports.extend(cohort.ports)
            for i, node in enumerate(group.manifest.nodes):
                self.rows.append(
                    {
                        "cluster": dict(
                            **group.manifest.audience,
                            anchor_key_id=group.manifest.anchor_key_id,
                            manifest_revision=group.manifest.revision,
                        ),
                        "origin": node["endpoints"]["https"],
                        "installationId": node["installation_id"],
                        "cohortFile": str(cohort.directory / f"profile{i}.json"),
                    }
                )
            print(f"Prepared signed group {g}, three identity voters and three SQL voters", flush=True)
        token = secrets.token_urlsafe(32)
        port = stack.enter_context(bridge(self.groups, token, root))
        self.all_ports.append(port)
        record(
            root / "ingresses.json",
            {"nodes": self.rows, "bridgeKey": token, "identityURL": f"http://127.0.0.1:{port}/identity"},
        )
        children = [
            spawn(
                stack,
                [args.node, Path(__file__).with_name("borders.mjs"), args.source, root, str(i)],
                root / f"ingress-{i}.log",
            )
            for i in range(len(self.rows))
        ]

        def ready():
            assert all(child.poll() is None for child in children), (
                "An ingress stopped; inspect its private log"
            )
            paths = [root / f"listener-{i}.json" for i in range(len(children))]
            assert all(path.is_file() for path in paths)
            return [read(path) for path in paths]

        self.ports = until(ready)
        self.all_ports.extend(self.ports)
        self.http = stack.enter_context(httpx.Client(timeout=40, trust_env=False))
        self.accounts = []
        for b, row in enumerate(self.rows):
            response = self.request(b, None, path="/api/runtime")
            assert (
                response["access"]["mode"] == "named-local"
                and response["capabilities"]["privateWorkspace"]["schema"] == 1
            )
            assert response["cluster"]["anchor_key_id"] == row["cluster"]["anchor_key_id"]
            self.accounts.append({name: self.login(b, name) for name in ("owner", "engineer")})
        subjects = [[entry["engineer"]["subject"] for entry in self.accounts[g : g + 3]] for g in (0, 3, 6)]
        assert all(len(set(group)) == 1 for group in subjects) and len({group[0] for group in subjects}) == 3
        self.event(
            "topology",
            {
                "signed_groups": len(self.groups),
                "distinct_ingresses": len(set(self.ports)),
                "distinct_http_processes": len({child.pid for child in children}),
                "tls_sql_voters": 9,
                "tls_etcd_voters": 9,
                "named_http_logins": 18,
                "origins": [r["origin"] for r in self.rows],
            },
        )

    def event(self, name, value):
        self.observations[name] = value
        record(self.root / "observations.json", self.observations)
        print(name, flush=True)

    def clock(self, value):
        next_path = self.root / "clock.next"
        record(next_path, value)
        os.replace(next_path, self.root / "clock.json")

    def request(self, b, session, body=None, *, path="/api/hud/workspace", expect=200, extra=None, full=False):
        row = self.rows[b]
        headers = {
            "Host": row["origin"].split("//")[1],
            "Origin": row["origin"],
            "X-NetClaw-Installation": row["installationId"],
            "X-NetClaw-Cluster-ID": row["cluster"]["cluster_id"],
            "X-NetClaw-Cluster-Generation": row["cluster"]["generation"],
            **(extra or {}),
        }
        if session:
            headers.update(
                {
                    "Cookie": "__Host-nc_owner_" + row["installationId"] + "=" + session["cookie"],
                    "X-NetClaw-CSRF": session["csrf"],
                }
            )
        # Each request supplies its own complete cookie. Client-side aggregation never selects the subject.
        url = f"http://127.0.0.1:{self.ports[b]}{path}"
        req = httpx.Request("GET" if body is None else "POST", url, headers=headers, json=body)
        res = self.http.send(req)
        assert res.status_code in ((expect,) if isinstance(expect, int) else expect), (
            b,
            path,
            (body or {}).get("action"),
            res.status_code,
            res.text[:200],
        )
        return res if full else res.json()

    def login(self, b, name):
        res = self.request(
            b,
            None,
            {"username": name, "password": self.groups[b // 3].passwords[name]},
            path="/api/hud/owner/session",
            extra={"X-NetClaw-Owner-Bootstrap": "1"},
            full=True,
        )
        val = res.json()
        return {
            "cookie": res.cookies["__Host-nc_owner_" + self.rows[b]["installationId"]],
            "csrf": val["csrf_token"],
            "subject": val["principal"]["subject"],
        }

    def mem(self, b, action, session="engineer", **params):
        return self.request(b, self.accounts[b][session], dict(action="memory_" + action, **params))

    def local_record(self, g, i, id):
        cohort = self.cohorts[g]
        subject = self.accounts[g * 3]["engineer"]["subject"]
        key = json.dumps([cohort.ns, subject], separators=(",", ":")).encode()
        name = "nc_memory_" + hashlib.sha256(key).hexdigest()
        return cohort.local(i, "SELECT content,vector,revision,expires FROM " + name + " WHERE id=?", id)

    def all_current(self, records, texts):
        from cluster import until

        def read(g, i):
            rows = self.local_record(g, i, records[g]["id"])
            if texts[g] is None:
                assert rows == []
            else:
                assert len(rows) == 1 and rows[0][0] == texts[g]
                vector = json.loads(rows[0][1])
                assert any(term == texts[g].split()[0].lower() for term, weight in vector)
            observation = {
                "checkpoint": self.checkpoint,
                "group": g,
                "voter": i,
                "route": "/db/query?level=none",
                "record": records[g]["id"],
                "row_count": len(rows),
            }
            if rows:
                observation.update(
                    content_sha256=hashlib.sha256(rows[0][0].encode()).hexdigest(),
                    vector_sha256=hashlib.sha256(rows[0][1].encode()).hexdigest(),
                    revision=rows[0][2],
                    expires=rows[0][3],
                )
            with (self.root / "direct-voter-reads.jsonl").open("a") as out:
                out.write(json.dumps(observation) + "\n")

        self.checkpoint += 1
        for g in range(3):
            for i in range(3):
                until(partial(read, g, i))

    def run(self):
        from cluster import until

        markers = [
            f"{tag} transceiver restored the synthetic circuit." for tag in ("Ultima", "Caldera", "Pulsar")
        ]
        messages, memories, commands = [], [], []
        for g in range(3):
            b = g * 3
            user = self.accounts[b]["engineer"]
            conversation, _ = capture(self.request, b, user, "conversation")
            msg, command = capture(self.request, b, user, "message", markers[g], conversation["id"])
            messages.append(msg)
            commands.append(command)
            current = self.mem(b, "list")["memories"]
            assert len(current) == 1 and current[0]["id"] == msg["id"] and current[0]["content"] == markers[g]
            memories.append(current[0])
        self.all_current(messages, markers)
        self.event("seed", {"direct_local_content_and_vector_reads": 9, "independent_owner_subjects": 3})
        for b in range(9):
            g = b // 3
            assert [r["id"] for r in self.mem(b, "export")["memories"]] == [messages[g]["id"]]
            assert self.mem(b, "search", query=markers[g].split()[0])["memories"][0]["id"] == messages[g]["id"]
            assert self.mem(b, "export", "owner")["memories"] == []
            assert self.mem(b, "search", "owner", query=markers[g].split()[0])["memories"] == []
            for foreign in range(3):
                if foreign == g:
                    continue
                assert self.mem(b, "search", query=markers[foreign].split()[0])["memories"] == []
                wrong = self.request(
                    b, self.accounts[foreign * 3]["engineer"], {"action": "memory_list"}, expect=(401, 403)
                )
                assert wrong.get("code") in ("invalid_session", "csrf_refused"), wrong
            for action in ("memory_erase", "memory_correct"):
                change = {"action": action, "id": messages[g]["id"], "revision": memories[g]["revision"]}
                if action == "memory_correct":
                    change["content"] = "Other content"
                assert (
                    self.request(b, self.accounts[b]["owner"], change, expect=404)["code"]
                    == "workspace_not_found"
                )
        self.event(
            "isolation",
            {
                "own_group_ingresses": 9,
                "foreign_group_cookie_refusals": 18,
                "foreign_collection_searches": 18,
                "administrator_mutations_refused": 18,
            },
        )
        # A second independent corpus in each cohort survives the first account's edits and erasure.
        peers = []
        for g in range(3):
            b = g * 3
            admin = self.accounts[b]["owner"]
            conversation, _ = capture(self.request, b, admin, "conversation")
            text = f"Nebula{g} telemetry cleared after replacing the test sensor."
            msg, _ = capture(self.request, b, admin, "message", text, conversation["id"])
            peers.append(msg["id"])
            assert self.mem(b + 2, "search", query=f"Nebula{g}")["memories"] == []
            assert self.mem(b + 2, "search", "owner", query=f"Nebula{g}")["memories"][0]["id"] == msg["id"]
        # Exercise relevance ranking over two live captures for the same user, through every ingress.
        for g in range(3):
            b = 3 * g
            sibling, _ = capture(
                self.request,
                b,
                self.accounts[b]["engineer"],
                "message",
                "Another transceiver is ready for a different test.",
                memories[g]["conversation"],
            )
            query = markers[g].split()[0] + " transceiver"
            for i in range(3):
                ranked = self.mem(b + i, "search", query=query)["memories"]
                assert [r["id"] for r in ranked] == [memories[g]["id"], sibling["id"]]
            self.mem(b, "erase", id=sibling["id"], revision=ranked[1]["revision"])
        self.event("ranked_search", {"ingresses": 9, "same_owner_candidates": 2, "relevant_first": 9})
        # Competing writes use the same observed revision on two independent HTTP ingresses.
        g = 0
        original = memories[g]
        new_texts = [
            "Orchid duplex mismatch explains the flaps.",
            "Crimson transceiver restored the test link.",
        ]

        def correct(i):
            body = {
                "action": "memory_correct",
                "id": original["id"],
                "revision": original["revision"],
                "content": new_texts[i],
            }
            return self.request(i, self.accounts[i]["engineer"], body, expect=(200, 409), full=True).status_code

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(correct, range(2)))
        assert sorted(codes) == [200, 409], codes
        markers[0] = new_texts[codes.index(200)]
        memories[0] = self.mem(2, "list")["memories"][0]
        assert memories[0]["expires"] == original["expires"] and memories[0]["revision"] != original["revision"]
        self.all_current(messages, markers)
        assert all(not self.mem(b, "search", query="Ultima")["memories"] for b in range(3))
        self.event("concurrent_correction", {"codes": codes, "old_term_removed_at_three_ingresses": True})

        # Take out the former leader while it still has the original row, then delete on its surviving quorum.
        cohort = self.cohorts[0]
        offline = cohort.leader(0)
        cohort.stop(offline)
        alive = [i for i in range(3) if i != offline]
        until(lambda: cohort.leader(alive[0]))
        record0 = memories[0]
        assert (
            self.mem(alive[0], "erase", id=record0["id"], revision=record0["revision"])["id"] == record0["id"]
        )
        stale = self.request(
            alive[1],
            self.accounts[alive[1]]["engineer"],
            {
                "action": "memory_correct",
                "id": record0["id"],
                "revision": record0["revision"],
                "content": "A late correction.",
            },
            expect=404,
        )
        assert stale["code"] == "workspace_not_found"
        for i in alive:
            assert self.local_record(0, i, record0["id"]) == []
        # With a second voter down, the private path must return no content.
        cohort.stop(alive[1])
        failure = self.request(
            alive[0], self.accounts[alive[0]]["engineer"], {"action": "memory_export"}, expect=503
        )
        assert "memories" not in failure
        cohort.start(alive[1])
        until(lambda: cohort.leader(alive[0]))
        cohort.start(offline)
        until(cohort.roster)
        markers[0] = None
        self.all_current(messages, markers)
        replay = self.request(offline, self.accounts[offline]["engineer"], commands[0])
        assert replay == messages[0] and self.mem(offline, "export")["memories"] == []
        self.event(
            "erase_and_rejoin",
            {
                "offline_original_leader": offline,
                "quorum_loss": failure["code"],
                "direct_post_rejoin_reads": 9,
                "stale_write": stale["code"],
                "replay_recreated": False,
            },
        )

        # Simultaneous erase and correction admit exactly one result for the old revision.
        original = memories[1]

        def race(i):
            body = {
                "action": ("memory_erase", "memory_correct")[i],
                "id": original["id"],
                "revision": original["revision"],
            }
            if i:
                body["content"] = "Saturn restored the parallel link."
            return self.request(
                3 + i, self.accounts[3 + i]["engineer"], body, expect=(200, 404, 409), full=True
            ).status_code

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(race, range(2)))
        assert codes.count(200) == 1, codes
        if codes[1] == 200:
            revised = self.mem(5, "list")["memories"][0]
            self.mem(5, "erase", id=revised["id"], revision=revised["revision"])
        assert self.mem(5, "export")["memories"] == []
        markers[1] = None
        self.all_current(messages, markers)
        self.event("erase_edit_race", {"codes": codes, "direct_reads": 9})

        # Revocation uses independent administrator credentials. The private data stays with its named owner.
        b = 8
        self.request(
            b,
            self.accounts[b]["owner"],
            {"action": "revoke", "name": "engineer"},
            path="/api/hud/owner/accounts",
        )
        for i in range(6, 9):
            assert (
                self.request(i, self.accounts[i]["engineer"], {"action": "memory_export"}, expect=401)["code"]
                == "invalid_session"
            )
            self.accounts[i]["engineer"] = self.login(i, "engineer")
            assert self.mem(i, "export")["memories"][0]["id"] == memories[2]["id"]
        self.event("revocation", {"revoked_sessions_refused": 3, "fresh_sessions": 3})

        for g in range(3):
            retained = self.mem(g * 3 + 2, "export", "owner")["memories"]
            assert [r["id"] for r in retained] == [peers[g]]
        self.event("independent_peer_records", {"unaffected_other_owners": 3})
        # Remove the last active rows through retention. Observe the idle group directly before using its memory routes.
        expiry = memories[2]["expires"]
        assert expiry == self.start + 90 * 86400000  # spec 209: 90-day default
        self.clock(expiry - 1)
        assert self.mem(6, "search", query="Pulsar")["memories"][0]["expires"] == expiry
        self.clock(expiry)
        assert self.mem(0, "export", "owner")["memories"] == []
        assert self.mem(3, "search", "owner", query="Nebula1")["memories"] == []
        markers[2] = None

        # No user request touches group 2 during this wait for the production one-minute idle sweeper.
        def idle_purge():
            assert all(self.local_record(2, i, memories[2]["id"]) == [] for i in range(3))

        until(idle_purge, timeout=85)
        for b in range(9):
            assert (
                self.mem(b, "export")["memories"] == []
                and self.mem(b, "search", query="Pulsar")["memories"] == []
            )
        self.all_current(messages, markers)
        # Verify every collection for this campaign on its local voters, including foreign namespace absence.
        for g, cohort in enumerate(self.cohorts):
            for i in range(3):
                tables = cohort.local(
                    i, "SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'nc_memory_*'"
                )
                assert all(
                    t[0] == "nc_memory_collection"
                    or t[0].startswith("nc_memory_")
                    and len(t[0]) == 74
                    and all(c in "0123456789abcdef" for c in t[0][10:])
                    for t in tables
                )
                assert cohort.local(i, "SELECT COUNT(*) FROM nc_memory_collection WHERE ns<>?", cohort.ns) == [
                    [0]
                ]
                for (table,) in tables:
                    if table != "nc_memory_collection":
                        assert cohort.local(i, "SELECT COUNT(*) FROM " + table) == [[0]]
        self.event(
            "expiry",
            {
                "retention_days": 90,
                "visible_one_ms_before_expiry": True,
                "rejected_at_exact_deadline": True,
                "idle_purge_three_direct_voters": True,
                "empty_content_and_vector_at_all_voters": 9,
                "empty_exports": 9,
            },
        )


def main():
    args = arguments()
    for key in ("source", "etcd", "rqlited", "node", "evidence_parent"):
        setattr(args, key, getattr(args, key).expanduser().resolve(strict=True))
    sys.path[:0] = [str(args.source), str(args.source / "mcp-servers/protocol-mcp")]
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(prefix="r18-nine-", dir=args.evidence_parent))
    if not __debug__:
        raise RuntimeError("Qualification requires Python assertions enabled")
    revision = subprocess.check_output(["git", "-C", str(args.source), "rev-parse", "HEAD"], text=True).strip()
    record(
        root / "source.json",
        {
            "revision": revision,
            "production": {
                name: hashlib.sha256(
                    (args.source / "ui/netclaw-visual/src/hud-server" / name).read_bytes()
                ).hexdigest()
                for name in (
                    "personal-memory.js",
                    "private-workspace.js",
                    "protected-server.js",
                    "workspace-cohort.js",
                )
            },
            "voter_binaries": {
                name: hashlib.sha256(getattr(args, name).read_bytes()).hexdigest()
                for name in ("etcd", "rqlited")
            },
        },
    )
    print("Private run", root, flush=True)
    campaign = None
    try:
        with ExitStack() as stack:
            campaign = Exercise(stack, root, args)
            campaign.run()
    finally:
        if campaign:
            for port in campaign.all_ports:
                with socket.socket() as sock:
                    sock.settimeout(0.3)
                    assert sock.connect_ex(("127.0.0.1", port)) != 0, port
            record(
                root / "retired.json",
                {"closed_owned_ports": len(set(campaign.all_ports)), "closed_ingresses": len(campaign.ports)},
            )
    from cluster import archive_voters

    archive_voters(root)
    print("Completed and retired", root, flush=True)


if __name__ == "__main__":
    main()
