#!/usr/bin/env python3
"""NetClaw Edge Border installer for a Catalyst 9300 (spec 9000).

Commands: preflight | install | status | remove | manifest
Reads C9K_HOST / C9K_USERNAME / C9K_PASSWORD from the environment or a 0600 .env. Never prints a secret.
Every device change is an entry in a manifest (contracts/ios-xe-install-manifest.md) with its removal.
NetClaw never issues reload / write erase / format. opera_xe and anything else not listed here is left alone.
"""
from __future__ import annotations
import argparse
import sys, json, os, re, stat, sys, time
from pathlib import Path

STORE = "usbflash1"   # the SSD's file system name; main() replaces it with the one the switch reports (usbflash0, usbflash1, ...)
APPID = "netclaw_edge"
FORBIDDEN = re.compile(r"^\s*(reload|write\s+erase|erase\s|format\s|delete\s+/force)", re.I)


QUIET_CHECK = ("python3 -c \"import json,socket;"
               "p=json.load(open('/var/lib/netclaw/run/slack-pending.json')) if __import__('os').path.exists('/var/lib/netclaw/run/slack-pending.json') else [];"
               "s=socket.socket(socket.AF_UNIX);s.settimeout(5);s.connect('/var/lib/netclaw/run/warmer.sock');s.sendall(b'{\\\"op\\\":\\\"gw_status\\\"}\\n');"
               "g=json.loads(s.makefile().readline() or '{}');print('QUIET' if not p and not g.get('inflight') else 'BUSY %d %s'%(len(p),g.get('inflight')))\"")


def wait_quiet(cli, timeout_s):
    """True once no Slack question is running or waiting and the gateway has no turn in flight (read inside the app container). False on timeout.
    A restart signs browsers out and cuts a running question off; this makes sure nobody is in the middle of asking."""
    end = time.time() + timeout_s
    while True:
        cli.sh.send("app-hosting connect appid " + APPID + " session /bin/sh\n"); time.sleep(4); cli._read(2)
        cli.sh.send(QUIET_CHECK + " | sed 's/^/Q:/'\n"); time.sleep(4)
        raw = cli._read(3)
        cli.sh.send("exit\n"); time.sleep(1); cli._read(1)
        if "Q:QUIET" in raw:
            return True
        if time.time() >= end:
            return False
        time.sleep(20)


# The IOx copy receipt only acknowledges transfer. A live copy can land as
# root:0600 after the entrypoint's ownership pass. Verify the same open file
# before changing its owner, then prove the service user can read it.
OVERLAY_CHECK = """
import hashlib, os, pwd, stat, sys
name, digest = sys.argv[1:]
user = pwd.getpwnam('netclaw')
directory = os.open('/var/lib/netclaw/overlay', os.O_DIRECTORY | os.O_NOFOLLOW)
fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
s = os.fstat(fd)
if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_uid not in (0, user.pw_uid):
    sys.exit(1)
if hashlib.file_digest(os.fdopen(os.dup(fd), 'rb'), 'sha256').hexdigest() != digest:
    sys.exit(1)
if s.st_uid == 0 and stat.S_IMODE(s.st_mode) == 0o600:
    os.fchown(fd, user.pw_uid, -1)
if os.geteuid() == 0:
    os.setgroups([])
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
if os.geteuid() != user.pw_uid:
    sys.exit(1)
with open('/var/lib/netclaw/overlay/' + name, 'rb') as check:
    if os.path.samestat(s, os.fstat(check.fileno())) and hashlib.file_digest(check, 'sha256').hexdigest() == digest:
        print('EDGE-READABLE-' + digest)
"""


def overlay_digest(source, name):
    import hashlib
    if not re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:py|js)", name):
        raise ValueError("Expected an overlay code filename")
    path = source / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular overlay source file")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_overlay(cli, name, digest):
    import base64
    import shlex
    code = base64.b64encode(OVERLAY_CHECK.encode()).decode()
    command = shlex.join(["python3", "-I", "-S", "-c", f"import base64;exec(base64.b64decode('{code}'))", name, digest])
    cli.sh.sendall(f"app-hosting connect appid {APPID} session /bin/sh\n")
    cli._read(4)
    # Never mistake an IOS prompt or an echoed command for the app console.
    cli.sh.sendall("printf 'EDGE-%s\\n' CONSOLE\n")
    if "EDGE-CONSOLE" not in cli._read(2).splitlines():
        return False
    try:
        cli.sh.sendall(command + "\n")
        result = cli._read(4)
        return f"EDGE-READABLE-{digest}" in result.splitlines()
    finally:
        cli.sh.sendall("exit\n")
        cli._read(2)


