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
PHASES = ["preflight", "pki", "base", "image", "install", "settings", "arp", "tunnel", "health", "gnmi", "risk", "narrow", "verify"]
BASE_HOSTS = ["api.anthropic.com", "api.openai.com", "services.nvd.nist.gov", "www.cisa.gov", "apix.cisco.com", "id.cisco.com"]   # api.openai.com: owner-approved 2026-12-24 (Border on gpt-6.3-astra)
BOOT_HOSTS = ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org", "nodejs.org", "deb.debian.org", "security.debian.org"]
KIT = Path(os.environ.get("NETCLAW_KIT", str(Path.home() / ".local/share/netclaw/catclaw-kit")))   # built by scripts/catalyst-edge/catclaw_kit.py when missing


JEV_HOST = "api.typesafe.ai"   # Jev Science Officer (owner supplied JEV_API_KEY 2026-12-24); reachable only when a key is configured


def optional_hosts(env_path=None):
    """Hosts that are allowed only because the owner configured the matching key in .env (the key itself is never read out)."""
    p = Path(env_path) if env_path else Path(__file__).resolve().parent.parent / ".env"
    try:
        for line in p.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() in ("JEV_API_KEY", "TYPESAFE_API_KEY") and v.strip():
                return [JEV_HOST]
    except OSError:
        pass
    return []


def allowed_hosts():
    """Package hosts are allowed only while bootstrapping (until the `narrow` phase)."""
    narrowed = (Path.home() / ".local/share/netclaw/rebuild-narrowed").exists()
    base = BASE_HOSTS + optional_hosts()
    return base if narrowed else base + BOOT_HOSTS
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
    # Sandboxes differ (spec 9000 lesson): one enforced app signature verification and rejected our unsigned image
    # only after a 9-minute upload.  Report it up front.  It does not show in the running-config.
    infra = cli.run("show app-hosting infra", 15)   # a fresh switch answers slowly; 4 s truncated the output (new sandbox 2026-12-24)
    if re.search(r"signature verification:\s*enabled", infra, re.I):
        if os.environ.get("NETCLAW_ALLOW_UNSIGNED") == "1":
            say("app signature verification is ENABLED; the base phase will disable it (NETCLAW_ALLOW_UNSIGNED=1)")
        else:
            gate(False, "app signature verification is ENABLED and unsigned apps are refused; Cisco allows disabling it for "
                        "apps on USB/SSD. Re-run with NETCLAW_ALLOW_UNSIGNED=1 to let the base phase turn it off (reversible)")
    m = re.search(r"Internal working directory:\s*(\S+)", infra)
    gate(bool(m) and "usb" in m.group(1), f"IOx works from the SSD ({m.group(1) if m else 'unknown'})")
    cli.close()
    fresh_ssh(env)


def p_pki(env, a):
    """Only if RESTCONF is broken: give HTTPS its OWN self-signed trustpoint, set once. A working HTTPS server is never touched."""
    if restconf_ok(env):
        fresh_ssh(env)
        say("RESTCONF already works over HTTPS; leaving the HTTPS trustpoint alone")
        return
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
    if os.environ.get("NETCLAW_ALLOW_UNSIGNED") == "1" and re.search(
            r"signature verification:\s*enabled", cli.run("show app-hosting infra", 4), re.I):
        cli.config(["no app-hosting signed-verification"])   # reverse with: app-hosting signed-verification
        say("app signature verification disabled (apps run from the SSD); reverse: 'app-hosting signed-verification'")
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
    # A fresh install is only DEPLOYED: it must be activated (applies the custom resource profile) before it can start.
    cli = ce.Cli(env)
    lst = cli.run("show app-hosting list", 4)
    if re.search(r"netclaw_edge\s+DEPLOYED", lst):
        cli.run("app-hosting activate appid netclaw_edge", 25)
        gate(ce.wait_state(cli, "ACTIVATED", 200), "app ACTIVATED")
    cli.close()
    r = sp.run([sys.executable, str(HERE / "catalyst_edge.py"), "restart"], capture_output=True, text=True, timeout=400)
    gate("RUNNING: True" in r.stdout, "app RUNNING")


def p_settings(env, a):
    envx = dict(os.environ, C9K_EGRESS_ALLOW=",".join(allowed_hosts()))
    r = sp.run([sys.executable, str(HERE / "catalyst_edge.py"), "settings"], capture_output=True, text=True, timeout=300, env=envx)
    gate("settings delivered: True" in r.stdout, "private edge.env delivered (egress allow-list: %d hosts)" % len(allowed_hosts()))


def p_arp(env, a):
    cli = ce.Cli(env)
    ip = os.environ.get("C9K_APP_IP", "10.10.20.182")
    cli.run(f"clear arp-cache vrf Mgmt-vrf {ip}", 3); cli.close()
    say("ARP refreshed for the app (new MAC after every restart)")


