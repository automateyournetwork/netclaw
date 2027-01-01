#!/usr/bin/env python3
"""Translate NetClaw's OpenClaw MCP registrations into Hermes config.yaml.

NetClaw's canonical MCP list lives in config/openclaw.json under the
``mcpServers`` key, where each entry is ``{command, args, env}`` — structurally
identical to what Hermes expects under ``mcp_servers`` in ~/.hermes/config.yaml.
This script performs that JSON→YAML port so a Hermes-based NetClaw install gets
the same network tooling an OpenClaw install would.

Two NetClaw-isms are normalised for Hermes, which runs from its own cwd and may
not share OpenClaw's ``${VAR}`` expansion semantics:

  * relative ``mcp-servers/...`` command/args paths are made absolute against
    the NetClaw repo root, and
  * ``${VAR}`` / ``${VAR:-default}`` env values are resolved against the shared
    .env (+ process env). A bare ``${VAR}`` with no value and no default is left
    as a literal placeholder so it's easy to grep and fill in later.

Merge is additive: if the target config.yaml has no ``mcp_servers:`` block the
generated block is appended; if one exists, only the server names it lacks are
added to it. Existing entries are never changed. A generated entry that differs
from the existing one, or a block whose shape we do not recognise, goes to a
sidecar file for the user to merge.

Usage:
    openclaw-to-hermes-mcp.py \
        --source   config/openclaw.json \
        --repo     /path/to/netclaw \
        --env      ~/.hermes/.env \
        --config   ~/.hermes/config.yaml \
        --sidecar  ~/.hermes/netclaw-mcp-servers.yaml

Stdlib only — no PyYAML dependency (the YAML we emit is a fixed, simple shape).
"""
from __future__ import annotations

import argparse
import json
import importlib.util
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
from mcp_environment import native_entry

_writer_spec = importlib.util.spec_from_file_location("netclaw_literal_writer", Path(__file__).with_name("write-env.py"))
_writer = importlib.util.module_from_spec(_writer_spec)
_writer_spec.loader.exec_module(_writer)

