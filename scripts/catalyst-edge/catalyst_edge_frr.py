#!/usr/bin/env python3
"""Install the FRR lab router (`frr_lab`) on the Catalyst 9300 as a FRESH app-hosting install (spec 9000, PROTOCOLS-HANDOFF.md).

Rules baked in (learned on the old sandbox):
  * vnics for ALL FOUR VLANs (3999 + 3901..3903) are configured BEFORE the install; never change vnics and upgrade in one step.
  * one `app-hosting` command at a time, each waited for; if IOx stops answering, stop and report (never queue more).
  * never touches netclaw_edge; never reloads/erases/formats (the Cli helper refuses them).
  * Steps: push (SCP, no IOxman needed) -> config -> install -> activate -> start.   `--only push|install|status`, `--dry-run`.
Switch-side VLANs/SVIs/trunk come from catalyst_edge_routing_lab.py (`--config-only`); run that BEFORE `install` so the VRF SVIs exist.
"""
import argparse, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # scripts/, where catalyst_edge.py lives
sys.path.insert(0, str(HERE))
import catalyst_edge as ce  # noqa: E402

APPID = "frr_lab"
TAR = HERE.parent / "build/frr-lab/frr-lab.tar"
# (guest-interface index, VLAN, guest address)  -> 172.31.254.3/29 on the Border link, 172.31.N.3/29 on each VRF link
VNICS = [(0, 3999, "172.31.254.3"), (1, 3901, "172.31.1.3"), (2, 3902, "172.31.2.3"), (3, 3903, "172.31.3.3")]


ROLE_IPS = {"ospf": "172.31.254.3", "isis": "172.31.254.5"}   # one small app per protocol (+BGP +LLDP)


def validate_vrrp(role, spec):
    # Check the same grammar as the image before rendering any IOS CLI.
    import runpy
    if role not in ROLE_IPS:
        raise ValueError("--vrrp requires --role")
    parse = runpy.run_path(str(HERE.parent / "deploy/frr-lab/gen_config.py"))["parse_vrrp"]
    if not parse(spec):
        raise ValueError("Empty VRRP group")


def config_lines(vnics=None, role=None, vrrp=None):
    if vrrp:
        validate_vrrp(role, vrrp)
    out = [f"app-hosting appid {APPID}", " app-vnic AppGigabitEthernet trunk"]
    for idx, vlan, ip in (vnics or VNICS):
        out += [f"  vlan {vlan} guest-interface {idx}", f"   guest-ipaddress {ip} netmask 255.255.255.248"]
    out += [" app-resource profile custom", "  cpu 400", "  memory 80", "  persist-disk 128", "  vcpu 1"] if role else \
           [" app-resource profile custom", "  cpu 600", "  memory 256", "  persist-disk 256", "  vcpu 1"]
    if role:
        ip = (vnics or VNICS)[0][2]
        out += [" app-resource docker", f'  run-opts 1 "-e FRR_ROLE={role} -e FRR_IP={ip}' + (f' -e FRR_VRRP={vrrp}' if vrrp else '') + '"']
    out += ["exit"]
    return out


def state(cli):
    m = re.search(rf"^{APPID}\s+(\S+)\s*$", cli.run("show app-hosting list", 15), re.M)
    return m.group(1) if m else None