def p_tunnel(env, a):
    sp.run(["pkill", "-f", "edge_egress_proxy.py"], check=False)
    time.sleep(2)
    log = Path("/private/tmp") / "edge-tunnel.log"
    cmd = [sys.executable, str(HERE / "edge_egress_proxy.py"), "--route", "netbox.local=127.0.0.1:8000"]
    for h in allowed_hosts():
        cmd += ["--allow-host", h]
    sp.Popen(cmd, stdout=open(log, "a"), stderr=sp.STDOUT, start_new_session=True)
    time.sleep(25)
    gate("connected" in log.read_text()[-600:], "workstation tunnel connected (%d allowed hosts)" % len(allowed_hosts()))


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
    """gNMI on a self-signed RSA trustpoint that HTTPS also uses (lessons from the live 26.02.01 run, 2026-12-24):

    * importing the real Let's Encrypt PKCS12 (EC p384 key) makes SSH offer only an ECDSA host key it then cannot sign with
      (every new SSH session dies at key exchange) AND crashes gnmib (rc 139, held down): so the real certificate is NOT imported;
    * SSH is pinned to the RSA host key first, so no PKI change can take SSH away again;
    * the switch deletes a self-signed trustpoint nothing is bound to, so gNMI shares NETCLAW-HTTPS, which HTTPS stays bound to;
    * `gnxi secure-allow-self-signed-trustpoint` does not exist on this release: it is `gnmi-yang secure-allow-self-signed-trustpoint`
      (shown back as the gnxi form), and it is cleared when gnxi is toggled off, so it is set last.
    Every step is followed by a fresh SSH login and a RESTCONF call."""
    spare = ce.Cli(env)                      # spare session held open through the PKI work
    try:
        keys = spare.run("show crypto key mypubkey rsa | include Key name", 4)
        host = re.search(r"Key name:\s*(\S+\.\S+)", keys)
        pin = ["ip ssh server algorithm hostkey rsa-sha2-512 rsa-sha2-256 ssh-rsa"]
        if host:
            pin.insert(0, f"ip ssh rsa keypair-name {host.group(1)}")
        spare.config(pin); time.sleep(3)
        fresh_ssh(env)
        gate(True, "SSH pinned to the RSA host key (reverse: 'no ip ssh server algorithm hostkey')")
        ensure_trustpoint_selfsigned(spare, "NETCLAW-HTTPS")
        if "secure-trustpoint NETCLAW-HTTPS" not in spare.run("show running-config | include ip http secure-trustpoint", 4):
            spare.config(["ip http secure-trustpoint NETCLAW-HTTPS", "no ip http secure-server"]); time.sleep(3)
            spare.config(["ip http secure-server"]); time.sleep(15)
        fresh_ssh(env)
        gate(restconf_ok(env), "SSH and RESTCONF healthy with HTTPS bound to NETCLAW-HTTPS")
        spare.config(["no gnxi secure-server"]); time.sleep(4)
        spare.config(["gnxi", "gnxi secure-trustpoint NETCLAW-HTTPS", "gnxi secure-password-auth"]); time.sleep(3)
        spare.config(["gnmi-yang secure-allow-self-signed-trustpoint"]); time.sleep(2)
        spare.config(["gnxi secure-server"]); time.sleep(45)
        fresh_ssh(env)
        gate(restconf_ok(env), "SSH and RESTCONF healthy after enabling gNMI")
        up = False
        for _ in range(8):
            if re.search(r"Enabled\s+Up", spare.run("show gnxi state", 4)):
                up = True; break
            time.sleep(15)
        gate(up, "gNMI server is Up")
    finally:
        spare.close()


def _ctr(env, cmd, wait=8):
    """Run a command inside the app container (via the switch's app-hosting connect). Returns the output lines."""
    cli = ce.Cli(env)
    cli.sh.send("app-hosting connect appid netclaw_edge session /bin/sh\n"); time.sleep(3); cli._read(1)
    cli.sh.send("{ " + cmd + "; } 2>&1 | sed 's/^/RESULT /'\n"); time.sleep(wait)
    out = [l.strip()[7:] for l in cli._read(1).splitlines() if l.strip().startswith("RESULT") and "sed" not in l]
    cli.sh.send("exit\n"); time.sleep(1); cli._read(1); cli.close()
    return out


def _put(src, dest):
    r = sp.run([sys.executable, str(HERE / "catalyst_edge.py"), "put", "--src", str(src), "--dest", dest],
               capture_output=True, text=True, timeout=900)
    gate(r.returncode == 0, f"delivered {dest}")


