#!/usr/bin/env python3
"""LAB-MODE reload test for the Catalyst 9300 Edge Border (spec 9000).  Owner-initiated only.

NetClaw never reloads a switch: scripts/catalyst_edge.py refuses `reload`, the Border's change engine refuses it, and
that does not change.  This is the one deliberate, separate exception, requested by the owner for the LAB switch:

  * it refuses unless NETCLAW_EDGE_MODE=lab (production needs an approved change request, which this does not provide);
  * it needs the explicit flag --lab-owner-approved;
  * it refuses unless the running config equals the startup config (so the reload proves what was saved);
  * every step is appended to ~/.local/share/netclaw/reload-test/audit.log (0600).

    python3 scripts/catalyst-edge/catalyst_edge_reload.py pre                              # read-only checks
    NETCLAW_EDGE_MODE=lab python3 scripts/catalyst-edge/catalyst_edge_reload.py reload --lab-owner-approved
    python3 scripts/catalyst-edge/catalyst_edge_reload.py post                             # waits for the app to come back by itself

Credentials come from .env (never printed).
"""
from __future__ import annotations
import argparse, json, os, re, socket, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # scripts/, where catalyst_edge.py lives
sys.path.insert(0, str(HERE))
import catalyst_edge as ce  # noqa: E402

APPID = "netclaw_edge"
STATE = Path.home() / ".local/share/netclaw/reload-test"
NOISE = re.compile(r"^(!|Building configuration|Current configuration|Using \d+ out of|version |ntp clock-period|Last configuration change|NVRAM config last updated|boot-start-marker|boot-end-marker)", re.I)


