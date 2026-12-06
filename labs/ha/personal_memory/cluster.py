"""Disposable native identity and SQL voters for the R18 local acceptance campaign."""

import asyncio
import hashlib
import json
import secrets
import socket
import ssl
import subprocess
import time
import uuid
from contextlib import ExitStack
from types import SimpleNamespace

import httpx
from bgp.federation.ha.authority import Authority
from bgp.federation.ha.config import sign_manifest, verify_manifest
from bgp.federation.ha.factory import HAServiceRuntime
from bgp.federation.ha.identity import GroupIdentity
from bgp.federation.protected_contract import key_id
from bgp.federation.protected_service import account_request
from cryptography import x509
from cryptography.hazmat.primitives import serialization

from labs.ha.etcd_lab import EtcdLab, certificate, private


def ports(count):
    with ExitStack() as held:
        listeners = [held.enter_context(socket.socket()) for _ in range(count)]
        for listener in listeners:
            listener.bind(("127.0.0.1", 0))
        return [listener.getsockname()[1] for listener in listeners]


def until(check, timeout=35):
    deadline = time.monotonic() + timeout
    while True:
        try:
            return check()
        except (httpx.TransportError, httpx.HTTPStatusError, OSError, KeyError, AssertionError) as error:
            if isinstance(error, httpx.HTTPStatusError) and error.response.status_code != 503:
                raise
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.2)


def spawn(stack, args, logfile):
    with logfile.open("ab") as log:
        child = subprocess.Popen(list(map(str, args)), stdout=log, stderr=log, stdin=subprocess.DEVNULL)
    stack.callback(stop, child)
    return child


def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


def read(path):
    return json.loads(path.read_text())


def tls_client(ca, cert, key, auth=None):
    context = ssl.create_default_context(cafile=str(ca))
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(cert, key)
    return httpx.Client(verify=context, auth=auth, timeout=5, trust_env=False, follow_redirects=False)


class Identity:
    """Production group identities and discovery against three real etcd voters."""

    def __init__(self, stack, directory, binary, label):
        lab = EtcdLab(directory).prepare()
        lab.prepare_cluster_identity(organization=label)
        self.lab = lab
        pki = directory / "pki"
        peer_ports = ports(3)
        client_ports = lab.document["ports"]
        self.ports = peer_ports + client_ports
        peers = [f"https://127.0.0.1:{port}" for port in peer_ports]
        peer_ca = x509.load_pem_x509_certificate((pki / "peer-ca.crt").read_bytes())
        peer_signer = serialization.load_pem_private_key((pki / "peer-ca.key").read_bytes(), None)
        for i, port in enumerate(client_ports):
            address = f"https://127.0.0.1:{port}"
            name = f"v{i}"
            certificate(pki, f"native{i}", issuer_key=peer_signer, issuer=peer_ca, names=(name, "127.0.0.1"))
            spawn(
                stack,
                [
                    binary,
                    "--name",
                    name,
                    "--data-dir",
                    directory / f"voter{i}-data",
                    "--initial-cluster",
                    ",".join(f"v{j}={peer}" for j, peer in enumerate(peers)),
                    "--initial-cluster-token",
                    lab.document["cluster_id"],
                    "--listen-client-urls",
                    address,
                    "--advertise-client-urls",
                    address,
                    "--listen-peer-urls",
                    peers[i],
                    "--initial-advertise-peer-urls",
                    peers[i],
                    "--cert-file",
                    pki / f"server{i}.crt",
                    "--key-file",
                    pki / f"server{i}.key",
                    "--trusted-ca-file",
                    pki / "client-ca.crt",
                    "--client-cert-auth",
                    "--peer-cert-file",
                    pki / f"native{i}.crt",
                    "--peer-key-file",
                    pki / f"native{i}.key",
                    "--peer-trusted-ca-file",
                    pki / "peer-ca.crt",
                    "--peer-client-cert-auth",
                    "--tls-min-version",
                    "TLS1.3",
                    "--log-level",
                    "warn",
                ],
                directory / f"etcd-{i}.log",
            )
        lab._bootstrap_rbac()
        ident = directory / "cluster-identity"
        raw = read(ident / "manifest.json")["manifest"]
        raw.update(identity_policy="named-local-v1", revision=2)
        self.envelope = sign_manifest(raw, (ident / "root.key").read_text())
        self.anchor = (ident / "root.crt").read_text()
        self.manifest = verify_manifest(self.envelope, self.anchor, expected_key_id=key_id(self.anchor))
        self.nodes = []
        self.descriptors = []
        for i, node in enumerate(self.manifest.nodes):
            store = lab.store(i)
            stack.callback(store.close)
            authority = Authority(store, self.manifest, node["node_id"])
            identity = GroupIdentity(authority, node["installation_id"], current=lambda: None)
            adapter = HAServiceRuntime(None, {}, self.manifest, self.envelope, self.anchor)
            adapter.node = SimpleNamespace(node_id=node["node_id"], authority=authority)
            adapter.operations = SimpleNamespace(identity=node)
            self.nodes.append(identity)
            self.descriptors.append(adapter)
        self.leader = self.nodes[0].authority
        self.leader.bootstrap(create=True)
        assert self.leader.campaign()
        self.passwords = {name: secrets.token_urlsafe(32) for name in ("owner", "engineer")}
        self.nodes[0].bootstrap("owner", "Same display name", self.passwords["owner"])
        admin = self.nodes[0].authenticate("owner", self.passwords["owner"])
        self.nodes[0].administer(
            admin["cookie"],
            "add",
            name="engineer",
            display="Same display name",
            password=self.passwords["engineer"],
        )
        self.last_renewed = time.monotonic()

    def renew(self):
        if time.monotonic() - self.last_renewed >= 2:
            if not self.leader.campaign():
                raise RuntimeError("Unexpected competing qualification authority")
            self.last_renewed = time.monotonic()

    def rpc(self, i, method, params):
        self.renew()
        identity = self.nodes[i]
        if method == "cluster.discovery":
            return asyncio.run(self.descriptors[i].public_discovery())
        if method == "owner.login":
            return identity.authenticate(params["username"], params["password"])
        if method == "owner.session":
            return identity.session(params["cookie"])
        if method in ("owner.features", "owner.manage", "owner.workspace_placement"):
            return account_request(identity, method, params)
        raise ValueError("Unknown identity method")


