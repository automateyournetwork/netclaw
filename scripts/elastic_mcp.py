#!/usr/bin/env python3
"""Administrator tooling for the Elastic Agent Builder MCP integration (spec 212).

Stdlib only. Registers Elastic's official Agent Builder MCP endpoint
(``{KIBANA_URL}[/s/{space}]/api/agent_builder/mcp``) as ``elastic-mcp`` through
NetClaw's native remote MCP support (url + transport + headers), keeps the
Kibana URL, Space and API key in the private runtime .env through the shared
private env writer (scripts/write-env.py), and diagnoses transport, auth and
tool-list drift against config/elastic-policy.json.

The deprecated standalone Elasticsearch MCP server is not used anywhere.

Secrets: the API key is only ever read from stdin or a no-echo prompt, written
only to the private .env, and every printed string passes through redact().
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SERVER_KEY = "elastic-mcp"
KEY_VAR = "ELASTIC_API_KEY"
URL_VAR = "ELASTIC_KIBANA_URL"
SPACE_VAR = "ELASTIC_SPACE"
NS_VAR = "ELASTIC_MCP_NAMESPACES"
AUTH_TEMPLATE = "ApiKey ${" + KEY_VAR + "}"
TRANSPORT = "streamable-http"
MCP_PATH = "/api/agent_builder/mcp"
# Server-side tool filter (Kibana `namespace` query parameter). Default keeps
# the two namespaces the network workflows use; "all" removes the filter.
DEFAULT_NAMESPACES = "platform.core,observability"
MIN_VERSION = (9, 2)        # MCP server: preview in 9.2, GA in 9.3 (Elastic docs)

FINDINGS = ("NOT_ENABLED", "URL_UNSET", "KEY_UNSET", "ENV_PERMISSIONS", "REGISTRATION_STALE",
            "TRANSPORT_FAILURE", "AUTH_FAILURE", "FORBIDDEN", "ENDPOINT_NOT_FOUND", "ZERO_TOOLS",
            "LICENSE_REQUIRED", "POLICY_GAP", "TOOL_DRIFT", "OK")

SECRET_FLAG = re.compile(r"^--?(key|api-?key|token|secret|password|bearer|authorization)(=|$)", re.I)
SPACE_ID = re.compile(r"^[a-z0-9_-]{1,64}$")
NAMESPACE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
REPO_ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = REPO_ROOT / "config" / "elastic-policy.json"


def _load_env_writer():
    spec = importlib.util.spec_from_file_location("netclaw_env_writer", REPO_ROOT / "scripts" / "write-env.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENV_WRITER = _load_env_writer()


class AdminError(Exception):
    """Operational failure with a message that is safe to print."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


# ----------------------------------------------------------------- redaction
_known_secrets: set[str] = set()


def register_secret(value: str | None) -> None:
    if value and len(value) >= 4:
        _known_secrets.add(value)


def redact(text) -> str:
    """Remove any registered secret and any ApiKey/Bearer/Basic credential value."""
    out = str(text)
    for secret in sorted(_known_secrets, key=len, reverse=True):
        out = out.replace(secret, "[REDACTED]")
    # A credential token contains a digit or base64 padding/symbols; plain words ("basic license") do not.
    out = re.sub(r"(?i)\b(apikey|bearer|basic)(\s+)(?!\$\{)(?=[A-Za-z0-9._~+/=:-]*[0-9=+/])[A-Za-z0-9._~+/=:-]{6,}",
                 r"\1\2[REDACTED]", out)
    out = re.sub(r"(?i)(api key id \[)[^\]]+(\])", r"\1[REDACTED]\2", out)
    return out


def say(message="", stream=None):
    print(redact(message), file=stream or sys.stdout)


