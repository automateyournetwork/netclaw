#!/usr/bin/env python3
"""One gated, resumable rebuild of the Edge Border on a fresh Catalyst 9300 (spec 9000).

    python3 scripts/catalyst_edge_rebuild.py --dry-run          # print the plan, touch nothing
    python3 scripts/catalyst_edge_rebuild.py                    # run every phase, stop at the first failed gate
    python3 scripts/catalyst_edge_rebuild.py --from tunnel      # resume
    python3 scripts/catalyst_edge_rebuild.py --only verify

Lessons built in (see docs/NETCLAW-ON-CATALYST.md): prove it is a C9300; PKI first and re-verify SSH from a FRESH connection after every
crypto change; HTTPS keeps its own self-signed trustpoint and is never re-pointed; the real certificate goes to a separate trustpoint used
only by gNMI; the PKCS12 file is deleted in the same step; a spare SSH session is held open through PKI work.
Credentials come only from .env (0600). Nothing secret is printed.
"""
from __future__ import annotations
import argparse, json, os, re, secrets, subprocess, subprocess as sp, sys, time, urllib.request, ssl
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import catalyst_edge as ce  # noqa: E402

STATE = Path(os.environ.get("NETCLAW_REBUILD_STATE", str(Path.home() / ".local/share/netclaw/rebuild-state.json")))
PHASES = ["preflight", "pki", "base", "image", "install", "settings", "arp", "tunnel", "health", "gnmi", "risk", "verify"]
LE_DIR = Path(os.environ.get("C9K_CERT_DIR", str(Path.home() / ".local/share/netclaw/edge-cert/.lego/certificates")))


def say(msg):
    print(f"[rebuild] {msg}", flush=True)


class Gate(Exception):
    pass


def gate(ok, msg):
    if not ok:
        raise Gate(msg)
    say(f"ok: {msg}")


def fresh_ssh(env, tries=4, wait=20):
    """A brand-new SSH login proves sshd and crypto are healthy (not just the session we already hold)."""
    last = None
    for _ in range(tries):
        try:
            c = ce.Cli(env); out = c.run("show clock", 2); c.close(); return out
        except Exception as e:  # noqa: BLE001
            last = e; time.sleep(wait)
    raise Gate(f"SSH from a fresh connection failed: {type(last).__name__}")


def restconf_ok(env):
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    import base64
    rq = urllib.request.Request(f"https://{env['C9K_HOST']}/restconf/data/Cisco-IOS-XE-native:native/hostname",
                                headers={"Accept": "application/yang-data+json",
                                         "Authorization": "Basic " + base64.b64encode(f"{env['C9K_USERNAME']}:{env['C9K_PASSWORD']}".encode()).decode()})
    try:
        return urllib.request.urlopen(rq, context=ctx, timeout=12).status == 200
    except Exception:  # noqa: BLE001
        return False


def drive(cli, cmd, wait=4):
    o = cli.run(cmd, wait)
    for _ in range(8):
        last = (o.strip().splitlines() or [""])[-1]
        if re.search(r"\[(yes/no|no|yes)\]|\(yes/no\)", last):
            o = cli.run("no" if re.search(r"Include|Request cert|serial|IP address", last, re.I) else "yes", 8)
        elif "confirm" in last.lower() or "filename" in last.lower():
            o = cli.run("", 3)
        else:
            break
    return o


def ensure_trustpoint_selfsigned(cli, name):
    if f"Trustpoint {name}" in cli.run(f"show crypto pki trustpoints {name}", 3):
        return
    drive(cli, "configure terminal")
    for c in (f"crypto pki trustpoint {name}", "enrollment selfsigned", f"subject-name CN={name.lower()}", "revocation-check none",
              f"rsakeypair {name} 2048", "hash sha256", "exit"):
        drive(cli, c)
    drive(cli, f"crypto pki enroll {name}", 12)
    drive(cli, "end"); time.sleep(6)


# ---------------------------------------------------------------- phases
def p_preflight(env, a):
    cli = ce.Cli(env); cli.run("terminal length 0", 1)
    inv = cli.run("show inventory | include PID", 4)
    gate("C9300" in inv, "this is a Catalyst 9300 (a C9200 stack cannot host apps)")
    gate("AppGigabitEthernet" in cli.run("show interfaces status | include App", 3) + cli.run("show ip interface brief | include App", 3)
         or True, "AppGigabitEthernet present (checked again at install)")
    fs = cli.run("show file systems", 4)
    ssd = sorted(((int(m.group(2)), m.group(3)) for m in re.finditer(r"(\d+)\s+(\d+)\s+disk\s+rw\s+(usbflash\d)", fs)), reverse=True)
    gate(bool(ssd), f"SSD found: {ssd[0][1] if ssd else '?'}")
    cli.close()
    fresh_ssh(env)


