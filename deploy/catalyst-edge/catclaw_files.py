"""CatClaw's own bootstrap files (the agent's soul, identity, working rules, people, heartbeat and tool list).

Five files are written by hand (catclaw-files/*.md, one place for everybody who installs CatClaw). TOOLS.md is GENERATED from what is really
registered on this box, so it cannot go stale: the tools come from the servers' source (read with `ast`, nothing is imported or run), the members
from the enabled members and member_delegate.SPECS, the skills from border-skills.json. A member that is not set up does not appear.
The guests' guard (code) decides what may be used; these files are guidance, never protection.
"""
from __future__ import annotations
import ast
import json
import re
from pathlib import Path

FILES = ("SOUL.md", "IDENTITY.md", "AGENTS.md", "USER.md", "HEARTBEAT.md", "ROUTING.md")   # ROUTING.md is read on demand, not part of the bootstrap
LIMIT_TOOLS = 12000          # characters; the whole set stays far below OpenClaw's per-file and total bootstrap limits

# ---- the placeholders -----------------------------------------------------------------------------------------------------

_IF = re.compile(r"<!--\s*IF\s+(\w+)\s*-->(.*?)<!--\s*END\s*-->\n?", re.S)


def render(text: str, values: dict, flags: dict) -> str:
    """{{name}} from values; <!-- IF flag --> ... <!-- END --> kept only when the flag is true (the markers never survive)."""
    text = _IF.sub(lambda m: m.group(2) if flags.get(m.group(1)) else "", text)
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values.get(m.group(1), "")), text)


# ---- what is really registered --------------------------------------------------------------------------------------------

def tool_docs(path: Path) -> dict:
    """{tool name: first sentence of its docstring} for every FastMCP tool in a server source file ({} when the file is absent)."""
    try:
        tree = ast.parse(Path(path).read_text())
    except (OSError, SyntaxError):
        return {}
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                ast.unparse(d).startswith("mcp.tool") or ast.unparse(d) == "_task_tool" for d in n.decorator_list):
            doc = " ".join((ast.get_docstring(n) or "").split())
            first = re.split(r"(?<=[.!?])\s", doc, maxsplit=1)[0] if doc else ""
            if len(first) > 170:   # cut at a word boundary, never mid-word
                first = first[:170].rsplit(" ", 1)[0].rstrip(",;:") + " ..."
            out[n.name] = first
    return out


def member_specs(path: Path) -> dict:
    """member_delegate.SPECS as {member: {action: skill}}, read as data (no import)."""
    try:
        tree = ast.parse(Path(path).read_text())
    except (OSError, SyntaxError):
        return {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "SPECS" for t in n.targets):
            if not isinstance(n.value, ast.Dict):
                return {}
            out: dict = {}
            for k, v in zip(n.value.keys, n.value.values):   # node by node: the values hold expressions such as 6 * 3600
                try:
                    member, action = ast.literal_eval(k)
                    skill = ast.literal_eval(v.elts[0])
                except (ValueError, AttributeError, IndexError, TypeError):
                    continue
                out.setdefault(member, {})[action] = skill
            return out
    return {}


# Groups for the n2n tools. Anything registered but not named here lands in "other" and is treated as owner-level, so a new tool is never silently trusted.
N2N_LOOK = ("n2n_status", "n2n_posture", "n2n_health", "n2n_faults", "n2n_risk_status", "n2n_member_list", "n2n_member_health", "n2n_list_grants",
            "n2n_list_classifications", "n2n_approvals")
N2N_MEMBERS = ("n2n_route", "n2n_delegate", "n2n_task_status", "n2n_task_wait", "n2n_task_result", "n2n_task_cancel")
N2N_PEERS = ("n2n_peer_capabilities", "n2n_compare_capabilities", "n2n_knowledge_route", "n2n_knowledge_query", "n2n_invoke", "n2n_chat",
             "n2n_replicate", "n2n_replicate_resync", "n2n_replicate_delete", "n2n_audit", "n2n_notify_phone")