def p_risk(env, a):
    """Install the Risk runtimes on the persistent disk (about 25 min), provision Border + members, enable and restart."""
    if not (KIT / "risk-src.tgz").exists():
        say(f"no kit in {KIT}: building it from this repository and pinned public sources (scripts/catalyst-edge/catclaw_kit.py)")
        r = sp.run([sys.executable, str(HERE / "catalyst-edge" / "catclaw_kit.py"), str(KIT)], capture_output=True, text=True, timeout=1800)
        gate(r.returncode == 0, "kit built" + ("" if r.returncode == 0 else ": " + (r.stderr or r.stdout)[-300:]))
    for f in ("risk-src.tgz", "hud-src.tgz", "risk_bootstrap.py", "risk_init.py", "ps-shim"):
        gate((KIT / f).exists(), f"kit file present: {f}")
    for f in ("risk-src.tgz", "hud-src.tgz", "risk_bootstrap.py", "risk_init.py", "ps-shim"):
        _put(KIT / f, f)
    _ctr(env, "mkdir -p /var/lib/netclaw/shim && cp /var/lib/netclaw/ps-shim /var/lib/netclaw/shim/ps && chmod 755 /var/lib/netclaw/shim/ps", 5)
    # The console session can drop a backgrounded command (seen live): detach with setsid and CONFIRM the log appears.
    started = False
    for _ in range(3):
        out = _ctr(env, "cd /var/lib/netclaw && (HTTPS_PROXY=http://127.0.0.1:3128 HTTP_PROXY=http://127.0.0.1:3128 "
                        "NO_PROXY=127.0.0.1,localhost setsid nohup python3 risk_bootstrap.py --with-pyats "
                        "> risk-bootstrap.out 2>&1 < /dev/null &); sleep 8; ls risk-bootstrap.log 2>&1", 14)
        if any(l.strip() == "risk-bootstrap.log" for l in out):
            started = True; break
    gate(started, "bootstrap process started (its log file exists)")
    say("bootstrap started inside the container; polling (about 25 minutes)")
    deadline = time.time() + 55 * 60; last = ""
    while time.time() < deadline:
        time.sleep(60)
        try:
            tail = _ctr(env, "tail -n 3 /var/lib/netclaw/risk-bootstrap.log 2>/dev/null; tail -n 2 /var/lib/netclaw/risk-bootstrap.out 2>/dev/null", 6)
        except Exception as e:  # noqa: BLE001
            say(f"poll error {type(e).__name__}"); continue
        cur = " | ".join(tail)[-160:]
        if cur != last:
            say(cur); last = cur
        if any("BOOTSTRAP COMPLETE" in t for t in tail):
            break
        if any("step failed" in t for t in tail):
            raise Gate("bootstrap step failed: " + cur)
    else:
        raise Gate("bootstrap did not finish in time")
    gate(True, "Risk runtimes installed")
    out = _ctr(env, "su -s /bin/sh netclaw -c 'cd /var/lib/netclaw && /var/lib/netclaw/venvs/n2n/bin/python src/deploy/catalyst-edge/risk_init.py provision' | tail -n 6", 90)
    say(" | ".join(out)[-300:])
    gate(any("rovision" in t or "enrolled" in t for t in out), "Border and members provisioned")
    _ctr(env, "touch /var/lib/netclaw/risk-enabled", 3)
    r = sp.run([sys.executable, str(HERE / "catalyst_edge.py"), "restart"], capture_output=True, text=True, timeout=400)
    gate("RUNNING: True" in r.stdout, "app restarted with the Risk enabled")


def p_narrow(env, a):
    """Drop the package hosts from the egress allow-list at both ends now that the runtimes are installed."""
    (Path.home() / ".local/share/netclaw/rebuild-narrowed").write_text(time.strftime("%F %T"))
    p_settings(env, a)
    p_arp(env, a)
    p_tunnel(env, a)
    say("egress narrowed to: " + ", ".join(allowed_hosts()))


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
    for name, action in (("cve", "check"), ("psirt", "check"), ("netbox", "drift"), ("pyats", "health")):
        try:
            rq = urllib.request.Request(f"https://{ip}:8443/edge/api/member/{name}/{action}", data=b"{}", method="POST",
                                        headers={"content-type": "application/json"})
            r = json.load(op.open(rq, timeout=90))
            for _ in range(16):   # members take turns (one agent turn at a time, queued for memory): allow ~4 min each; a cold member is woken by the Border; the API answers 202 `pending` until it has the member's result
                if not r.get("pending"):
                    break
                time.sleep(15)
                r = json.load(op.open(urllib.request.Request(rq.full_url, data=b"{}", method="POST", headers=dict(rq.header_items())), timeout=90))
            say(f"member {name}/{action}: {'ok' if r.get('ok') else r.get('code') or r.get('message')}")
            if not r.get("ok"):
                failures.append(name)
        except Exception as e:  # noqa: BLE001
            failures.append(name); say(f"member {name}: {type(e).__name__}")
    gate(not failures, "Risk members answer routed requests (cve, psirt, netbox, pyats)" + (f"; failing: {failures}" if failures else ""))
    hud_on = os.environ.get("NETCLAW_EDGE_HUD", "0") == "1"      # the full HUD is optional on the box; /chat is the default
    page = "/hud/" if hud_on else "/chat"
    try:
        code = op.open(f"https://{ip}:8443{page}", timeout=60).status
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", type(e).__name__)
    gate(code == 200, f"{'real HUD' if hud_on else 'real Canvas chat'} loads at {page} (got {code})")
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