# ------------------------------------------------------------ url and space
def normalize_kibana_url(value: str | None, allow_http: bool = False) -> str:
    """Validate the Kibana base URL (scheme://host[:port][/basePath]), no trailing slash."""
    if not value:
        raise AdminError("Kibana URL is required (--kibana-url https://kibana.example.com).", 2)
    url = value.strip().rstrip("/")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        raise AdminError("Kibana URL must be an absolute http(s) URL.", 2)
    if parsed.username or parsed.password:
        raise AdminError("Kibana URL must not carry credentials; use the API key.", 2)
    if parsed.query or parsed.fragment or parsed.params:
        raise AdminError("Kibana URL must not carry a query or fragment.", 2)
    if "/api/" in parsed.path + "/" or re.search(r"/s/[^/]+$", parsed.path):
        raise AdminError("Give the Kibana base URL only; the Space and /api/agent_builder/mcp are added for you.", 2)
    if parsed.scheme == "http" and parsed.hostname not in LOOPBACK and not allow_http:
        raise AdminError("Refusing plain HTTP to a non-loopback Kibana (the API key would travel in clear). "
                         "Use https, or pass --allow-http on a trusted network.", 2)
    return url


def validate_space(value: str | None) -> str | None:
    if value is None or value.strip() in ("", "default"):
        return None
    space = value.strip()
    if not SPACE_ID.fullmatch(space):
        raise AdminError("Space ID must be lowercase letters, digits, '_' or '-' (the Kibana space ID, not its name).", 2)
    return space


def validate_namespaces(value: str | None) -> str | None:
    """None means no server-side filter ('all')."""
    if value is None:
        return DEFAULT_NAMESPACES
    value = value.strip()
    if value.lower() == "all":
        return None
    items = [v.strip() for v in value.split(",") if v.strip()]
    if not items or not all(NAMESPACE.fullmatch(i) for i in items):
        raise AdminError("Namespaces must be a comma-separated list such as platform.core,observability, or 'all'.", 2)
    return ",".join(items)


def mcp_url(kibana_url: str, space: str | None, namespaces: str | None) -> str:
    url = kibana_url + (f"/s/{space}" if space else "") + MCP_PATH
    if namespaces:
        url += "?" + urllib.parse.urlencode({"namespace": namespaces}, safe=",")
    return url


# ------------------------------------------------------------- paths + files
def runtime_home(home: str | None) -> Path:
    return Path(home or os.environ.get("OPENCLAW_HOME") or Path.home() / ".openclaw").expanduser()


def env_path(home: Path) -> Path:
    return home / ".env"


def config_path(home: Path) -> Path:
    override = os.environ.get("OPENCLAW_CONFIG_PATH")
    if override:
        return Path(override)
    for candidate in (home / "openclaw.json", home / "config" / "openclaw.json"):
        if candidate.exists():
            return candidate
    return home / "openclaw.json"


def _regular(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not stat.S_ISREG(path.stat().st_mode)):
        raise AdminError(f"{path.name} must be a regular file, not a symlink.")


def write_private(path: Path, data: str) -> None:
    _regular(path)
    ENV_WRITER.write_private(path, data)


def dotenv_get(path: Path, key: str) -> str | None:
    if not path.exists():
        return None
    _regular(path)
    value = ENV_WRITER.values(path.read_text()).get(key)
    return value if value not in (None, "") else None


def dotenv_set(path: Path, key: str, value: str | None) -> None:
    """Set through the shared private env writer, or remove (value None)."""
    _regular(path)
    if value is not None:
        try:
            ENV_WRITER.update(path, key, value)
        except ValueError as err:
            raise AdminError(f"Cannot update the env file: {type(err).__name__}.", 2)
        return
    if not path.exists():
        return
    pattern = re.compile(r"^\s*(?:export\s+)?" + re.escape(key) + r"\s*=")
    lines = [l for l in path.read_text().splitlines() if not pattern.match(l)]
    write_private(path, ("\n".join(lines) + "\n") if lines else "")


