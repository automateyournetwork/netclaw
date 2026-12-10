"""Spec 211 (NCA-2026-11-16) cluster A federation hardening regressions.

F-029 replicate_batch paging, F-054 DefenseClaw block-list fail-closed,
F-065 GAIT trail permissions, F-067 credential-shaped inventory text,
F-076 principal grouping, Appendix C #17 (edge dispatch dict guard) and
#22 (patch-claw-certs state-count check fails closed).
"""
import asyncio
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path
import uuid

import pytest

from bgp.federation import controls, gait, invocation, protected_contract as pc
from bgp.federation.channel import RpcError
from bgp.federation.inventory import InventoryBuilder

REPO = Path(__file__).resolve().parents[2]


# ---- F-029 ---------------------------------------------------------------

class _Chan:
    def __init__(self, peer):
        self.peer_identity = peer
        self.attestation = "possession"


@pytest.fixture
def replica_service(manager, monkeypatch, tmp_path):
    from bgp.federation import knowledge as kn
    from bgp.federation.service import FederationService
    monkeypatch.setenv("RAG_DATA_DIR", str(tmp_path / "norag"))
    monkeypatch.setenv("RAG_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    svc = FederationService(local_as=65001, router_id="4.4.4.4", manager=manager)
    monkeypatch.setattr(kn, "build_entries", lambda *a, **k: [{
        "collection_id": "knowledge:documents", "name": "d", "description": "d", "tags": [],
        "doc_count": 1, "page_count": 1, "chunk_count": 3, "retrieval": "n2n/knowledge/query",
        "embedding_model": "BAAI/bge-small-en-v1.5"}])
    manager.local_consent(65099, "9.9.9.9")
    manager.remote_consent(65099, "9.9.9.9")
    peer = "as65099-9.9.9.9"
    svc.authz.grant(peer, "knowledge_replica", "knowledge:documents")
    seen = []
    from bgp.federation import chroma_store_bridge as bridge
    monkeypatch.setattr(bridge, "get_chunks_page", lambda coll, offset, limit: (
        seen.append((offset, limit)) or {"ids": [], "embeddings": [], "texts": [], "metadatas": []}))
    return svc, peer, seen


def test_replicate_batch_limit_is_clamped(replica_service):
    svc, peer, seen = replica_service
    asyncio.run(svc.invoker.handle_replicate_batch(
        _Chan(peer), {"collection_id": "knowledge:documents", "offset": 0, "limit": 2147483647}))
    assert seen == [(0, invocation.REPLICATE_MAX_PAGE)]


@pytest.mark.parametrize("offset,limit", [(-1, 10), (0, 0), (0, -5), ("0", 10), (0, "10"), (0, True), (0, 1.5)])
def test_replicate_batch_bad_paging_refused(replica_service, offset, limit):
    svc, peer, seen = replica_service
    with pytest.raises(RpcError):
        asyncio.run(svc.invoker.handle_replicate_batch(
            _Chan(peer), {"collection_id": "knowledge:documents", "offset": offset, "limit": limit}))
    assert seen == []


# ---- F-054 ---------------------------------------------------------------

def _fake_exec(monkeypatch, behaviour):
    async def create(*args, **kwargs):
        if behaviour == "error":
            raise PermissionError("denied")
        class Proc:
            killed = False
            async def communicate(self):
                await asyncio.sleep(3600)
            def kill(self):
                Proc.killed = True
        return Proc()
    monkeypatch.setattr(invocation.asyncio, "create_subprocess_exec", create)


@pytest.mark.parametrize("behaviour", ["error", "timeout"])
def test_defenseclaw_status_error_or_timeout_denies(monkeypatch, behaviour):
    monkeypatch.setattr(invocation, "_security_mode", lambda: "defenseclaw")
    _fake_exec(monkeypatch, behaviour)
    real_wait_for = asyncio.wait_for
    monkeypatch.setattr(invocation.asyncio, "wait_for",
                        lambda aw, timeout: real_wait_for(aw, timeout=0.05))
    assert asyncio.run(invocation._defenseclaw_inspect("cml-mcp.list_labs", {})) is False


def test_unreadable_security_config_denies(monkeypatch, tmp_path):
    cfg = tmp_path / "openclaw.json"
    cfg.write_text("{not json")
    monkeypatch.setattr(controls, "_security_config_path", lambda: cfg)
    assert controls.security_mode() == "unreadable"
    assert asyncio.run(invocation._defenseclaw_inspect("cml-mcp.list_labs", {})) is False
    ok, detail = controls.require_defenseclaw_mode()
    assert ok is False and "unreadable" in detail


def test_missing_security_config_is_hobby(monkeypatch, tmp_path):
    monkeypatch.setattr(controls, "_security_config_path", lambda: tmp_path / "absent.json")
    assert controls.security_mode() == "hobby"
    assert asyncio.run(invocation._defenseclaw_inspect("cml-mcp.list_labs", {})) is True


# ---- F-065 ---------------------------------------------------------------

def _mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_best_effort_emit_creates_private_trail(tmp_path):
    old = os.umask(0o022)
    try:
        gd = tmp_path / "gait"
        assert gait.emit("delegation", actor="a", subject="b", gait_dir=gd)
    finally:
        os.umask(old)
    assert _mode(gd) == 0o700
    assert _mode(gd / gait.TRAIL_FILE) == 0o600


def test_ensure_repo_tightens_existing_trail(tmp_path):
    gd = tmp_path / "gait-loose"
    gd.mkdir(mode=0o755)
    os.chmod(gd, 0o755)
    gait._repo_ready.pop(str(gd), None)
    ready, _ = gait.ensure_repo(gd)
    assert ready
    os.chmod(gd / gait.TRAIL_FILE, 0o644)
    gait._repo_ready.pop(str(gd), None)
    gait.ensure_repo(gd)
    assert _mode(gd) == 0o700 and _mode(gd / gait.TRAIL_FILE) == 0o600


# ---- F-067 ---------------------------------------------------------------

@pytest.mark.parametrize("literal", [
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "ghp_" + "a" * 36,
    "xoxb-" + "1234567890-abcdef",
    "sk-ant-" + "a1" * 20,
    "-----BEGIN OPENSSH PRIVATE KEY-----",
    "eyJhbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiIxMjM0NTY3ODkwIn0" + ".abcdefghijklmnop",
])
def test_credential_shaped_skill_description_blocked(manager, tmp_path, literal):
    builder = InventoryBuilder(manager, env_path=str(tmp_path / "absent.env"))
    with pytest.raises(ValueError, match="credential-shaped"):
        builder._assert_no_secrets({"skills": [{"name": "x", "description": f"use key {literal} here"}]})


@pytest.mark.parametrize("text", [
    "Manage CML labs and topology via the REST API.",
    "Query ServiceNow change requests (sk-learn style task id 123).",
    "BGP session to 2001:db8::1 on port 179; eyJ is not a token.",
])
def test_ordinary_descriptions_pass(manager, tmp_path, text):
    builder = InventoryBuilder(manager, env_path=str(tmp_path / "absent.env"))
    builder._assert_no_secrets({"skills": [{"name": "x", "description": text}]})


# ---- F-076 ---------------------------------------------------------------

def _principal(**kw):
    base = {"issuer": "local", "subject": str(uuid.uuid4()), "display_name": "Alex", "roles": ["owner"]}
    base.update(kw)
    return base


def test_principal_grouping():
    pc.validate_principal(_principal())  # local accounts choose their display name
    pc.validate_principal(_principal(issuer="open-lab", roles=["lab-operator"],
                                      display_name="Unauthenticated lab operator"))
    for bad in (_principal(issuer="open-lab", roles=["lab-operator"], display_name="Alex"),
                _principal(issuer="device-key", roles=["device-operator"], display_name="Owner"),
                _principal(roles=["lab-operator"]),
                _principal(issuer="open-lab", roles=["owner"])):
        with pytest.raises(pc.ProtectedError):
            pc.validate_principal(bad)


# ---- Appendix C #17 --------------------------------------------------------

@pytest.mark.asyncio
async def test_edge_dispatch_non_object_challenge_refused(tmp_path):
    from test_ha_edge_service_179 import services
    _, manifest, nodes = services(tmp_path)
    node_id = manifest.nodes[0]["node_id"]
    params = {"client_nonce": "n", "token": "t", "member_id": "m", "certificate": "c",
              "challenge": "not-an-object", "signature": "s"}
    with pytest.raises(pc.ProtectedError, match="device_ingress_mismatch"):
        await nodes[0].ha_runtime.node.edge_dispatch("edge/enroll", params, ingress_node_id=node_id)


# ---- Appendix C #22 --------------------------------------------------------

def _counts_script():
    text = (REPO / "scripts" / "patch-claw-certs.sh").read_text()
    return re.search(r"python3 - \"\$DB\" <<'PY'\n(.*?)\nPY\n", text, re.S).group(1)


def _counts(db):
    return subprocess.run([sys.executable, "-c", _counts_script(), str(db)],
                          capture_output=True, text=True)


def test_state_counts_absent_db_is_zero_and_not_created(tmp_path):
    db = tmp_path / "federation.db"
    out = _counts(db)
    assert out.returncode == 0 and set(json.loads(out.stdout).values()) == {0}
    assert not db.exists()


def test_state_counts_reads_tables(tmp_path):
    db = tmp_path / "federation.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE federation_peer (x)")
        conn.execute("INSERT INTO federation_peer VALUES (1)")
    out = _counts(db)
    assert out.returncode == 0 and json.loads(out.stdout)["federation_peer"] == 1


def test_state_counts_unreadable_db_fails_closed(tmp_path):
    db = tmp_path / "federation.db"
    db.write_bytes(b"this is not a sqlite database" * 100)
    out = _counts(db)
    assert out.returncode == 2 and out.stdout == "" and "unreadable" in out.stderr
