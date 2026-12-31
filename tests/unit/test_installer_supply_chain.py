"""Offline supply-chain tests. Never run a downloaded executable."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / ("install-" + name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


source = load("source")
artifact = load("pinned-artifact")


def release(names, link=False):
    data = io.BytesIO()
    with tarfile.open(mode="w:gz", fileobj=data) as tar:
        for name in names:
            info = tarfile.TarInfo(name)
            if link:
                info.type = tarfile.SYMTYPE
                info.linkname = "../outside"
            else:
                info.size = 4
            tar.addfile(info, io.BytesIO(b"test"))
    raw = data.getvalue()
    pin = {"url": "https://fixture.invalid/uv-test.tar.gz", "sha256": hashlib.sha256(raw).hexdigest()}
    return pin, lambda *args, **kwargs: io.BytesIO(raw)


def test_archive_download_is_bounded_and_never_executes_files(tmp_path):
    pin, opener = release(["uv-test/uv", "../outside", "uv-test/uvx"])
    dest = tmp_path / "bin"
    assert artifact.install_archive("uv", pin, dest, opener) == "installed_verified"
    assert artifact.install_archive("uv", pin, dest, opener) == "already_verified"
    assert sorted(p.name for p in dest.iterdir()) == ["uv", "uvx"]
    assert not (tmp_path / "outside").exists()
    for file in dest.iterdir():
        assert file.read_bytes() == b"test" and file.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize("names,link", [
    (["uv-test/uv"], False), (["uv-test/uv", "uv-test/uvx"], True),
    (["uv-test/uv", "uv-test/uv", "uv-test/uvx"], False)])
def test_incomplete_link_or_duplicate_has_no_partial_install(tmp_path, names, link):
    pin, opener = release(names, link)
    with pytest.raises(ValueError):
        artifact.install_archive("uv", pin, tmp_path, opener)
    assert not list(tmp_path.iterdir())


def test_preserve_existing_tool_and_reject_symlinks(tmp_path):
    pin, opener = release(["uv-test/uv", "uv-test/uvx"])
    existing = tmp_path / "uvx"
    existing.write_text("operator")
    with pytest.raises(ValueError):
        artifact.install_archive("uv", pin, tmp_path, opener)
    assert not (tmp_path / "uv").exists() and existing.read_text() == "operator"
    alias = tmp_path / "alias"
    alias.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError):
        artifact.install_archive("uv", pin, alias, opener)


@pytest.mark.parametrize("bad", ["", "0" * 64, "broken"])
def test_checksum_validation_before_unpack(tmp_path, bad, monkeypatch):
    pin, opener = release(["gtrace"])
    monkeypatch.setattr(tarfile, "open", lambda *a, **k: pytest.fail("unverified archive parsed"))
    with pytest.raises(ValueError):
        artifact.install_archive("gtrace", {**pin, "sha256": bad}, tmp_path, opener)
    assert not list(tmp_path.iterdir())


def test_download_error_is_sanitized_and_never_retried(tmp_path, monkeypatch, capsys):
    calls = []
    def fail(*args, **kwargs):
        calls.append(1)
        raise OSError("private-marker")
    monkeypatch.setattr(artifact, "install_archive", fail)
    monkeypatch.setattr(artifact.sys, "argv", ["installer", "uv", "--destination", str(tmp_path)])
    assert artifact.main() == 1
    assert calls == [1] and "private-marker" not in capsys.readouterr().err


def accounts(monkeypatch, path, members=(), primary=True, others=()):
    """Fake the account database for the directory's real owner and group."""
    from types import SimpleNamespace as NS
    info = path.stat()
    owner = NS(pw_name="owner", pw_uid=info.st_uid, pw_gid=info.st_gid if primary else info.st_gid + 1)
    entries = [owner] + [NS(pw_name=name, pw_uid=info.st_uid + 1 + i, pw_gid=info.st_gid)
                         for i, name in enumerate(others)]
    monkeypatch.setattr(artifact.pwd, "getpwuid", lambda uid: owner)
    monkeypatch.setattr(artifact.pwd, "getpwall", lambda: entries)
    monkeypatch.setattr(artifact.grp, "getgrgid",
                        lambda gid: NS(gr_name="owner", gr_gid=gid, gr_mem=list(members)))