def backup(path: Path) -> Path | None:
    """Private 0600 backup plus a digest-only journal (never values)."""
    if not path.exists():
        return None
    stamp = time.strftime("%Y%m%dT%H%M%S")
    dest = path.with_name(f"{path.name}.elastic-{stamp}.bak")
    n = 0
    while dest.exists():
        n += 1
        dest = path.with_name(f"{path.name}.elastic-{stamp}-{n}.bak")
    data = path.read_text()
    write_private(dest, data)
    write_private(dest.with_name(dest.name + ".state.json"),
                  json.dumps({"backup_sha256": hashlib.sha256(data.encode()).hexdigest(), "source": path.name}) + "\n")
    return dest


def load_config(path: Path) -> dict:
    _regular(path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except ValueError:
        raise AdminError(f"{path.name} is not valid JSON; refusing to modify it.")
    if not isinstance(data, dict):
        raise AdminError(f"{path.name} has an unexpected shape; refusing to modify it.")
    return data


def registration(url: str) -> dict:
    return {
        "url": url,
        "transport": TRANSPORT,
        "headers": {"Authorization": AUTH_TEMPLATE},
        "env": {KEY_VAR: "${" + KEY_VAR + "}"},
    }


# ----------------------------------------------------------------- key input
def read_key(args) -> str | None:
    if getattr(args, "key_stdin", False):
        key = sys.stdin.read().strip("\r\n")
    elif sys.stdin.isatty() and getattr(args, "need_key_prompt", False):
        key = getpass.getpass("Elastic API key, encoded form (hidden): ").strip()
    else:
        return None
    if not key:
        raise AdminError("No API key supplied.", 2)
    if any(c in key for c in ("\r", "\n", "\0")):
        raise AdminError("API key must be single-line text.", 2)
    if key.lower().startswith(("apikey ", "bearer ", "basic ")):
        raise AdminError("Supply only the encoded API key, without the 'ApiKey ' prefix.", 2)
    register_secret(key)
    return key


def reject_secret_args(argv: list[str]) -> None:
    for token in argv:
        if SECRET_FLAG.match(token):
            raise AdminError("Secrets are never accepted as arguments. Use --key-stdin or the hidden prompt.", 2)


# ------------------------------------------------------------------ commands
def state(home: Path) -> dict:
    cfg_path = config_path(home)
    cfg = load_config(cfg_path)
    reg = (cfg.get("mcpServers") or {}).get(SERVER_KEY)
    env = env_path(home)
    mode = None
    if env.exists() and not env.is_symlink():
        mode = stat.S_IMODE(env.stat().st_mode)
    key = dotenv_get(env, KEY_VAR)
    register_secret(key)
    return {
        "config_path": str(cfg_path), "env_path": str(env), "registered": reg is not None,
        "registration": reg, "kibana_url": dotenv_get(env, URL_VAR), "space": dotenv_get(env, SPACE_VAR),
        "namespaces": dotenv_get(env, NS_VAR), "key_set": bool(key), "env_mode": mode,
    }


def _settings_from(args, st: dict | None = None) -> tuple[str, str | None, str | None]:
    """Arguments win; otherwise the stored settings (already validated when written)."""
    st = st or {}
    stored_url = st.get("kibana_url") if not args.kibana_url else None
    kibana = normalize_kibana_url(args.kibana_url or stored_url, args.allow_http or bool(stored_url))
    space = validate_space(args.space if args.space is not None else st.get("space"))
    namespaces = validate_namespaces(args.namespaces if args.namespaces is not None else st.get("namespaces"))
    return kibana, space, namespaces


def _write_settings(env: Path, kibana: str, space: str | None, namespaces: str | None) -> None:
    dotenv_set(env, URL_VAR, kibana)
    dotenv_set(env, SPACE_VAR, space)
    dotenv_set(env, NS_VAR, namespaces or "all")


def cmd_enable(args) -> int:
    home = runtime_home(args.home)
    env, cfgp = env_path(home), config_path(home)
    kibana, space, namespaces = _settings_from(args)
    args.need_key_prompt = not args.dry_run and dotenv_get(env, KEY_VAR) is None
    key = read_key(args)
    cfg = load_config(cfgp)
    if cfgp.exists() and "mcpServers" not in cfg:
        raise AdminError(f"{cfgp.name} has no mcpServers container; refusing to guess its layout.")
    url = mcp_url(kibana, space, namespaces)
    say("Elastic Agent Builder MCP enable")
    say(f"  endpoint  : {url}")
    say(f"  space     : {space or 'default'}")
    say(f"  namespaces: {namespaces or 'all (no server-side filter)'}")
    say(f"  transport : {TRANSPORT}")
    say(f"  header    : Authorization: {AUTH_TEMPLATE}   (resolved at runtime, never written)")
    say(f"  env file  : {env}  ({KEY_VAR}: {'will be set' if key else 'unchanged/unset'})")
    say(f"  config    : {cfgp}")
    if urllib.parse.urlparse(kibana).scheme == "http":
        say("WARNING: plain HTTP. The API key is sent in clear on every request; use only on a trusted network.")
    if args.dry_run:
        say("Dry run: nothing written.")
        return 0
    if key is None and dotenv_get(env, KEY_VAR) is None:
        say("WARNING: no API key stored yet. Run: printf '%s' \"$KEY\" | scripts/integrations/elastic-enable.sh rotate --key-stdin")
    if key is not None:
        backup(env)
        dotenv_set(env, KEY_VAR, key)
    _write_settings(env, kibana, space, namespaces)
    cfg.setdefault("mcpServers", {})[SERVER_KEY] = registration(url)
    write_private(cfgp, json.dumps(cfg, indent=2) + "\n")
    say("Enabled. Reload the OpenClaw MCP runtime, then run: scripts/integrations/elastic-enable.sh diagnose --live")
    say("Reminder: use a read-only API key (see docs/ELASTIC.md); Elastic enforces its privileges server-side.")
    return 0


def cmd_update(args) -> int:
    home = runtime_home(args.home)
    st = state(home)
    if not st["registered"] and not st["kibana_url"]:
        raise AdminError("Not enabled; run enable first.", 2)
    kibana, space, namespaces = _settings_from(args, st)
    url = mcp_url(kibana, space, namespaces)
    previous = (st["registration"] or {}).get("url")
    say(f"Elastic update: {previous or 'none'} -> {url}")
    if args.dry_run:
        say("Dry run: nothing written.")
        return 0
    cfgp = config_path(home)
    cfg = load_config(cfgp)
    cfg.setdefault("mcpServers", {})[SERVER_KEY] = registration(url)
    write_private(cfgp, json.dumps(cfg, indent=2) + "\n")
    _write_settings(env_path(home), kibana, space, namespaces)
    say("Updated registration (key untouched).")
    return 0


def cmd_rotate(args) -> int:
    home = runtime_home(args.home)
    env = env_path(home)
    args.need_key_prompt = True
    key = read_key(args)
    if key is None:
        raise AdminError("Provide the new key with --key-stdin or run interactively.", 2)
    if args.dry_run:
        say("Dry run: key would be replaced; registration untouched.")
        return 0
    bak = backup(env)
    dotenv_set(env, KEY_VAR, key)
    say("Credential rotated (value not shown). Registration unchanged. Invalidate the old key in Kibana."
        + (f" Private backup: {bak.name}" if bak else ""))
    return 0


def cmd_disable(args) -> int:
    home = runtime_home(args.home)
    cfgp = config_path(home)
    cfg = load_config(cfgp)
    present = SERVER_KEY in (cfg.get("mcpServers") or {})
    if args.dry_run:
        say(f"Dry run: would remove registration ({'present' if present else 'absent'})"
            + (" and purge credential and settings." if args.purge_credential else "; credential kept."))
        return 0
    if present:
        del cfg["mcpServers"][SERVER_KEY]
        write_private(cfgp, json.dumps(cfg, indent=2) + "\n")
        say("Registration removed.")
    else:
        say("Registration already absent (no change).")
    env = env_path(home)
    if args.purge_credential:
        if any(dotenv_get(env, v) is not None for v in (KEY_VAR, URL_VAR, SPACE_VAR, NS_VAR)):
            backup(env)
            for var in (KEY_VAR, URL_VAR, SPACE_VAR, NS_VAR):
                dotenv_set(env, var, None)
        say("Credential and settings purged from the private env file.")
    else:
        say("Credential kept (use --purge-credential to remove it).")
    return 0


def cmd_status(args) -> int:
    st = state(runtime_home(args.home))
    reg = st["registration"] or {}
    out = {
        "registered": st["registered"], "endpoint": reg.get("url"), "transport": reg.get("transport"),
        "kibana_url": st["kibana_url"], "space": st["space"] or "default",
        "namespaces": st["namespaces"], "key_set": st["key_set"],
        "env_mode": oct(st["env_mode"]) if st["env_mode"] is not None else None,
        "config_path": st["config_path"], "env_path": st["env_path"],
    }
    if args.json:
        say(json.dumps(out, indent=2))
    else:
        for k, v in out.items():
            say(f"{k:12}: {v}")
    return 0


# ------------------------------------------------------------------ transport
def _parse_body(raw: bytes, content_type: str):
    text = raw.decode("utf-8", "replace")
    if "text/event-stream" in content_type:
        for line in text.splitlines():
            if line.startswith("data:"):
                try:
                    return json.loads(line[5:].strip())
                except ValueError:
                    continue
        return None
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        return None


def rpc(url: str, key: str, payload: dict, session: str | None = None, timeout: float = 30.0):
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream",
               "Authorization": "ApiKey " + key}
    if session:
        headers["Mcp-Session-Id"] = session
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - validated URL
        return (_parse_body(resp.read(), resp.headers.get("Content-Type", "")),
                resp.headers.get("Mcp-Session-Id") or session)