def load_env(path=".env"):
    env = dict(os.environ)
    p = Path(path)
    if p.exists():
        if p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            sys.exit(f"{path} is readable by group/others; run chmod 600 {path}")
        for line in p.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    for k in ("C9K_HOST", "C9K_USERNAME", "C9K_PASSWORD"):
        if not env.get(k):
            sys.exit(f"{k} is not set (put it in .env)")
    return env


class Cli:
    def __init__(self, env):
        import paramiko
        self.c = paramiko.SSHClient()
        self.c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        self.c.connect(env["C9K_HOST"], username=env["C9K_USERNAME"], password=env["C9K_PASSWORD"],
                       look_for_keys=False, allow_agent=False, timeout=30)
        self.sh = self.c.invoke_shell(width=250)
        self._read(2); self.sh.send("terminal length 0\n"); self._read(0.5)

    def _read(self, wait):
        time.sleep(wait); out = b""
        while self.sh.recv_ready():
            out += self.sh.recv(65535); time.sleep(0.15)
        return out.decode(errors="replace")

    def run(self, cmd, wait=3):
        if FORBIDDEN.match(cmd):
            raise SystemExit(f"refusing forbidden command: {cmd.split()[0]}")
        self.sh.send(cmd + "\n")
        return self._read(wait)

    def config(self, lines, wait=1.5):
        self.run("configure terminal", 1)
        out = ""
        for l in lines:
            out += self.run(l, wait)
        self.run("end", 1)
        return out

    def write_private_file(self, path, content):
        """Create a file on the switch through the encrypted SSH session using tclsh; the value never appears in argv or logs."""
        self.run("tclsh", 1)
        self.sh.send(f'set f [open "{path}" w]\n'); self._read(0.5)
        for line in content.splitlines():
            esc = line.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("[", "\\[")
            self.sh.send(f'puts $f "{esc}"\n'); self._read(0.2)
        self.sh.send("close $f\n"); self._read(0.5)
        self.sh.send("exit\n"); self._read(1)

    def close(self):
        self.c.close()


def preflight(cli, budget_mem=1536, budget_cpu=3700):
    """Read-only. Returns findings and a list of refusals (FR-028)."""
    out = {}
    out["version"] = (re.search(r"Version\s+(\S+)", cli.run("show version | include ^Cisco IOS XE")) or [None, "?"])[1]
    iox = cli.run("show iox-service")
    out["iox_running"] = bool(re.search(r"CAF\)\s*:\s*Running", iox)) and bool(re.search(r"IOxman\)\s*:\s*Running", iox))
    out["apps"] = re.findall(r"^(\S+)\s+(DEPLOYED|ACTIVATED|RUNNING|STOPPED)\s*$", cli.run("show app-hosting list"), re.M)
    res = cli.run("show app-hosting resource")
    m = re.search(r"Memory:\s*Quota:\s*(\d+).*?Available:\s*(\d+)", res, re.S)
    c = re.search(r"CPU:\s*Quota:\s*\d+\(Percentage\).*?Available:\s*(\d+)\(Percentage\).*", res, re.S)
    out["mem_available_mb"] = int(m.group(2)) if m else None
    out["cpu_available_pct"] = int(c.group(1)) if c else None
    out["ssd_free_mb"] = int((re.search(r"Available:\s*(\d+)\(MB\)\s*\n*$", res.strip() + "\n") or [0, 0])[1] or 0)
    out["users"] = re.findall(r"^\*?\s*\d+\s+vty\s+\d+\s+(\S+)\s", cli.run("show users"), re.M)
    out["config_lock"] = "locked" in cli.run("show configuration lock").lower()
    refusals = []
    if not out["iox_running"]:
        refusals.append("IOx is not running (the install enables it, but check nobody turned it off on purpose)")
    if out["mem_available_mb"] is not None and out["mem_available_mb"] < budget_mem:
        refusals.append(f"only {out['mem_available_mb']} MB available for apps, need {budget_mem}")
    if out["cpu_available_pct"] is not None and out["cpu_available_pct"] < 5:
        refusals.append("no CPU headroom for app hosting")
    out["refusals"] = refusals
    return out


