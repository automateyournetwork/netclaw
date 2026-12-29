"""Provisioning of the on-box members (deploy/catalyst-edge/risk_init.py): every skill requirement is satisfied by the member's
own env, secrets live only in member env files, and the missing system packages (ssh, pgrep) are handled. Offline: no network,
no device, no real member."""
import importlib.util
import json
import os
import pathlib
import stat
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy" / "catalyst-edge"))
import risk_init as ri  # noqa: E402
import risk_bootstrap as rb  # noqa: E402

DEFAULT_MEMBERS = ["cve", "psirt", "netbox", "pyats", "jev"]
SECRETS = {"NETBOX_URL": "https://nb.example", "NETBOX_TOKEN": "nbt_SECRET-NB", "NVD_API_KEY": "SECRET-NVD",
           "CISCO_PSIRT_OPENVULN_API_KEY": "SECRET-PSIRT-ID", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET": "SECRET-PSIRT-SEC"}


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A fake data volume with the repository as the delivered source tree."""
    data = tmp_path / "data"
    data.mkdir()
    edge = {"ANTHROPIC_API_KEY": "sk-test", "NETCLAW_EDGE_HOSTNAME": "cat9300", "C9K_HOST": "172.31.254.1", "C9K_USERNAME": "svc",
            "C9K_PASSWORD": "swpw", **SECRETS}
    (data / "edge.env").write_text(ri.dotenv(edge))
    for name, value in (("DATA", data), ("SOURCE", ROOT), ("VENVS", data / "venvs"), ("EDGE_ENV", data / "edge.env"),
                        ("MEMBER_SECRET_DIR", data / "secrets")):
        monkeypatch.setattr(ri, name, value)
    monkeypatch.setenv("NETCLAW_PROFILES_PYTHON", sys.executable)
    return data


def stage_all(box):
    cfg = ri.settings()
    ms = {k: v for k, v in ri.edge_values().items() if k in ("ANTHROPIC_API_KEY", "HTTPS_PROXY", "NO_PROXY")}
    out = {}
    for m in cfg["members"]:
        home, scope = ri.stage_member(cfg, m, ms)
        out[m] = (home, scope, ri.read_env(home / ".env"))
    return cfg, ms, out


def load_profiles():
    spec = importlib.util.spec_from_file_location("in2n_profiles_t", ROOT / "scripts/in2n-profiles.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_default_member_set_is_the_four_the_live_box_runs(box):
    assert ri.settings()["members"] == DEFAULT_MEMBERS


def test_every_requirement_of_every_scoped_skill_is_provided_by_the_member_env(box):
    """The live bug: nvd-cve needed NVD_MCP_SCRIPT and netbox-reconcile PYATS_TESTBED_PATH, neither provisioned, so the Border
    refused to route to the member. Derived from the staged SKILL.md files, so it cannot drift from the skills."""
    _, _, staged = stage_all(box)
    profiles = load_profiles()
    for member, (home, scope, env) in staged.items():
        assert scope, member
        for skill in scope:
            req = ri.skill_requires_env(home / "workspace/skills" / skill / "SKILL.md")
            missing = [k for k in req if not env.get(k)]
            assert not missing, f"member {member}: skill {skill} requires {missing} which the member env does not provide"
        # the profile gate (any-of) is satisfied too
        meta = profiles.PROFILE_MATCHERS.get(ri.PROFILE_OF[member], {}) if member not in ri.FIXED_SCOPE else {}   # jev: fixed scope, no profile
        assert not meta.get("requires_env") or any(env.get(k) for k in meta["requires_env"]), member
        assert ri.requirement_gaps(member, scope, env, home / "workspace/skills") == {}


def test_script_paths_come_from_the_installer_contract_and_exist(box):
    contract = json.loads((ROOT / "config/installer-access.json").read_text())["components"]
    for member, comp in ri.MEMBER_COMPONENT.items():
        rule = contract[comp]
        got = ri.component_scripts(member)
        assert got == {rule["script_env"]: str(ROOT / rule["script"])}, member
        # The component sources are git-ignored clones the installer fetches: a clean checkout has none, but a present clone must hold the script.
        clone = ROOT.joinpath(*pathlib.Path(rule["script"]).parts[:2])
        if clone.is_dir():
            assert pathlib.Path(next(iter(got.values()))).is_file(), (member, got)
        assert ri.FALLBACK_SCRIPTS[member] == {rule["script_env"]: rule["script"]}, f"FALLBACK_SCRIPTS drifted for {member}"
    assert ri.component_scripts("cve")["NVD_MCP_SCRIPT"].endswith("mcp-servers/mcp-nvd/mcp_nvd/main.py")


def test_scripts_fall_back_when_the_contract_file_is_not_delivered(box, monkeypatch, tmp_path):
    monkeypatch.setattr(ri, "SOURCE", tmp_path / "nosrc")
    assert ri.component_scripts("cve") == {"NVD_MCP_SCRIPT": str(tmp_path / "nosrc/mcp-servers/mcp-nvd/mcp_nvd/main.py")}


def test_netbox_member_needs_no_pyats_testbed_and_the_edge_note_is_in_its_copy_only(box):
    _, _, staged = stage_all(box)
    home, scope, env = staged["netbox"]
    assert "PYATS_TESTBED_PATH" not in env and "PYATS_MCP_SCRIPT" not in env and "NETCLAW_PASSWORD" not in env   # no switch access
    text = (home / "workspace/skills/netbox-reconcile/SKILL.md").read_text()
    assert "PYATS_TESTBED_PATH" not in text.split("\n---", 2)[0] and "NETBOX_MCP_SCRIPT" in text.split("\n---", 2)[0]
    assert "Edge RISK member note" in text and text.startswith("---\nname: netbox-reconcile")
    original = (ROOT / "workspace/skills/netbox-reconcile/SKILL.md").read_text()
    assert "PYATS_TESTBED_PATH" in original.split("\n---", 2)[0] and "Edge RISK member note" not in original   # repo untouched
    # staging again is idempotent
    ri.stage_member(ri.settings(), "netbox", {"ANTHROPIC_API_KEY": "sk-test"})
    assert (home / "workspace/skills/netbox-reconcile/SKILL.md").read_text().count("Edge RISK member note") == 1


def test_pyats_member_has_its_switch_access_and_aetest_paths(box):
    _, _, staged = stage_all(box)
    _, _, env = staged["pyats"]
    assert env["PYATS_MCP_SCRIPT"].endswith("scripts/pyats-stdio.py") and pathlib.Path(env["PYATS_MCP_SCRIPT"]).is_file()
    assert env["PYATS_VENV"] == env["NETCLAW_PYATS_VENV"] and env["NETCLAW_PYATS_TESTS"].endswith("deploy/catalyst-edge")
    assert env["NETCLAW_USERNAME"] == "svc" and env["NETCLAW_PASSWORD"] == "swpw" and env["C9K_HOST"] == "172.31.254.1"
    assert pathlib.Path(env["PYATS_TESTBED_PATH"]).is_file()
    assert (pathlib.Path(env["NETCLAW_PYATS_TESTS"]) / "pyats_tests/edge_checks.py").is_file()


def test_credentials_land_only_in_the_owning_members_private_env(box):
    cfg, ms, staged = stage_all(box)
    owner = {"NETBOX_TOKEN": "netbox", "NETBOX_URL": "netbox", "NVD_API_KEY": "cve", "CISCO_CLIENT_ID": "psirt", "CISCO_CLIENT_SECRET": "psirt"}
    secret_values = {"nbt_SECRET-NB", "SECRET-NVD", "SECRET-PSIRT-ID", "SECRET-PSIRT-SEC"}
    for member, (home, _, env) in staged.items():
        assert mode(home / ".env") == 0o600 and mode(home) == 0o700
        text = (home / ".env").read_text()
        for key, who in owner.items():
            assert (key in env) == (who == member), (member, key)
        for value in secret_values:
            assert (value in text) == (
                (value == "nbt_SECRET-NB" and member == "netbox") or (value == "SECRET-NVD" and member == "cve")
                or (value.startswith("SECRET-PSIRT") and member == "psirt")), (member, value)
    assert staged["psirt"][2]["CISCO_CLIENT_ID"] == "SECRET-PSIRT-ID" and "CISCO_PSIRT_OPENVULN_API_KEY" not in staged["psirt"][2]
    # the Border's env (what the Border and its agent run with) holds none of them
    border = ri.dotenv(ri.border_env(cfg, ms, {"openclaw": "t1", "border_mcp": "t2"}))
    for value in secret_values | {"swpw"}:
        assert value not in border
    for key in ("NETBOX_TOKEN", "NVD_API_KEY", "CISCO_CLIENT_ID", "NETCLAW_PASSWORD", "C9K_PASSWORD"):
        assert key not in border
    assert not any(secret in json.dumps(ri.member_servers(m)) for m in cfg["members"] for secret in secret_values)


def test_secret_files_win_over_edge_env_and_migration_does_not_edit_edge_env(box, capsys):
    before = (box / "edge.env").read_text()
    moved = ri.migrate_member_secrets()
    assert moved == {"netbox": ["NETBOX_TOKEN", "NETBOX_URL"], "cve": ["NVD_API_KEY"],
                     "psirt": ["CISCO_PSIRT_OPENVULN_API_KEY", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET"]}
    assert (box / "edge.env").read_text() == before
    for member in moved:
        f = box / "secrets" / f"{member}.env"
        assert mode(f) == 0o600 and mode(f.parent) == 0o700
    assert not (box / "secrets/pyats.env").exists()
    # now edge.env can lose the credentials entirely and provisioning still works
    (box / "edge.env").write_text(ri.dotenv({k: v for k, v in ri.edge_values().items() if k not in SECRETS}))
    assert ri.member_secret_values("netbox") == {"NETBOX_URL": "https://nb.example", "NETBOX_TOKEN": "nbt_SECRET-NB"}
    _, _, staged = stage_all(box)
    assert staged["cve"][2]["NVD_API_KEY"] == "SECRET-NVD" and staged["psirt"][2]["CISCO_CLIENT_SECRET"] == "SECRET-PSIRT-SEC"
    assert "NETBOX_TOKEN" not in (box / "edge.env").read_text()
    (box / "secrets/cve.env").write_text(ri.dotenv({"NVD_API_KEY": "rotated"}))
    assert ri.member_secret_values("cve") == {"NVD_API_KEY": "rotated"}


def test_missing_credentials_are_reported_at_provisioning_not_hidden(box, capsys):
    (box / "edge.env").write_text(ri.dotenv({"ANTHROPIC_API_KEY": "sk-test"}))
    _, _, staged = stage_all(box)
    out = capsys.readouterr().out
    assert "member psirt: skill cisco-psirt-advisories requires env CISCO_CLIENT_ID, CISCO_CLIENT_SECRET" in out
    assert "CISCO_CLIENT_ID" not in staged["psirt"][2] and "secrets/psirt.env" in out      # an empty value is not 'provisioned'
    assert not [l for l in out.splitlines() if "member cve:" in l and "NVD_MCP_SCRIPT" in l]


# ---- system packages -------------------------------------------------------------------------------------------------------
def test_dockerfile_installs_openssh_and_procps():
    text = (ROOT / "deploy/catalyst-edge/Dockerfile").read_text()
    apt = [l for l in text.splitlines() if "apt-get install" in l][0]
    assert "openssh-client" in apt and "procps" in apt


def test_bootstrap_installs_missing_system_packages_once_and_skips_when_present(monkeypatch):
    said, ran = [], []
    monkeypatch.setattr(rb, "say", said.append)
    monkeypatch.setattr(rb, "run", lambda cmd, **kw: ran.append(cmd) or "")
    monkeypatch.setattr(rb, "apt_env", lambda: {})
    monkeypatch.setattr(rb.shutil, "which", lambda t: None)
    rb.step_system_packages()
    assert ran[0][:2] == ["apt-get", "update"] and ran[1][:3] == ["apt-get", "install", "-y"] and ran[1][-2:] == ["openssh-client", "procps"]
    ran.clear()
    monkeypatch.setattr(rb.shutil, "which", lambda t: "/usr/bin/" + t if t == "ssh" else None)
    rb.step_system_packages()
    assert ran[1][-1:] == ["procps"] and "openssh-client" not in ran[1]
    ran.clear()
    monkeypatch.setattr(rb.shutil, "which", lambda t: "/usr/bin/" + t)
    rb.step_system_packages()
    assert ran == [] and "present" in said[-1]
    assert rb.step_system_packages.__name__ == "step_system_packages" and "step_system_packages" in (ROOT / "deploy/catalyst-edge/risk_bootstrap.py").read_text().split("def main")[1]


def test_bootstrap_system_package_failure_is_not_fatal_and_says_what_is_missing(monkeypatch):
    said = []
    monkeypatch.setattr(rb, "say", said.append)
    monkeypatch.setattr(rb, "apt_env", lambda: {})
    monkeypatch.setattr(rb.shutil, "which", lambda t: None)

    def boom(cmd, **kw):
        raise SystemExit("step failed (100): apt-get")
    monkeypatch.setattr(rb, "run", boom)
    rb.step_system_packages()
    assert "could not install openssh-client procps" in said[-1] and "pyATS needs ssh" in said[-1]


def test_status_survives_a_missing_pgrep(box, monkeypatch, capsys, tmp_path):
    import risk_warm
    monkeypatch.setattr(risk_warm, "client_call", lambda *a, **k: {"ok": False, "error": "warmer_unreachable"})

    def no_pgrep(cmd, **kw):
        raise FileNotFoundError(2, "No such file or directory", "pgrep")
    monkeypatch.setattr(ri.subprocess, "run", no_pgrep)
    proc = tmp_path / "proc"
    for pid, cmdline in (("11", b"python\0federation-control.py\0run\0"), ("12", b"openclaw\0gateway\0run\0"),
                         ("13", b"python\0in2n-member.py\0"), ("14", b"python\0in2n-member.py\0"), (str(os.getpid()), b"risk_init.py\0status\0in2n-member.py")):
        (proc / pid).mkdir(parents=True)
        (proc / pid / "cmdline").write_bytes(cmdline)
    (proc / "self").mkdir()
    monkeypatch.setattr(ri, "count_processes", lambda pattern, proc=proc, _f=ri.count_processes: _f(pattern, proc))
    assert ri.status() == 0
    out = capsys.readouterr().out
    assert "federation-control.py: 1 process(es)" in out and "openclaw: 1 process(es)" in out and "in2n-member.py: 2 process(es)" in out


def test_count_processes_prefers_pgrep_when_present(monkeypatch):
    class R:
        stdout = "7\n"
    monkeypatch.setattr(ri.subprocess, "run", lambda *a, **k: R())
    assert ri.count_processes("x") == 7


def test_border_has_its_own_federation_identity_and_secured_channels(box):
    """The Itential gateway Border is as65001-4.4.4.4 and enforces certificate-secured channels; the Edge must not reuse that
    identity and must enforce too (spec 9000, 2026-12-24)."""
    cfg = ri.settings() if hasattr(ri, "settings") else {"risk": "r", "cluster": "c"}
    env = ri.border_env({"risk": "r", "cluster": "c"}, {}, {"openclaw": "t1", "border_mcp": "t2"})
    assert (env["NETCLAW_LOCAL_AS"], env["NETCLAW_ROUTER_ID"]) == ("65010", "10.10.20.182")
    assert (env["NETCLAW_LOCAL_AS"], env["NETCLAW_ROUTER_ID"]) != ("65001", "4.4.4.4")
    assert env["N2N_CERT_MODE"] == "enforce"