def initialize(url: str, key: str) -> tuple[dict, str | None]:
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "netclaw-elastic-diagnose", "version": "1"}}}
    body, session = rpc(url, key, init)
    try:
        rpc(url, key, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
    except urllib.error.HTTPError as err:
        if err.code not in (202, 400, 404, 405):
            raise
    return ((body or {}).get("result") or {}), session


def list_tools(url: str, key: str) -> tuple[dict, list[dict]]:
    """MCP initialize then tools/list. Raises urllib errors for the caller to classify."""
    info, session = initialize(url, key)
    body, _ = rpc(url, key, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session)
    tools = ((body or {}).get("result") or {}).get("tools")
    return info, (tools if isinstance(tools, list) else [])


def _error_message(err: urllib.error.HTTPError) -> str:
    """Kibana's JSON error message (first 300 chars), read once and cached; redacted on output."""
    if not hasattr(err, "_netclaw_message"):
        try:
            body = json.loads(err.read() or b"{}")
            err._netclaw_message = str(body.get("message", ""))[:300] if isinstance(body, dict) else ""
        except (ValueError, OSError):
            err._netclaw_message = ""
    return err._netclaw_message


def finding(status: str, detail: str, hints=None, **extra) -> dict:
    assert status in FINDINGS
    out = {"status": status, "detail": redact(detail), "hints": [redact(h) for h in (hints or [])]}
    out.update(extra)
    return out


def check_endpoint_override(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme in ("http", "https") and parsed.hostname in LOOPBACK:
        return url
    raise AdminError("--endpoint-override must be a loopback http(s) URL (tests only).", 2)


def namespaces_of(url: str | None) -> list[str] | None:
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url or "").query).get("namespace")
    return [n.strip() for n in query[0].split(",") if n.strip()] if query else None


