#!/usr/bin/env python3
"""Administer the NetClaw Qualys integration without AI (spec 216).

Subcommands
  tools          print the NetClaw allowlist and the denied upstream tools
  policy-check   validate config/qualys-policy.json; with the venv present, start the
                 launcher in-process (no API call) and compare its tools/list
  diagnose       venv, pinned versions, qualys-cli profile, OS keyring, environment
                 credentials, registration; --live adds a read-only `qualys-cli doctor`
  report         VM / PC / coverage report for an approved inventory, from saved tool
                 responses (--from-dir) or live read-only qualys-cli calls (--live)

Secrets are never printed: the keyring check reports present/absent only.
Exit codes: 0 ok, 1 findings/failure, 2 usage.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10: parse through the component venv (3.11+)
    tomllib = None

REPO = Path(__file__).resolve().parent.parent
SERVER_DIR = REPO / "mcp-servers" / "qualys-mcp"
POLICY = REPO / "config" / "qualys-policy.json"
sys.path.insert(0, str(SERVER_DIR))
import qualys_assess as qa  # noqa: E402

SECRET_ENV = ("QUALYS_PASSWORD", "QUALYS_TOKEN")
_ERR_TYPES = {2: "configuration_error", 3: "auth_error", 4: "not_found", 5: "rate_limit", 6: "timeout", 7: "server_error"}


def home() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


def venv_dir() -> Path:
    return Path(os.environ.get("QUALYS_VENV") or SERVER_DIR / ".venv")


def venv_python() -> Path:
    return venv_dir() / "bin" / "python"


def cli_path() -> Path:
    return venv_dir() / "bin" / "qualys-cli"


def profile_name() -> str:
    return (os.environ.get("QUALYS_PROFILE") or "").strip() or "default"


def load_policy() -> dict:
    return json.loads(POLICY.read_text(encoding="utf-8"))


def child_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV}
    env["QUALYS_OUTPUT_MODE"] = "agentic"
    return env


class Report:
    def __init__(self):
        self.lines: list[tuple[str, str]] = []

    def add(self, level: str, msg: str):
        self.lines.append((level, msg))
        print(f"[{level}] {msg}")

    @property
    def failed(self) -> bool:
        return any(level == "FAIL" for level, _ in self.lines)


# -------------------------------------------------------------------- tools --

def cmd_tools(_args) -> int:
    pol = load_policy()
    print(f"{pol['package']['name']} {pol['package']['version']} (pinned); write guard {pol['write_guard']}")
    print("Allowed:")
    for k, v in pol["allowed_tools"].items():
        print(f"  {k:28} {v}")
    print("Denied:")
    for k, v in pol["denied_tools"].items():
        print(f"  {k:28} {v}")
    return 0


def policy_findings(pol: dict) -> list[str]:
    out = []
    allowed, denied = set(pol.get("allowed_tools", {})), set(pol.get("denied_tools", {}))
    if "qualys_cli" in allowed or "qualys_cli" not in denied:
        out.append("qualys_cli must be denied")
    if allowed & denied:
        out.append(f"tools both allowed and denied: {sorted(allowed & denied)}")
    if pol.get("write_guard", {}).get("QUALYS_MCP_DENY_WRITE") != "1":
        out.append("write_guard.QUALYS_MCP_DENY_WRITE must be '1'")
    mods = set(pol.get("write_guard", {}).get("QUALYS_MCP_ALLOWED_MODULES", "").split(","))
    if not mods or not mods <= {"vm", "pc", "doctor"}:
        out.append(f"allowed modules must be a subset of vm,pc,doctor (got {sorted(mods)})")
    forbidden_words = ("launch", "create", "delete", "update", "cancel", "remediat", "patch", "scan_list", "qualys_cli")
    for t in allowed:
        if any(w in t for w in forbidden_words):
            out.append(f"allowlisted tool {t!r} has a write- or pass-through-shaped name")
    return out


def cmd_policy_check(args) -> int:
    pol = load_policy()
    findings = policy_findings(pol)
    for f in findings:
        print(f"[FAIL] {f}")
    if not venv_python().exists():
        print(f"[SKIP] component venv not installed ({venv_dir()}); static policy check only")
        return 1 if findings else 0
    code = ("import asyncio,json,sys; sys.path.insert(0, sys.argv[1]); import netclaw_qualys_server as s;"
            "u=s.build_server(); print(json.dumps(sorted(t.name for t in asyncio.run(u.mcp.list_tools()))))")
    proc = subprocess.run([str(venv_python()), "-I", "-c", code, str(SERVER_DIR)], capture_output=True, text=True,
                          env=child_env(), timeout=120)
    if proc.returncode != 0:
        print(f"[FAIL] launcher refused to start: {proc.stderr.strip().splitlines()[-1:]}")
        return 1
    tools = json.loads(proc.stdout.strip().splitlines()[-1])
    ok = tools == sorted(pol["allowed_tools"])
    print(f"[{'OK' if ok else 'FAIL'}] launcher tools/list = {tools}")
    if "qualys_cli" in tools:
        print("[FAIL] qualys_cli is exposed")
        ok = False
    return 0 if ok and not findings else 1


# ----------------------------------------------------------------- diagnose --

_KEYRING_PROBE = r"""
import json, sys, tomllib, os
from pathlib import Path
out = {"backend": None, "credential": "unknown", "error": None}
try:
    import keyring
    kr = keyring.get_keyring()
    out["backend"] = f"{type(kr).__module__}.{type(kr).__name__}"
    cfg = Path(os.environ["HOME"]) / ".config" / "qualys-cli" / "config.toml"
    user = ""
    if cfg.exists():
        user = (tomllib.loads(cfg.read_text()).get("profiles", {}).get(sys.argv[1], {}) or {}).get("username", "")
    if not user:
        out["credential"] = "no username in profile"
    else:
        pw = keyring.get_password(f"qualys-cli-{sys.argv[1]}", user)
        out["credential"] = "present" if pw else "absent"
