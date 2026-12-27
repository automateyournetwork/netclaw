"""Identity card (spec 9000 item i5): AAA / TACACS+ / RADIUS server reachability, SSH version and weak algorithms, certificate expiry (flag under 30 days),
smart-licence state. Read-only show commands. (Time and NTP have their own card, ext_time.py.) Certificate days are counted from this Border's clock."""
from __future__ import annotations
import time
import cardkit as K
import devparse as D
from findings import make

ID, TITLE, WIDTH, EVERY = "identity", "Logins, certificates and licence", 6, 60
SECTION = "security"
CERT_WARN_DAYS = 30
OFFSET_WARN_MS = 100.0
HTML = '<div id="identity_body" class=mut>Loading...</div>'
JS = K.js("identity", r"""
html+=tab(['Area','State'],(d.summary||[]).map(r=>[r.area,{chip:[r.state,r.level]}]));
if((d.aaa||[]).length)html+=h3('AAA servers')+tab(['Type','Host','State'],d.aaa.map(s=>[s.kind,s.host,{chip:[s.state,s.state==='UP'?'ok':'bad']}]));
if((d.certs||[]).length)html+=h3('Certificates (soonest expiry first)')+tab(['Name','Trustpoint','Expires','Days left'],d.certs.map(c=>[c.subject,c.trustpoints,c.expires,{chip:[c.days,c.days<0?'bad':c.days<30?'warn':'ok']}]));
""")
CMDS_FAST = ("show aaa servers",)
CMDS_SLOW = ("show ip ssh", "show crypto pki certificates", "show license summary")