def drift_check(tools: list[dict], policy: dict, namespaces: list[str] | None = None) -> tuple[dict | None, list[str]]:
    """Compare a live tools/list with the policy.

    Returns (blocking finding or None, warnings). New tools that are not in the
    policy's known_tools are drift (blocking); allowlisted tools that the server
    does not offer are a warning (older stack, namespace filter or privileges).
    """
    names = [t.get("name", "") for t in tools]
    c = classify(tools, policy)
    gap = [e["name"] for e in policy["allow"] if _read_only_hint(tools, e["name"]) is False]
    if gap:
        return finding("POLICY_GAP", "Allowlisted tool(s) now advertise readOnlyHint=false: " + ", ".join(gap),
                       ["Remove them from config/elastic-policy.json allow, or block them in DefenseClaw."],
                       classification=c), []
    prefixes = tuple(n.replace(".", "_") + "_" for n in namespaces) if namespaces else ("",)
    missing = [e["name"] for e in policy["allow"] if e["name"].startswith(prefixes) and e["name"] not in names]
    warnings = ["allowlisted but not offered: " + ", ".join(missing)] if missing else []
    known = set(policy.get("known_tools", []))
    new_writes = [n for n in c["denied"] if n not in known]
    new_unknown = [n for n in c["unlisted"] if n not in known]
    if new_writes or new_unknown:
        parts = []
        if new_writes:
            parts.append("new write-capable (denied): " + ", ".join(new_writes))
        if new_unknown:
            parts.append("new unlisted (deny by default): " + ", ".join(new_unknown))
        return finding("TOOL_DRIFT", "; ".join(parts),
                       ["New tools stay blocked until reviewed: run policy-check --live, then add reviewed "
                        "read-only names to config/elastic-policy.json (allow and known_tools)."],
                       classification=c), warnings
    return None, warnings