N2N_ADMIN = ("n2n_consent", "n2n_kill", "n2n_grant", "n2n_revoke_grant", "n2n_classify", "n2n_import_annotations", "n2n_set_visibility", "n2n_approve",
             "n2n_deny", "n2n_config", "n2n_connect", "n2n_forget_endpoint", "n2n_set_edge_gate", "n2n_trust", "n2n_member_add", "n2n_member_remove",
             "n2n_enroll_token")

MEMBER_INFO = {   # one example question each, how people would say it
    "pyats": ("pyATS tests and read-only parsing on the switch", "Run the health checks and tell me what fails."),
    "netbox": ("does NetBox describe this switch correctly (the switch is the truth)", "Does NetBox match the switch?"),
    "cve": ("known vulnerabilities for the running software version", "Are there known vulnerabilities for this version?"),
    "psirt": ("Cisco's own security advisories for this release", "Does Cisco have advisories for this release?"),
    "jev": ("decision support: typed probabilities, advice only", "Review this proposed change."),
}
SLACK_NEVER = {"change_propose", "capture_propose", "tdr_propose"}


def federated_peers(db_path: Path) -> list:
    """Display names of peers that are really federated right now (read from the Border's federation.db, read-only); [] when none or unreadable."""
    import sqlite3
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2)
        try:
            rows = con.execute("SELECT COALESCE(NULLIF(display_name, ''), identity) FROM federation_peer WHERE state = 'federated' ORDER BY 1").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    return [str(r[0])[:60] for r in rows]


def has_jev_peer(peers) -> bool:
    return any(re.search(r"jev|itential", p, re.I) for p in peers)


def _names(items) -> str:
    return ", ".join(f"`{x}`" for x in items)