def collect(rt):
    return K.ttl(K.key(rt, "identity"), 20, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _slow(rt):
    return K.ttl(K.key(rt, "identity:slow"), 600, lambda: (lambda r: r if any(v is not None for v in r.values()) else None)(K.run_many(rt, CMDS_SLOW)))


def _collect(rt, now=time.time):
    r = K.run_many(rt, CMDS_FAST)
    s = _slow(rt) or {c: None for c in CMDS_SLOW}
    if all(v is None for v in list(r.values()) + list(s.values())):
        return {"available": False, "error": "no identity data could be read from the switch"}
    f, summary = [], []
    # ---- AAA
    aaa = D.parse_aaa_servers(r[CMDS_FAST[0]]) if r[CMDS_FAST[0]] is not None else None
    if aaa is None:
        f.append(make("info", "AAA servers could not be read", "show aaa servers"))
        summary.append({"area": "Login servers (AAA)", "state": "unknown", "level": ""})
    elif not aaa:
        f.append(make("info", "No TACACS+ or RADIUS servers are configured: logins use the switch's local accounts", "show aaa servers printed nothing"))
        summary.append({"area": "Login servers (AAA)", "state": "none configured (local only)", "level": ""})
    else:
        dead = [a for a in aaa if a["state"] not in ("UP", "UNKNOWN")]
        for a in dead:
            f.append(make("critical" if len(dead) == len(aaa) else "warning", f"{a['kind']} server {a['host']} is {a['state']}", "show aaa servers"))
        if not dead:
            f.append(make("ok", f"All {len(aaa)} AAA server(s) are reachable", ", ".join(a["host"] for a in aaa)))
        summary.append({"area": "Login servers (AAA)", "state": f"{len(aaa) - len(dead)} of {len(aaa)} up", "level": "bad" if dead and len(dead) == len(aaa) else "warn" if dead else "ok"})
    # ---- SSH
    ssh = D.parse_ssh(s[CMDS_SLOW[0]]) if s.get(CMDS_SLOW[0]) else None
    if ssh is None:
        f.append(make("info", "SSH settings could not be read", "show ip ssh"))
        summary.append({"area": "SSH", "state": "unknown", "level": ""})
    else:
        bad = False
        if not ssh["enabled"]:
            f.append(make("info", "SSH is disabled on the switch", "show ip ssh"))
        else:
            if not ssh["version"].startswith("2"):
                bad = True
                f.append(make("critical", f"SSH version {ssh['version']} is allowed: version 1 is insecure", "show ip ssh"))
            if ssh["weak"]:
                bad = True
                f.append(make("warning", "SSH still offers weak algorithms", ", ".join(ssh["weak"])))
            if ssh["modulus"] and ssh["modulus"] < 2048:
                bad = True
                f.append(make("warning", f"The SSH host key is only {ssh['modulus']} bits", "use 2048 or more"))
            if not bad:
                f.append(make("ok", f"SSH version {ssh['version']} with no weak algorithms offered", f"host key {ssh['modulus']} bits" if ssh["modulus"] else ""))
        summary.append({"area": "SSH", "state": ("off" if not ssh["enabled"] else f"version {ssh['version']}" + (", weak algorithms" if ssh["weak"] else "")), "level": "warn" if bad else "ok"})
    # ---- certificates
    certs = D.parse_certs(s[CMDS_SLOW[1]]) if s.get(CMDS_SLOW[1]) is not None else None
    cert_rows = []
    if certs is None:
        f.append(make("info", "Certificates could not be read", "show crypto pki certificates"))
        summary.append({"area": "Certificates", "state": "unknown", "level": ""})
    else:
        t0 = now()
        for c in certs:
            if c["not_after"] is not None:
                days = int((c["not_after"] - t0) // 86400)
                cert_rows.append({"subject": c["subject"] or c["kind"], "trustpoints": c["trustpoints"], "days": days, "expires": time.strftime("%Y-%m-%d", time.gmtime(c["not_after"]))})
        cert_rows.sort(key=lambda c: c["days"])
        soon = [c for c in cert_rows if c["days"] < CERT_WARN_DAYS]
        for c in soon[:5]:
            f.append(make("critical" if c["days"] < 0 else "warning", f"Certificate {c['subject']} " + ("has expired" if c["days"] < 0 else f"expires in {c['days']} days"), f"{c['expires']}, trustpoint {c['trustpoints']}"))
        if cert_rows and not soon:
            f.append(make("ok", f"No certificate expires within {CERT_WARN_DAYS} days", f"next is {cert_rows[0]['subject']} in {cert_rows[0]['days']} days"))
        elif not cert_rows:
            f.append(make("info", "No certificates are installed", "show crypto pki certificates"))
        summary.append({"area": "Certificates", "state": (f"{len(soon)} need attention" if soon else (f"next expiry in {cert_rows[0]['days']} days" if cert_rows else "none")), "level": "warn" if soon else "ok"})
    # ---- licence
    lic = D.parse_license(s[CMDS_SLOW[2]]) if s.get(CMDS_SLOW[2]) else None
    if lic is None:
        f.append(make("info", "Smart licence state could not be read", "show license summary"))
        summary.append({"area": "Smart licence", "state": "unknown", "level": ""})
    else:
        badu = [u for u in lic["usage"] if u["status"] not in ("IN USE", "AUTHORIZED", "NOT IN USE", "EVAL MODE")]
        for u in badu:
            f.append(make("critical" if "OUT OF COMPLIANCE" in u["status"] or "EXPIRED" in u["status"] else "warning", f"Licence {u['name']} is {u['status']}", "show license summary"))
        unreg = lic["registered"] is False or (lic["registered"] is None and lic["smart_account"] in ("<none>", ""))
        if lic["usage"] and not badu:
            f.append(make("ok", f"All {len(lic['usage'])} licence(s) in use are in order", ", ".join(u["name"] for u in lic["usage"])))
        if unreg:
            f.append(make("info", "The switch is not registered with a Smart Account (usual in a lab)", f"Smart Account {lic['smart_account'] or 'unknown'}"))
        summary.append({"area": "Smart licence", "state": ("problem" if badu else "in use" + (", not registered" if unreg else ", registered")), "level": "warn" if badu else "ok"})
    return {"available": True, "summary": summary, "aaa": aaa or [], "ssh": ssh, "certs": cert_rows[:8],
            "license": lic, "findings": f,
            "explain": "This checks whether the switch can reach its login servers, whether SSH is set up safely, "
                       "and whether any certificate or licence is about to cause a problem."}