_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(:-([^}]*))?\}")


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a KEY=VALUE .env file. Missing file -> empty dict."""
    if not path or not path.is_file():
        return {}
    return _writer.values(path.read_text())


def expand(value: str, env: dict[str, str]) -> str:
    """Resolve ${VAR} / ${VAR:-default} against env. Unresolved bare vars
    keep their literal ${VAR} form as an obvious placeholder."""

    def repl(m: re.Match) -> str:
        name, has_default, default = m.group(1), m.group(2), m.group(3)
        if name in env and env[name] != "":
            return env[name]
        if has_default:
            return default if default is not None else ""
        return m.group(0)  # leave ${VAR} literal

    return _VAR_RE.sub(repl, value)


def abspath_arg(token: str, repo: Path) -> str:
    """Make a relative NetClaw path (mcp-servers/...) absolute; leave bare
    commands (python3, npx, ...) and already-absolute paths untouched."""
    if token.startswith("mcp-servers/") or token.startswith("scripts/") or token.startswith("src/"):
        return str((repo / token).resolve())
    return token


def yaml_scalar(s: str) -> str:
    """Double-quote a scalar with minimal escaping (safe for our value set)."""
    return json.dumps(s, ensure_ascii=False)


def companion_env(env_block: dict, env_file_vars: dict[str, str]) -> dict[str, str]:
    """Return .env vars that belong to a server's own namespace but are absent
    from its explicit env block.

    OpenClaw sources the shared ~/.openclaw/.env into its own process, so every
    MCP subprocess inherits it in full — a server can read e.g. CML_VERIFY_SSL
    even though it never appears in that server's openclaw.json ``env`` block.
    Hermes, by contrast, passes ONLY the explicit block to the subprocess, so any
    such implicitly-inherited var silently disappears in the port. The concrete
    fallout: cml-mcp then verifies a self-signed cert and crashes at import, and
    the client sits forever on "connecting".

    We reproduce the inheritance *scoped to the server's own prefix* — the token
    before the first underscore of a key it already declares (``CML`` from
    ``CML_URL``). That materialises CML_VERIFY_SSL for cml-mcp while deliberately
    NOT dragging CHKP_* into a Check Point server whose block keys are generic
    (``MANAGEMENT_HOST``, ``API_KEY``), since those share no prefix. Only the
    parsed .env file is a source — never the porting shell's ambient environment
    — so the output stays reproducible and free of unrelated host vars."""
    # Runtime pointers are shared by many wrappers. They never grant access
    # to the rest of the NETCLAW namespace, including companion API keys.
    prefixes = {k.split("_", 1)[0] for k in env_block if "_" in k} - {"NETCLAW"}
    return {
        k: v
        for k, v in env_file_vars.items()
        if not k.startswith("AWS_") and k not in env_block and "_" in k and k.split("_", 1)[0] in prefixes
    }


def is_configured(spec: dict, repo: Path, env: dict[str, str]) -> bool:
    """A server is 'configured' when none of its command/args/url/header/env
    values still holds an unresolved ``${VAR}`` placeholder after .env
    expansion. Unconfigured servers (missing required creds) are emitted
    ``enabled: false`` so Hermes never launches them — no failed connect, no
    reconnect-park churn, no shutdown-teardown noise. Fill the creds in .env
    and re-run the port (or flip ``enabled: true``) to bring one online."""
    probe: list[str] = []
    command = spec.get("command")
    url = spec.get("url")
    if command:
        probe.append(abspath_arg(str(command), repo))
        for a in (spec.get("args") or []):
            probe.append(abspath_arg(expand(str(a), env), repo))
    elif url:
        probe.append(expand(str(url), env))
    for hv in (spec.get("headers") or {}).values():
        probe.append(expand(str(hv), env))
    for ev in (spec.get("env") or {}).values():
        probe.append(expand(str(ev), env))
    return not any("${" in p for p in probe)


def emit_yaml(
    servers: dict[str, dict],
    repo: Path,
    env: dict[str, str],
    env_file_vars: dict[str, str],
) -> str:
    lines = ["mcp_servers:"]
    for name, spec in servers.items():
        spec = native_entry(name, spec, env, allow_legacy=True)
        lines.append(f"  {name}:")
        command = spec.get("command")
        url = spec.get("url")
        if command:
            lines.append(f"    command: {yaml_scalar(abspath_arg(str(command), repo))}")
            args = spec.get("args") or []
            if args:
                lines.append("    args:")
                for a in args:
                    lines.append(f"      - {yaml_scalar(abspath_arg(expand(str(a), env), repo))}")
        elif url:
            lines.append(f"    url: {yaml_scalar(expand(str(url), env))}")
            headers = spec.get("headers") or {}
            if headers:
                lines.append("    headers:")
                for hk, hv in headers.items():
                    lines.append(f"      {hk}: {yaml_scalar(expand(str(hv), env))}")
        env_block = spec.get("env") or {}
        companions = {} if name.startswith("aws-") else companion_env(env_block, env_file_vars)
        if env_block or companions:
            lines.append("    env:")
            for ek, ev in env_block.items():
                lines.append(f"      {ek}: {yaml_scalar(expand(str(ev), env))}")
            for ek, ev in companions.items():
                lines.append(f"      {ek}: {yaml_scalar(ev)}  # inherited from .env (implicit under OpenClaw)")
        enabled = "true" if is_configured(spec, repo, env) else "false"
        lines.append(f"    enabled: {enabled}")
    return "\n".join(lines) + "\n"


class UnrecognisedConfig(ValueError):
    """The existing YAML has a shape this script will not edit."""


_KEY = r"""(?:"([^"\\]+)"|'([^']+)'|([A-Za-z0-9_][\w.\-]*))\s*:(?=\s|$)"""
_ENTRY_RE = re.compile(_KEY)
_TOP_RE = re.compile(r"""(["']?)mcp_servers\1\s*:(?=\s|$)([^\n]*)""")
_FIELD_RE = re.compile(rf"(-\s+)?(?:{_KEY}\s*)?(.*)")
_COMMENT_RE = re.compile(r"(?:^|\s)#.*$")
_UNTYPED_RE = re.compile(r"(?i)true|false|yes|no|on|off|null|~|[-+.\d][\d.e_:+-]*")