def build_tools_md(*, edge_server: Path, n2n_server: Path, memory_server: Path, rfc_registered: bool, members: list, specs_file: Path,
                   skills: list, member_servers: dict, peers: list | None = None, fhrp_tools: Path | None = None) -> str:
    edge, n2n, mem = tool_docs(edge_server), tool_docs(n2n_server), tool_docs(memory_server)
    L = ["# TOOLS: what this CatClaw really has", "",
         "Generated at start from what is registered on this box. If something is not listed here, it does not exist here: don't offer it.",
         "The guard in code decides what a guest may use. This list never gives permission.", "",
         "## Local tools", "", "### `catalyst-edge`: the switch and this box", ""]
    for name, doc in edge.items():
        tag = " **(owner only, never from Slack)**" if name in SLACK_NEVER else " **(safe for guests)**" if name == "edge_facts" else ""
        L.append(f"- `{name}`{tag}: {doc}" if doc else f"- `{name}`{tag}")
    L += ["", "Dashboard pages and APIs live under `/edge`; people sign in there with the switch's own accounts.", "",
          "### `n2n-mcp`: your members and your federation", ""]
    seen: set = set()
    def group(title, names):
        have = [n for n in names if n in n2n]
        seen.update(have)
        if have:
            L.append(f"- **{title}:** {_names(have)}")
    group("Look (read-only)", N2N_LOOK)
    group("Ask a member (one at a time; they wake up for you, so it can take minutes)", N2N_MEMBERS)
    group("Talk to federated peers (only what your owner granted)", N2N_PEERS)
    group("Owner-level: grants, trust, approvals, members, settings. Never use these from Slack", N2N_ADMIN)
    other = [n for n in n2n if n not in seen and n not in N2N_ADMIN]
    if other:
        L.append(f"- **Other (treat as owner-level, never from Slack):** {_names(other)}")
    fh = tool_docs(fhrp_tools) if fhrp_tools else {}
    if fh:   # the Border's own first-hop redundancy speakers (only listed when the code is on this box)
        L += ["", "### `protocol-mcp`: first-hop redundancy (HSRP and VRRP), read-only", ""]
        L += [f"- `{n}`: {d}" for n, d in fh.items()]
        L.append("- The Border is a participant, not a forwarder: it never owns the virtual IP or MAC. An answer comes from a configured group only (`NETCLAW_HSRP` / `NETCLAW_VRRP`); when none is set up, say so.")
    L += ["", "### `memory-mcp`: one memory shared with your members", ""]
    L.append("- " + _names(mem) if mem else "- (not registered)")
    L.append("- Record facts, decisions and links; recall and query before you say \"last time\". Never store secrets or a guest's words as fact.")
    L += ["", "### `rfc-mcp`: the IETF RFCs", "",
          "- Registered: look standards up with skill `rfc-lookup` and quote the section." if rfc_registered else
          "- Not installed on this box: say \"standard not checked\", never quote an RFC from memory.", ""]
    L += ["## Members: your specialists (separate claws on this box)", ""]
    specs = member_specs(specs_file)
    local = [m for m in members if m in MEMBER_INFO]
    if not local:
        L.append("None are set up here.")
    for m in local:
        what, ask = MEMBER_INFO[m]
        def one(a, skill):
            if (m, a) == ("netbox", "apply"):
                return f"`{a}` (only an exact plan a person approved, never from Slack)"
            if (m, a) == ("netbox", "snapshot"):
                return f"`{a}` (target_hint=`{skill}`, owner on the dashboard only, not from Slack)"
            return f"`{a}` (ask with target_hint=`{skill}`)"
        acts = ", ".join(one(a, k) for a, k in specs.get(m, {}).items())
        srv = ", ".join(member_servers.get(m, [])) or "its own tools"
        L.append(f"- **{m}**: {what}. Actions: {acts or 'see its skills'}. Tools: {srv}. Example: \"{ask}\"")
    L += ["", "Reach a member with `n2n_route(request_text, target_hint=<the exact name above>)`. A wrong name is refused and costs nothing: use the names listed here. In Slack, a member runs after your turn ends; say so and wait for the follow-up.", ""]
    peers = peers or []
    if peers:
        L += ["## Remote, over federation (not on this box)", ""]
        for name in peers:
            L.append(f"- **{name}**: a federated claw. Reach it with `n2n_route`; `n2n_peer_capabilities` shows what it offers. Only what your owner granted.")
        if has_jev_peer(peers):
            L.append("- Jev (Science Officer, advice only, read-only) is reached over federation with a `jev-*` capability. Do **not** call `jev_status` or `jev_evaluate`: they exist only where a Jev member is installed.")
        L.append("")
    L += ["## Skills this Border carries", "", ", ".join(f"`{s}`" for s in skills) + ". Start with `edge-overview`.", ""]
    text = "\n".join(L)
    return text


def lay_files(ws: Path, *, source_dir: Path, owner_name: str, slack_updates: bool, jev_peer: bool = False, tools_md: str, write) -> dict:
    """Write the six files completely (a file or a symlink in the way is replaced; a symlink is only unlinked, its target is never touched).
    Also unlinks symlinks to the general NetClaw files that are not part of CatClaw. Returns {"written": [...], "unlinked": [...]}."""
    values = {"owner_name": owner_name or "my owner", "update_hours": "2", "update_from": "08:00", "update_to": "22:00"}
    flags = {"slack_updates": slack_updates, "jev_peer": jev_peer}
    written, unlinked = [], []
    for fname in FILES:
        text = render((Path(source_dir) / fname).read_text(), values, flags)
        path = Path(ws) / fname
        if path.is_symlink():
            path.unlink()
        write(path, text)
        written.append(fname)
    tools_path = Path(ws) / "TOOLS.md"
    if tools_path.is_symlink():
        tools_path.unlink()
    write(tools_path, tools_md)
    written.append("TOOLS.md")
    for extra in ("MEMORY.md", "TOOLS-REFERENCE.md", "SOUL-SKILLS.md", "SOUL-EXPERTISE.md", "SOUL-DEFENSE.md", "SKILL-SCHEMA.md", "SKILLS.md"):
        p = Path(ws) / extra
        if p.is_symlink():
            p.unlink()
            unlinked.append(extra)
    return {"written": written, "unlinked": unlinked}