def cmd_diagnose(args) -> int:
    home = runtime_home(args.home)
    st = state(home)
    key = dotenv_get(env_path(home), KEY_VAR)
    reg = st["registration"] or {}
    url = reg.get("url")
    if args.endpoint_override:
        url = check_endpoint_override(args.endpoint_override)
    mode = st["env_mode"]
    result = None
    if not st["registered"]:
        result = finding("NOT_ENABLED", "No elastic-mcp registration found.",
                         ["Run: scripts/integrations/elastic-enable.sh enable --kibana-url https://<kibana> [--space <id>] --key-stdin"])
    elif not st["kibana_url"] and not args.endpoint_override:
        result = finding("URL_UNSET", f"{URL_VAR} is not set in the private env file.",
                         ["Run: scripts/integrations/elastic-enable.sh update --kibana-url https://<kibana>"])
    elif not key:
        result = finding("KEY_UNSET", f"{KEY_VAR} is not set in the private env file.",
                         ["Run: printf '%s' \"$KEY\" | scripts/integrations/elastic-enable.sh rotate --key-stdin"])
    elif mode is not None and mode & 0o077:
        result = finding("ENV_PERMISSIONS", f"Env file mode is {oct(mode)}; expected 0600.",
                         [f"chmod 600 {st['env_path']}"])
    elif reg.get("transport") != TRANSPORT or reg.get("headers", {}).get("Authorization") != AUTH_TEMPLATE \
            or MCP_PATH not in (reg.get("url") or ""):
        result = finding("REGISTRATION_STALE",
                         "Registration lacks transport=streamable-http, the ApiKey header template or the "
                         "/api/agent_builder/mcp path (OpenClaw falls back to legacy SSE without the transport).",
                         ["Run: scripts/integrations/elastic-enable.sh update"])
    elif not args.live:
        result = finding("OK", "Offline checks passed (registration, transport, URL, key present, permissions). "
                               "No network check was performed; use --live.")
    else:
        try:
            info, tools = list_tools(url, key)
            server = (info.get("serverInfo") or {}).get("name")
            if not tools:
                result = finding("ZERO_TOOLS", "Authenticated but the server lists no tools.",
                                 ["The namespace filter may exclude every tool (try update --namespaces all).",
                                  "The key may lack index or feature privileges in this Space."], server=server)
            else:
                policy = load_policy(Path(args.policy) if args.policy else POLICY_PATH)
                blocking, warnings = drift_check(tools, policy, namespaces_of(url))
                allowed = classify(tools, policy)["allowed"]
                result = blocking or finding(
                    "OK", f"Connected to {server or 'MCP server'}; {len(tools)} tool(s) listed, "
                          f"{len(allowed)} allowlisted read-only; no unreviewed tools.",
                    [f"warning: {w}" for w in warnings], server=server)
                result.setdefault("server", server)
                result["tool_count"] = len(tools)
                result["warnings"] = warnings
        except urllib.error.HTTPError as err:
            if err.code == 401:
                result = finding("AUTH_FAILURE", "HTTP 401 from Kibana.",
                                 ["Possible causes (not confirmed): wrong, expired or invalidated API key; "
                                  "key created on a different cluster."])
            elif err.code == 403 and _error_message(err).lower().count("license"):
                result = finding("LICENSE_REQUIRED", "HTTP 403 from Kibana: " + _error_message(err),
                                 ["Agent Builder needs an Enterprise license on self-managed Elastic "
                                  "(the 30-day trial includes it; measured on 9.6.0: basic -> 403).",
                                  "On a basic license use the elasticsearch-logs skill instead."])
            elif err.code == 403:
                result = finding("FORBIDDEN", "HTTP 403 from Kibana.",
                                 ["The key needs the Kibana application privilege feature_agentBuilder.read "
                                  "for this Space (resources: space:<id>).",
                                  "A key scoped to one Space gets 403 on another Space's URL."])
            elif err.code == 404:
                result = finding("ENDPOINT_NOT_FOUND", "HTTP 404 for /api/agent_builder/mcp.",
                                 ["Agent Builder MCP needs Elastic Stack 9.2 or later (GA 9.3) or Serverless.",
                                  "Check the Kibana base path and the Space ID."])
            elif err.code == 400 and "namespace=" in (url or ""):
                result = finding("TRANSPORT_FAILURE", "HTTP 400 from Kibana.",
                                 ["This Kibana may not accept the namespace filter; "
                                  "run: scripts/integrations/elastic-enable.sh update --namespaces all"])
            else:
                result = finding("TRANSPORT_FAILURE", f"HTTP {err.code} from Kibana.")
        except (urllib.error.URLError, OSError, TimeoutError) as err:
            result = finding("TRANSPORT_FAILURE", f"Cannot reach Kibana: {type(err).__name__}.",
                             ["Check the URL, DNS, TLS trust and that Kibana is up."])
    report = {"endpoint": url, "space": st["space"] or "default", **result}
    if args.json:
        say(json.dumps(report, indent=2))
    else:
        say(f"status : {report['status']}")
        say(f"endpoint: {report['endpoint']}")
        say(f"detail : {report['detail']}")
        for h in report["hints"]:
            say(f"  hint : {h}")
    return 0 if report["status"] == "OK" else 1