@pytest.mark.parametrize("members,primary,others", [
    ((), True, ()),            # Ubuntu default: the owner's private primary group
    (("owner",), False, ()),   # a group whose only member is the owner
])
def test_group_writable_directory_of_a_private_group_is_accepted(tmp_path, monkeypatch, members, primary, others):
    pin, opener = release(["uv-test/uv", "uv-test/uvx"])
    dest = tmp_path / "bin"
    dest.mkdir()
    dest.chmod(0o775)
    accounts(monkeypatch, dest, members, primary, others)
    assert artifact.install_archive("uv", pin, dest, opener) == "installed_verified"
    assert artifact.install_archive("uv", pin, dest, opener) == "already_verified"
    assert sorted(p.name for p in dest.iterdir()) == ["uv", "uvx"]


@pytest.mark.parametrize("mode,members,others", [
    (0o775, ("owner", "colleague"), ()),   # the group has another member
    (0o775, (), ("colleague",)),           # another account's primary group
    (0o757, (), ()),                       # writable by everyone
    (0o777, (), ()),
])
def test_directory_writable_by_another_account_is_refused(tmp_path, monkeypatch, mode, members, others):
    pin, opener = release(["uv-test/uv", "uv-test/uvx"])
    dest = tmp_path / "bin"
    dest.mkdir()
    dest.chmod(mode)
    accounts(monkeypatch, dest, members, True, others)
    with pytest.raises(artifact.ArtifactError, match="writable by other accounts"):
        artifact.install_archive("uv", pin, dest, opener)
    assert not list(dest.iterdir())


def test_refusal_reason_is_reported_but_download_errors_stay_generic(tmp_path, monkeypatch, capsys):
    dest = tmp_path / "bin"
    dest.mkdir()
    dest.chmod(0o777)
    monkeypatch.setattr(artifact.sys, "argv", ["installer", "gtrace", "--destination", str(dest)])
    monkeypatch.setattr(artifact, "install", lambda *a, **k: pytest.fail("downloaded into an unsafe directory"))
    assert artifact.main() == 1
    err = capsys.readouterr().err
    assert "writable by other accounts" in err and f"chmod go-w '{dest}'" in err
    assert not err.rstrip().endswith(".")  # the command can be copied as printed


@pytest.mark.parametrize("component", ["uv", "gtrace"])
def test_platform_pins(component):
    for system in ("Linux", "Darwin"):
        for arch in ("arm64", "x86_64"):
            item = artifact.artifact_for(component, system, arch)
            assert re.fullmatch("[0-9a-f]{64}", item["sha256"])
            assert item["url"].startswith("https://github.com/") and "/latest/" not in item["url"]
    with pytest.raises(ValueError):
        artifact.artifact_for(component, "Linux", "unknown")


def test_existing_checkout_requires_matching_origin_commit_and_contents(tmp_path, monkeypatch):
    url = "https://github.com/example/source.git"
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()
    git("init", "-q", "--template=")
    git("remote", "add", "origin", url)
    file = tmp_path / "file"
    file.write_text("original")
    git("add", "file")
    git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
    revision = git("rev-parse", "HEAD")
    monkeypatch.setattr(source, "pin", lambda origin: (revision, []))
    source.acquire(tmp_path, url)
    for origin, commit in [(url + "other", revision), (url, "0" * 40)]:
        with pytest.raises(ValueError):
            source.verify(tmp_path, origin, commit, [])
    extra = tmp_path / "unknown.py"
    extra.touch()
    with pytest.raises(ValueError):
        source.acquire(tmp_path, url)
    extra.unlink()
    file.write_text("edited")
    with pytest.raises(ValueError):
        source.acquire(tmp_path, url)
    assert file.read_text() == "edited"
    source.verify(tmp_path, url, revision, [{"path": "file", "after_sha256": hashlib.sha256(b"edited").hexdigest()}])


def test_unknown_origin_and_bad_pins_never_start_git(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "git", lambda *args: pytest.fail("git invoked"))
    with pytest.raises(KeyError):
        source.acquire(tmp_path, "https://github.com/example/unknown.git")
    monkeypatch.setattr(source, "pin", lambda url: ("main", []))
    with pytest.raises(ValueError):
        source.acquire(tmp_path, "unused")


