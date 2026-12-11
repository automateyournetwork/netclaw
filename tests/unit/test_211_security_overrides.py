"""Spec 211 (F-001): security-floor overrides for the upstream-pinned Hermes companion.

Upstream Hermes v0.21.6 exact-pins certifi, PyJWT, Pillow, mcp, httpx2/httpcore2
and opentelemetry-api at vulnerable versions. config/security-overrides.txt
raises them through `uv pip install --override`; the operator can add, replace,
remove or (loudly) disable them. Policy: docs/DEPENDENCY-POLICY.md. Stdlib only.
"""
import io
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/lib"))
import security_overrides as so

CONSTRAINTS = ROOT / "config/hermes-hud-agent-constraints.txt"
# Lowest versions with no known advisory (osv-scanner 2.7.1, 2026-12-10).
FLOORS = {"certifi": "2026.10.18", "pyjwt": "2.15.0", "pillow": "13.0.0", "mcp": "2.2.0",
          "httpx2": "2.12.0", "httpcore2": "2.10.0", "opentelemetry-api": "1.45.2"}
HASHED_LOCKS = ["dingtalk", "feishu", "google-chat", "teams", "telegram"]


def _v(text):
    return tuple(int(p) for p in re.findall(r"\d+", text)[:3])


def _pins(path):
    pins = {}
    for line in path.read_text().splitlines():
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)", line)
        if m:
            pins[so.canonical(m.group(1))] = m.group(2)
    return pins


def test_tracked_overrides_are_exact_pins_at_or_above_fixed():
    entries, removed = so.parse(ROOT / so.TRACKED)
    assert not removed
    for name, line in entries.items():
        assert re.fullmatch(r"[a-z0-9-]+==[0-9][0-9.]*", line.lower()), line
    for name, fixed in FLOORS.items():
        assert name in entries, name
        assert _v(entries[name].split("==")[1]) >= _v(fixed), entries[name]


def test_constraints_and_locks_agree_with_overrides():
    entries, _ = so.parse(ROOT / so.TRACKED)
    wanted = {name: line.split("==")[1] for name, line in entries.items()}
    files = [CONSTRAINTS] + [ROOT / f"installer/native-comms/hermes/{c}.txt" for c in HASHED_LOCKS]
    for path in files:
        pins = _pins(path)
        for name, version in wanted.items():
            if name in pins:
                assert pins[name] == version, f"{path.name}: {name}=={pins[name]} != {version}"


def _args(tmp_path, **kw):
    stream = io.StringIO()
    args = so.uv_args(ROOT, CONSTRAINTS, stream=stream, **kw)
    files = dict(zip(args[::2], args[1::2]))
    constraints = Path(files["-c"]).read_text()
    overrides = Path(files["--override"]).read_text() if "--override" in files else ""
    return constraints, overrides, stream.getvalue()


def test_default_applies_tracked_overrides_and_drops_constraint_pins(tmp_path):
    constraints, overrides, log = _args(tmp_path, user_file="", disabled=False)
    assert "certifi==2026.10.18" in overrides and "pyjwt==2.15.0" in overrides
    assert not re.search(r"^(certifi|pyjwt|pillow|mcp|httpx2)==", constraints, re.MULTILINE)
    assert re.search(r"^aiohttp==", constraints, re.MULTILINE)  # unrelated pins kept
    assert "WARNING" not in log


def test_opt_out_warns_and_installs_upstream_pins(tmp_path):
    constraints, overrides, log = _args(tmp_path, user_file="", disabled=True)
    assert overrides == ""
    assert "WARNING" in log and "DISABLED" in log
    # Dropped from constraints as well, so the upstream exact pins can resolve.
    assert not re.search(r"^certifi==", constraints, re.MULTILINE)


def test_env_switch_values(monkeypatch):
    for value in ("off", "OFF", "0", "false", "no", "disabled"):
        assert so.disabled_by_env(value)
    for value in ("", "on", "1"):
        assert not so.disabled_by_env(value)


def test_operator_file_adds_replaces_and_removes(tmp_path):
    user = tmp_path / "mine.txt"
    user.write_text("# site pins\ncertifi==2026.11.20\n!pillow\nidna==3.21  # extra\n")
    constraints, overrides, log = _args(tmp_path, user_file=str(user), disabled=False)
    assert "certifi==2026.11.20" in overrides and "certifi==2026.10.18" not in overrides
    assert "idna==3.21" in overrides
    assert "pillow" not in overrides
    assert not re.search(r"^(pillow|idna)==", constraints, re.MULTILINE)
    assert "removes security floors for: pillow" in log


def test_operator_file_must_exist(tmp_path):
    with pytest.raises(ValueError):
        so.uv_args(ROOT, CONSTRAINTS, user_file=str(tmp_path / "missing.txt"), stream=io.StringIO())


def test_operator_file_rejects_options(tmp_path):
    user = tmp_path / "bad.txt"
    user.write_text("--index-url https://example.invalid/simple\n")
    with pytest.raises(ValueError):
        so.parse(user)


def test_installer_passes_overrides():
    text = (ROOT / "scripts/install-hermes-hud-agent.py").read_text()
    assert "uv_args(" in text and "*pins" in text
    assert "--dep-overrides" in text and "--no-security-overrides" in text
    harness = (ROOT / "scripts/lib/setup_harness.py").read_text()
    assert "--dep-overrides" in harness and "--no-security-overrides" in harness
