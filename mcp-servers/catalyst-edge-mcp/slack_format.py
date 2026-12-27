"""Standard Markdown -> what Slack shows well. Run AFTER clean_answer. Stdlib only."""
import re

_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_HEAD = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*#*$", re.M)
_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
WIDTH = 50   # Slack answers appear in the narrow thread pane: 52 characters fitted there, 60 wrapped (seen 27 Dec)


def _cells(line):
    return [re.sub(r"[*`]", "", c).strip() for c in line.strip().strip("|").split("|")]


def _wrap(s, w):
    out, cur = [], ""
    for word in s.split():
        while len(word) > w:
            if cur:
                out.append(cur); cur = ""
            out.append(word[:w]); word = word[w:]
        if len(cur) + len(word) + bool(cur) <= w:
            cur += (" " if cur else "") + word
        else:
            out.append(cur); cur = word
    return out + [cur] if cur or not out else out


def _table(rows):
    n = max(map(len, rows)); rows = [r + [""] * (n - len(r)) for r in rows]
    w = [max(len(r[i]) for r in rows) for i in range(n)]
    room = WIDTH - 2 * (n - 1)
    while sum(w) > room and max(w) > 8:
        w[w.index(max(w))] -= 1
    lines = []
    for k, r in enumerate(rows):
        cols = [_wrap(c, w[i]) for i, c in enumerate(r)]
        for j in range(max(map(len, cols))):
            lines.append("  ".join((c[j] if j < len(c) else "").ljust(w[i]) for i, c in enumerate(cols)).rstrip())
        if k == 0:
            lines.append("  ".join("-" * x for x in w))
    return "```\n" + "\n".join(lines) + "\n```"


def to_slack(text):
    src, out, i = str(text or "").split("\n"), [], 0
    plain = []

    def flush():
        if plain:
            t = "\n".join(plain)
            t = re.sub(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$", "", t, flags=re.M)   # a horizontal rule has no Slack form
            t = _HEAD.sub(lambda m: "*" + m.group(1).replace("**", "") + "*", t)
            t = _LINK.sub(r"<\2|\1>", _BOLD.sub(r"*\1*", t))
            out.append(re.sub(r"^(\s*)[-*] ", r"\1• ", t, flags=re.M)); plain.clear()
    while i < len(src):
        if "|" in src[i] and i + 1 < len(src) and "|" in src[i + 1] and _SEP.match(src[i + 1]):
            flush(); rows = [_cells(src[i])]; i += 2
            while i < len(src) and "|" in src[i] and src[i].strip():
                rows.append(_cells(src[i])); i += 1
            out.append(_table(rows)); continue
        plain.append(src[i]); i += 1
    flush()
    return "\n".join(out)


def split_slack(text, limit=3500):
    """Posts of at most `limit` characters; a code block that is cut is closed and opened again."""
    posts, cur, code = [], "", False
    for line in text.split("\n"):
        while len(line) > limit - 10:
            if cur:
                posts.append(cur + ("\n```" if code else "")); cur = "```" if code else ""
            posts.append(line[:limit - 10]); line = line[limit - 10:]
        if cur and len(cur) + len(line) + 6 > limit:
            posts.append(cur + ("\n```" if code else "")); cur = "```" if code else ""
        cur += ("\n" if cur else "") + line
        if line.strip() == "```":
            code = not code
    return posts + [cur] if cur.strip() else posts or ["(empty answer)"]


# configuration lines: only when a line really looks like IOS, never an English sentence ("No, the switch is fine.")
CONFIG_LINE = re.compile(
    r"^[ \t]*(?:no[ \t]+)?(?:interface[ \t]+(?:Gi|Te|Tw|Fo|Hu|Ap|Lo|Vl|Po|Tu|Vlan|Loopback|Gigabit|TenGig|Port-channel|Tunnel)\w*[ \t]*[\d/.]+[ \t]*"
    r"|router[ \t]+(?:bgp|ospf|ospfv3|isis|eigrp|rip)\b[^.\n]*|ipv?6?[ \t]+(?:address|route|access-list|ospf|http|ssh|nat|prefix-list|name-server|vrf)\b.*"
    r"|neighbor[ \t]+(?:\[address removed\]|\S+)[ \t]+(?:remote-as|activate|description|update-source|password|route-map)\b.*|network[ \t]+(?:\d|\[address).*"
    r"|username[ \t]+\S+[ \t]+(?:privilege|secret|password)\b.*|enable[ \t]+(?:secret|password)\b.*|snmp-server[ \t]+\S+.*"
    r"|logging[ \t]+(?:host|buffered|trap|source-interface)\b.*|line[ \t]+(?:vty|con|aux)\b.*|access-list[ \t]+\d+.*|ntp[ \t]+(?:server|peer)\b.*"
    r"|hostname[ \t]+\S+[ \t]*|switchport\b[^.\n]*|shutdown[ \t]*|aaa[ \t]+(?:new-model|authentication|authorization|accounting|group)\b.*"
    r"|crypto[ \t]+(?:pki|key|isakmp|ipsec|ikev2)\b.*|vrf[ \t]+(?:definition|forwarding)\b.*|route-map[ \t]+\S+[ \t]+(?:permit|deny)\b.*"
    r"|spanning-tree[ \t]+(?:mode|vlan|portfast|extend)\b.*|configure[ \t]+terminal[ \t]*|show[ \t]+running-config\b[^.\n]*)$", re.I | re.M)

if __name__ == "__main__":
    md = ("## Who I am\n**CatClaw**, an AI agent. See [NetClaw](https://github.com/automateyournetwork/netclaw).\n\n"
          "| Capability | What I do | Speed |\n|---|:--|---|\n| **Interfaces** | Read status, counters and errors on every port of the switch | seconds |\n"
          "| Helpers | One at a time: tests, records, CVE and PSIRT security checks, because we share one small memory | minutes |\n\n- one\n- two\nNo, the switch is fine.")
    print(to_slack(md))
    t = to_slack(md); assert "|--" not in t and "**" not in t and t.count("```") == 2 and max(len(l) for l in t.split("```")[1].split("\n")) <= 50 and "---" not in to_slack("a\n---\nb")
    for s in ("No, the switch is fine.", "No changes were made.", "Interface status is healthy.", "Network health is good.", "Router and switch are up.", "IP addresses are hidden.", "Line by line, all good.", "End of report.", "Description of my job: watch.", "Logging works.", "NTP is synchronized."):
        assert not CONFIG_LINE.search(s), s
    for s in ("interface GigabitEthernet1/0/1", "interface Loopback202", " ip address [address removed] 255.255.255.0", "router bgp 65010", "no shutdown", " neighbor [address removed] remote-as 1", "username bob privilege 15 secret 9 x", "snmp-server community public RO", "ntp server [address removed]", "line vty 0 4", "enable secret 9 abc", "switchport mode trunk"):
        assert CONFIG_LINE.search(s), s
    big = "```\n" + "\n".join("row %d %s" % (i, "x" * 60) for i in range(120)) + "\n```"
    p = split_slack(big); assert all(len(x) <= 3500 and x.count("```") == 2 for x in p), [(len(x), x.count("```")) for x in p]
    assert split_slack("") == ["(empty answer)"] and all(len(x) <= 3500 for x in split_slack("a" * 9000)); print("ALL OK", len(p), "posts")