def test_build_environment_preserves_parent_but_not_provider_values():
    env = dict(os.environ, AWS_SECRET_ACCESS_KEY="fixture", ANTHROPIC_API_KEY="fixture",
               GITHUB_TOKEN="fixture", SSH_AUTH_SOCK="fixture", NODE_OPTIONS="fixture",
               CUSTOM_SECRET="fixture", PIP_FIND_LINKS="/vendor")
    result = subprocess.run(["bash", "-c", """
set -eu
source scripts/lib/installer-env.sh
netclaw_build env
test "$CUSTOM_SECRET" = fixture
"""], cwd=ROOT, env=env, check=True, capture_output=True, text=True)
    assert "fixture" not in result.stdout and "PIP_FIND_LINKS=/vendor" in result.stdout


def test_git_failure_propagates_even_when_caller_catches_it(tmp_path):
    result = subprocess.run(["bash", "-c", """
source scripts/lib/common.sh
source scripts/lib/install-steps.sh
MCP_DIR="$1"
clone_or_pull() { return 7; }
netclaw_pip_install() { echo unexpected; }
component_install_netbox || exit 42
""", "probe", str(tmp_path)], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 42 and "unexpected" not in result.stdout


def test_legacy_and_scoped_sources_are_all_pinned():
    combined = ""
    for name in ["lib/install-steps.sh", "lib/plan-special.sh", "lib/common.sh",
                 "integrations/checkpoint-enable.sh", "integrations/chrome-devtools-enable.sh"]:
        script = (ROOT / "scripts" / name).read_text()
        assert not re.search(r"(curl|wget).*\|\s*(?:sudo\s+)?(?:ba)?sh\b", script)
        assert not re.search(r"\bgit (?:clone|.*\bpull\b)|@latest\b|chrome@stable|sudo setcap", script)
        combined += script
    origins = re.findall(r'(?:clone_or_pull|clone_owned) [^\n]+?[" ](https://github.com/[^"\s]+\.git)', combined)
    assert set(origins) == set(json.loads((ROOT / "config/installer-sources.json").read_text())["sources"])
    for origin in origins:
        assert re.fullmatch("[0-9a-f]{40}", source.pin(origin)[0])
    for line in combined.splitlines():
        if "clone_or_pull " in line and "https://" in line:
            assert "|| return 1" in line or "|| exit 1" in line


@pytest.mark.parametrize("listener,ok", [
    ("127.0.0.1:5900", True), ("[::1]:5900", True), ("0.0.0.0:5900", False),
    ("*:5900", False), ("127.0.0.1:9999", False)])
def test_desktop_is_observed_without_running_skill_code(tmp_path, listener, ok):
    actions = tmp_path / "skills/computer-use/scripts"
    actions.mkdir(parents=True)
    for name in ("screenshot.sh", "click.sh", "setup-vnc.sh"):
        file = actions / name
        file.write_text('#!/bin/sh\necho unexpected\n')
        file.chmod(0o700)
    result = subprocess.run(["bash", "-c", """
set -eu
source scripts/lib/install-steps.sh
log_info() { echo "$1"; }
log_error() { echo "$1"; }
RUNTIME_HOME="$1"
ss() { echo "LISTEN 0 5 $LISTENER *:*"; echo "LISTEN 0 5 127.0.0.1:6080 *:*"; }
sudo() { echo unexpected; return 42; }
component_install_computer_use
""", "fixture", str(tmp_path)], cwd=ROOT, env={**os.environ, "LISTENER": listener},
                            capture_output=True, text=True)
    assert (result.returncode == 0) == ok
    assert "unexpected" not in result.stdout


def test_missing_hermes_uses_exact_revision_without_provider_keys(tmp_path):
    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\ntest -z "$GITHUB_TOKEN" || exit 99\nprintf "%s\\n" "$@"\n')
    uv.chmod(0o700)
    out = subprocess.check_output(["bash", "-c", """
set -eu
source scripts/lib/install-steps.sh
NETCLAW_DIR="$PWD"
log_info() { :; }
clone_or_pull() { echo "$1 $2"; }
_install_pinned_hermes
"""], cwd=ROOT, env={**os.environ, "HOME": str(tmp_path), "PATH": str(tmp_path) + ":" + os.environ["PATH"],
                     "GITHUB_TOKEN": "fixture"}, text=True)
    revision = json.loads((ROOT / "config/hermes-hud-compatibility.json").read_text())["revision"]
    url = "https://github.com/NousResearch/hermes-agent.git"
    assert source.pin(url) == (revision, [])
    assert "hermes-" + revision + " " + url in out
    assert "--editable" in out and out.strip().endswith("hermes-" + revision + "[mcp]")
    assert "--force" not in out
    assert "--overrides" in out and "security-overrides.txt" in out