class Cohort:
    """Private TLS SQL cluster with per-voter observations that never forward to the leader."""

    def __init__(self, stack, directory, binary, identity):
        directory.mkdir(mode=0o700)
        self.stack, self.directory, self.binary, self.identity = stack, directory, binary, identity
        self.ports = ports(6)
        self.processes = {}
        self.nodes = []
        for name in ("api", "peer"):
            signer, authority = certificate(directory, name)
            for i in range(3):
                certificate(directory, f"{name}{i}", issuer_key=signer, issuer=authority, names=("127.0.0.1",))
            if name == "api":
                certificate(directory, "border", issuer_key=signer, issuer=authority, names=("border",))
        for i in range(3):
            cert = x509.load_pem_x509_certificate((directory / f"api{i}.crt").read_bytes())
            pin = hashlib.sha256(
                cert.public_key().public_bytes(
                    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
                )
            ).hexdigest()
            self.nodes.append(
                {
                    "id": f"v{i}",
                    "location": f"site-{i}",
                    "origin": f"https://127.0.0.1:{self.ports[i * 2]}",
                    "raftAddress": f"127.0.0.1:{self.ports[i * 2 + 1]}",
                    "spkiSha256": pin,
                }
            )
        secret, admin = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        private(directory / "password", secret.encode())
        private(
            directory / "auth.json",
            [
                {"username": "border", "password": secret, "perms": ["query", "execute", "status"]},
                {"username": "operator", "password": admin, "perms": ["all"]},
            ],
        )
        self.client = stack.enter_context(
            tls_client(
                directory / "api.crt", directory / "border.crt", directory / "border.key", ("operator", admin)
            )
        )
        self.start(0)
        until(lambda: self.leader(0))
        self.start(1, join=True)
        self.start(2, join=True)
        until(self.roster)
        ns = f"group/{identity.manifest.cluster_id}/{identity.manifest.generation}"
        cohort_id = str(uuid.uuid4())
        leader = self.leader(0)
        results = (
            self.client.post(
                self.nodes[leader]["origin"] + "/db/execute?transaction",
                json=[
                    [
                        "CREATE TABLE nc_workspace_cohort(singleton INTEGER PRIMARY KEY CHECK(singleton=1),cohort_id TEXT NOT NULL,namespace TEXT NOT NULL)"
                    ],
                    ["INSERT INTO nc_workspace_cohort VALUES(1,?,?)", cohort_id, ns],
                ],
            )
            .raise_for_status()
            .json()["results"]
        )
        assert len(results) == 2 and all("error" not in row for row in results)
        self.ns = ns
        for i, node in enumerate(identity.manifest.nodes):
            private(
                directory / f"profile{i}.json",
                {
                    "schemaVersion": 1,
                    "namespace": ns,
                    "cohortId": cohort_id,
                    "installationId": node["installation_id"],
                    "approvedLocations": [n["location"] for n in self.nodes],
                    "nodes": self.nodes[i:] + self.nodes[:i],
                    "caFile": str(directory / "api.crt"),
                    "certFile": str(directory / "border.crt"),
                    "keyFile": str(directory / "border.key"),
                    "username": "border",
                    "passwordFile": str(directory / "password"),
                },
            )

    def start(self, i, join=False):
        cfg, d = self.nodes[i], self.directory
        assert i not in self.processes or self.processes[i].poll() is not None
        args = [
            self.binary,
            "-node-id",
            cfg["id"],
            "-http-addr",
            cfg["origin"].split("//")[1],
            "-raft-addr",
            cfg["raftAddress"],
            "-http-ca-cert",
            d / "api.crt",
            "-http-cert",
            d / f"api{i}.crt",
            "-http-key",
            d / f"api{i}.key",
            "-http-verify-client",
            "-node-ca-cert",
            d / "peer.crt",
            "-node-cert",
            d / f"peer{i}.crt",
            "-node-key",
            d / f"peer{i}.key",
            "-node-verify-client",
            "-auth",
            d / "auth.json",
            "-fk",
        ]
        if join:
            args += ["-join", self.nodes[0]["raftAddress"], "-join-as", "operator", "-join-interval", "250ms"]
        self.processes[i] = spawn(self.stack, args + [d / f"raft{i}"], d / f"voter{i}.log")

    def stop(self, i):
        stop(self.processes[i])

    def inventory(self, i):
        return (
            self.client.get(self.nodes[i]["origin"] + "/nodes?ver=2&nonvoters&timeout=1s")
            .raise_for_status()
            .json()["nodes"]
        )

    def leader(self, i):
        leaders = [n for n in self.inventory(i) if n["reachable"] and n["leader"]]
        assert len(leaders) == 1
        return [n["id"] for n in self.nodes].index(leaders[0]["id"])

    def roster(self):
        assert all(len([n for n in self.inventory(i) if n["voter"] and n["reachable"]]) == 3 for i in range(3))

    def local(self, i, sql, *params):
        url = self.nodes[i]["origin"] + "/db/query?level=none"
        result = self.client.post(url, json=[[sql, *params]]).raise_for_status().json()["results"][0]
        assert "error" not in result, result.get("error")
        return result.get("values", [])