except Exception as exc:
    out["error"] = type(exc).__name__ + ": " + str(exc)[:200]
print(json.dumps(out))
"""

_SELFTEST_SET = "import keyring,sys; keyring.set_password('netclaw-qualys-selftest', 'probe', sys.argv[1])"
_SELFTEST_GET = "import keyring,sys; print('match' if keyring.get_password('netclaw-qualys-selftest','probe')==sys.argv[1] else 'mismatch')"
_SELFTEST_DEL = "import keyring; keyring.delete_password('netclaw-qualys-selftest','probe')"


def _venv_run(code: str, *argv: str, timeout: int = 30) -> subprocess.CompletedProcess:
    cmd = [str(venv_python()), "-I", "-c", code, *argv]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, env=child_env(), timeout=timeout)
    except subprocess.TimeoutExpired:
        # Measured on macOS: with HOME pointing anywhere but the account's real home, the
        # Keychain call blocks waiting for an unlock/create prompt nobody can answer.
        msg = (f"timed out after {timeout}s: the keyring is locked or waiting for an interactive unlock prompt "
               "(check HOME is the NetClaw account's real home, and that its keyring is unlocked)")
        return subprocess.CompletedProcess(cmd, 124, "", msg)


def check_config(rep: Report, profile: str) -> dict:
    cfg = home() / ".config" / "qualys-cli" / "config.toml"
    if not cfg.exists():
        rep.add("FAIL", f"{cfg} missing: run `{cli_path()} configure --profile {profile}` as the NetClaw service account")
        return {}
    mode = stat.S_IMODE(cfg.stat().st_mode)
    if mode & 0o077:
        rep.add("FAIL", f"{cfg} mode {oct(mode)}; expected 0600 (chmod 600)")
    else:
        rep.add("OK", f"{cfg} mode 0600")
    try:
        if tomllib is not None:
            data = tomllib.loads(cfg.read_text(encoding="utf-8"))
        else:
            p = _venv_run("import json,sys,tomllib; print(json.dumps(tomllib.load(open(sys.argv[1],'rb'))))", str(cfg))
            data = json.loads(p.stdout)
    except Exception as exc:  # noqa: BLE001 - report, never crash a diagnose
        rep.add("FAIL", f"cannot parse {cfg}: {type(exc).__name__}")
        return {}
    prof = (data.get("profiles") or {}).get(profile)
    if prof is None:
        rep.add("FAIL", f"profile {profile!r} not in {cfg}; profiles present: {sorted((data.get('profiles') or {}))}")
        return {}
    rep.add("OK", f"profile {profile!r} present (username set: {'yes' if prof.get('username') else 'no'})")
    if prof.get("password"):
        rep.add("FAIL", "plaintext 'password' in config.toml: the keyring was unavailable when `configure` ran. "
                        "Fix the keyring, re-run configure, and confirm the key is gone")
    if prof.get("token"):
        rep.add("WARN", "a cached JWT is stored in config.toml (JWT modules only; VM/PC use Basic auth). Harmless here, but it is a bearer token at rest")
    for key in ("locked_mode", "allowed_modules"):
        if key in prof:
            rep.add("INFO", f"profile sets {key}={prof[key]!r}")
    return prof


def check_env_credentials(rep: Report):
    present = [k for k in SECRET_ENV + ("QUALYS_USERNAME",) if os.environ.get(k)]
    if present:
        rep.add("WARN", f"{', '.join(present)} set in this shell; environment credentials override the keyring in qualys-cli. "
                        "The NetClaw launcher removes QUALYS_PASSWORD/QUALYS_TOKEN, but unset them here too")
    envfile = home() / ".openclaw" / ".env"
    if envfile.exists():
        names = []
        for line in envfile.read_text(encoding="utf-8", errors="replace").splitlines():
            name = line.split("=", 1)[0].strip().removeprefix("export ").strip()
            if name in SECRET_ENV and line.split("=", 1)[-1].strip():
                names.append(name)
        if names:
            rep.add("FAIL", f"{envfile} defines {', '.join(names)}; Qualys credentials belong in the OS keyring only (remove them)")
        else:
            rep.add("OK", f"no Qualys secret in {envfile}")


def check_registration(rep: Report):
    cfg = Path(os.environ.get("OPENCLAW_CONFIG_PATH") or home() / ".openclaw" / "openclaw.json")
    if not cfg.exists():
        rep.add("INFO", f"{cfg} not found; registration not checked")
        return
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        rep.add("WARN", f"cannot parse {cfg}")
        return
    servers = (data.get("mcp") or {}).get("servers") or data.get("mcpServers") or {}
    entry = servers.get("qualys-mcp")
    if not entry:
        rep.add("WARN", f"qualys-mcp is not registered in {cfg}; re-run the installer component 'qualys'")
        return
    args = " ".join(entry.get("args") or [])
    if "netclaw_qualys_server.py" not in args:
        rep.add("FAIL", "qualys-mcp registration does not start netclaw_qualys_server.py (the allowlisting launcher); "
                        "starting qualys-cli-mcp directly exposes qualys_cli")
    else:
        rep.add("OK", "qualys-mcp registered through the allowlisting launcher")
    env = entry.get("env") or {}
    if any(k in env for k in SECRET_ENV):
        rep.add("FAIL", "qualys-mcp registration passes a Qualys secret in env; remove it")


def cmd_diagnose(args) -> int:
    rep = Report()
    pol = load_policy()
    profile = args.profile or profile_name()
    print(f"Qualys integration diagnose (profile {profile!r}; {qa.VALIDATION_LABEL})")
    for f in policy_findings(pol):
        rep.add("FAIL", f"policy: {f}")
    if not venv_python().exists():
        rep.add("FAIL", f"component venv missing: {venv_dir()} (install component 'qualys')")
    else:
        proc = _venv_run("import importlib.metadata as m,json; print(json.dumps({n: m.version(n) for n in ('qualys-cli-mcp','qualys-cli','keyring')}))")
        if proc.returncode != 0:
            rep.add("FAIL", "cannot read package versions from the component venv")
        else:
            vers = json.loads(proc.stdout)
            want = {pol["package"]["name"]: pol["package"]["version"], pol["package"]["cli_name"]: pol["package"]["cli_version"]}
            for name, v in want.items():
                rep.add("OK" if vers.get(name) == v else "FAIL", f"{name} {vers.get(name)} (pinned {v})")
            rep.add("INFO", f"keyring {vers.get('keyring')}")
    check_config(rep, profile)
    check_env_credentials(rep)
    if venv_python().exists():
        proc = _venv_run(_KEYRING_PROBE, profile)
        try:
            kr = json.loads(proc.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            kr = {"error": (proc.stderr or "no output").strip()[-200:]}
        backend = kr.get("backend") or "none"
        if kr.get("error"):
            rep.add("FAIL", f"keyring error ({backend}): {kr['error']}. On Linux this usually means no unlocked Secret Service "
                            "for this account (after a restart, nobody has logged in). See docs/QUALYS.md#after-a-restart")
        elif "fail" in backend.lower() or "null" in backend.lower():
            rep.add("FAIL", f"no usable keyring backend ({backend}); qualys-cli would fall back to a plaintext password")
        else:
            rep.add("OK" if kr.get("credential") == "present" else "FAIL",
                    f"keyring backend {backend}; credential for qualys-cli-{profile} {kr.get('credential')}")
        if args.keyring_selftest:
            token = os.urandom(12).hex()
            steps = [("store", _venv_run(_SELFTEST_SET, token)), ("read from a new process", _venv_run(_SELFTEST_GET, token)),
                     ("delete", _venv_run(_SELFTEST_DEL))]
            for label, p in steps:
                good = p.returncode == 0 and (label != "read from a new process" or p.stdout.strip() == "match")
                rep.add("OK" if good else "FAIL", f"keyring self-test {label}: {'ok' if good else (p.stderr.strip().splitlines() or ['failed'])[-1][:160]}")
    check_registration(rep)
    if args.live:
        if not cli_path().exists():
            rep.add("FAIL", "qualys-cli missing from the component venv")
        else:
            p = subprocess.run([str(cli_path()), "--profile", profile, "doctor", "--profile", profile], capture_output=True,
                               text=True, env=child_env(), timeout=120)
            rep.add("OK" if p.returncode == 0 else "FAIL", f"live `qualys-cli doctor` exit {p.returncode} ({_ERR_TYPES.get(p.returncode, 'ok' if p.returncode == 0 else 'error')})")
    print("RESULT:", "FAIL" if rep.failed else "OK")
    return 1 if rep.failed else 0


# ------------------------------------------------------------------- report --

def _envelope(proc: subprocess.CompletedProcess, cmd: list[str]) -> dict:
    command = " ".join(cmd[1:])
    if proc.returncode != 0:
        err = proc.stderr.strip()
        etype = _ERR_TYPES.get(proc.returncode, "error")
        try:
            obj = json.loads(err)
            err, etype = obj.get("error", err), obj.get("type", etype)
        except (json.JSONDecodeError, AttributeError):
            pass
        return {"ok": False, "data": None, "exit_code": proc.returncode, "error": err[:500], "error_type": etype, "command": command}
    raw = proc.stdout.strip()
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {"ok": False, "data": None, "exit_code": 0, "error": "non-JSON output", "error_type": "error", "command": command}
    return {"ok": True, "data": data, "exit_code": 0, "error": None, "command": command}


def _run_cli(argv: list[str], profile: str, timeout: int) -> dict:
    cmd = [str(cli_path()), "--profile", profile, *argv, "--format", "json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=child_env(), timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "data": None, "exit_code": -1, "error": f"timed out after {timeout}s", "error_type": "timeout", "command": " ".join(argv)}
    return _envelope(proc, cmd)


def collect_live(inventory: list[dict], policy_ids: list[str], pol: dict, profile: str, timeout: int) -> dict:
    """Run the same fixed, read-only commands the allowlisted MCP tools run. Stops a service at its first failure."""
    lim = pol["limits"]
    ips = sorted({d["ip"] for d in inventory if d.get("ip")})
    batches = [ips[i:i + lim["max_ips_per_call"]] for i in range(0, len(ips), lim["max_ips_per_call"])]
    out = {"host_list": [], "scan_coverage": [], "detections": [], "kb": [], "posture": {}}
    plans = [
        ("host_list", lambda b: ["vm", "host", "list", "--ips", ",".join(b), "--limit", str(len(b))]),
        ("scan_coverage", lambda b: ["vm", "host", "detection", "--ips", ",".join(b), "--qids", "45038", "--show-igs",
                                     "--no-show-results", "--status", "New,Active,Re-Opened,Fixed", "--limit", str(lim["detection_host_limit"])]),
        ("detections", lambda b: ["vm", "host", "detection", "--ips", ",".join(b), "--no-show-results",
                                  "--status", "Active,New,Re-Opened", "--limit", str(lim["detection_host_limit"])]),
    ]
    vm_failed = False
    for key, build in plans:
        for b in batches:
            if vm_failed:
                break
            env = _run_cli(build(b), profile, timeout)
            out[key].append(env)
            if not env["ok"]:
                vm_failed = True  # one failure is reported once; do not hammer a failing service per batch
    qids = sorted({f["qid"] for e in out["detections"] if e.get("ok") for fl in qa.normalize_detections(e).values() for f in fl})
    for i in range(0, len(qids), lim["kb_qids_per_call"]):
        env = _run_cli(["vm", "kb", "list", "--ids", ",".join(qids[i:i + lim["kb_qids_per_call"]])], profile, timeout)
        out["kb"].append(env)
        if not env["ok"]:
            break
    for pid in policy_ids:
        out["posture"][pid] = [_run_cli(["pc", "posture", "list", "--policy-id", pid, "--limit", str(lim["posture_row_limit"])], profile, timeout)]
    return out


def collect_dir(path: Path, policy_ids: list[str]) -> dict:
    out = {"host_list": [], "scan_coverage": [], "detections": [], "kb": [], "posture": {}}
    for f in sorted(path.glob("*.json")):
        env = json.loads(f.read_text(encoding="utf-8"))
        stem = f.stem
        for key in ("host_list", "scan_coverage", "detections", "kb"):
            if stem.startswith(key):
                out[key].append(env)
        if stem.startswith("posture_"):
            pid = stem.split("_")[1]
            out["posture"].setdefault(pid, []).append(env)
    for pid in policy_ids:
        out["posture"].setdefault(pid, None)
    return out


def cmd_report(args) -> int:
    pol = load_policy()
    inventory = qa.load_inventory(args.inventory)
    if not inventory:
        print("[FAIL] the inventory is empty; nothing to assess (an empty inventory is not a pass)")
        return 1
    policy_ids = [p for p in (args.policy_ids or os.environ.get("QUALYS_PC_POLICY_IDS", "")).split(",") if p.strip().isdigit()]
    if args.live:
        if not cli_path().exists():
            print(f"[FAIL] {cli_path()} missing; install component 'qualys'")
            return 1
        responses = collect_live(inventory, policy_ids, pol, args.profile or profile_name(), args.timeout)
    else:
        responses = collect_dir(Path(args.from_dir), policy_ids)
    rep = qa.build_report(inventory, responses, vm_stale_days=args.vm_stale_days or pol["defaults"]["vm_stale_days"],
                          pc_stale_days=args.pc_stale_days or pol["defaults"]["pc_stale_days"], policy_ids=policy_ids)
    print(json.dumps(rep, indent=2, default=str) if args.json else qa.render_text(rep))
    return 1 if rep["failures"] else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="qualys-admin", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tools")
    sub.add_parser("policy-check")
    d = sub.add_parser("diagnose")
    d.add_argument("--profile")
    d.add_argument("--live", action="store_true", help="also run a read-only `qualys-cli doctor` (network)")
    d.add_argument("--keyring-selftest", action="store_true",
                   help="store, read from a new process, and delete a dummy keyring entry (netclaw-qualys-selftest)")
    r = sub.add_parser("report")
    r.add_argument("--inventory", required=True, help="JSON device list, NetBox/Nautobot devices export, or pyATS testbed YAML")
    src = r.add_mutually_exclusive_group(required=True)
    src.add_argument("--from-dir", help="directory of saved tool envelopes (host_list*.json, scan_coverage*.json, detections*.json, kb*.json, posture_<id>*.json)")
    src.add_argument("--live", action="store_true", help="run read-only qualys-cli commands from the component venv")
    r.add_argument("--policy-ids", help="approved PC policy IDs (default QUALYS_PC_POLICY_IDS)")
    r.add_argument("--profile")
    r.add_argument("--vm-stale-days", type=int)
    r.add_argument("--pc-stale-days", type=int)
    r.add_argument("--timeout", type=int, default=120)
    r.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    return {"tools": cmd_tools, "policy-check": cmd_policy_check, "diagnose": cmd_diagnose, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