def manifest(app_ip, gateway, host_ip, mem=1888, cpu=3000, vcpu=2, syslog_port=5514, link_vlan=3999,
             link_switch="172.31.254.1", link_app="172.31.254.2", snmp_port=162, snmpv3_user="netclaw", flow_interface="GigabitEthernet1/0/1"):
    """Every change, in order, with its removal (see contracts/ios-xe-install-manifest.md). Reflects what the live switch accepted."""
    return [
        {"id": "iox", "purpose": "Application Hosting", "apply": ["iox"], "remove": [], "note": "left enabled on removal; other apps may need it"},
        {"id": "scp", "purpose": "image delivery (the managed security policy rejects HTTP/TFTP copies)", "apply": ["ip scp server enable"],
         "remove": ["no ip scp server enable"]},
        {"id": "vtp", "purpose": "VLAN 3999 cannot be created while VTP is server/primary-less (operator-approved)", "apply": ["vtp mode transparent"],
         "remove": [], "note": "VTP mode is not restored automatically; it was 'server' (VTPv3) before"},
        {"id": "link", "purpose": "private /29 between the switch (.1), the Border container (.2) and the FRR lab router (.3); the container cannot reach the switch's own management IP",
         "apply": [f"vlan {link_vlan}", " name netclaw-edge-link", f"interface Vlan{link_vlan}", " description netclaw-edge app link spec 9000",
                   f" ip address {link_switch} 255.255.255.248", " no shutdown",
                   "interface AppGigabitEthernet1/0/1", " description netclaw-edge app trunk spec 9000", " switchport mode trunk",
                   f" switchport trunk allowed vlan {link_vlan}"],
         "remove": [f"no interface Vlan{link_vlan}", "default interface AppGigabitEthernet1/0/1", f"no vlan {link_vlan}"]},
        {"id": "app", "purpose": "management-network and link attachment, resource profile, data mount",
         "apply": [f"app-hosting appid {APPID}", " app-vnic management guest-interface 0",
                   f"  guest-ipaddress {app_ip} netmask 255.255.255.0", f" app-default-gateway {gateway} guest-interface 0",
                   " app-vnic AppGigabitEthernet trunk", f"  vlan {link_vlan} guest-interface 1",
                   f"   guest-ipaddress {link_app} netmask 255.255.255.248",
                   " app-resource profile custom", f"  cpu {cpu}", f"  memory {mem}", f"  persist-disk 2048", f"  vcpu {vcpu}",
                   " app-resource docker", '  run-opts 1 "-v $(APP_DATA):/var/lib/netclaw"'],
         "remove": [f"no app-hosting appid {APPID}"]},
        {"id": "frr", "purpose": "OPTIONAL: a separate FRR router app (own container, vnic and MAC) on the private /29 so the switch sees an independent neighbour; "
                                 "shrink the Border to leave it room (e.g. Border cpu 3000 / memory 1792, FRR cpu 600 / memory 256)",
         "apply": ["app-hosting appid frr_lab", " app-vnic AppGigabitEthernet trunk", f"  vlan {link_vlan} guest-interface 0",
                   "   guest-ipaddress 172.31.254.3 netmask 255.255.255.248", " app-resource profile custom", "  cpu 600", "  memory 256",
                   "  persist-disk 256", "  vcpu 1"],
         "remove": ["no app-hosting appid frr_lab"]},
        {"id": "logging", "purpose": "syslog feeder", "apply": [f"logging host {app_ip} vrf Mgmt-vrf transport udp port {syslog_port}"],
         "remove": [f"no logging host {app_ip} vrf Mgmt-vrf transport udp port {syslog_port}"]},
        {"id": "snmp", "purpose": "NOT APPLIED: the managed security policy rejects SNMPv2c; link events arrive by syslog and RESTCONF polling",
         "apply": [], "remove": []},
        {"id": "snmpv3", "opt_in": True,
         "purpose": "OPT-IN (install with --with-snmpv3; never applied by default): SNMPv3 authPriv traps (SHA-256 + AES-128) to the Border, "
                    "which replaces the rejected SNMPv2c path. Secrets are placeholders here: they come from C9K_SNMPV3_AUTH_PASSWORD / "
                    "C9K_SNMPV3_PRIV_PASSWORD in the operator's private env at apply time, and the same users must be in the app's "
                    "private <data>/snmpv3-users.json. Command syntax is UNVERIFIED on a live switch: check `snmp-server user ? v3 auth ?` first.",
         "secrets": ["SNMPV3_AUTH_PASSWORD", "SNMPV3_PRIV_PASSWORD"],
         "apply": ["snmp-server group NETCLAW-V3 v3 priv",
                   f"snmp-server user {snmpv3_user} NETCLAW-V3 v3 auth sha256 <SNMPV3_AUTH_PASSWORD> priv aes 128 <SNMPV3_PRIV_PASSWORD>",
                   "snmp-server enable traps snmp linkdown linkup",
                   f"snmp-server host {app_ip} vrf Mgmt-vrf traps version 3 priv {snmpv3_user} udp-port {snmp_port}"],
         "apply_informs": [f"snmp-server host {app_ip} vrf Mgmt-vrf informs version 3 priv {snmpv3_user} udp-port {snmp_port}"],
         "remove": [f"no snmp-server host {app_ip} vrf Mgmt-vrf traps version 3 priv {snmpv3_user} udp-port {snmp_port}",
                    f"no snmp-server host {app_ip} vrf Mgmt-vrf informs version 3 priv {snmpv3_user} udp-port {snmp_port}",
                    "no snmp-server enable traps snmp linkdown linkup",
                    f"no snmp-server user {snmpv3_user} NETCLAW-V3 v3", "no snmp-server group NETCLAW-V3 v3 priv"],
         "note": "informs are optional: replace the traps host line with apply_informs; the Border answers with a signed Response"},
        {"id": "ntp", "purpose": "Clock: the Border's time bridge answers SNTP on the private link (time from HTTPS Date headers via the egress proxy), because lab networks often block UDP 123 to public NTP; on a switch with real NTP, replace this with your own servers",
         "apply": [f"ntp server {link_app}"], "remove": [f"no ntp server {link_app}"], "note": "accuracy about 1 second; see mcp-servers/catalyst-edge-mcp/timebridge.py"},
        {"id": "cdp", "purpose": "CDP on, so the Border can show the switch's neighbours (the sandbox default is 'no cdp run')", "apply": ["cdp run"],
         "remove": ["no cdp run"]},
        {"id": "netflow", "purpose": f"Flexible NetFlow: export IPv4 flows seen on Vlan{link_vlan} and {flow_interface} (input) to the Border collector over the private link, UDP 2055 (the platform refuses the management VRF and Gi0/0 for exporters)",
         "apply": ["flow exporter NC-EXPORTER", f" destination {link_app}", f" source Vlan{link_vlan}", " transport udp 2055",
                   " export-protocol netflow-v9", " template data timeout 60", "exit",
                   "flow record NC-RECORD", " match ipv4 tos", " match ipv4 protocol", " match ipv4 source address", " match ipv4 destination address",
                   " match transport source-port", " match transport destination-port", " match interface input", " collect interface output",
                   " collect counter bytes long", " collect counter packets long", " collect timestamp absolute first", " collect timestamp absolute last", "exit",
                   "flow monitor NC-MONITOR", " exporter NC-EXPORTER", " cache timeout active 60", " cache timeout inactive 15", " record NC-RECORD", "exit",
                   f"interface Vlan{link_vlan}", " ip flow monitor NC-MONITOR input", "exit",
                   f"interface {flow_interface}", " ip flow monitor NC-MONITOR input", "exit"],
         "remove": [f"interface Vlan{link_vlan}", " no ip flow monitor NC-MONITOR input", "exit",
                    f"interface {flow_interface}", " no ip flow monitor NC-MONITOR input", "exit", "no flow monitor NC-MONITOR", "no flow record NC-RECORD",
                    "no flow exporter NC-EXPORTER"],
         "note": f"pick a data port that carries traffic with C9K_FLOW_INTERFACE (default {flow_interface}); the management port cannot export flows"},
        {"id": "qos", "purpose": f"Observe-only QoS policy on {flow_interface} input and on the app port in and out: counts EF, AF and default traffic and takes no action on packets",
         "apply": ["class-map match-any NC-EF", " match dscp ef", "exit", "class-map match-any NC-AF", " match dscp af11 af21 af31 af41", "exit",
                   "policy-map NC-OBSERVE", " class NC-EF", " class NC-AF", " class class-default", "exit",
                   f"interface {flow_interface}", " service-policy input NC-OBSERVE", "exit",
                   "interface AppGigabitEthernet1/0/1", " service-policy input NC-OBSERVE", " service-policy output NC-OBSERVE", "exit"],
         "remove": [f"interface {flow_interface}", " no service-policy input NC-OBSERVE", "exit",
                    "interface AppGigabitEthernet1/0/1", " no service-policy input NC-OBSERVE", " no service-policy output NC-OBSERVE", "exit",
                    "no policy-map NC-OBSERVE", "no class-map NC-EF", "no class-map NC-AF"],
         "note": "the app port is where the Border's own traffic flows, so its counters move; the uplink policy counts what crosses the data port"},
        {"id": "gnmi", "purpose": "NOT USED by the Border (gNMI reports 'not provisioned'); telemetry is RESTCONF polling", "apply": [], "remove": []},
    ]