def audit(msg: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(STATE, 0o700)
    p = STATE / "audit.log"
    with open(p, "a") as f:
        f.write(f"{time.strftime('%F %T')} {msg}\n")
    os.chmod(p, 0o600)


def say(m: str) -> None:
    print(f"[reload-test] {m}", flush=True)


HEXLINE = re.compile(r"^\s*(?:[0-9A-F]{2,8}\s?)+$")
CERTREF = re.compile(r"^(\s*certificate (?:ca|self-signed) [0-9A-Fa-f]+)(?: nvram:\S+)?$")


def cfg_lines(text: str) -> set[str]:
    """Normalised config lines. IOS-XE prints a built-in certificate inline in the running config and as an `nvram:` file
    reference in the startup config: the same configuration shown two ways, so hex bodies and `quit` are dropped and the
    `certificate ... nvram:` reference is reduced to the bare `certificate ca 01` form before comparing."""
    out = set()
    for ln in text.splitlines():
        ln = ln.rstrip()
        m = CERTREF.match(ln)
        if m:
            out.add(m.group(1)); continue
        if HEXLINE.match(ln) or ln.strip() == "quit":
            continue
        if not ln or NOISE.match(ln.strip()) or ln.strip().endswith("#") or ln.startswith(("more ", "cat9300", "show ")):
            continue
        out.add(ln)
    return out


def checks(cli, env) -> list[tuple[str, bool, str]]:
    res = []
    inv = cli.run("show inventory | include PID", 4)
    res.append(("C9300 platform", "C9300" in inv, inv.strip().splitlines()[-2][:70] if inv.strip() else ""))
    run = cfg_lines(cli.run("more system:running-config", 8))
    start = cfg_lines(cli.run("more nvram:startup-config", 8))
    only_run, only_start = sorted(run - start), sorted(start - run)
    res.append(("running config == startup config", not only_run and not only_start,
                f"{len(only_run)} only in running, {len(only_start)} only in startup" + (f" e.g. {only_run[:2]}" if only_run else "")))
    sec = cli.run("show running-config | section app-hosting appid", 4)
    res.append(("app set to start on boot (`start` under the appid)", bool(re.search(r"^\s+start\s*$", sec, re.M)), "needed for the app to return RUNNING by itself"))
    lst = cli.run("show app-hosting list", 4)
    m = re.search(rf"^{APPID}\s+(\S+)", lst, re.M)
    res.append(("app currently RUNNING", bool(m and m.group(1) == "RUNNING"), m.group(1) if m else "not listed"))
    infra = cli.run("show app-hosting infra", 10)
    if "Internal working directory" not in infra:      # the console can lag one command behind: ask once more
        infra = cli.run("show app-hosting infra", 12)
    res.append(("IOx works from the SSD", "usb" in (re.search(r"Internal working directory:\s*(\S+)", infra) or [None, ""])[1], ""))
    ver = re.search(r"signature verification:\s*(\w+)", infra, re.I)
    res.append(("signature verification state recorded", bool(ver), ver.group(1) if ver else "?"))
    return res


def show(res) -> bool:
    ok = True
    for name, good, note in res:
        print(f"  {'PASS' if good else 'FAIL'}  {name}  {note}")
        ok &= good
    return ok


def wait_ssh(host: str, up: bool, timeout: int) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection((host, 22), timeout=4):
                if up:
                    return True
        except OSError:
            if not up:
                return True
        time.sleep(5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=["pre", "reload", "post"])
    ap.add_argument("--lab-owner-approved", action="store_true")
    a = ap.parse_args()
    env = ce.load_env(str(HERE.parent / ".env"))
    host = env["C9K_HOST"]

    if a.phase == "pre":
        cli = ce.Cli(env); ok = show(checks(cli, env)); cli.close()
        audit(f"pre-checks {'passed' if ok else 'FAILED'}")
        return 0 if ok else 1

    if a.phase == "reload":
        mode = os.environ.get("NETCLAW_EDGE_MODE", "").lower()
        if mode != "lab":
            print("refusing: NETCLAW_EDGE_MODE is not 'lab'. A production reload needs an approved change request."); return 3
        if not a.lab_owner_approved:
            print("refusing: pass --lab-owner-approved (the owner's explicit instruction for this lab switch)"); return 3
        cli = ce.Cli(env); res = checks(cli, env)
        if not show(res):
            cli.close(); audit("reload REFUSED: pre-checks failed"); print("refusing to reload: fix the failures above first"); return 1
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        (STATE / "pre.json").write_text(json.dumps({"at": time.time(), "checks": [[n, g, d] for n, g, d in res]}))
        os.chmod(STATE / "pre.json", 0o600)
        audit("RELOAD issued in LAB mode on the owner's instruction (checks passed, running == startup)")
        cli.sh.send("reload\n")
        out, confirmed = "", False
        for _ in range(12):   # the console lags: WAIT for the prompt (up to ~40 s) instead of closing on a blind read
            out += cli._read(3)
            if re.search(r"Save\? \[yes/no\]", out):
                cli.sh.send("no\n"); out = ""      # configs differ: never save here; answer no, then expect the confirm
            elif re.search(r"\[confirm\]", out):
                cli.sh.send("\n"); confirmed = True; time.sleep(2); break
        audit(f"reload confirm prompt answered: {confirmed}")
        if not confirmed:
            cli.c.close(); print("the switch never showed `Proceed with reload? [confirm]`: reload NOT confirmed, nothing changed"); return 4
        cli.c.close()
        say("reload issued; waiting for the switch to go down, then come back")
        went_down = wait_ssh(host, False, 240)
        audit(f"switch went down: {went_down}")
        came_up = wait_ssh(host, True, 1500)
        audit(f"switch SSH answers again: {came_up}")
        print("switch is back (SSH answers); run: catalyst_edge_reload.py post" if came_up else "switch did NOT come back within 25 minutes")
        return 0 if came_up else 2

    # post: change nothing, wait for the app to recover by itself
    say("waiting for IOx and the app to come back with no help")
    end = time.time() + 900
    state, cli = "?", None
    while time.time() < end:
        try:
            cli = ce.Cli(env)
            lst = cli.run("show app-hosting list", 4)
            m = re.search(rf"^{APPID}\s+(\S+)", lst, re.M)
            state = m.group(1) if m else "not listed"
            if state == "RUNNING":
                break
            cli.close(); cli = None
        except Exception as e:  # noqa: BLE001
            state = f"waiting ({type(e).__name__})"
        time.sleep(15)
    res = [("app RUNNING again with no intervention", state == "RUNNING", state)]
    if cli:
        infra = cli.run("show app-hosting infra", 4)
        v = re.search(r"signature verification:\s*(\w+)", infra, re.I)
        res.append(("app-hosting infra answers", "IOX version" in infra, v.group(1) if v else ""))
        res.append(("startup config kept the app definition", "app-hosting appid" in cli.run("show startup-config | section app-hosting appid", 6), ""))
        cli.close()
    import ssl, urllib.request
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    code = "?"
    for _ in range(24):
        try:
            urllib.request.urlopen(f"https://{env.get('C9K_APP_IP', '10.10.20.182')}:8443/edge/api/state", context=ctx, timeout=8)
        except urllib.error.HTTPError as e:
            code = str(e.code)
            if e.code == 401:
                break
        except Exception as e:  # noqa: BLE001
            code = type(e).__name__
        time.sleep(15)
    res.append(("Border dashboard answers (401 = up, sign-in required)", code == "401", code))
    ok = show(res)
    audit(f"post-reload checks {'passed' if ok else 'FAILED'}: " + "; ".join(f"{n}={g}" for n, g, _ in res))
    print("\nNot checked here: the reverse tunnel (the workstation must redial), members waking cold, feeds. Run the rebuild verify phase for those.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