def _scalar(text: str) -> tuple[str, bool]:
    """(value, True when YAML would not read the bare text as a string)."""
    if text.startswith('"'):
        try:
            return json.JSONDecoder().raw_decode(text)[0], False
        except ValueError:
            return text, False
    quoted = re.match(r"'((?:[^']|'')*)'", text)
    if quoted:
        return quoted[1].replace("''", "'"), False
    text = _COMMENT_RE.sub("", text).strip()
    return text, bool(_UNTYPED_RE.fullmatch(text))


def _definition(lines: list[str]) -> list[tuple]:
    """An entry's fields without indentation, quoting style or comments.

    Only good enough to recognise an entry we generated, also after Hermes has
    re-saved it. Anything else compares as different, which is the safe answer.
    """
    fields = []
    for line in lines[1:]:
        text = line.strip()
        if text and not text.startswith("#"):
            dash, *names, value = _FIELD_RE.match(text).groups()
            fields.append((bool(dash), next((n for n in names if n), None), _scalar(value)))
    return fields


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def read_block(text: str) -> tuple[list[str], int, int, int, dict[str, list[str]]] | None:
    """Locate the top-level mcp_servers block without a YAML parser.

    Returns (lines, header index, insertion index, child indent, entries), or
    None when the file has no such key. Raises UnrecognisedConfig otherwise.
    """
    lines = re.findall(r"[^\n]*\n|[^\n]+", text)
    if next((ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#")), "").startswith(("{", "[")):
        raise UnrecognisedConfig("the file uses inline YAML or JSON")
    headers = [i for i, ln in enumerate(lines) if _TOP_RE.match(ln)]
    if not headers:
        return None
    if len(headers) > 1:
        raise UnrecognisedConfig("mcp_servers is declared more than once")
    header = headers[0]
    value = _COMMENT_RE.sub("", _TOP_RE.match(lines[header])[2]).strip()
    empty = value in ("{}", "null", "~")
    if value and not empty:
        raise UnrecognisedConfig("mcp_servers is not a plain block")

    insert, indent, name, entries = header + 1, 0, None, {}
    for number, line in enumerate(lines[header + 1:], header + 1):
        text = line.strip()
        if not text or line.startswith("#"):
            continue
        if line[0] not in " \t":
            if line.startswith("-"):
                raise UnrecognisedConfig("mcp_servers is a list")
            break
        insert = number + 1
        if text.startswith("#"):
            continue
        depth = _indent(line)
        indent = indent or depth
        if empty or "\t" in line[:len(line) - len(line.lstrip())] or depth < indent:
            raise UnrecognisedConfig("mcp_servers has unexpected indentation")
        if depth == indent:
            match = _ENTRY_RE.match(text)
            name = next(filter(None, match.groups())) if match else None
            if name is None or name in entries:
                raise UnrecognisedConfig("mcp_servers has an entry this script cannot read")
            entries[name] = []
        entries[name].append(line)
    return lines, header, insert, indent or 2, entries


def add_entries(lines: list[str], header: int, insert: int, indent: int, block: str) -> str:
    """Insert generated entries after the block's last line; keep every other line."""
    lines = list(lines)
    # An explicit empty value has to go before the block can have children.
    lines[header] = re.sub(r":\s*(?:\{\}|null|~)(?=\s|$)", ":", lines[header], count=1)
    if not lines[insert - 1].endswith("\n"):
        lines[insert - 1] += "\n"
    added = [" " * indent + ln[2:] for ln in block.splitlines(keepends=True)[1:]]
    return "".join(lines[:insert] + added + lines[insert:])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", required=True, help="path to config/openclaw.json")
    ap.add_argument("--repo", required=True, help="NetClaw repo root (for absolute paths)")
    ap.add_argument("--env", default="", help="shared .env for ${VAR} resolution")
    ap.add_argument("--config", required=True, help="target ~/.hermes/config.yaml")
    ap.add_argument("--sidecar", default="", help="fallback file if config.yaml already has mcp_servers")
    args = ap.parse_args()

    source = Path(args.source)
    if not source.is_file():
        print(f"[ERROR] source not found: {source}", file=sys.stderr)
        return 1

    try:
        servers = json.loads(source.read_text()).get("mcpServers", {})
    except (json.JSONDecodeError, OSError) as e:
        print(f"[ERROR] could not read {source}: {e}", file=sys.stderr)
        return 1

    servers.pop("hermes-hud-mcp", None)  # Never expose the private control plane to an agent.
    if not servers:
        print("[WARN] no mcpServers found in source — nothing to translate")
        return 0

    repo = Path(args.repo).resolve()
    env_file_vars = parse_env_file(Path(args.env)) if args.env else {}
    env = dict(os.environ)
    env.update(env_file_vars)

    injected = sum(
        len(companion_env(s.get("env") or {}, env_file_vars)) for name, s in servers.items() if not name.startswith("aws-")
    )
    if injected:
        print(f"[INFO] materialised {injected} .env var(s) implicitly inherited under "
              f"OpenClaw into their server env blocks (e.g. CML_VERIFY_SSL).")

    config = Path(args.config)
    config.parent.mkdir(parents=True, exist_ok=True)

    existing = ""
    if config.is_file():
        with config.open(newline="") as stream:  # keep the file's own line endings
            existing = stream.read()

    disabled = sum(1 for name,s in servers.items() if not is_configured(
        native_entry(name,s,env,allow_legacy=True), repo, env))
    if disabled:
        print(f"[INFO] {disabled}/{len(servers)} servers have unresolved required "
              f"env → emitted enabled:false (fill creds in .env + re-run to enable).")

    sidecar = Path(args.sidecar) if args.sidecar else config.with_name("netclaw-mcp-servers.yaml")
    try:
        found = read_block(existing)
    except UnrecognisedConfig as reason:
        _writer.write_private(sidecar, emit_yaml(servers, repo, env, env_file_vars))
        print(f"[WARN] {config} was not modified: {reason}.")
        print(f"[WARN] Generated {len(servers)} servers to {sidecar} — merge them under mcp_servers manually,")
        print("[WARN] or run 'hermes config edit' and paste them in.")
        return 0

    if found is None:
        suffix = "" if not existing or existing.endswith("\n") else "\n"
        _writer.write_private(config, existing + suffix
            + "\n# NetClaw MCP servers (generated by openclaw-to-hermes-mcp.py)\n"
            + emit_yaml(servers, repo, env, env_file_vars))
        print(f"[INFO] wrote {len(servers)} MCP servers into {config}")
        return 0

    lines, header, insert, indent, entries = found
    missing = {name: spec for name, spec in servers.items() if name not in entries}
    differing = {
        name: spec for name, spec in servers.items() if name in entries
        and _definition(entries[name]) != _definition(
            emit_yaml({name: spec}, repo, env, env_file_vars).splitlines()[1:])
    }
    if differing:
        _writer.write_private(sidecar, emit_yaml(differing, repo, env, env_file_vars))
    if missing:
        block = emit_yaml(missing, repo, env, env_file_vars)
        _writer.write_private(config, add_entries(lines, header, insert, indent, block))
    print(f"[INFO] added {len(missing)} new MCP servers to {config}; existing entries were not changed")
    if differing:
        print(f"[WARN] {len(differing)} existing entries differ from the generated ones: {', '.join(differing)}")
        print(f"[WARN] The generated versions are in {sidecar}. Copy an entry over if you want it,")
        print("[WARN] for example after adding its credentials to .env.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
