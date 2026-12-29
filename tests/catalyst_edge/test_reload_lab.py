import sys, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "catalyst-edge"))
import catalyst_edge as ce          # noqa: E402
import catalyst_edge_reload as rl   # noqa: E402


def run(args, env_mode=None):
    import os
    env = {k: v for k, v in os.environ.items() if k != "NETCLAW_EDGE_MODE"}
    # A documentation address and fixture credentials: these tests are refused before any connection; a clean checkout has no .env.
    for key, value in (("C9K_HOST", "192.0.2.1"), ("C9K_USERNAME", "fixture"), ("C9K_PASSWORD", "fixture")):
        env.setdefault(key, value)
    if env_mode:
        env["NETCLAW_EDGE_MODE"] = env_mode
    return subprocess.run([sys.executable, str(ROOT / "scripts/catalyst-edge/catalyst_edge_reload.py"), *args], capture_output=True, text=True, env=env, timeout=60)


def test_the_normal_cli_still_refuses_reload():
    assert ce.FORBIDDEN.match("reload") and ce.FORBIDDEN.match("  write erase") and ce.FORBIDDEN.match("format flash:")


def test_reload_needs_lab_mode():
    r = run(["reload", "--lab-owner-approved"], env_mode="production")
    assert r.returncode == 3 and "not 'lab'" in r.stdout


def test_reload_needs_the_owner_flag():
    r = run(["reload"], env_mode="lab")
    assert r.returncode == 3 and "--lab-owner-approved" in r.stdout


def test_config_compare_ignores_noise_but_keeps_real_lines():
    a = "Building configuration...\nCurrent configuration : 1\n!\nhostname x\napp-hosting appid netclaw_edge\n start\nend\n"
    b = "! Last configuration change at 1\nhostname x\napp-hosting appid netclaw_edge\n start\nend\n"
    assert rl.cfg_lines(a) == rl.cfg_lines(b)
    assert " start" in rl.cfg_lines(a)
    assert rl.cfg_lines(a) != rl.cfg_lines(a + "iox\n")