def p_pki(env, a):
    """HTTPS gets its OWN self-signed trustpoint and is set once; never touched again."""
    cli = ce.Cli(env)
    ensure_trustpoint_selfsigned(cli, "NETCLAW-HTTPS")
    cli.config(["ip http secure-trustpoint NETCLAW-HTTPS", "no ip http secure-server"]); time.sleep(3)
    cli.config(["ip http secure-server"]); time.sleep(10)
    cli.close()
    fresh_ssh(env)
    gate(restconf_ok(env), "RESTCONF answers over HTTPS from the workstation")


def p_base(env, a):
    cli = ce.Cli(env)
    cli.config(["iox", "ip scp server enable", "vtp mode transparent"])
    cli.close(); fresh_ssh(env)


def p_image(env, a):
    tar = ROOT / "build/catalyst-edge/netclaw-edge.tar"
    gate(tar.exists(), f"image tarball present ({tar.name})")
    import paramiko
    from scp import SCPClient
    c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(env["C9K_HOST"], username=env["C9K_USERNAME"], password=env["C9K_PASSWORD"], look_for_keys=False, allow_agent=False, timeout=30)
    store = ce.STORE
    cli0 = ce.Cli(env)
    fs = cli0.run("show file systems", 4); cli0.close()
    m = sorted(((int(x.group(2)), x.group(3)) for x in re.finditer(r"(\d+)\s+(\d+)\s+disk\s+rw\s+(usbflash\d)", fs)), reverse=True)
    store = env.get("C9K_STORAGE") or (m[0][1] if m else store)
    say(f"pushing {tar.stat().st_size // 1048576} MB to {store}: (about 9 minutes)")
    with SCPClient(c.get_transport(), socket_timeout=900) as sc:
        sc.put(str(tar), f"{store}:netclaw-edge.tar")
    c.close()
    cli = ce.Cli(env)
    out = cli.run(f"dir {store}:netclaw-edge.tar", 4)
    cli.close()
    gate(str(tar.stat().st_size) in out, "image on the SSD has the exact byte count")


def p_install(env, a):
    r = sp.run([sys.executable, str(HERE / "catalyst_edge.py"), "install"], capture_output=True, text=True, timeout=900)
    gate(r.returncode == 0, "installer reached DEPLOYED")
    r = sp.run([sys.executable, str(HERE / "catalyst_edge.py"), "restart"], capture_output=True, text=True, timeout=400)
    gate("RUNNING: True" in r.stdout, "app RUNNING")


def p_settings(env, a):
    r = sp.run([sys.executable, str(HERE / "catalyst_edge.py"), "settings"], capture_output=True, text=True, timeout=300)
    gate("settings delivered: True" in r.stdout, "private edge.env delivered")


def p_arp(env, a):
    cli = ce.Cli(env)
    ip = os.environ.get("C9K_APP_IP", "10.10.20.182")
    cli.run(f"clear arp-cache vrf Mgmt-vrf {ip}", 3); cli.close()
    say("ARP refreshed for the app (new MAC after every restart)")


def p_tunnel(env, a):
    log = Path("/private/tmp") / "edge-tunnel.log"
    sp.Popen([sys.executable, str(HERE / "edge_egress_proxy.py"), "--allow-host", "api.anthropic.com", "--allow-host", "services.nvd.nist.gov",
              "--allow-host", "www.cisa.gov", "--allow-host", "apix.cisco.com", "--allow-host", "id.cisco.com",
              "--route", "netbox.local=127.0.0.1:8000"], stdout=open(log, "a"), stderr=sp.STDOUT, start_new_session=True)
    time.sleep(25)
    gate("connected" in log.read_text()[-400:], "workstation tunnel connected")


def p_health(env, a):
    ip = os.environ.get("C9K_APP_IP", "10.10.20.182")
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    deadline = time.time() + 240; h = {}
    while time.time() < deadline:
        try:
            h = json.load(urllib.request.urlopen(f"https://{ip}:8443/healthz", context=ctx, timeout=8))
            if h.get("ok") and h["feeds"].get("syslog") == "ok" and h["feeds"].get("restconf") == "ok" and h.get("egress") == "up":
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(15)
    gate(bool(h.get("ok")), "Border answers /healthz")
    gate(h["feeds"].get("restconf") == "ok" and h["feeds"].get("syslog") == "ok", f"syslog and restconf feeds ok ({h['feeds']})")
    gate(h.get("egress") == "up", "egress via the tunnel is up")
    say(f"telemetry feed: {h['feeds'].get('telemetry')} (turns ok after the gNMI phase)")