def archive_voters(root, extra_directories=()):
    """Archive the stopped identity and SQL voters, verifying each original file before compacting."""
    import shutil
    from zipfile import ZIP_DEFLATED, ZipFile

    if read(root / "retired.json")["closed_ingresses"] != 9:
        raise RuntimeError("The ingress retirement receipt is incomplete")
    directories = [root / f"identity{g}" / f"voter{i}-data" for g in range(3) for i in range(3)]
    directories += [root / f"sql{g}" / f"raft{i}" for g in range(3) for i in range(3)]
    directories.extend(extra_directories)
    if not all(directory.is_dir() and not directory.is_symlink() for directory in directories):
        raise RuntimeError("The voter data inventory is incomplete")
    archive = root / "retired-voters.zip"
    digests = {}
    with ZipFile(archive, "x", compression=ZIP_DEFLATED, compresslevel=1) as package:
        archive.chmod(0o600)
        for directory in directories:
            for source in sorted(directory.rglob("*")):
                if source.is_symlink():
                    raise RuntimeError("Unexpected link in frozen voter data")
                if source.is_file():
                    name = source.relative_to(root).as_posix()
                    with source.open("rb") as stream:
                        digests[name] = hashlib.file_digest(stream, "sha256").hexdigest()
                    package.write(source, arcname=name)
    with ZipFile(archive) as package:
        if set(package.namelist()) != set(digests):
            raise RuntimeError("The archive inventory differs from the frozen voters")
        for name, digest in digests.items():
            with package.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    raise RuntimeError("Archived voter content differs from the frozen source")
    with archive.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    private(
        root / "retired-voter-archive.json",
        {"sha256": checksum, "verified_files": len(digests), "retired_data_directories": len(directories)},
    )
    for directory in directories:
        shutil.rmtree(directory)