def wait_for(cli, want, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if state(cli) == want:
            return True
        time.sleep(6)
    return False


def iox_ok(cli):
    return "not responding" not in cli.run("show app-hosting list", 15)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["push", "install", "reconfigure", "status"]); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tar", help="image tarball to push/install instead of build/frr-lab/frr-lab.tar (e.g. the committed image for bisecting)")
    ap.add_argument("--remote", default="frr-lab.tar", help="file name on the SSD for push/install (use another name to keep the default image intact)")
    ap.add_argument("--role", choices=sorted(ROLE_IPS), help="install a ROLE app: appid frr_<role>, address from the role table, FRR_ROLE/FRR_IP passed to the container")
    ap.add_argument("--vrrp", help='with --role: also run VRRPv3 in the app, "<vrid>:<virtual ip>[:<priority>[:preempt]]", e.g. 2:172.31.254.4:90')
    ap.add_argument("--vlans", help="comma list of VLANs to give vnics (default all four: 3999,3901,3902,3903); '3999' = single-vnic test")
    a = ap.parse_args(argv)
    if a.vrrp is not None:
        try:
            validate_vrrp(a.role, a.vrrp)
        except ValueError as exc:
            ap.error(str(exc))
    global TAR, APPID
    if a.role:
        APPID = f"frr_{a.role}"
    if a.tar:
        TAR = Path(a.tar).resolve()
    vn = [v for v in VNICS if not a.vlans or str(v[1]) in a.vlans.split(",")]
    vn = [(i, v, ip) for i, (_, v, ip) in enumerate(vn)]
    if a.role:
        vn = [(0, 3999, ROLE_IPS[a.role])]          # guest-interface indexes stay contiguous
    if a.dry_run:
        print("\n".join(config_lines(vn, a.role, a.vrrp))); print("then: app-hosting install appid", APPID, "package <store>:frr-lab.tar; activate; start"); return 0
    env = ce.load_env(str(HERE.parent / ".env")); cli = ce.Cli(env)
    try:
        fs = cli.run("show file systems", 8)
        m = sorted(((int(x.group(2)), x.group(3)) for x in re.finditer(r"(\d+)\s+(\d+)\s+disk\s+rw\s+(usbflash\d)", fs)), reverse=True)
        store = env.get("C9K_STORAGE") or (m[0][1] if m else ce.STORE)
        if a.only == "status":
            print("state:", state(cli)); return 0
        if a.only in (None, "push"):
            if not TAR.exists():
                print(f"missing {TAR} (run deploy/frr-lab/build.sh)"); return 1
            import paramiko
            from scp import SCPClient
            c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(env["C9K_HOST"], username=env["C9K_USERNAME"], password=env["C9K_PASSWORD"], look_for_keys=False, allow_agent=False, timeout=30)
            t0 = time.time()
            with SCPClient(c.get_transport(), socket_timeout=900) as sc:
                sc.put(str(TAR), f"{store}:{a.remote}")
            c.close()
            out = cli.run(f"dir {store}:{a.remote}", 10)
            ok = str(TAR.stat().st_size) in out
            print(f"pushed in {time.time()-t0:.0f}s; exact byte count on the SSD: {ok}")
            if not ok:
                return 1
        if a.only in (None, "install"):
            if not iox_ok(cli):
                print("STOP: IOx is not answering; not queueing app-hosting work. Check show iox-service / PROCHOLDDOWN."); return 1
            if state(cli):
                print(f"STOP: {APPID} already exists in state {state(cli)}; remove it first (stop, deactivate, uninstall), one at a time."); return 1
            cli.config([f"no app-hosting appid {APPID}"], 1.0)      # clear any leftover app config (e.g. old vnics) so the fresh install has exactly these vnics
            bad = [l for l in cli.config(config_lines(vn, a.role, a.vrrp), 1.0).splitlines() if "% " in l or "Invalid input" in l]
            if bad:
                print("STOP: switch rejected the app config:", bad[0][:120]); return 1
            cli.run(f"app-hosting install appid {APPID} package {store}:{a.remote}", 10)
            print("DEPLOYED:", wait_for(cli, "DEPLOYED", 600))
            cli.run(f"app-hosting activate appid {APPID}", 25); print("ACTIVATED:", wait_for(cli, "ACTIVATED", 240))
            cli.run(f"app-hosting start appid {APPID}", 20); ok = wait_for(cli, "RUNNING", 300); print("RUNNING:", ok)
            if ok:
                cli.run("write memory", 8)
            return 0 if ok else 1
        if a.only == "reconfigure":
            # change an existing app's settings (e.g. memory): stop -> deactivate -> apply config -> activate -> start, one command at a time
            st = state(cli)
            if not st:
                print(f"STOP: {APPID} is not installed"); return 1
            if not iox_ok(cli):
                print("STOP: IOx is not answering; not queueing app-hosting work."); return 1
            if st == "RUNNING":
                cli.run(f"app-hosting stop appid {APPID}", 40); print("STOPPED:", wait_for(cli, "STOPPED", 120)); st = state(cli)
            if st in ("STOPPED", "ACTIVATED"):
                cli.run(f"app-hosting deactivate appid {APPID}", 40); print("DEPLOYED:", wait_for(cli, "DEPLOYED", 120))
            bad = [l for l in cli.config(config_lines(vn, a.role, a.vrrp), 1.0).splitlines() if "% " in l or "Invalid input" in l]
            if bad:
                print("STOP: switch rejected the app config:", bad[0][:120]); return 1
            cli.run(f"app-hosting activate appid {APPID}", 40); print("ACTIVATED:", wait_for(cli, "ACTIVATED", 240))
            cli.run(f"app-hosting start appid {APPID}", 30); ok = wait_for(cli, "RUNNING", 300); print("RUNNING:", ok)
            if ok:
                cli.run("write memory", 8)
            return 0 if ok else 1
        return 0
    finally:
        cli.close()


if __name__ == "__main__":
    sys.exit(main())
