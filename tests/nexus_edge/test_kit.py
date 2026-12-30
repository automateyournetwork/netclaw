"""The release must be built from a reviewed tree, without local artifacts."""

import importlib.util
from pathlib import Path
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[2]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


kit = module("nexusclaw_kit", "scripts/catalyst-edge/nexusclaw_kit.py")
host = module("preflight", "deploy/catalyst-edge/nexus/preflight.py")


@pytest.mark.parametrize(
    "bad",
    [
        ".env",
        "foo.key",
        "events.log",
        "config.json",
        "risk.db",
        "../oops.py",
        "tests/a.py",
        "nxos/static/scenarios.js",
        "nxos/replay.py",
        "nxos/test_probe.py",
        "nxos/fixtures.json",
        "__pycache__/a.pyc",
    ],
)
def test_no_private_state_or_builder_input(bad):
    assert not kit.allowed(kit.EDGE + "/" + bad)


def test_reviewed_blobs_only(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Nexus", "-c", "user.email=dev@example.test", *args], cwd=repo
        )

    git("init", "-q")
    for name in kit.EXACT:
        src = repo / name
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text("2.2.8" if name == "VERSION" else "approved")
    (repo / kit.EDGE / "README.md").write_text("Operator guide")
    git("add", ".")
    git("commit", "-qm", "review")
    commit = git("rev-parse", "HEAD").strip().decode()
    (repo / "VERSION").write_text("0.0.0")
    (repo / kit.NEXUS / ".env").write_text("local only")
    dest = tmp_path / "build"
    assert kit.stage(commit, dest, repo) == "2.2.8"
    assert not (dest / kit.NEXUS / ".env").exists()
    assert not list(dest.rglob(".git"))
    assert not (dest / kit.EDGE / "README.md").exists()
    assert (dest / kit.NEXUS).stat().st_mode & 0o005 == 0o005
    with pytest.raises(ValueError):
        kit.stage("HEAD", dest, repo)
    link = repo / kit.EDGE / "nxos" / "local.py"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(repo / "VERSION")
    git("add", "-f", str(link))
    git("commit", "-qm", "invalid link")
    with pytest.raises(ValueError, match="Unexpected source entry"):
        kit.stage(git("rev-parse", "HEAD").strip().decode(), tmp_path / "other", repo)


def test_preflight_is_explicit_about_virtual_proof():
    manifest = dict(profile="nxos", images={name: dict(layer_bytes=512 * 1024**2) for name in kit.TAGS})
    assert host.validate(manifest, 12, 2200, 2048, True, "x86_64")["ok"]
    assert host.validate(manifest, 16, 2200, 2048, False, "x86_64")["ok"]
    manifest["files"] = {"nexusclaw-peer.tar": {"bytes": 120 * 1024**2}}
    assert host.validate(manifest, 12, 2200, 900, True, "x86_64", peer_update=True)["ok"]
    assert not host.validate(manifest, 12, 2200, 900, True, "x86_64")["ok"]
    failed = host.validate(manifest, 12, 512, 1024, False, "arm64")
    assert len(failed["issues"]) == 4 and not failed["ok"]
    with pytest.raises(ValueError):
        host.validate(dict(manifest, images={}), 16, 2200, 2048, False, "x86_64")


def test_peer_update_only_credits_shared_layer_chain():
    size = 100 * 1024**2
    peer = dict(layer_bytes=3 * size, layers=[dict(id=k, bytes=size) for k in "abc"])
    data = dict(
        profile="nxos",
        images={"netclaw-edge": dict(layer_bytes=size), "nexusclaw-peer": peer},
        files={"nexusclaw-peer.tar": {"bytes": size}},
    )

    def check(chain):
        return host.validate(data, 12, 3000, 500, True, "amd64", True, chain)

    assert not check("")["ok"] and check("abc")["ok"]
    assert check("axc")["required_mib"] == 492 and check("xbc")["required_mib"] == 592


def test_rolling_edge_sizing_accounts_for_temporary_archive_and_existing_layers():
    mib = 1024**2
    ui = dict(layer_bytes=500 * mib, layers=[dict(id="a", bytes=490 * mib), dict(id="b", bytes=10 * mib)])
    manifest = dict(
        profile="nxos",
        images={"netclaw-edge": ui, "nexusclaw-peer": dict(layer_bytes=mib)},
        files={"netclaw-edge.tar": dict(bytes=170 * mib)},
    )
    args = (manifest, 12, 3200, 500, True, "amd64")
    assert host.validate(*args, edge_update=True, cached=["a"])["required_mib"] == 372
    assert not host.validate(*args, edge_update=True, cached=["b"])["ok"]
    with pytest.raises(ValueError):
        host.validate(*args, edge_update=True, peer_update=True)
    ui["layers"][0]["bytes"] = -1
    with pytest.raises(ValueError):
        host.validate(*args, edge_update=True, cached=["a"])


@pytest.mark.parametrize(
    "key,sample,expected,absent",
    [
        (
            "interface",
            "Vlan77 forward-enabled protocol-up/link-up/admin-up",
            "forwardenabled",
            "forward-enabled",
        ),
        ("l2", "10 0000.0000.0001 192.0.2.1 BGP -- 0 192.0.2.2 (Label: 120)", "192.0.2.2", "Label"),
    ],
)
def test_genie_format_diagnostic_never_replaces_the_native_count(key, sample, expected, absent):
    parser = module("verify_genie", "deploy/catalyst-edge/nexus/verify_genie.py")

    class Fixture:
        def parse(self, cmd, output):
            assert cmd == parser.COMMANDS[key] and expected in output and absent not in output
            return {"interface": {"a": {"host_ip": "192.0.2.1"}, "b": {"host_ip": "192.0.2.2"}}}

    assert parser.coverage(Fixture(), key, sample, 1)["variant_count"] == 2
    assert not parser.coverage(Fixture(), key, sample, 2)
    assert not parser.coverage(Fixture(), key, sample + " not-a-known-format", 1)
    assert not parser.coverage(Fixture(), key, sample, None)
    assert not parser.coverage(None, key, sample, 1)