# --------------------------------------------------------------------- policy
def load_policy(path: Path = POLICY_PATH) -> dict:
    policy = json.loads(path.read_text())
    if (policy.get("mode") != "deny-by-default" or policy.get("read_only") is not True
            or not isinstance(policy.get("allow"), list) or not isinstance(policy.get("deny_patterns"), list)):
        raise AdminError("Policy file does not satisfy the deny-by-default read-only schema.")
    return policy


def _read_only_hint(tools: list, name: str):
    for t in tools:
        if isinstance(t, dict) and t.get("name") == name:
            return (t.get("annotations") or {}).get("readOnlyHint")
    return None


def classify(tools: list, policy: dict) -> dict:
    """allowed / denied / unlisted. Deny patterns and readOnlyHint=false win over the allowlist."""
    allow = {e["name"] for e in policy["allow"]}
    deny = [re.compile(p, re.I) for p in policy["deny_patterns"]]
    out = {"allowed": [], "denied": [], "unlisted": []}
    for t in tools:
        name = t.get("name", "") if isinstance(t, dict) else str(t)
        hint = (t.get("annotations") or {}).get("readOnlyHint") if isinstance(t, dict) else None
        if any(p.search(name) for p in deny) or (hint is False and name not in allow):
            out["denied"].append(name)
        elif name in allow:
            out["allowed"].append(name)
        else:
            out["unlisted"].append(name)
    return out


