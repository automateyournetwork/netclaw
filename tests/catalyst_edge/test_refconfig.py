import pathlib, re, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
CFG = ROOT / "deploy/catalyst-edge/parent-switch-reference.cfg"


def test_reference_config_matches_the_installer_manifest():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/catalyst-edge/catalyst_edge_refconfig.py"), "--check"])
    assert r.returncode == 0, "run: python3 scripts/catalyst-edge/catalyst_edge_refconfig.py"


def _commands():
    return [l.strip().lower() for l in CFG.read_text().splitlines() if l.strip() and not l.lstrip().startswith("!")]


def test_no_destructive_commands_in_applied_or_removal_lines():
    removal = [l[1:].strip().lower() for l in CFG.read_text().splitlines() if l.startswith("! ") and not l.startswith("! =")]
    for line in _commands() + removal:
        assert not re.match(r"(reload|write erase|erase |format |delete )", line), line


def test_secrets_are_placeholders_only():
    for line in _commands():
        if " password " in f" {line} " or "auth sha" in line or "priv aes" in line:
            assert re.search(r"<[a-z0-9_]+>", line), line
