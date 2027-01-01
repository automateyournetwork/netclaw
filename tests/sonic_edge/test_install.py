import os
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INSTALL = ROOT / "scripts" / "sonic-edge" / "install.sh"
BUILD = ROOT / "deploy" / "sonic-edge" / "build.sh"
ON_SWITCH = ROOT / "deploy" / "sonic-edge" / "on-switch.sh"


def test_scripts_are_executable_enough_to_parse():
    for path in (INSTALL, BUILD, ON_SWITCH):
        text = path.read_text()
        assert text.startswith("#!")
        subprocess.run(["bash", "-n", str(path)], check=True)


def test_install_help_and_dry_run_check():
    help_out = subprocess.run(["bash", str(INSTALL), "--help"], check=True, capture_output=True, text=True)
    assert "install" in help_out.stdout
    env = os.environ.copy()
    proc = subprocess.run(
        ["bash", str(INSTALL), "--dry-run", "status"],
        check=True,
        capture_output=True,
        text=True,
        env=env,
        cwd=str(ROOT),
    )
    assert "dry-run" in proc.stdout


def test_on_switch_usage():
    proc = subprocess.run(["bash", str(ON_SWITCH)], capture_output=True, text=True)
    assert proc.returncode == 2
    assert "load|start|status|stop|uninstall" in proc.stderr


def test_env_examples_have_no_secret_values():
    example = (ROOT / "deploy" / "sonic-edge" / "edge.env.example").read_text()
    secrets = (ROOT / "deploy" / "sonic-edge" / "edge.secrets.env.example").read_text()
    assert "NETCLAW_SONIC_MODE=read-only" in example
    for line in secrets.splitlines():
        if "API_KEY=" in line:
            assert line.strip().endswith("=") or line.strip().startswith("#")