def cmd_policy_check(args) -> int:
    policy = load_policy(Path(args.policy) if args.policy else POLICY_PATH)
    if args.tools_file:
        data = json.loads(Path(args.tools_file).read_text())
        if isinstance(data, dict):
            data = (data.get("result") or data).get("tools", data)
        tools = [t if isinstance(t, dict) else {"name": str(t)} for t in data]
    elif args.live:
        home = runtime_home(args.home)
        st = state(home)
        key = dotenv_get(env_path(home), KEY_VAR)
        url = check_endpoint_override(args.endpoint_override) if args.endpoint_override \
            else (st["registration"] or {}).get("url")
        if not key or not url:
            raise AdminError("Not enabled or key unset; cannot list tools.")
        try:
            _, tools = list_tools(url, key)
        except (urllib.error.URLError, OSError) as err:
            raise AdminError(f"Cannot list tools: {type(err).__name__}")
    else:
        raise AdminError("Provide --tools-file FILE or --live.", 2)
    result = classify(tools, policy)
    if args.json:
        say(json.dumps(result, indent=2))
    else:
        for bucket in ("allowed", "denied", "unlisted"):
            say(f"{bucket} ({len(result[bucket])}): {', '.join(result[bucket]) or '-'}")
        blocked = result["denied"] + result["unlisted"]
        if blocked:
            say("If DefenseClaw is enabled, block anything not allowlisted:")
            for name in blocked:
                say(f"  defenseclaw tool block {name}")
        say("Note: without DefenseClaw this policy is enforced by agent instructions and the API key's "
            "Elastic privileges, not a hard per-tool gate in NetClaw.")
    return 0


# ------------------------------------------------------------------------ cli
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="runtime home (default ~/.openclaw)")
    common.add_argument("--dry-run", action="store_true", help="preview only; write nothing")
    common.add_argument("--json", action="store_true")
    target = argparse.ArgumentParser(add_help=False)
    target.add_argument("--kibana-url", help="Kibana base URL, e.g. https://kibana.example.com")
    target.add_argument("--space", help="Kibana Space ID (omit or 'default' for the default Space)")
    target.add_argument("--namespaces", help=f"server-side tool filter (default {DEFAULT_NAMESPACES}; 'all' = none)")
    target.add_argument("--allow-http", action="store_true", help="permit plain HTTP to a non-loopback Kibana")
    p = argparse.ArgumentParser(prog="elastic-enable.sh", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("enable", parents=[common, target]); s.add_argument("--key-stdin", action="store_true"); s.set_defaults(fn=cmd_enable)
    s = sub.add_parser("update", parents=[common, target]); s.set_defaults(fn=cmd_update)
    s = sub.add_parser("rotate", parents=[common]); s.add_argument("--key-stdin", action="store_true"); s.set_defaults(fn=cmd_rotate)
    s = sub.add_parser("disable", parents=[common]); s.add_argument("--purge-credential", action="store_true"); s.set_defaults(fn=cmd_disable)
    s = sub.add_parser("status", parents=[common]); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("diagnose", parents=[common]); s.add_argument("--live", action="store_true"); s.add_argument("--policy"); s.add_argument("--endpoint-override", help="loopback URL for tests"); s.set_defaults(fn=cmd_diagnose)
    s = sub.add_parser("policy-check", parents=[common]); s.add_argument("--tools-file"); s.add_argument("--live", action="store_true"); s.add_argument("--policy"); s.add_argument("--endpoint-override"); s.set_defaults(fn=cmd_policy_check)
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        reject_secret_args(argv)
        args = build_parser().parse_args(argv)
        return args.fn(args)
    except AdminError as err:
        say("ERROR: " + str(err), sys.stderr)
        return err.code
    except SystemExit:
        raise
    except Exception as err:  # never leak values through tracebacks
        say(f"ERROR: unexpected {type(err).__name__}", sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
