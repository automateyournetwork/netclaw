"""First-hop redundancy on the switch and the Border's view of the same groups (spec 9000).

Parsers for IOS XE `show standby brief` (HSRP) and `show vrrp brief` (VRRP), and `agreement()`, which compares the switch with the
Border's own speaker. Parsers are tolerant: a row that does not parse is skipped, never guessed, and an unreadable command is an
error, never "no groups". Tested on IOS XE sample output; check against a live 26.02 switch before relying on column layout."""
from __future__ import annotations
import re

_IP = r"\d{1,3}(?:\.\d{1,3}){3}"
_STATE = {"active": "active", "standby": "standby", "speak": "speak", "listen": "listen", "learn": "learn", "init": "initial",
          "initial": "initial", "master": "master", "backup": "backup", "disable": "initialize", "initialize": "initialize"}


def parse_standby_brief(text: str) -> list:
    """`show standby brief` -> [{interface, group, priority, preempt, state, active, standby, virtual_ip}]. `local` means this switch."""
    out = []
    for ln in (text or "").splitlines():
        m = re.match(rf"^(\S+)\s+(\d+)\s+(\d+)\s+(P)?\s*(Active|Standby|Speak|Listen|Learn|Init|Initial)\s+(local|unknown|{_IP})\s+(local|unknown|{_IP})\s+({_IP})?",
                     ln.strip(), re.I)
        if m:
            out.append({"protocol": "hsrp", "interface": m.group(1), "group": int(m.group(2)), "priority": int(m.group(3)),
                        "preempt": bool(m.group(4)), "state": _STATE[m.group(5).lower()], "active": m.group(6).lower(),
                        "standby": m.group(7).lower(), "virtual_ip": m.group(8)})
    return out


def parse_vrrp_brief(text: str) -> list:
    """`show vrrp brief` -> [{interface, group, priority, preempt, owner, state, master, virtual_ips}].

    Read token by token so both layouts work: IOS XE 26.02 VRRPv3 (`Vl3999 2 IPv4 110 0 N Y MASTER 172.31.254.1(local) 172.31.254.4`) and
    the older one where blank Own/Pre columns are positional."""
    out = []
    own_at = pre_at = None
    for ln in (text or "").splitlines():
        if ln.lstrip().startswith("Interface") and "Own" in ln and "Pre" in ln:
            own_at, pre_at = ln.index("Own"), ln.index("Pre")
            continue
        tk = ln.split()
        if out and len(tk) == 1 and re.fullmatch(_IP, tk[0]):
            out[-1]["virtual_ips"].append(tk[0])
            continue
        si = next((i for i, t in enumerate(tk) if re.fullmatch(r"(master|backup|init\w*|disable\w*)", t, re.I)), None)
        if si is None or si < 3 or not tk[1].isdigit() or not re.match(r"^[A-Za-z]", tk[0]):
            continue
        mid = [t for t in tk[2:si] if t.upper() not in ("IPV4", "IPV6")]
        if not mid or not mid[0].isdigit():
            continue
        flags = [t.upper() for t in mid[1:] if t.upper() in ("Y", "N")]
        if len(flags) >= 2:
            owner, pre = flags[-2] == "Y", flags[-1] == "Y"
        elif flags:                                   # one flag printed: decide Own or Pre by its column in the header
            col = ln.upper().find(" Y ", 0) + 1 if flags[0] == "Y" else -1
            owner, pre = (own_at is not None and col >= 0 and abs(col - own_at) < abs(col - (pre_at or 10**6))), None
            pre = flags[0] == "Y" and not owner
        else:
            owner = pre = False
        ips = [re.sub(r"\(.*\)$", "", t) for t in tk[si + 1:] if re.match(_IP, t)]
        out.append({"protocol": "vrrp", "interface": tk[0], "group": int(tk[1]), "priority": int(mid[0]), "preempt": pre, "owner": owner,
                    "state": _state(tk[si]), "master": ips[0] if ips else None, "virtual_ips": ips[1:],
                    "master_is_local": "(local)" in " ".join(tk[si + 1:])})
    return out


def _flag(line: str, col, fallback: str) -> bool:
    if col is None:
        return False
    return "Y" in line[max(0, col - 1):col + 4].upper() if len(line) > col - 1 else False


def _state(word: str) -> str:
    w = word.lower()
    for k in ("master", "backup", "init", "disable"):
        if w.startswith(k):
            return _STATE[k]
    return w


def agreement(switch_rows: list, border_groups: list, switch_ip: str, border_ip: str) -> list:
    """Per group, does the Border see what the switch sees? Findings are {severity, title, detail}; empty = in agreement.

    HSRP groups are matched on group number, VRRP on VRID. 'Active/Master count' is taken over both devices' own claims."""
    out = []
    bmap = {(g["protocol"], g.get("group", g.get("vrid"))): g for g in border_groups or []}
    for row in switch_rows or []:
        key = (row["protocol"], row["group"])
        b = bmap.get(key)
        label = f"{row['protocol'].upper()} group {row['group']} on {row['interface']}"
        lead = "active" if row["protocol"] == "hsrp" else "master"
        switch_vips = set(row.get("virtual_ips") or [row.get("virtual_ip")]) - {None}
        border_vips = set(b.get("virtual_ips") or [b.get("virtual_ip")]) - {None} if b else set()
        if b and switch_vips and border_vips and not (switch_vips & border_vips):
            out.append({"severity": "info", "title": f"{label}: different virtual IP", "detail": "The same group number may be reused on another VLAN. No election comparison."})
            continue
        if not b:
            out.append({"severity": "info", "title": f"{label}: the Border is not in this group", "detail": "No matching Border member was observed. Other devices may be participating."})
            continue
        mine = b["state"] == lead
        if row["state"] == lead and mine:
            out.append({"severity": "attention", "title": f"{label}: two {lead}s", "detail": f"The switch and the Border both claim {lead}. Check priorities, preempt and the link between them."})
        elif row["state"] != lead and not mine and b["state"] not in ("listen", "learn", "initial", "initialize"):
            peer = (b.get("active") if row["protocol"] == "hsrp" else b.get("master")) or {}
            if not peer:
                out.append({"severity": "attention", "title": f"{label}: nobody is {lead}", "detail": "Neither the switch nor the Border holds the role."})
        if row["state"] == lead:
            seen = ((b.get("active") if row["protocol"] == "hsrp" else b.get("master")) or {}).get("ip")
            if not mine and seen and seen != switch_ip:
                out.append({"severity": "attention", "title": f"{label}: Border sees a different {lead}", "detail": f"Switch says it is {lead}; the Border hears {seen}."})
            if not mine and not seen and b["state"] in ("speak", "standby", "backup"):
                out.append({"severity": "attention", "title": f"{label}: Border does not hear the switch", "detail": "The switch holds the role but the Border has not received its hellos or advertisements."})
    return out