def render_snmpv3(entry, env):
    """Fill the SNMPv3 placeholders from the operator's private env. Refuses (never guesses) if a secret is missing or weak."""
    lines = []
    vals = {k: env.get("C9K_" + k, "") for k in entry["secrets"]}
    bad = [k for k, v in vals.items() if len(v) < 8 or any(c.isspace() for c in v)]
    if bad:
        raise SystemExit("snmpv3: set " + ", ".join("C9K_" + k for k in bad) + " (8+ characters, no spaces) in your private env file")
    for line in entry["apply"]:
        for k, v in vals.items():
            line = line.replace(f"<{k}>", v)
        lines.append(line)
    return lines


def deliver_settings(cli, values):
    """Put a private settings file into the app's data directory without ever placing a secret in the running config.
    Writes through the encrypted SSH session (tclsh), copies it with app-hosting data from flash:, then deletes every temporary copy."""
    content = "\n".join(f"{k}={v}" for k, v in values.items())
    cli.write_private_file(f"{STORE}:edge.env", content)
    o = cli.run(f"copy {STORE}:edge.env flash:edge.env", 4)
    for _ in range(6):      # the switch's reply can arrive one read late: keep answering its prompts (empty line = accept) until it is back at the prompt
        if "filename" in o.lower() or "confirm" in o.lower():
            o = cli.run("", 4)
        elif o.strip().endswith("#") and "bytes copied" in o.lower():
            break
        else:
            o = o + cli.run("", 2)
            if "bytes copied" in o.lower() and o.strip().endswith("#"):
                break
    cli.run(f"app-hosting data appid {APPID} delete edge.env", 4)   # copy refuses to overwrite
    out = cli.run(f"app-hosting data appid {APPID} copy flash:edge.env edge.env", 6)
    ok = "Successfully copied" in out
    for f in ("flash:edge.env", f"{STORE}:edge.env"):
        o = cli.run(f"delete {f}", 2)
        for _ in range(3):
            if "confirm" in o.lower() or "filename" in o.lower():
                o = cli.run("", 2)
    return ok