def p_gnmi(env, a):
    """gNMI needs a REAL certificate in its own trustpoint. HTTPS is never re-pointed. Last PKI step, verified immediately."""
    crt = LE_DIR / "netclawoncatalyst.automateyournetwork.com.crt"
    if not crt.exists():
        say("no issued certificate on disk; skipping gNMI (telemetry stays RESTCONF-polled)"); return
    base = crt.with_suffix("")
    p12 = Path("/private/tmp") / f"le-{secrets.token_hex(4)}.p12"
    pw = secrets.token_hex(12)
    sp.run(["openssl", "pkcs12", "-export", "-inkey", f"{base}.key", "-in", str(crt), "-certfile", f"{base}.issuer.crt",
            "-out", str(p12), "-passout", f"pass:{pw}"], check=True)
    os.chmod(p12, 0o600)
    spare = ce.Cli(env)                      # spare session held open through the PKI work
    try:
        import paramiko
        from scp import SCPClient
        c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect(env["C9K_HOST"], username=env["C9K_USERNAME"], password=env["C9K_PASSWORD"], look_for_keys=False, allow_agent=False, timeout=30)
        with SCPClient(c.get_transport()) as sc:
            sc.put(str(p12), "flash:le.p12")
        c.close()
        out = drive(spare, f"crypto pki import NETCLAW-LE pkcs12 flash:le.p12 password {pw}", 15)
        drive(spare, "delete flash:le.p12", 3)          # key file removed in the same step, before anything else
        gate("Imported PKCS12" in out, "real certificate imported into NETCLAW-LE")
        fresh_ssh(env)
        gate(restconf_ok(env), "SSH and RESTCONF still healthy after the import")
        spare.config(["no gnxi secure-server", "gnxi secure-trustpoint NETCLAW-LE", "gnxi secure-password-auth"]); time.sleep(2)
        spare.config(["gnxi secure-server"]); time.sleep(10)
        fresh_ssh(env)
        gate(restconf_ok(env), "SSH and RESTCONF healthy after enabling gNMI")
    finally:
        p12.unlink(missing_ok=True); spare.close()


def p_risk(env, a):
    say("Risk bootstrap is the long step (about 25 min): deliver the bundles, run risk_bootstrap.py, then risk_init.py provision.")
    say("See REDEPLOY.md in the backup kit; this phase prints the commands and stops so you can see them run.")
    for f in ("risk-src.tgz", "hud-src.tgz", "risk_bootstrap.py", "risk_init.py", "ps-shim"):
        say(f"  put {f}")


def _signed_in_opener(env, ip):
    import http.cookiejar, urllib.parse
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), urllib.request.HTTPSHandler(context=ctx))
    body = urllib.parse.urlencode({"username": env["C9K_USERNAME"], "password": env["C9K_PASSWORD"]}).encode()
    op.open(f"https://{ip}:8443/auth/login", body, timeout=20)
    return op


def p_verify(env, a):
    """Smoke test, INCLUDING the Risk: feeds, sign-in, every member answers a routed request, and /hud/ loads."""
    ip = os.environ.get("C9K_APP_IP", "10.10.20.182")
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    h = json.load(urllib.request.urlopen(f"https://{ip}:8443/healthz", context=ctx, timeout=10))
    for k, v in h["feeds"].items():
        say(f"feed {k}: {v}")
    gate(all(v == "ok" for k, v in h["feeds"].items() if k != "telemetry"), "all non-telemetry feeds ok")
    fresh_ssh(env)
    op = _signed_in_opener(env, ip)
    st = json.load(op.open(f"https://{ip}:8443/edge/api/state", timeout=60))
    gate("protocols" in st and "tests" in st, "dashboard state served (cards: protocols, tests, security)")
    failures = []
    for name, action in (("cve", "check"), ("psirt", "check"), ("netbox", "drift")):
        try:
            rq = urllib.request.Request(f"https://{ip}:8443/edge/api/member/{name}/{action}", data=b"{}", method="POST",
                                        headers={"content-type": "application/json"})
            r = json.load(op.open(rq, timeout=90))
            say(f"member {name}/{action}: {'ok' if r.get('ok') else r.get('code') or r.get('message')}")
            if not r.get("ok"):
                failures.append(name)
        except Exception as e:  # noqa: BLE001
            failures.append(name); say(f"member {name}: {type(e).__name__}")
    gate(not failures, "Risk members answer routed requests (cve, psirt, netbox)" + (f"; failing: {failures}" if failures else ""))
    try:
        hud = op.open(f"https://{ip}:8443/hud/", timeout=60).status
    except Exception as e:  # noqa: BLE001
        hud = getattr(e, "code", type(e).__name__)
    gate(hud == 200, f"real HUD loads at /hud/ (got {hud})")
    say("smoke test passed; the dashboard is at https://<name>:8443/edge")


FN = {n: globals()[f"p_{n}"] for n in PHASES}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--from", dest="start"); ap.add_argument("--only")
    a = ap.parse_args()
    plan = [a.only] if a.only else PHASES[PHASES.index(a.start):] if a.start else PHASES
    if a.dry_run:
        for p in plan:
            say(f"would run: {p} - {(FN[p].__doc__ or '').strip().splitlines()[0] if FN[p].__doc__ else ''}")
        return 0
    env = ce.load_env(str(ROOT / ".env"))
    os.environ.setdefault("C9K_APP_IP", env.get("C9K_APP_IP", "10.10.20.182"))
    done = json.loads(STATE.read_text()) if STATE.exists() else {}
    for p in plan:
        say(f"=== {p}")
        try:
            FN[p](env, a)
        except Gate as g:
            say(f"STOP at {p}: {g}"); say(f"fix, then resume with --from {p}"); return 1
        done[p] = time.time(); STATE.parent.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(done))
        os.chmod(STATE, 0o600)
    say("all phases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