def wait_state(cli, wanted, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        m = re.search(rf"^{APPID}\s+(\S+)\s*$", cli.run("show app-hosting list"), re.M)
        if m and m.group(1) == wanted:
            return True
        time.sleep(5)
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--when-quiet", action="store_true", help="restart: wait until no Slack question or chat turn is running or waiting")
    ap.add_argument("--quiet-timeout", type=int, default=600, help="restart --when-quiet: give up after this many seconds (nothing is stopped)")
    ap.add_argument("command", choices=["preflight", "install", "status", "remove", "manifest", "settings", "restart", "upgrade", "cert", "overlay", "put"])
    ap.add_argument("--env", default=".env")
    ap.add_argument("--src", help="put: local file")
    ap.add_argument("--dest", help="put: path inside the app data directory")
    ap.add_argument("--with-snmpv3", action="store_true", help="install: also apply the opt-in SNMPv3 trap block (remove: also remove it)")
    ap.add_argument("--slow", action="store_true", help="overlay: send via the SSH shell instead of SCP")
    ap.add_argument("--files", nargs="*", default=None, help="overlay: only these files")
    ap.add_argument("--app-ip", default="10.10.20.182")
    ap.add_argument("--gateway", default="10.10.20.254")
    ap.add_argument("--manifest-out", default=str(Path.home() / ".local/share/netclaw/catalyst-edge-manifest.json"))
    a = ap.parse_args(argv)
    env = load_env(a.env)
    man = manifest(a.app_ip, a.gateway, env["C9K_HOST"], flow_interface=env.get("C9K_FLOW_INTERFACE") or "GigabitEthernet1/0/1")
    if a.command == "manifest":
        print(json.dumps(man, indent=2)); return 0
    cli = Cli(env)
    global STORE
    # the SSD's file system name differs between switches (usbflash0 / usbflash1); use the one with the most free space
    fs = sorted(((int(m.group(2)), m.group(3)) for m in re.finditer(r"(\d+)\s+(\d+)\s+disk\s+rw\s+(usbflash\d)", cli.run("show file systems", 4))), reverse=True)
    STORE = env.get("C9K_STORAGE") or (fs[0][1] if fs else STORE)
    try:
        pf = preflight(cli)
        if a.command in ("preflight", "status"):
            print(json.dumps(pf, indent=2)); return 1 if pf["refusals"] and a.command == "preflight" else 0
        if a.command == "install":
            if pf["refusals"] and not (len(pf["refusals"]) == 1 and "IOx is not running" in pf["refusals"][0]):
                print("refusing to install:", *pf["refusals"], sep="\n  "); return 2
            Path(a.manifest_out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.manifest_out).write_text(json.dumps({"app_ip": a.app_ip, "entries": man, "at": time.time()}, indent=2))
            os.chmod(a.manifest_out, 0o600)
            for e in man:
                if e["id"] == "frr" and "--with-frr" not in sys.argv:
                    continue   # the FRR lab router is a separate app, installed later
                if e.get("opt_in"):
                    if not (e["id"] == "snmpv3" and a.with_snmpv3):
                        continue     # opt-in blocks are never applied by default
                    print("applying", e["id"], "(secrets from the private env; not printed)"); cli.config(render_snmpv3(e, env)); continue
                print("applying", e["id"]); cli.config(e["apply"])
            print("installing app (this can take a few minutes)")
            cli.run(f"app-hosting install appid {APPID} package {STORE}:netclaw-edge.tar", 5)
            if not wait_state(cli, "DEPLOYED", 600):
                print("app did not reach DEPLOYED"); return 3
            print("done: DEPLOYED. Next: deliver credentials, then activate and start."); return 0
        if a.command == "settings":
            vals = {"C9K_HOST": "172.31.254.1", "C9K_USERNAME": env["C9K_USERNAME"], "C9K_PASSWORD": env["C9K_PASSWORD"],
                    "NETCLAW_EDGE_MODE": "lab", "NETCLAW_EDGE_HOSTNAME": "netclawoncatalyst.automateyournetwork.com"}
            if env.get("C9K_TUNNEL_SECRET"):
                vals["NETCLAW_EDGE_TUNNEL_SECRET"] = env["C9K_TUNNEL_SECRET"]
                vals["HTTPS_PROXY"] = "http://127.0.0.1:3128"
                vals["NO_PROXY"] = "127.0.0.1,localhost,172.31.254.1"
                # named workstation services reached through the tunnel (the Mac dials, the container never picks an address)
                vals["NETCLAW_EDGE_EGRESS_ALLOW"] = env.get("C9K_EGRESS_ALLOW") or "api.anthropic.com,api.openai.com,services.nvd.nist.gov,www.cisa.gov,apix.cisco.com,id.cisco.com"
                vals["NETCLAW_EDGE_FORWARDS"] = "8000=netbox.local:8000"   # the HUD now runs on the box itself
                vals["NETCLAW_HUD_UPSTREAM"] = "http://127.0.0.1:3000"
                vals["NETCLAW_NETBOX_URL"] = "http://127.0.0.1:8000"
                if env.get("LOCAL_NETBOX_TOKEN"):
                    vals["NETBOX_TOKEN"] = env["LOCAL_NETBOX_TOKEN"]
            if env.get("ANTHROPIC_API_KEY"):
                vals["ANTHROPIC_API_KEY"] = env["ANTHROPIC_API_KEY"]
            jev = env.get("JEV_API_KEY") or env.get("TYPESAFE_API_KEY")     # Jev Science Officer member; owner supplied the key 2026-12-24
            if jev:
                vals["JEV_API_KEY"] = jev
                vals["JEV_ENABLED"] = "true"
                if "NETCLAW_EDGE_EGRESS_ALLOW" in vals and "api.typesafe.ai" not in vals["NETCLAW_EDGE_EGRESS_ALLOW"]:
                    vals["NETCLAW_EDGE_EGRESS_ALLOW"] += ",api.typesafe.ai"
            oai = env.get("OPENAI_API_KEY") or env.get("openai_api_key")      # Border on openai/gpt-6.3-astra (owner-approved 2026-12-24)
            if oai:
                vals["OPENAI_API_KEY"] = oai
            for k in ("CISCO_PSIRT_OPENVULN_API_KEY", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET"):   # PSIRT member; edge.env only
                if env.get(k):
                    vals[k] = env[k]
            for k in ("SLACK_APP_TOKEN", "SLACK_BOT_TOKEN", "NETCLAW_EDGE_SLACK_USERS", "NETCLAW_EDGE_SLACK_CHANNELS", "NETCLAW_EDGE_SLACK_PER_MIN", "NETCLAW_EDGE_SLACK_DMS", "NETCLAW_EDGE_SLACK_READONLY", "NETCLAW_EDGE_SLACK_REDACT_NAMES",
                      "NETCLAW_EDGE_SLACK_OPEN_CHANNELS", "NETCLAW_EDGE_SLACK_OWNER_NAME", "NETCLAW_EDGE_SLACK_QUEUE_MAX", "NETCLAW_EDGE_SLACK_OPEN_PER_10MIN", "NETCLAW_EDGE_SLACK_DAILY_MAX",
                      "NETCLAW_EDGE_SLACK_HEARTBEAT", "NETCLAW_EDGE_SLACK_HEARTBEAT_TZ", "NETCLAW_EDGE_SLACK_HEARTBEAT_CHANNEL"):
                if env.get(k):      # local Slack (docs/EDGE-SLACK.md): tokens and the allowed people go to edge.env only, never to a log
                    vals[k] = env[k]
            if env.get("SLACK_APP_TOKEN") and env.get("SLACK_BOT_TOKEN") and "NETCLAW_EDGE_EGRESS_ALLOW" in vals:
                for host in ("slack.com", "*.slack.com"):
                    if host not in vals["NETCLAW_EDGE_EGRESS_ALLOW"].split(","):
                        vals["NETCLAW_EDGE_EGRESS_ALLOW"] += "," + host
            vals["NETCLAW_EDGE_MODEL"] = "claude-sonnet-5-5"
            vals["NETCLAW_EDGE_SUBS_ENABLE"] = "gnmi_if_state,gnmi_bgp,gnmi_ospf,gnmi_isis,gnmi_stp,gnmi_lldp,gnmi_cdp,gnmi_platform"   # probed live 2026-12-25
            vals["NETCLAW_MEMBER_MODE_DEFAULT"] = "cold"; vals["NETCLAW_MEMBER_MAX"] = "1"; vals["NETCLAW_MEMBER_MARGIN"] = "0.10"   # one core member at a time in the small IOx pool; see risk_warm
            vals["NETCLAW_LOCAL_AS"] = "65010"   # Border AS; without it the routing card compares against the 65001 default
            vals["NETCLAW_DAEMON_API_KEY_FILE"] = "/var/lib/netclaw/border/netclaw-federation/daemon-api.env"   # path only; the Edge app reads the BGP daemon API with it
            print("settings delivered:", deliver_settings(cli, vals), "(keys:", ", ".join(vals), ")"); return 0
        if a.command == "upgrade":
            # 1. push the new image under a temporary name while the current app keeps running (SCP is slow, ~140 KB/s)
            import paramiko
            from scp import SCPClient
            local = str(Path(__file__).resolve().parent.parent / "build/catalyst-edge/netclaw-edge.tar")
            c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(env["C9K_HOST"], username=env["C9K_USERNAME"], password=env["C9K_PASSWORD"], look_for_keys=False, allow_agent=False, timeout=30)
            t0 = time.time()
            with SCPClient(c.get_transport(), socket_timeout=120) as sc:
                sc.put(local, f"{STORE}:netclaw-edge-new.tar")
            c.close()
            print(f"pushed in {time.time()-t0:.0f}s")
            # 2. in-place upgrade: stop, deactivate, `app-hosting upgrade` (keeps config, data and, we expect, the MAC), activate, start.
            #    Never uninstall: a new MAC leaves the lab gateway with a stale ARP entry and the Border unreachable.
            for step in ("stop", "deactivate"):
                cli.run(f"app-hosting {step} appid {APPID}", 12)
                if step == "deactivate":
                    wait_state(cli, "DEPLOYED", 120)
            cli.run(f"app-hosting upgrade appid {APPID} package {STORE}:netclaw-edge-new.tar", 6)
            print("DEPLOYED:", wait_state(cli, "DEPLOYED", 600))
            cli.run(f"app-hosting activate appid {APPID}", 25); print("ACTIVATED:", wait_state(cli, "ACTIVATED", 200))
            cli.run(f"app-hosting start appid {APPID}", 20); print("RUNNING:", wait_state(cli, "RUNNING", 240))
            return 0
        if a.command == "overlay":
            # Code files are not secret. The switch's SCP server closes the SSH connection after ONE transfer, so each file
            # gets its own connection; the file is then copied into the app data directory and the temp copy deleted.
            import paramiko
            from scp import SCPClient
            src = Path(__file__).resolve().parent.parent / "mcp-servers" / "catalyst-edge-mcp"
            names = a.files or sorted(p.name for p in src.glob("*.py") if p.name != "__init__.py")
            digests = {name: overlay_digest(src, name) for name in names}
            bad = 0
            for n in names:
                if a.slow:
                    cli.write_private_file("flash:ov-tmp.py", (src / n).read_text())
                else:
                    c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                    c.connect(env["C9K_HOST"], username=env["C9K_USERNAME"], password=env["C9K_PASSWORD"], look_for_keys=False, allow_agent=False, timeout=30)
                    try:
                        with SCPClient(c.get_transport(), socket_timeout=60) as sc:
                            sc.put(str(src / n), "flash:ov-tmp.py")
                    finally:
                        c.close()
                # copy refuses to overwrite, so the old file is deleted first: a failed copy would leave NO file and the app
                # would fall back to the older image copy (it crashed that way). Retry, flushing the console between tries.
                ok, out = False, ""
                for _attempt in range(3):
                    cli.run("", 1)
                    cli.run(f"app-hosting data appid {APPID} delete overlay/{n}", 4)
                    out = cli.run(f"app-hosting data appid {APPID} copy flash:ov-tmp.py overlay/{n}", 8)
                    ok = "Successfully copied" in out
                    if ok:
                        break
                bad += 0 if ok else 1
                if not ok:
                    print(f"overlay/{n}", "FAILED: " + " ".join(out.split())[-80:])
                o = cli.run("delete flash:ov-tmp.py", 2)
                for _ in range(3):
                    if "confirm" in o.lower() or "filename" in o.lower():
                        o = cli.run("", 2)
                if ok:
                    if not verify_overlay(cli, n, digests[n]):
                        print(f"overlay/{n} copied but service readability was not verified. Stopping.")
                        return 5
                    print(f"overlay/{n} verified")
            return 0 if not bad else 5
        if a.command == "put":
            # One file into the app's data directory (SCP to flash:, data copy, delete the temp copy). Not for secrets.
            import paramiko
            from scp import SCPClient
            c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(env["C9K_HOST"], username=env["C9K_USERNAME"], password=env["C9K_PASSWORD"], look_for_keys=False, allow_agent=False, timeout=30)
            try:
                with SCPClient(c.get_transport(), socket_timeout=300) as sc:
                    sc.put(a.src, "flash:put-tmp.bin")
            finally:
                c.close()
            cli.run(f"app-hosting data appid {APPID} delete {a.dest}", 4)
            out = cli.run(f"app-hosting data appid {APPID} copy flash:put-tmp.bin {a.dest}", 30)
            ok = "Successfully copied" in out
            o = cli.run("delete flash:put-tmp.bin", 2)
            for _ in range(3):
                if "confirm" in o.lower() or "filename" in o.lower():
                    o = cli.run("", 2)
            print(a.dest, "ok" if ok else "FAILED: " + " ".join(out.split())[-100:])
            return 0 if ok else 5
        if a.command == "cert":
            d = Path.home() / ".local/share/netclaw/edge-cert/.lego/certificates"
            name = "netclawoncatalyst.automateyournetwork.com"
            ok = True
            for src, dst in ((f"{name}.crt", "tls/fullchain.pem"), (f"{name}.key", "tls/privkey.pem")):
                cli.write_private_file("flash:edge-tmp.pem", (d / src).read_text())
                cli.run(f"app-hosting data appid {APPID} delete {dst}", 4)   # copy refuses to overwrite the placeholder
                out = cli.run(f"app-hosting data appid {APPID} copy flash:edge-tmp.pem {dst}", 8)
                good = "Successfully copied" in out
                ok = ok and good
                print(dst, "delivered" if good else "FAILED: " + " ".join(out.split())[-120:])
                o = cli.run("delete flash:edge-tmp.pem", 2)
                for _ in range(3):
                    if "confirm" in o.lower() or "filename" in o.lower():
                        o = cli.run("", 2)
            return 0 if ok else 4
        if a.command == "restart":
            if a.when_quiet and not wait_quiet(cli, a.quiet_timeout):
                print("NOT restarted: a Slack question or chat turn is still running or waiting. Nothing was stopped."); return 3
            cli.run(f"app-hosting stop appid {APPID}", 12); time.sleep(3)
            cli.run(f"app-hosting start appid {APPID}", 20)
            print("RUNNING:", wait_state(cli, "RUNNING", 240)); return 0
        if a.command == "remove":
            cli.run(f"app-hosting stop appid {APPID}", 8); cli.run(f"app-hosting deactivate appid {APPID}", 8)
            cli.run(f"app-hosting uninstall appid {APPID}", 8)
            for e in reversed(man):
                if e.get("opt_in") and not a.with_snmpv3:
                    continue
                if e["remove"]:
                    cli.config(e["remove"])
            print("removed; iox and gnxi left in place (see manifest notes)"); return 0
    finally:
        cli.close()


if __name__ == "__main__":
    sys.exit(main())
