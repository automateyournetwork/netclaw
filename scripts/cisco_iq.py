#!/usr/bin/env python3
"""Administrator tooling for the Cisco IQ remote MCP integration (specs 191, 213, 215).

Stdlib only. Registers Cisco IQ through NetClaw's native remote MCP support
(url + transport + headers), manages the credential in the private runtime .env,
and diagnoses the connection.

Contract source: the official guide https://iq.cisco.com/apidocs/mcp-server as
quoted verbatim in issue #391 (read 2026-12-08; the page returns 403 to
automation). See specs/213-cisco-iq-contract-drift/research.md and the
"Contract Provenance" section of specs/191-cisco-iq-mcp/spec.md.

Secrets: the API key is only ever read from stdin or a no-echo prompt, written
only to the private .env, and every printed string passes through redact().
"""
from __future__ import annotations

import argparse
import copy
import fnmatch
import getpass
import hashlib
import http.client
import itertools
import json
import os
import re
import stat
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

SERVER_KEY = "cisco-iq-mcp"
KEY_VAR = "CISCO_IQ_API_KEY"
REGION_VAR = "CISCO_IQ_REGION"
ACCOUNT_VAR = "CISCO_IQ_ACCOUNT_ID"   # expected account binding (spec 225); not a secret
KEY_TEMPLATE = "${" + KEY_VAR + "}"
AUTH_TEMPLATE = "Bearer " + KEY_TEMPLATE

# Single source of truth for regional endpoints (issue #346). Mirrored in docs,
# catalog and the skill; tests assert they agree.
REGIONS = {
    "emea": "https://eu-central-1.iq.cisco.com/mcp",
    "us": "https://us-west-2.iq.cisco.com/mcp",
    "apjc": "https://ap-southeast-2.iq.cisco.com/mcp",
}

# Global host (documented alternative): needs X-IQ-Region on every request that
# carries the key. The region stays mandatory because the header needs a value.
GLOBAL_ENDPOINT = "https://iq.cisco.com/mcp"
REGION_SIGNAL = {"emea": "EMEA", "us": "US", "apjc": "APJC"}
HOSTS = ("regional", "global")
REGION_HEADER = "X-IQ-Region"
# OpenClaw selects legacy SSE for a url-only remote entry (spec 201, 1.27.1);
# Cisco IQ serves Streamable HTTP ("http" in Claude Code / VS Code terms).
TRANSPORT = "streamable-http"
KEY_PREFIX = "iqb_"   # documented: "The token starts with iqb_" (warning only)

# The four documented tools (guide "Tools" section, quoted in issue #391,
# read 2026-12-08). Only the first three are read tools; mutate changes data.
DOCUMENTED_TOOLS = {
    "discover": "Finds the entities, the connecting paths, and the actions for a question.",
    "describe": "Looks up one name exactly: the full details of an entity, the request contract "
                "of an action, or the schema of a type.",
    "query": "Reads data with one structured query, or with one read-only action that the "
             "structured query cannot do.",
    "mutate": "Runs one action that changes data, such as create, update, delete, or deactivate.",
}
READ_TOOLS = ("discover", "describe", "query")

FINDINGS = ("NOT_ENABLED", "KEY_UNSET", "ENV_PERMISSIONS", "DUPLICATE_AUTH_HEADER",
            "REGION_SIGNAL_MISSING", "TRANSPORT_FAILURE", "AUTH_HEADER_MISSING",
            "AUTH_FAILURE", "RPC_ERROR", "MALFORMED_RESPONSE", "INCOMPATIBLE_PROTOCOL",  # spec 226
            "ZERO_TOOLS", "TOOL_LIST_DRIFT", "TOOL_ERROR", "OK")

# Documented HTTP 401 causes and actions (guide "Checking the Connection").
AUTH_401_CAUSES = (
    "Key malformed, unknown, expired, revoked, or deactivated: check the key's status and "
    "expiresAt in Cisco IQ; create a new key if needed, then rotate.",
    "Ask an administrator to check the owner and account status, key assignment and resource groups.",
    "Host (or X-IQ-Region value) is not the region that holds the key's account: use the "
    "account's region (update --region).",
    "The client sent more than one Authorization header: send it once.",
)

SECRET_FLAG = re.compile(r"^--?(key|api-?key|token|secret|password|bearer|authorization)(=|$)", re.I)
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
REPO_ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = REPO_ROOT / "config" / "cisco-iq-policy.json"

ASSIGNMENT = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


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
    """Remove any registered secret, Bearer token or Authorization value."""
    out = str(text)
    for secret in sorted(_known_secrets, key=len, reverse=True):
        out = out.replace(secret, "[REDACTED]")
    out = re.sub(r"(?i)(bearer\s+)(?!\$\{)[A-Za-z0-9._~+/=-]+", r"\1[REDACTED]", out)
    out = re.sub(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?)(?!Bearer \$\{)[^\s,'\"}]+(\s+[^\s,'\"}]+)?",
                 lambda m: m.group(1) + "[REDACTED]" if "${" not in m.group(0) else m.group(0), out)
    return out


def say(message="", stream=None):
    print(redact(message), file=stream or sys.stdout)


# ------------------------------------------------------------------- region
def validate_region(value: str | None) -> str:
    if not value:
        raise AdminError("Region is required. Choose one of: " + ", ".join(REGIONS)
                         + ". It is never inferred from this host.", 2)
    region = value.strip().lower()
    if region not in REGIONS:
        raise AdminError("Unknown region. Choose one of: " + ", ".join(REGIONS), 2)
    return region


def check_endpoint(url: str, allow_loopback_http: bool = False) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.username is not None or parsed.password is not None or (allow_loopback_http and parsed.hostname not in LOOPBACK):
        raise AdminError("Endpoint overrides must be loopback test URLs without user information.", 2)
    if parsed.scheme == "https":
        return url
    if parsed.scheme == "http" and allow_loopback_http and parsed.hostname in LOOPBACK:
        return url
    raise AdminError("Refusing non-HTTPS endpoint (plain HTTP is allowed only for loopback test overrides).", 2)


# ------------------------------------------------------------- paths + files
def runtime_home(home: str | None) -> Path:
    return Path(home or os.environ.get("OPENCLAW_STATE_DIR") or os.environ.get("OPENCLAW_HOME") or Path.home() / ".openclaw").expanduser()


def env_path(home: Path) -> Path:
    return home / ".env"


def config_path(home: Path) -> Path:
    """Detect the runtime config (F1): prefer an existing file; both known
    locations are supported; otherwise default to <home>/openclaw.json."""
    override = os.environ.get("OPENCLAW_CONFIG_PATH")
    if override:
        return Path(override).expanduser()
    for candidate in (home / "openclaw.json", home / "config" / "openclaw.json"):
        if candidate.exists():
            return candidate
    return home / "openclaw.json"


def _regular(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not stat.S_ISREG(path.stat().st_mode)):
        raise AdminError(f"{path.name} must be a regular file, not a symlink.")


def write_private(path: Path, data: str) -> None:
    _regular(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix=".netclaw-config-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def dotenv_quote(value: str) -> str:
    if any(c in value for c in ("\r", "\n", "\0")):
        raise AdminError("Values must be single-line text.", 2)
    if re.fullmatch(r"[A-Za-z0-9_@%+=:,./-]+", value):
        return value
    return json.dumps(value, ensure_ascii=False)


def dotenv_get(path: Path, key: str) -> str | None:
    if not path.exists():
        return None
    _regular(path)
    found = None
    for line in path.read_text().splitlines():
        m = ASSIGNMENT.match(line.strip())
        if m and m[1] == key:
            raw = m[2].strip()
            if raw.startswith('"'):
                try:
                    found = json.loads(raw)
                    continue
                except ValueError:
                    pass
            found = raw.strip("'\"")
    return found


def dotenv_set(path: Path, key: str, value: str | None) -> None:
    """Set (or, when value is None, remove) one assignment, keeping the rest."""
    _regular(path)
    original = path.read_text() if path.exists() else ""
    pattern = re.compile(r"^\s*(?:export\s+)?" + re.escape(key) + r"\s*=")
    lines = [l for l in original.splitlines() if not pattern.match(l)]
    if value is not None:
        lines.append(f"{key}={dotenv_quote(value)}")
    write_private(path, ("\n".join(lines) + "\n") if lines else "")


def backup(path: Path) -> Path | None:
    """Private 0600 backup plus a digest-only journal (never values)."""
    if not path.exists():
        return None
    stamp = time.strftime("%Y%m%dT%H%M%S")
    dest = path.with_name(f"{path.name}.cisco-iq-{stamp}.bak")
    n = 0
    while dest.exists():
        n += 1
        dest = path.with_name(f"{path.name}.cisco-iq-{stamp}-{n}.bak")
    data = path.read_text()
    write_private(dest, data)
    journal = dest.with_name(dest.name + ".state.json")
    write_private(journal, json.dumps({"backup_sha256": hashlib.sha256(data.encode()).hexdigest(),
                                       "source": path.name}) + "\n")
    return dest


def load_config(path: Path) -> dict:
    _regular(path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(), object_pairs_hook=_unique_object)
    except ValueError:
        raise AdminError(f"{path.name} is not valid JSON; refusing to modify it.")
    if not isinstance(data, dict):
        raise AdminError(f"{path.name} has an unexpected shape; refusing to modify it.")
    return data


def validate_account(value: str) -> str:
    """An expected Cisco IQ account id: an opaque identifier, never a secret (spec 225)."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
        raise AdminError("--account must be the Cisco IQ account id (letters, digits, . _ : -).", 2)
    return value


def validate_host(value: str | None) -> str:
    host = (value or "regional").strip().lower()
    if host not in HOSTS:
        raise AdminError("Unknown host. Choose one of: " + ", ".join(HOSTS), 2)
    return host


def registration(region: str, host: str = "regional") -> dict:
    headers = {"Authorization": AUTH_TEMPLATE}
    if host == "global":
        headers[REGION_HEADER] = REGION_SIGNAL[region]
    return {
        "url": GLOBAL_ENDPOINT if host == "global" else REGIONS[region],
        "transport": TRANSPORT,
        "headers": headers,
        "env": {KEY_VAR: KEY_TEMPLATE},
    }


def header_values(reg: dict | None, name: str) -> list:
    """All values of a header in a registration, matching the name case-insensitively."""
    headers = (reg or {}).get("headers") or {}
    return [v for k, v in headers.items() if isinstance(k, str) and k.lower() == name.lower()]


def warn_key_prefix(key: str | None) -> None:
    if key is not None and not key.startswith(KEY_PREFIX):
        say("WARNING: the key does not start with the documented prefix '" + KEY_PREFIX
            + "'. Stored anyway; check that you copied a Cisco IQ API key (value not shown).")


# ----------------------------------------------------------------- key input
def read_key(args) -> str | None:
    if getattr(args, "key_stdin", False):
        key = sys.stdin.read().strip("\r\n")
    elif sys.stdin.isatty() and getattr(args, "need_key_prompt", False):
        key = getpass.getpass("Cisco IQ API key (hidden): ").strip()
    else:
        return None
    if not key:
        raise AdminError("No API key supplied.", 2)
    if any(c in key for c in ("\r", "\n", "\0")):
        raise AdminError("API key must be single-line text.", 2)
    register_secret(key)
    return key


def reject_secret_args(argv: list[str]) -> None:
    for token in argv:
        if SECRET_FLAG.match(token):
            raise AdminError("Secrets are never accepted as arguments. Use --key-stdin or the hidden prompt.", 2)


# ------------------------------------------------------------------ commands
def _servers(cfg):
    """Select one installed layout. New OpenClaw configurations use mcp.servers."""
    native = cfg.get("mcp", {})
    if not isinstance(native, dict) or ("servers" in native and "mcpServers" in cfg):
        raise AdminError("Conflicting or invalid MCP server layouts.")
    if "mcpServers" in cfg:
        servers = cfg["mcpServers"]
    else:
        if cfg and not cfg.keys() & {"mcp", "agents", "gateway", "meta", "skills", "tools", "plugins"}:
            raise AdminError("Unknown configuration layout. Refusing to guess the server container.")
        servers = cfg.setdefault("mcp", {}).setdefault("servers", {})
    if not isinstance(servers, dict):
        raise AdminError("The MCP server container must be an object.")
    reg = servers.get(SERVER_KEY, {})
    if not isinstance(reg, dict) or not all(isinstance(reg.get(k, {}), dict) for k in ("headers", "env", "toolFilter")):
        raise AdminError("Malformed Cisco IQ registration.")
    return servers


def _configure(cfg, region, host):
    servers = _servers(cfg)
    previous = servers.get(SERVER_KEY, {})
    if "command" in previous or "args" in previous:
        raise AdminError("The existing Cisco IQ registration uses a different transport.")
    reg = registration(region, host)
    headers = {k: v for k, v in previous.get("headers", {}).items()
               if k.lower() not in ("authorization", REGION_HEADER.lower())}
    reg["headers"] = {**headers, **reg["headers"]}
    reg["env"] = {**previous.get("env", {}), **reg["env"]}
    if "mcpServers" not in cfg and "toolFilter" not in previous:
        reg["toolFilter"] = {"include": list(READ_TOOLS)}
    servers[SERVER_KEY] = {**previous, **reg}
    return servers[SERVER_KEY]


def _check_local_inputs(home, account=None):
    conflict = config_override_conflict(home)
    if conflict:
        raise AdminError(conflict)
    if account is not None:
        validate_account(account)
    _regular(env_path(home))


def _duplicate_binding(path):
    found = set()
    for line in path.read_text().splitlines() if path.exists() else ():
        match = ASSIGNMENT.match(line.strip())
        if match and match[1] in (KEY_VAR, ACCOUNT_VAR, REGION_VAR):
            if match[1] in found:
                return True
            found.add(match[1])
    return False


def _allows_reads(reg):
    policy = reg.get("toolFilter", {})
    include = policy.get("include", list(READ_TOOLS))
    exclude = policy.get("exclude", [])
    return (reg.get("enabled", True) is True and not policy.keys() - {"include", "exclude"}
            and isinstance(include, list) and isinstance(exclude, list)
            and all(isinstance(n, str) for n in include + exclude)
            and set(include) == set(READ_TOOLS) and not any(fnmatch.fnmatchcase(n, pat) for n in READ_TOOLS for pat in exclude))


def state(home: Path) -> dict:
    cfg_path = config_path(home)
    cfg = load_config(cfg_path)
    reg = _servers(cfg).get(SERVER_KEY)
    env = env_path(home)
    mode = None
    if env.exists() and not env.is_symlink():
        mode = stat.S_IMODE(env.stat().st_mode)
    key = dotenv_get(env, KEY_VAR)
    register_secret(key)
    return {
        "config_path": str(cfg_path), "env_path": str(env), "registered": reg is not None,
        "registration": reg, "region": dotenv_get(env, REGION_VAR),
        "duplicate_binding": _duplicate_binding(env), "key_set": bool(key), "env_mode": mode, "host": host_of(reg),
        "key_prefix_ok": (key.startswith(KEY_PREFIX) if key else None),
    }


def region_of_url(url: str | None) -> str | None:
    for name, endpoint in REGIONS.items():
        if url == endpoint:
            return name
    return None


def host_of(reg: dict | None) -> str | None:
    url = (reg or {}).get("url")
    if url == GLOBAL_ENDPOINT:
        return "global"
    if region_of_url(url):
        return "regional"
    return None


def region_of_registration(reg: dict | None) -> str | None:
    """Region named by a registration: the regional URL, or the X-IQ-Region header."""
    url = (reg or {}).get("url")
    if url == GLOBAL_ENDPOINT:
        signals = header_values(reg, REGION_HEADER)
        inverse = {v: k for k, v in REGION_SIGNAL.items()}
        return inverse.get(signals[0]) if len(signals) == 1 and isinstance(signals[0], str) else None
    return region_of_url(url)


def cmd_enable(args) -> int:
    region = validate_region(args.region)
    host = validate_host(args.host)
    home = runtime_home(args.home)
    env, cfgp = env_path(home), config_path(home)
    args.need_key_prompt = not args.dry_run and dotenv_get(env, KEY_VAR) is None
    key = read_key(args)
    cfg = load_config(cfgp)
    reg = _configure(cfg, region, host)
    say(f"Cisco IQ enable (region={region}, host={host})")
    say(f"  endpoint : {reg['url']}   (transport: {TRANSPORT})")
    say(f"  header   : Authorization: {AUTH_TEMPLATE}   (resolved at runtime, never written)")
    if host == "global":
        say(f"  header   : {REGION_HEADER}: {REGION_SIGNAL[region]}")
    say(f"  env file : {env}  ({KEY_VAR}: {'will be set' if key else 'unchanged/unset'}, {REGION_VAR}={region})")
    say(f"  config   : {cfgp}")
    if args.dry_run:
        say("Dry run: nothing written.")
        return 0
    if key is None and dotenv_get(env, KEY_VAR) is None:
        say("WARNING: no API key stored yet. Run: printf '%s' \"$KEY\" | scripts/integrations/cisco-iq-enable.sh rotate --key-stdin")
    warn_key_prefix(key)
    if key is not None:
        backup(env)
        dotenv_set(env, KEY_VAR, key)
    dotenv_set(env, REGION_VAR, region)
    if getattr(args, "account", None):
        dotenv_set(env, ACCOUNT_VAR, validate_account(args.account))
    write_private(cfgp, json.dumps(cfg, indent=2) + "\n")
    say("Enabled. Reload the OpenClaw MCP runtime, then run: scripts/integrations/cisco-iq-enable.sh diagnose")
    say("Use a service-account-owned key with the minimum role and resource groups. "
        "Verify discover, describe and query, never mutate. Qualify after rotation.")
    return 0


def cmd_update(args) -> int:
    home = runtime_home(args.home)
    st = state(home)
    region = validate_region(args.region or st["region"] or region_of_registration(st["registration"]))
    host = validate_host(args.host or st["host"])
    previous = st["region"] or region_of_registration(st["registration"])
    say(f"Cisco IQ update: {previous or 'none'} -> {region} (host={host}, transport={TRANSPORT})")
    if args.dry_run:
        say("Dry run: nothing written.")
        return 0
    cfgp = config_path(home)
    cfg = load_config(cfgp)
    _configure(cfg, region, host)
    write_private(cfgp, json.dumps(cfg, indent=2) + "\n")
    dotenv_set(env_path(home), REGION_VAR, region)
    if getattr(args, "account", None):
        dotenv_set(env_path(home), ACCOUNT_VAR, validate_account(args.account))
    say("Updated registration (key untouched).")
    return 0


def cmd_rotate(args) -> int:
    home = runtime_home(args.home)
    env = env_path(home)
    args.need_key_prompt = True
    key = read_key(args)
    if key is None:
        raise AdminError("Provide the new key with --key-stdin or run interactively.", 2)
    warn_key_prefix(key)
    if args.dry_run:
        say("Dry run: key would be replaced; registration untouched.")
        return 0
    bak = backup(env)
    dotenv_set(env, KEY_VAR, key)
    say("Credential rotated (value not shown). Registration unchanged."
        + (f" Private backup: {bak.name}" if bak else ""))
    return 0


def cmd_disable(args) -> int:
    home = runtime_home(args.home)
    cfgp = config_path(home)
    cfg = load_config(cfgp)
    servers = _servers(cfg)
    present = SERVER_KEY in servers
    if args.dry_run:
        say(f"Dry run: would remove registration ({'present' if present else 'absent'})"
            + (" and purge credential." if args.purge_credential else "; credential kept."))
        return 0
    if present:
        del servers[SERVER_KEY]
        write_private(cfgp, json.dumps(cfg, indent=2) + "\n")
        say("Registration removed.")
    else:
        say("Registration already absent (no change).")
    env = env_path(home)
    if args.purge_credential:
        if any(dotenv_get(env, k) is not None for k in (KEY_VAR, REGION_VAR, ACCOUNT_VAR)):
            backup(env)
            dotenv_set(env, KEY_VAR, None)
            dotenv_set(env, REGION_VAR, None)
            dotenv_set(env, ACCOUNT_VAR, None)
        say("Credential, account and region purged from the private env file.")
    else:
        say("Credential kept (use --purge-credential to remove it).")
    return 0


def cmd_status(args) -> int:
    st = state(runtime_home(args.home))
    out = {
        "registered": st["registered"],
        "region": st["region"],
        "endpoint": (st["registration"] or {}).get("url"),
        "host": st["host"],
        "transport": (st["registration"] or {}).get("transport"),
        "key_set": st["key_set"],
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
class RpcFailure(Exception):
    """A JSON-RPC level failure: an error object, a missing result, or a broken lifecycle (spec 226)."""
    def __init__(self, status: str, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
MAX_TOOL_PAGES = 20


MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class RpcSession:
    """One allocator per initialized session, even when no HTTP session ID was issued."""

    def __init__(self, session_id, version):
        self.session_id = session_id
        self.version = version
        self.ids = itertools.count(2)  # initialize used 1


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward a credential to a redirect target.


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON member")
    return result


def _parse_body(raw: bytes, content_type: str, want_id=None):
    """Read one correlated JSON or SSE response. NetAPI uses the uncorrelated legacy form."""
    try:
        text = raw.decode("utf-8")
        if "text/event-stream" in content_type.lower():
            events = re.split(r"\n\n+", text.replace("\r\n", "\n").replace("\r", "\n"))
            bodies = ["\n".join(line[5:].lstrip(" ") for line in event.split("\n") if line.startswith("data:"))
                      for event in events]
        else:
            bodies = [text]
        match = None
        for body in bodies:
            if not body.strip():
                continue
            msg = json.loads(body, object_pairs_hook=_unique_object)
            if want_id is None:
                return msg
            if (not isinstance(msg, dict) or type(msg.get("id")) is not type(want_id)
                    or msg["id"] != want_id):
                continue
            if (match is not None or msg.get("jsonrpc") != "2.0" or "method" in msg
                    or ("result" in msg) == ("error" in msg)
                    or not isinstance(msg.get("error", msg.get("result")), dict)):
                return None
            match = msg
        return match
    except (ValueError, RecursionError):
        return None


def rpc_result(body, method: str) -> dict:
    if not isinstance(body, dict):
        raise RpcFailure("MALFORMED_RESPONSE", f"{method}: missing or mismatched JSON-RPC response.")
    if "error" in body:
        code = body["error"].get("code")
        raise RpcFailure("RPC_ERROR", f"{method}: JSON-RPC error {code if type(code) is int else 'unknown'}.")
    if not isinstance(body.get("result"), dict):
        raise RpcFailure("MALFORMED_RESPONSE", f"{method}: the reply has no result object.")
    return body["result"]


def extra_headers(reg: dict | None) -> dict:
    """Non-secret headers a registration adds (only X-IQ-Region is forwarded)."""
    values = header_values(reg, REGION_HEADER)
    return {REGION_HEADER: values[0]} if len(values) == 1 else {}


def rpc(url: str, key: str, payload: dict, session: RpcSession | None, timeout: float = 10.0,
        headers_extra: dict | None = None):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "Authorization": "Bearer " + key, **(headers_extra or {})}
    if session:
        headers["MCP-Protocol-Version"] = session.version
        if session.session_id:
            headers["Mcp-Session-Id"] = session.session_id
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise RpcFailure("MALFORMED_RESPONSE", "Response exceeds the local limit. Evidence is incomplete.")
        sid = resp.headers.get("Mcp-Session-Id")
        if sid is not None and (not re.fullmatch(r"[!-~]{1,1024}", sid) or session and sid != session.session_id):
            raise RpcFailure("MALFORMED_RESPONSE", "Invalid or changed session identifier.")
        if "id" not in payload:
            if resp.status != 202 or raw.strip():
                raise RpcFailure("MALFORMED_RESPONSE", "Expected an empty notification acknowledgement.")
            return None, sid
        ctype = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if ctype not in ("application/json", "text/event-stream"):
            raise RpcFailure("MALFORMED_RESPONSE", "Unexpected response content type.")
        body = _parse_body(raw, ctype, payload["id"])
        if body is None:
            raise RpcFailure("MALFORMED_RESPONSE", "Missing, ambiguous or mismatched JSON-RPC response.")
        return body, sid


def open_session(url: str, key: str, headers_extra: dict | None = None) -> RpcSession:
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "netclaw-cisco-iq-diagnose", "version": "1"}}}
    body, sid = rpc(url, key, init, None, headers_extra=headers_extra)
    version = rpc_result(body, "initialize").get("protocolVersion")
    if version not in SUPPORTED_PROTOCOLS:
        raise RpcFailure("INCOMPATIBLE_PROTOCOL", "The server selected an unsupported protocol version.")
    session = RpcSession(sid, version)
    rpc(url, key, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session,
        headers_extra=headers_extra)
    return session


def list_tools_paged(url: str, key: str, session: RpcSession, headers_extra: dict | None = None) -> list[dict]:
    """Read every page. Never drop malformed entries that might conceal additional capabilities."""
    tools, cursor, seen = [], None, set()
    for _ in range(MAX_TOOL_PAGES):
        payload = {"jsonrpc": "2.0", "id": next(session.ids), "method": "tools/list"}
        if cursor:
            payload["params"] = {"cursor": cursor}
        result = rpc_result(rpc(url, key, payload, session, headers_extra=headers_extra)[0], "tools/list")
        page_tools = result.get("tools")
        if not isinstance(page_tools, list) or not all(
                isinstance(t, dict) and isinstance(t.get("name"), str) and t["name"].strip()
                for t in page_tools):
            raise RpcFailure("MALFORMED_RESPONSE", "tools/list: invalid catalog.")
        tools.extend(page_tools)
        cursor = result.get("nextCursor")
        if cursor is None:
            if len({t["name"] for t in tools}) != len(tools):
                raise RpcFailure("MALFORMED_RESPONSE", "tools/list: duplicate tool name.")
            return tools
        if not _valid_cursor(cursor) or cursor in seen:
            raise RpcFailure("MALFORMED_RESPONSE", "tools/list: the server sent an invalid or repeated a cursor.")
        seen.add(cursor)
    raise RpcFailure("MALFORMED_RESPONSE", f"tools/list: more than {MAX_TOOL_PAGES} pages.")


def list_tools(url: str, key: str, headers_extra: dict | None = None) -> list[dict]:
    """MCP initialize then every page of tools/list. Raises urllib errors or RpcFailure."""
    session = open_session(url, key, headers_extra)
    return list_tools_paged(url, key, session, headers_extra)


def finding(status: str, detail: str, hints=None, **extra) -> dict:
    assert status in FINDINGS
    out = {"status": status, "detail": redact(detail), "hints": [redact(h) for h in (hints or [])]}
    out.update({k: (redact(v) if isinstance(v, str) else v) for k, v in extra.items()})
    return out


def diagnose_state(args) -> tuple[dict, dict, str | None, str | None]:
    home = runtime_home(args.home)
    st = state(home)
    key = dotenv_get(env_path(home), KEY_VAR)
    url = (st["registration"] or {}).get("url")
    if args.endpoint_override:
        url = check_endpoint(args.endpoint_override, allow_loopback_http=True)
    return st, {}, key, url


def offline_finding(st: dict, key: str | None) -> dict | None:
    """Checks that need no network, in contract order (specs/213 contracts/diagnose.md)."""
    reg = st["registration"]
    mode = st["env_mode"]
    if not st["registered"]:
        return finding("NOT_ENABLED", "No cisco-iq-mcp registration found.",
                       ["Run: scripts/integrations/cisco-iq-enable.sh enable --region <emea|us|apjc>"])
    if not key:
        return finding("KEY_UNSET", f"{KEY_VAR} is not set in the private env file.",
                       ["Run: printf '%s' \"$KEY\" | scripts/integrations/cisco-iq-enable.sh rotate --key-stdin"])
    if mode is not None and mode & 0o077:
        return finding("ENV_PERMISSIONS", f"Env file mode is {oct(mode)}; expected 0600.",
                       [f"chmod 600 {st['env_path']}"])
    if st["host"] is None:
        return finding("NOT_ENABLED", "Registered URL is neither a regional endpoint nor the global host.",
                       ["Run enable/update with an explicit region."])
    if len(header_values(reg, "Authorization")) > 1:
        return finding("DUPLICATE_AUTH_HEADER",
                       "The registration sends more than one Authorization header; Cisco IQ answers 401.",
                       ["Send the header once: scripts/integrations/cisco-iq-enable.sh update rewrites the registration."])
    if st["host"] == "global" and region_of_registration(reg) is None:
        return finding("REGION_SIGNAL_MISSING",
                       f"Global host without a valid {REGION_HEADER} header (US, EMEA or APJC); "
                       "Cisco IQ answers 400 'Missing required region signal'.",
                       ["Run: scripts/integrations/cisco-iq-enable.sh update --region <emea|us|apjc> "
                        "(or --host regional to use the regional host)."])
    if (st.get("duplicate_binding") or header_values(reg, "Authorization") != [AUTH_TEMPLATE]
            or reg.get("transport") != TRANSPORT or st["region"] not in REGIONS
            or region_of_registration(reg) != st["region"]
            or st["host"] == "regional" and header_values(reg, REGION_HEADER)
            or reg.get("env", {}).get(KEY_VAR, KEY_TEMPLATE) != KEY_TEMPLATE
            or "command" in reg or "args" in reg or not _allows_reads(reg)):
        return finding("NOT_ENABLED", "The registration, region, credential source or read filter is inconsistent.")
    return None


def trace_id_of(headers) -> str | None:
    """The W3C trace id from a `traceparent` response header, if present. Never fabricated."""
    value = (headers.get("traceparent") if headers else None) or ""
    parts = value.strip().split("-")
    return parts[1] if len(parts) == 4 and re.fullmatch(r"[0-9a-f]{32}", parts[1]) else None


def http_finding(err: urllib.error.HTTPError, st: dict, url: str | None) -> dict:
    """Map an HTTP status to the documented cause (issue #391 status table)."""
    try:
        body = err.read(4096).decode("utf-8", "replace")
    except Exception:  # body is optional evidence only
        body = ""
    www = (err.headers.get("WWW-Authenticate") if err.headers else None) or ""
    invalid_token = 'error="invalid_token"' in www.replace(" ", "")
    meta = {"http_status": err.code, "www_authenticate": www or None, "invalid_token": invalid_token,
            "trace_id": trace_id_of(err.headers)}
    ctype = (err.headers.get("Content-Type") if err.headers else "") or ""
    if "text/html" in ctype:
        meta["before_api"] = True   # an HTML page: rejected before the Cisco IQ API (proxy, WAF, gateway)
    region = st["region"] or region_of_registration(st["registration"])
    if err.code == 400 and ("Missing required region signal" in body or st["host"] == "global"):
        return finding("REGION_SIGNAL_MISSING",
                       f"HTTP 400 from the endpoint: the global host needs {REGION_HEADER}: US|EMEA|APJC.",
                       ["Use the regional host (update --host regional) or re-apply the region header "
                        "(update --region <emea|us|apjc>)."], **meta)
    if err.code == 401:
        hints = ["Documented 401 causes (one applies; diagnose cannot tell which):"]
        hints += ["  - " + c for c in AUTH_401_CAUSES]
        hints.append("Registered region: " + str(region) + ". Other regions: "
                     + ", ".join(r for r in REGIONS if r != region) + " (never switched automatically).")
        if invalid_token:
            hints.append("WWW-Authenticate carries error=\"invalid_token\": the key reached Cisco IQ and was rejected.")
        else:
            hints.append("WWW-Authenticate has no error=\"invalid_token\". On 2026-12-11 Cisco IQ answered a request "
                         "with no Authorization header this way; check that no proxy strips the header.")
        if st.get("key_prefix_ok") is False:
            hints.append("The stored key does not start with the documented prefix 'iqb_' (a malformed key gets 401).")
        return finding("AUTH_FAILURE", "HTTP 401 from the endpoint.", hints, **meta)
    if err.code == 403 and meta.get("before_api"):
        return finding("TRANSPORT_FAILURE", "HTTP 403 with an HTML page: rejected before the Cisco IQ API.",
                       ["A proxy, firewall or gateway answered, not Cisco IQ; there is no API trace id.",
                        "Check egress filtering for the endpoint host."], **meta)
    if err.code == 403:
        return finding("AUTH_HEADER_MISSING",
                       "HTTP 403 from the endpoint: per the Cisco IQ guide the request had no Authorization header.",
                       ["diagnose sends 'Authorization: Bearer <key>'; if it was lost, check proxies between this "
                        "host and Cisco IQ.",
                        "For the agent runtime: check that the registration header is "
                        "'Authorization: Bearer ${CISCO_IQ_API_KEY}' and that the runtime resolves it."], **meta)
    return finding("TRANSPORT_FAILURE", f"HTTP {err.code} from the endpoint.", **meta)


# --------------------------------------------------------------- tool errors
# Documented tool-error model (guide "Tool Errors", quoted verbatim in issue #393, read 2026-12-08):
# a failed tool call is a normal MCP result marked as an error; the HTTP request succeeds.
# The exact wire nesting (structuredContent vs a JSON text block) is NOT documented and has not
# been observed live: parse_tool_error() accepts both. Marked unverified-wire-shape.
PROBLEM_MEMBERS = ("code", "severity", "at", "span", "found", "message", "validValues", "closest",
                   "fix", "alternatives", "source", "traceId")
ERROR_CODES = {   # code -> (action, documented action text)
    "REQUIRED_FIELD": ("add_field", "Add the value (details.field names it) and call again."),
    "FORBIDDEN": ("stop_admin", "The agent cannot fix this. Ask an administrator."),
    "NOT_FOUND": ("close_name_or_discover", "Use a close name, or call discover. For a record, check the id "
                                            "and that the key is for the right account."),
    "BAD_USER_INPUT": ("describe", "Compare the arguments with the result of describe."),
    "VALIDATION_FAILED": ("describe", "Compare the arguments with the result of describe."),
    "CONFLICT": ("reread", "Read the record again before you try again."),
    "RATE_LIMITED": ("wait", "Wait before the next call (the tool does not return Retry-After)."),
    "TIMEOUT": ("wait_and_shrink", "Wait a short time and try again. If a large call fails again, make it smaller."),
    "DATA_FETCH_ERROR": ("shrink_once", "Make the response smaller with max, select, and filter. Then try one "
                                        "more time. If it fails again, report it."),
    "SERVICE_UNAVAILABLE": ("wait_and_shrink", "Wait a short time and try again. If a large call fails again, "
                                               "make it smaller."),
}
TOOL_PROBE_ENTITY = "assessment.finding"


def _json_or_none(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def parse_tool_error(result) -> dict | None:
    """Return the error carried by an MCP tool result, or None when the result is not an error.

    Looks in structuredContent first, then in JSON text content blocks (unverified-wire-shape).
    """
    if not isinstance(result, dict) or result.get("isError", False) is False:
        return None
    if result.get("isError") is not True:
        return {"code": "MALFORMED_RESPONSE", "problems": [], "wire": "unknown", "suggestedRequest": None}
    payload, wire = None, "unknown"
    blocks = result.get("content", [])
    if not isinstance(blocks, list):
        return {"code": "MALFORMED_RESPONSE", "problems": [], "wire": wire, "suggestedRequest": None}
    if isinstance(result.get("structuredContent"), dict):
        payload, wire = result["structuredContent"], "structuredContent"
    else:
        for block in result.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "text":
                data = _json_or_none(block.get("text"))
                if isinstance(data, dict):
                    payload, wire = data, "content-text-json"
                    break
    payload = payload or {}
    texts = [b.get("text", "") for b in result.get("content") or [] if isinstance(b, dict)]
    problems = payload.get("problems", [])
    if not isinstance(problems, list) or not all(isinstance(p, dict) for p in problems):
        payload, problems = {"code": "MALFORMED_RESPONSE"}, []
    for text in texts:
        alternate = _json_or_none(text)
        if isinstance(alternate, dict) and alternate and alternate != payload:
            # Never retry an ambiguous tool failure, even if another representation suggests recovery.
            other = alternate.get("problems")
            forbidden = alternate.get("code") == "FORBIDDEN" or payload.get("code") == "FORBIDDEN"
            if isinstance(other, list):
                forbidden |= any(isinstance(p, dict) and p.get("code") == "FORBIDDEN" for p in other)
            payload = {"code": "FORBIDDEN" if forbidden else "MALFORMED_RESPONSE"}
    return {
        "code": payload.get("code") or (problems[0].get("code") if problems else None),
        "message": payload.get("message") or (texts[0] if texts else None),
        "details": payload.get("details"),
        "problems": [{k: p[k] for k in PROBLEM_MEMBERS if k in p} for p in problems],
        "suggestedRequest": payload.get("suggestedRequest"),
        "wire": wire,
    }


def _projection_repair(original):
    """Construct the sole permitted change. No defaults, cursor reuse or arbitrary patch execution."""
    if not isinstance(original, dict) or _grouped(original):
        return None
    problems = lint_query(original)
    if not problems or any("query.expand_not_selected" not in p for p in problems):
        return None
    candidate = copy.deepcopy(original)
    stack = [candidate]
    while stack:
        node = stack.pop()
        if "after" in node:
            return None
        for alias, child in node.get("expand", {}).items():
            # An omitted or empty selection requests the default fields. Replacing it changes scope.
            if not node.get("select"):
                return None
            if alias not in node["select"]:
                node["select"].append(alias)
            stack.append(child)
    return candidate if not lint_query(candidate) else None


def _identical(left, right):
    # Python == would accept JSON true for 1 or false for 0.
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(right, sort_keys=True, allow_nan=False)


def suggestion_keeps_scope(original: dict, suggested: dict) -> tuple[bool, list[str]]:
    """Compare the entire effective request. This comparison alone is never permission to send."""
    candidate = _projection_repair(original)
    if candidate is not None and isinstance(suggested, dict) and _identical(candidate, suggested):
        return True, []
    return False, ["cannot prove an exact selection repair on the original request"]


def _patched_selection(original, errors):
    """Evaluate only unambiguous append operations to selection lists. Review other RFC 6902 edits."""
    candidate = copy.deepcopy(original)
    for problem in errors:
        edits = problem.get("fix")
        if "alternatives" in problem:
            alternatives = problem["alternatives"]
            if edits is not None or not isinstance(alternatives, list) or len(alternatives) != 1:
                return None
            edits = alternatives[0]
        if not isinstance(edits, list) or not edits:
            return None
        for op in edits:
            if (not isinstance(op, dict) or set(op) != {"op", "path", "value"} or op["op"] != "add"
                    or not isinstance(op["path"], str) or not isinstance(op["value"], str)
                    or not re.fullmatch(r"(?:/expand/[\w-]+)*/select/-", op["path"])):
                return None
            node = candidate
            for part in op["path"].split("/")[1:-1]:
                node = node.get(part) if isinstance(node, dict) else None
            if not isinstance(node, list):
                return None
            node.append(op["value"])
    return candidate


def error_action(error: dict, seen: list | None = None, original: dict | None = None, *,
                 approved_account=None, bound_account=None, remaining_calls=None,
                 allow_projection_repair=False, stop_on_error=False) -> dict:
    """Classify an error. Only a preapproved, in-budget selection repair can permit resubmission."""
    problems = error.get("problems") or []
    if not isinstance(problems, list) or not all(isinstance(p, dict) for p in problems):
        return {"action": "stop_report", "reason": "Malformed error details."}
    codes = [error.get("code"), *(p.get("code") for p in problems)]
    if "FORBIDDEN" in codes:
        return {"action": "stop_admin", "reason": ERROR_CODES["FORBIDDEN"][1]}
    if stop_on_error or (remaining_calls is not None and (type(remaining_calls) is not int or remaining_calls <= 0)):
        return {"action": "stop_report", "reason": "The stop policy or call limit prevents another call."}
    errors = [p for p in problems if p.get("severity", "error") != "warning"]
    if problems and not errors and not error.get("code"):
        return {"action": "continue_with_note", "reason": "Report the warnings."}
    repeats = max(((seen or []).count((p.get("code"), p.get("at"))) for p in errors), default=0)
    if repeats:
        return {"action": "stop_report" if repeats > 1 else "review_suggested_request",
                "reason": "The same failure recurred. Review the schema and obtain approval before another call."}
    suggestion = error.get("suggestedRequest")
    has_edits = any("fix" in p or "alternatives" in p for p in errors)
    if suggestion is not None or has_edits:
        review = {"action": "review_suggested_request",
                  "reason": "Review the original request, account, exact selection repair and retry allowance."}
        if (allow_projection_repair is not True or not isinstance(bound_account, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", bound_account) or bound_account != approved_account
                or type(remaining_calls) is not int or remaining_calls < 1
                or original is None or "query.expand_not_selected" not in codes
                or any(c not in (None, "query.expand_not_selected", "VALIDATION_FAILED") for c in codes)):
            return review
        if has_edits and not suggestion_keeps_scope(original, _patched_selection(original, errors))[0]:
            return review
        if suggestion is not None and not suggestion_keeps_scope(original, suggestion)[0]:
            return review
        return {"action": "send_suggested_request" if suggestion is not None else "apply_fix",
                "reason": "Only the approved missing selections were appended. One retry is permitted."}
    code = error.get("code")
    action = ERROR_CODES.get(code) if isinstance(code, str) else None
    if action:
        return {"action": action[0], "reason": action[1]}
    if errors:
        return {"action": "describe", "reason": ERROR_CODES["VALIDATION_FAILED"][1]}
    return {"action": "stop_report", "reason": "Report the undocumented error."}


def call_tool(url: str, key: str, session: RpcSession, name: str, arguments: dict,
              headers_extra: dict | None = None) -> dict:
    body, _ = rpc(url, key, {"jsonrpc": "2.0", "id": next(session.ids), "method": "tools/call",
                             "params": {"name": name, "arguments": arguments}}, session,
                  headers_extra=headers_extra)
    return body or {}


def tool_list_drift(names: list[str]) -> dict:
    read = set(READ_TOOLS)
    present = set(names)
    return {"missing": sorted(read - present), "unexpected": sorted(present - set(DOCUMENTED_TOOLS)),
            "mutate_exposed": "mutate" in present}


def probe_arguments(tool: dict) -> dict | None:
    """Arguments for a read-only describe probe, from describe's advertised input schema.

    The documented required input of describe is `name` (discover's is `intent`). The probe is
    skipped when the schema does not offer `name` or requires anything else.
    """
    schema = tool.get("inputSchema") or {}
    props = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    if (props and "name" not in props) or (required - {"name"}):
        return None
    return {"name": TOOL_PROBE_ENTITY}


def live_finding(url: str, key: str, st: dict, probe: bool) -> dict:
    headers = extra_headers(st["registration"])
    try:
        session = open_session(url, key, headers)
        tools = list_tools_paged(url, key, session, headers)
    except RpcFailure as fail:
        return finding(fail.status, fail.detail,
                       ["A protocol failure, not a permissions problem: the reply did not establish a tool list.",
                        "Check proxies or gateways between this host and Cisco IQ; retry later."])
    names = [t.get("name", "") for t in tools if isinstance(t, dict)]
    if not names:
        return finding("ZERO_TOOLS", "Authenticated but the server lists no tools.",
                       ["An empty catalog is not a documented outcome. Expect discover, describe and query.",
                        "Check account status, region, the key assignment and effective resource groups.",
                        "Then run: scripts/integrations/cisco-iq-enable.sh policy-check --live"], tools=[])
    drift = tool_list_drift(names)
    notes = []
    if drift["mutate_exposed"]:
        notes.append("The key exposes mutate. NetClaw denies it. Use a dedicated least-privilege "
                     "service-account-owned key and verify its assignment.")
    if drift["missing"] or drift["unexpected"]:
        return finding("TOOL_LIST_DRIFT",
                       "Advertised tools differ from the documented set (discover, describe, query[, mutate]).",
                       ["Missing documented read tools: " + (", ".join(drift["missing"]) or "-"),
                        "Undocumented tools (stay blocked until reviewed): " + (", ".join(drift["unexpected"]) or "-"),
                        "Run: scripts/integrations/cisco-iq-enable.sh policy-check --live"] + notes, tools=names, drift=drift)
    probe_result = None
    if probe:
        describe = next(t for t in tools if t.get("name") == "describe")
        arguments = probe_arguments(describe)
        if arguments is None:
            notes.append("Tool probe skipped: describe's input schema has no `name` member.")
        else:
            reply = call_tool(url, key, session, "describe", arguments, headers)
            if "error" not in reply and (not isinstance(reply.get("result"), dict) or not (
                    "content" in reply["result"] or "structuredContent" in reply["result"])):
                return finding("MALFORMED_RESPONSE", "The describe probe returned no tool result.",
                               ["An empty or malformed envelope is not a successful lookup."], tools=names,
                               probe={"tool": "describe", "arguments": arguments, "malformed": True})
            if "error" in reply:
                err = reply.get("error") or {}
                return finding("TOOL_ERROR", "The describe probe failed with a JSON-RPC error.",
                               [f"JSON-RPC error {err.get('code')}."], tools=names,
                               probe={"tool": "describe", "jsonrpc_error": err.get("code")})
            error = parse_tool_error(reply.get("result"))
            if error is None:
                probe_result = {"tool": "describe", "arguments": arguments, "isError": False,
                                "evidence": "lookup returned a result (name resolution not checked)"}
            elif error["code"] == "NOT_FOUND":
                probe_result = {"tool": "describe", "arguments": arguments, "isError": True, "code": "NOT_FOUND",
                                "evidence": "connectivity only: the name was not resolved"}
                notes.append(f"describe reached Cisco IQ but has no record named '{TOOL_PROBE_ENTITY}' (NOT_FOUND). "
                             "This establishes connectivity only. Check names and permissions separately.")
            else:
                action = error_action(error)
                hints = [f"Tool-level error {error['code']}.",
                         "Documented action: " + action["reason"],
                         "The MCP request itself succeeded (HTTP 200); this is not an HTTP or transport failure."]
                if error["code"] == "FORBIDDEN":
                    hints.append("FORBIDDEN is terminal for the agent: check the effective key assignment "
                                 "(docs/CISCO-IQ.md, 'Which key to use').")
                return finding("TOOL_ERROR", "The describe probe returned a tool result marked isError.", hints,
                               tools=names, probe={"tool": "describe", "arguments": arguments, "isError": True,
                                                   "code": error["code"], "wire": error["wire"],
                                                   "problems": len(error["problems"])})
    return finding("OK", f"Connected; server lists {len(names)} tool(s): {', '.join(sorted(names))}.",
                   notes, tools=names, probe=probe_result)


def cmd_diagnose(args) -> int:
    st, _, key, url = diagnose_state(args)
    result = offline_finding(st, key)
    if result is None and not args.live:
        result = finding("OK", "Offline checks passed (registration, key present, permissions, headers). "
                               "No network check was performed; use --live.")
    elif result is None:
        try:
            result = live_finding(url, key, st, probe=not args.no_tool_probe)
        except RpcFailure as fail:
            result = finding(fail.status, fail.detail)
        except urllib.error.HTTPError as err:
            result = http_finding(err, st, url)
        except (urllib.error.URLError, OSError, TimeoutError) as err:
            result = finding("TRANSPORT_FAILURE", f"Cannot reach endpoint: {type(err).__name__}.")
    report = {"region": st["region"] or region_of_registration(st["registration"]), "endpoint": url,
              "host": st["host"], "key_prefix_ok": st["key_prefix_ok"], **result}
    if args.json:
        say(json.dumps(report, indent=2))
    else:
        say(f"status : {report['status']}")
        say(f"region : {report['region']}  host : {report['host']}")
        say(f"detail : {report['detail']}")
        if report.get("www_authenticate"):
            say(f"www-authenticate : {report['www_authenticate']}")
        if report["key_prefix_ok"] is False:
            say("note   : the stored key does not start with the documented prefix 'iqb_'")
        for h in report["hints"]:
            say(f"  hint : {h}")
    return 0 if report["status"] == "OK" else 1


def cmd_explain_error(args) -> int:
    """Classify a captured tool result (JSON file) with the documented error model. Offline."""
    data = json.loads(Path(args.file).read_text(), object_pairs_hook=_unique_object)
    result = data.get("result", data) if isinstance(data, dict) else data
    error = parse_tool_error(result)
    if error is None:
        out = {"isError": False, "action": "none",
               "reason": "Not an error result. An empty result is a coverage statement, not an error."}
    else:
        seen = [tuple(x) for x in json.loads(args.seen)] if args.seen else []
        original = (json.loads(Path(args.request).read_text(), object_pairs_hook=_unique_object)
                    if getattr(args, "request", None) else None)
        out = {"isError": True, **error, **error_action(
                   error, seen, original, approved_account=args.approved_account, bound_account=args.bound_account,
                   remaining_calls=args.remaining_calls, allow_projection_repair=args.allow_projection_repair,
                   stop_on_error=args.stop_on_error),
               "suggestedRequest": error["suggestedRequest"] is not None}
    if args.json:
        say(json.dumps(out, indent=2))
    else:
        for k in ("isError", "code", "message", "wire", "action", "reason"):
            if k in out:
                say(f"{k:9}: {out[k]}")
        for p in out.get("problems") or []:
            say(f"  problem: {p.get('code')} at {p.get('at')} ({p.get('severity', 'error')}): {p.get('message')}")
    return 0


# ------------------------------------------------------------- coverage (223)
_ROW_KNOWN = {"ACTIVE", "EXPIRED", "OVERDUE", "SIGNED", "TERMINATED"}   # asset.CoverageStatus
_LINE_KNOWN = {"ACTIVE", "EXPIRED", "INACTIVE"}                         # asset.CoverageLineStatus


def _in_window(start, end, day: str) -> bool | None:
    """Inclusive dates. Null bounds are open, malformed bounds are unknown."""
    try:
        lo, hi = (date.fromisoformat(v[:10]) if v is not None else None for v in (start, end))
        on = date.fromisoformat(day)
        if lo and hi and lo > hi:
            return None
        return (lo is None or lo <= on) and (hi is None or on <= hi)
    except (ValueError, TypeError):
        return None


def _coverage_rows(raw):
    if raw is None or isinstance(raw, dict) and "items" not in raw and "href" in raw:
        return [], "unavailable"
    envelope = raw if isinstance(raw, dict) else {"items": raw}
    items = envelope.get("items")
    if not isinstance(items, list):
        return [], "incomplete"
    valid = [row for row in items if isinstance(row, dict)]
    ids = [row.get("id") for row in valid]
    if (len(valid) != len(items) or not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids)
            or any(envelope.get(k) is not None for k in ("next", "after", "nextCursor"))
            or any(envelope.get(k) for k in ("partial", "truncated", "incomplete", "hasMore", "errors"))
            or "count" in envelope and (type(envelope["count"]) is not int or envelope["count"] != len(items))):
        return valid, "incomplete"
    return valid, "complete" if items else "empty"


def _tier_contribution(row, src, kind, in_force, as_of):
    """Return true, false or unknown. A missing prerequisite cannot establish the highest tier."""
    if in_force == "no" or row.get("type") == "WARRANTY" or src.get("sourceType") == "WARRANTY":
        return False
    if in_force != "yes" or "entitlementTier" not in row:
        return None
    tier = row["entitlementTier"]
    if tier is None:
        return False
    if (not isinstance(tier, dict) or type(tier.get("ordinal")) is not int
            or not row.get("type") or not src.get("sourceType") or not src.get("status")):
        return None
    dates = _in_window(src.get("startDate"), src.get("endDate"), as_of)
    if dates is None:
        return None
    if not dates or src["status"] != "ACTIVE":
        return False
    template = src.get("coverageTemplate")
    brand = template.get("serviceBrand") if isinstance(template, dict) else None
    if kind == "PARTNER" or brand == "CISCO_BRANDED":
        return True
    if kind in ("CUSTOMER", "PLATFORM_ADMIN") and brand in (
            "COLLABORATIVE_PROFESSIONAL_SERVICES", "CO_BRANDED", "PARTNER_BRANDED"):
        return False
    return None


def coverage_assessment(asset: dict, as_of: str) -> dict:
    """Report visible lines independently from completeness and effective entitlement."""
    items, collection = _coverage_rows(asset.get("coverages"))
    rows, contributing = [], []
    uncertain = collection != "complete"
    account = asset.get("account")
    kind = account.get("kind") if isinstance(account, dict) else None
    for row in items:
        src = row.get("source") if isinstance(row.get("source"), dict) else {}
        status, line = row.get("status"), src.get("coverageLineStatus")
        unclassified = []
        for key, value, known in (("status", status, _ROW_KNOWN), ("source.coverageLineStatus", line, _LINE_KNOWN)):
            if value is not None and (not isinstance(value, str) or value not in known):
                unclassified.append(f"{key}={value}")
        dated = _in_window(row.get("startDate"), row.get("endDate"), as_of)
        if unclassified:
            in_force, reason = "unknown", "unfamiliar status value"
        elif status in ("EXPIRED", "TERMINATED"):
            in_force, reason = "no", f"row status {status}"
        elif line in ("EXPIRED", "INACTIVE"):
            in_force, reason = "no", f"source line {line} governs, even under a live agreement"
        elif dated is False:
            in_force, reason = "no", f"{as_of} is outside the inclusive row dates"
        elif status != "ACTIVE" or line is None or dated is None:
            in_force, reason = "unknown", "insufficient row status, line status or date evidence"
        else:
            in_force, reason = "yes", "row and line ACTIVE, dates include the as-of day"
        contribution = _tier_contribution(row, src, kind, in_force, as_of)
        uncertain |= contribution is None
        if contribution:
            contributing.append(row["entitlementTier"])
        rows.append({"id": row.get("id"), "type": row.get("type"), "in_force": in_force, "reasons": [reason],
                     "contributes_tier": contribution is True, "grant_unknown": contribution is None, "unclassified": unclassified})
    expected = max(contributing, key=lambda t: t["ordinal"]) if contributing and not uncertain else None
    returned = asset.get("effectiveEntitlementTier")
    if "effectiveEntitlementTier" not in asset:
        note = "Effective tier was not returned. Finding visibility is unknown."
    elif returned is None:
        note = "Explicit null is not No Support. Findings are hidden until the effective tier is derived."
    elif uncertain or not isinstance(returned, dict) or type(returned.get("ordinal")) is not int:
        note = "Insufficient coverage or tier evidence. No conclusion about contracts or effective entitlement."
    elif expected is None:
        note = "No qualifying grant in these visible rows. Report the returned tier."
    elif returned["ordinal"] == expected["ordinal"]:
        note = "Returned tier matches the highest visible qualifying grant."
    else:
        note = "Returned tier differs from visible grants. Report it unchanged and check visibility and the brand rule."
    return {"asset": asset.get("id"), "as_of": as_of, "collection": collection, "rows": rows,
            "returned_effective_tier": returned, "expected_effective_tier": expected, "tier_note": note}


def cmd_explain_coverage(args) -> int:
    """Explain coverage and entitlement for a saved asset (offline; never contacts Cisco IQ)."""
    try:
        data = json.loads(Path(args.file).read_text(), object_pairs_hook=_unique_object)
    except (OSError, ValueError) as exc:
        say(f"error: cannot read {args.file}: {exc.__class__.__name__}", sys.stderr)
        return 2
    items = data.get("items") if isinstance(data, dict) and "items" in data else [data]
    as_of = args.as_of or time.strftime("%Y-%m-%d", time.gmtime())
    out = [coverage_assessment(a, as_of) for a in items if isinstance(a, dict)]
    if args.json:
        say(json.dumps(out, indent=2))
    else:
        for a in out:
            say(f"asset {a['asset']} (as of {a['as_of']} UTC)")
            for r in a["rows"]:
                say(f"  {r['id']} {r['type']}: in force {r['in_force']} ({'; '.join(r['reasons'])})"
                    + ("  [contributes tier]" if r["contributes_tier"] else ""))
            say(f"  tier: {a['tier_note']}")
    return 0


# ------------------------------------------------------------ query rules (224)
_UNSUPPORTED_METHODS = re.compile(r"\.(startsWith|endsWith|matches)\s*\(")
_TAG_STRING_METHOD = re.compile(r"tags(?:\.`[^`]+`|\.[A-Za-z_][\w.]*|\[[^\]]+\])\s*\.\s*(i?contains|i?startsWith|i?endsWith|matches)\s*\(")
_IN_NULL = re.compile(r"\bin\s*\[[^\]]*\bnull\b")


def _grouped(req: dict) -> bool:
    return bool(req.get("groupby") or req.get("apply"))


_CEL_LITERAL = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`""")
_BAD_OPERATOR = re.compile(r"(?i)\.(?:eq|ne|gt|ge|lt|le|and|or|not)\.|\b(?:AND|OR|NOT)\b|(?<![!<>=])=(?!=)")
_ENTITY = re.compile(r"entity:[A-Za-z_][\w-]*\.[A-Za-z_]\w*")
_EXPAND_KEYS = {"after", "count", "filter", "max", "select", "orderby", "expand", "relationship"}
_QUERY_KEYS = (_EXPAND_KEYS - {"relationship"}) | {"from", "groupby", "having", "apply", "compute",
                                                  "fieldLabels", "range", "series"}


def _lint_filter(value, location, problems):
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{location}: expected a nonempty CEL expression")
        return
    # Ignore quoted strings and tag keys. Never normalize or rewrite the approved expression.
    expr = _CEL_LITERAL.sub("`literal`", value)
    if _BAD_OPERATOR.search(expr):
        problems.append(f"{location}: restgw.filter_invalid (use CEL ==, &&, || and !)")
    for method in _UNSUPPORTED_METHODS.findall(expr):
        problems.append(f"{location}: plain {method}() is not supported. Check the case-insensitive form.")
    if _TAG_STRING_METHOD.search(expr):
        problems.append(f"{location}: tag values accept only == and list membership, not string methods")
    if _IN_NULL.search(expr):
        problems.append(f"{location}: null is not allowed in an `in` list")


def _valid_cursor(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 8192


def _lint_projection(node, path, grouped, problems, depth=0):
    if depth > 16 or not isinstance(node, dict):
        problems.append(f"{path}expected a bounded expansion object")
        return
    if node.keys() - (_EXPAND_KEYS if depth else _QUERY_KEYS):
        problems.append(f"{path}unknown request member")
    if "filter" in node:
        _lint_filter(node["filter"], path + "filter", problems)
    if "orderby" in node and (not isinstance(node["orderby"], str) or not node["orderby"].strip()):
        problems.append(f"{path}orderby: expected a nonempty string")
    if "relationship" in node and not (isinstance(node["relationship"], str) and node["relationship"].strip()):
        problems.append(f"{path}relationship: expected a name")
    if "count" in node and type(node["count"]) is not bool:
        problems.append(f"{path}count: expected a boolean")
    if "after" in node:
        if not _valid_cursor(node["after"]):
            problems.append(f"{path}after: invalid cursor")
        if "count" in node and (depth or not grouped):
            problems.append(f"{path}count: remove count when sending after on an ordinary or nested read")
    if depth and "max" in node and (type(node["max"]) is not int or not 1 <= node["max"] <= 100):
        problems.append(f"{path}max must be 1-100")
    selected = node.get("select", [])
    if (not isinstance(selected, list) or not all(isinstance(f, str) and f.strip() for f in selected)
            or len(set(selected)) != len(selected)):
        problems.append(f"{path}select: expected a list of distinct field names")
        selected = []
    expanded = node.get("expand", {})
    if not isinstance(expanded, dict):
        problems.append(f"{path}expand: expected an object keyed by relationship alias")
        return
    for alias, child in expanded.items():
        if not isinstance(alias, str) or not alias.strip():
            problems.append(f"{path}expand: invalid alias")
            continue
        where = f"{path}expand.{alias}."
        if not grouped and alias not in selected:
            problems.append(f"{where}query.expand_not_selected (include {alias} in {path}select)")
        _lint_projection(child, where, grouped, problems, depth + 1)


def lint_query(req: dict) -> list[str]:
    """Check documented JSON request rules without changing any input or inferring a live schema."""
    if not isinstance(req, dict):
        return ["expected a query object"]
    problems = []
    source = req.get("from")
    metric = isinstance(source, str) and re.fullmatch(r"metric:[\w.-]+", source)
    if metric:
        if not isinstance(req.get("range"), dict) or not req["range"]:
            problems.append("range: required for metric reads")
        if any(k in req for k in ("select", "expand", "compute", "after")) or req.get("count"):
            problems.append("metric: incompatible projection or pagination")
    else:
        if not isinstance(source, str) or not _ENTITY.fullmatch(source):
            problems.append("from: must be entity:<ns>.<name> (or metric:<name> with range)")
        if "range" in req or "series" in req:
            problems.append("range and series are only valid on metric reads")
    if "fieldLabels" in req:
        problems.append("fieldLabels: only valid on structured file exports, never on JSON or grouped reads")
    grouped = _grouped(req)
    for member in ("groupby", "apply", "compute"):
        if member in req and (not isinstance(req[member], dict) or not req[member]):
            problems.append(f"{member}: expected a nonempty object")
    if isinstance(req.get("apply"), dict):
        for alias, action in req["apply"].items():
            if not isinstance(action, dict):
                problems.append("apply: expected an aggregation")
            elif "filter" in action:
                _lint_filter(action["filter"], f"apply.{alias}.filter", problems)
    if "having" in req:
        if not grouped:
            problems.append("having: requires an aggregation")
        _lint_filter(req["having"], "having", problems)
    mx = req.get("max")
    if type(mx) is not int or not 0 <= mx <= 100:
        problems.append("max: set an explicit integer from 0-100 on the query tool")
    if grouped:
        if "select" in req:
            problems.append("select: rejected on a grouped read")
        if mx == 0:
            problems.append("max: 0 is refused on a grouped read")
        if "after" in req and not req.get("groupby"):
            problems.append("after: a single bucket does not page")
    elif not metric:
        if not req.get("orderby"):
            problems.append("orderby: set a stable orderby (add id as a tie-breaker)")
        if mx == 0 and req.get("count") is not True:
            problems.append("max: 0 needs count: true")
    _lint_projection(req, "", grouped, problems)
    return problems


def _page_rows(resp):
    if (not isinstance(resp, dict) or not isinstance(resp.get("items"), list)
            or not all(isinstance(row, dict) for row in resp["items"])
            or any(resp.get(flag) for flag in ("truncated", "partial", "incomplete", "hasMore", "error", "errors"))
            or "count" in resp and (type(resp["count"]) is not int or resp["count"] < len(resp["items"]))):
        raise ValueError("Incomplete or malformed page")
    return resp["items"]


def next_page_request(req: dict, resp: dict, *, seen=()) -> dict | None:
    """Continue one root query. Only an explicit null after establishes its last page."""
    _page_rows(resp)
    if "after" not in resp or resp.get("next") is not None or resp.get("nextCursor") is not None:
        raise ValueError("Missing or conflicting root cursor")
    cursor = resp["after"]
    if cursor is None:
        return None
    if not _valid_cursor(cursor) or cursor == req.get("after") or cursor in seen:
        raise ValueError("Invalid or repeated root cursor")
    nxt = copy.deepcopy(req)
    nxt["after"] = cursor
    if not _grouped(req):
        nxt.pop("count", None)
    return nxt


def relationship_cursors(parents, aliases):
    """Extract child continuations by (parent ID, alias). Never substitute a root cursor."""
    cursors = {}
    for parent in parents:
        for alias in aliases:
            child = parent.get(alias)
            if not isinstance(child, dict) or not any(k in child for k in ("items", "next", "href")):
                continue
            _page_rows(child)
            if child.get("after") is not None:
                raise ValueError("Unexpected cursor inside relationship")
            cursor = child.get("next")
            if cursor is None:
                continue
            pid = parent.get("id")
            if (not isinstance(pid, str) or not pid or not _valid_cursor(cursor) or (pid, alias) in cursors):
                raise ValueError("Invalid or ambiguous relationship continuation")
            cursors[pid, alias] = cursor
    return cursors


def next_relationship_request(req, parent, alias, *, seen=()):
    """Continue only a preapproved, single-parent query. Splitting a population changes the predicate."""
    pid = parent.get("id")
    if (not isinstance(pid, str) or not re.fullmatch(r"[\w.:-]+", pid) or req.get("filter") != f"id == '{pid}'"
            or req.get("max") != 1 or "after" in req or alias not in req.get("expand", {})
            or alias not in parent or not isinstance(parent[alias], dict)):
        raise ValueError("A separate approved single-parent request is required")
    _page_rows(parent[alias])
    cursor = relationship_cursors([parent], [alias]).get((pid, alias))
    if cursor is None:
        return None
    nxt = copy.deepcopy(req)
    child = nxt["expand"][alias]
    if cursor == child.get("after") or cursor in seen:
        raise ValueError("Repeated relationship cursor")
    child.pop("count", None)
    child["after"] = cursor
    return nxt


def cmd_lint_query(args) -> int:
    """Lint a saved structured query body against the documented rules (offline)."""
    try:
        req = json.loads(Path(args.file).read_text(), object_pairs_hook=_unique_object)
    except (OSError, ValueError) as exc:
        say(f"error: cannot read {args.file}: {exc.__class__.__name__}", sys.stderr)
        return 2
    problems = lint_query(req if isinstance(req, dict) else {})
    if args.json:
        say(json.dumps({"ok": not problems, "problems": problems}, indent=2))
    else:
        say("ok" if not problems else "\n".join(f"- {p}" for p in problems))
    return 0 if not problems else 1


# ---------------------------------------------------------- qualification (225)
ACCOUNT_PROBE = {"from": "entity:iam.account", "select": ["id"], "orderby": "id asc", "max": 2}


def _payload(result):
    """One complete structured result or a single JSON text representation of it."""
    if not isinstance(result, dict) or result.get("isError", False) is not False or _has_cap(result):
        return None
    content = result.get("content", [])
    if not isinstance(content, list):
        return None
    payload = result.get("structuredContent")
    if "structuredContent" in result and not isinstance(payload, dict):
        return None
    for block in content:
        if not isinstance(block, dict) or block.get("type") != "text" or not isinstance(block.get("text"), str):
            return None
        text = block["text"]
        try:
            other = json.loads(text, object_pairs_hook=_unique_object)
        except (ValueError, RecursionError):
            if not payload or text.lstrip().startswith(("{", "[")):
                return None
            continue
        if not isinstance(other, dict):
            return None
        if payload is None:
            payload = other
        elif other and not _identical(payload, other):
            return None
    if not isinstance(payload, dict) or any(payload.get(k) for k in (
            "truncated", "partial", "incomplete", "hasMore", "next", "nextCursor", "error", "errors", "problems")):
        return None
    return payload


def _account_evidence(result):
    payload = _payload(result)
    if (payload is None or "after" not in payload or payload["after"] is not None
            or not isinstance(payload.get("items"), list)):
        return None
    rows = payload["items"]
    if "count" in payload and (type(payload["count"]) is not int or payload["count"] != len(rows)):
        return None
    if not all(isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"].strip() for row in rows):
        return None
    return [row["id"] for row in rows]  # Never discard duplicates or malformed evidence.


def config_override_conflict(home: Path) -> str | None:
    """An OPENCLAW_CONFIG_PATH outside this home redirects the registration away from this binding."""
    try:
        config_path(home).expanduser().resolve().relative_to(home.resolve())
        return None
    except ValueError:
        return "The configuration path is outside the selected installation."


class _ReadChannel:
    """The serialized run owns one channel and one allowance for every tools/call, including qualification."""

    def __init__(self, home, url, key, st, limit):
        self.home, self.url, self._key, self._state = home, url, key, st
        self.headers = extra_headers(st["registration"])
        self.limit, self.spent = limit, 0
        self.session = None
        self.bound = None
        self.expected = dotenv_get(env_path(home), ACCOUNT_VAR)

    def dispatch(self, name, arguments):
        if self.spent >= self.limit:
            raise RpcFailure("BUDGET_EXHAUSTED", "The backend call allowance is exhausted.")
        if (not self.session or name not in READ_TOOLS or
                (not self.bound and (self.spent or name != "query" or not _identical(arguments, ACCOUNT_PROBE)))):
            raise RpcFailure("ACCOUNT_UNVERIFIED", "This dispatch is outside the qualified read boundary.")
        if (config_override_conflict(self.home) or self._state != state(self.home)
                or self._key != dotenv_get(env_path(self.home), KEY_VAR)
                or self.expected != dotenv_get(env_path(self.home), ACCOUNT_VAR)):
            raise RpcFailure("BINDING_CHANGED", "Configuration or credentials changed. Qualify again.")
        self.spent += 1  # A timeout or uncertain transport result still consumes a call.
        return rpc_result(call_tool(self.url, self._key, self.session, name, arguments, self.headers), "tools/call")


def _supports_reads(tools):
    expected = {"query": "from", "describe": "name", "discover": "intent"}
    for tool in tools:
        schema = tool.get("inputSchema")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            return False
        props, required = schema.get("properties"), schema.get("required", [])
        if not isinstance(props, dict) or not isinstance(required, list):
            return False
        field = expected[tool["name"]]
        if (not isinstance(props.get(field), dict) or props[field].get("type", "string") != "string"
                or any(not isinstance(k, str) or k not in props for k in required)):
            return False
        if not all(isinstance(k, str) and k in (ACCOUNT_PROBE if field == "from" else (field,)) for k in required):
            return False
    return True


def qualify(home: Path, url: str | None, key: str | None, st: dict, expected: str | None, *, channel=None) -> dict:
    """Establish a single-account binding for this connection only. Never persist a readiness flag."""
    out = {"connectivity": "not checked", "read_only": None, "binding": "unknown", "ready": False, "reasons": []}

    def fail(binding, reason):
        out["binding"] = binding
        out["reasons"].append(reason)
        return out

    conflict = config_override_conflict(home)
    if conflict:
        return fail("CONFIG_OVERRIDE_CONFLICT", conflict)
    if not expected:
        return fail("BINDING_UNKNOWN", f"Set the expected account with enable/update --account ({ACCOUNT_VAR}).")
    validate_account(expected)
    configured = dotenv_get(env_path(home), ACCOUNT_VAR)
    if configured is not None and configured != expected:
        return fail("ACCOUNT_MISMATCH", "The request conflicts with the configured account.")
    unsafe = offline_finding(st, key)
    if unsafe:
        return fail(unsafe["status"], unsafe["detail"])
    if not url or (url != st["registration"]["url"] and urllib.parse.urlparse(url).hostname not in LOOPBACK):
        return fail("NOT_ENABLED", "The endpoint does not match the selected registration.")
    channel = channel or _ReadChannel(home, url, key, st, 1)
    try:
        channel.session = open_session(url, key, channel.headers)
        tools = list_tools_paged(url, key, channel.session, channel.headers)
        out["connectivity"] = "OK"
        readiness = read_only_readiness(classify([tool["name"] for tool in tools], load_policy()))
        out["read_only"] = readiness["read_only_ready"]
        out["reasons"] += readiness["reasons"]
        if not out["read_only"]:
            return out
        if not _supports_reads(tools):
            out["read_only"] = False
            return fail("ACCOUNT_UNVERIFIED", "The advertised read input schemas are incomplete or incompatible.")
        ids = _account_evidence(channel.dispatch("query", ACCOUNT_PROBE))
    except RpcFailure as fail_rpc:
        out["connectivity"] = fail_rpc.status
        return fail("ACCOUNT_UNVERIFIED", fail_rpc.detail)
    except urllib.error.HTTPError as err:
        out["connectivity"] = f"HTTP {err.code}"
        return fail("ACCOUNT_UNVERIFIED", "Run diagnose --live.")
    except (urllib.error.URLError, OSError, TimeoutError):
        out["connectivity"] = "TRANSPORT_FAILURE"
        return fail("ACCOUNT_UNVERIFIED", "The account read could not be verified.")
    if ids is None:
        return fail("ACCOUNT_UNVERIFIED", "Account evidence was incomplete, invalid or refused.")
    if ids != [expected]:
        return fail("ACCOUNT_MISMATCH", "Expected one matching account on one complete page.")
    channel.bound = expected
    out.update(binding="BOUND", ready=True)
    return out


def cmd_qualify(args) -> int:
    """Qualify this binding (live, read-only): connectivity, read-only readiness, account identity."""
    home = runtime_home(args.home)
    conflict = config_override_conflict(home)
    if conflict:
        result = {"connectivity": "not checked", "read_only": None, "binding": "CONFIG_OVERRIDE_CONFLICT",
                  "ready": False, "reasons": [conflict]}
    else:
        st, _, key, url = diagnose_state(args)
        expected = args.expect_account or dotenv_get(env_path(home), ACCOUNT_VAR)
        result = qualify(home, url, key, st, expected)
        result["expected_account"] = expected
    if args.json:
        say(json.dumps(result, indent=2))
    else:
        for k in ("connectivity", "read_only", "binding", "ready"):
            say(f"{k:12}: {result[k]}")
        for r in result["reasons"]:
            say(f"  reason : {r}")
    return 0 if result["ready"] else 1


# ---------------------------------------------------------- bounded reads (232)
_DISPLAY_CAP = re.compile(r"\[(?:[^\]]{0,40})?(?:display cap|truncat|omitted due to size)", re.I)


def _has_cap(value):
    if isinstance(value, dict):
        return any(value.get(k) is True for k in ("truncated", "partial", "incomplete", "hasMore")) or any(
            _has_cap(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_cap(v) for v in value)
    return isinstance(value, str) and bool(_DISPLAY_CAP.search(value))


def _extract_fields(entry, wanted):
    fields = entry.get("fields")
    if isinstance(fields, dict):
        fields = [{**(value if isinstance(value, dict) else {}), "name": key} for key, value in fields.items()]
    if not isinstance(fields, list):
        raise RpcFailure("INCOMPLETE_SCHEMA", "Field metadata unavailable.")
    selected = []
    for name in wanted:
        hits = [({"name": f} if isinstance(f, str) else f) for f in fields
                if f == name or isinstance(f, dict) and f.get("name") == name]
        if len(hits) != 1:
            raise RpcFailure("INCOMPLETE_SCHEMA", "A required field was absent or ambiguous.")
        selected.append({k: v for k, v in hits[0].items()
                         if k in ("name", "type", "kind", "target", "nullable", "filterable")
                         and (isinstance(v, str) and len(v) <= 160 or isinstance(v, bool))})
    return selected


def _name_list(names):
    return (isinstance(names, list) and 1 <= len(names) <= 12
            and all(isinstance(f, str) and 0 < len(f) <= 128 for f in names) and len(set(names)) == len(names))


def _schema_evidence(name, call, payload):
    """Extract exact names without treating a discriminator, substring or missing preview as a root."""
    if not payload or payload.get("after") is not None:
        raise RpcFailure("INCOMPLETE_SCHEMA", "Discovery or description was incomplete.")
    targets = call["focus"] if name == "discover" else [call["arguments"]["name"]]
    matches = {target: [] for target in targets}
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict):
            candidate = item.get("name")
            if isinstance(candidate, str) and candidate in matches:
                matches[candidate].append(item)
            stack.extend(item.values())
    evidence = []
    for target, found in matches.items():
        if len(found) != 1:
            raise RpcFailure("INCOMPLETE_SCHEMA", "An exact schema name was absent or ambiguous.")
        entry = found[0]
        if name == "describe" and (entry.get("kind") != "entity" or entry.get("urn") != "entity:" + target
                                   or entry.get("queryable", True) is not True):
            raise RpcFailure("INCOMPLETE_SCHEMA", "The description did not confirm the requested entity.")
        evidence.append({k: v for k, v in entry.items() if k in ("name", "kind", "urn")
                         and isinstance(v, str) and len(v) <= 160})
        if "fields" in call:
            evidence[-1]["fields"] = _extract_fields(entry, call["fields"])
    return evidence


def _initial_request(node):
    return "after" not in node and all(_initial_request(v) for v in node.get("expand", {}).values())


def _validate_read(work):
    if not isinstance(work, dict) or work.keys() - {"account", "maxCalls", "calls", "stopOnError", "retryAfterSeconds"}:
        raise AdminError("Expected an approved single-account read request.", 2)
    validate_account(work.get("account"))
    limit = work.get("maxCalls")
    calls = work.get("calls")
    if (type(limit) is not int or not 1 <= limit <= 256 or not isinstance(calls, list)
            or not 1 <= len(calls) <= 256):
        raise AdminError("Provide 1-256 approved reads and an integer maxCalls of 1-256.", 2)
    stop, delay = work.get("stopOnError", True), work.get("retryAfterSeconds")
    if type(stop) is not bool or (stop and "retryAfterSeconds" in work) or (
            not stop and (type(delay) is not int or not 1 <= delay <= 60)):
        raise AdminError("Recovery requires stopOnError false and a retry delay of 1-60 seconds.", 2)
    described = set()
    for call in calls:
        if not isinstance(call, dict) or not isinstance(call.get("arguments"), dict) or call.get("name") not in READ_TOOLS:
            raise AdminError("Expected a named read and an arguments object.", 2)
        name, args = call["name"], call["arguments"]
        extras = call.keys() - {"name", "arguments"}
        if name == "discover":
            focus = call.get("focus")
            if (extras != {"focus"} or set(args) != {"intent"} or not isinstance(args["intent"], str)
                    or not args["intent"].strip() or not _name_list(focus)):
                raise AdminError("Discovery requires intent and 1-12 distinct exact focus names.", 2)
        elif name == "describe":
            if (extras - {"fields"} or "fields" in call and not _name_list(call["fields"])
                    or set(args) != {"name"} or not isinstance(args["name"], str)
                    or not _ENTITY.fullmatch("entity:" + args["name"]) or len(args["name"]) > 128):
                raise AdminError("Describe one bare entity name.", 2)
            described.add("entity:" + args["name"])
        else:
            if (extras - {"followRelationship"} or lint_query(args) or not _initial_request(args)
                    or args["from"] not in described or args["from"] == ACCOUNT_PROBE["from"]
                    or not (_grouped(args) or args.get("select") or args["max"] == 0)):
                raise AdminError("Approve an initial, projected, valid query after its exact description.", 2)
            if "followRelationship" in call:
                alias = call["followRelationship"]
                if (not isinstance(alias, str) or alias not in args.get("expand", {}) or args["max"] != 1
                        or "id" not in args.get("select", []) or not re.fullmatch(r"id == '[\w.:-]+'", args.get("filter", ""))):
                    raise AdminError("Child pagination requires a reviewed single-parent request.", 2)


def _validate_children(rows, node, continuing=None):
    """Deeper pending lists are incomplete even when the outer query and first child have ended."""
    for alias, child_query in node.get("expand", {}).items():
        for parent in rows:
            if alias not in parent:
                raise ValueError("Requested expansion missing")
            raw = parent[alias]
            if raw is None:
                continue  # explicit null is a returned value, never positive evidence
            if isinstance(raw, list):
                if len(raw) >= child_query.get("max", 100):
                    raise ValueError("Full child array without pagination evidence")
                children = raw
            elif isinstance(raw, dict) and any(k in raw for k in ("items", "next", "href")):
                children = _page_rows(raw)
                if (raw.get("after") is not None or raw.get("nextCursor") is not None
                        or alias != continuing and (raw.get("next") is not None
                                                    or raw.get("count", len(children)) != len(children))):
                    raise ValueError("Incomplete child collection")
            elif isinstance(raw, dict):
                children = [raw]
            else:
                raise ValueError("Child evidence requires expanded rows")
            if not all(isinstance(c, dict) for c in children):
                raise ValueError("Unexpanded child references")
            ids = [item["id"] for item in children if "id" in item]
            if (len(children) > child_query.get("max", 100)
                    or not all(isinstance(i, str) and i for i in ids)
                    or len(set(ids)) != len(ids)
                    or "id" in child_query.get("select", []) and len(ids) != len(children)):
                raise ValueError("Inconsistent child records")
            _validate_children(children, child_query)


class _Pages:
    """Progress belongs to just one approved query, including one optional parent-specific expansion."""

    def __init__(self):
        self.seen = set()
        self.identities = set()
        self.total = None
        self.rows = 0
        self.next = None

    def accept(self, call, args, payload):
        if not payload:
            raise ValueError("Missing or incomplete result")
        root = next_page_request(args, payload, seen=self.seen)
        rows = payload["items"]
        if len(rows) > args["max"]:
            raise ValueError("Unexpected page length")
        alias = call.get("followRelationship")
        if not _grouped(args):
            _validate_children(rows, args, alias)
        if alias:
            if root or len(rows) != 1:
                raise ValueError("Ambiguous parent or unfinished sibling")
            self.next = next_relationship_request(args, rows[0], alias, seen=self.seen)
            payload = rows[0][alias]
            rows = payload["items"]
            args = args["expand"][alias]
            if len(rows) > args.get("max", 100):
                raise ValueError("Unexpected child page length")
            if self.next:
                self.seen.add(payload["next"])
        else:
            self.next = root
            if root:
                self.seen.add(payload["after"])
        if args.get("count") and "count" not in payload:
            raise ValueError("Missing requested count")
        if "count" in payload:
            if self.total is not None and self.total != payload["count"]:
                raise ValueError("Inconsistent count")
            self.total = payload["count"]
        self.rows += len(rows)
        for row in rows:
            if _grouped(args):
                keys = args.get("groupby", {}).keys()
                if not keys <= row.keys():
                    raise ValueError("Incomplete group key")
                group = json.dumps([row[k] for k in keys], sort_keys=True)
                if group in self.identities:
                    raise ValueError("Repeated group")
                self.identities.add(group)
            elif "id" in args.get("select", []) or "id" in row:
                identity = row.get("id")
                if not isinstance(identity, str) or not identity or identity in self.identities:
                    raise ValueError("Missing or repeated record identity")
                self.identities.add(identity)
        if self.total is not None and args.get("max") != 0 and (
                self.rows > self.total or self.next is None and self.total != self.rows):
            raise ValueError("Result does not reconcile with count")
        return len(rows)


class ReadRun:
    """One operator-owned sequence. Delegates may advance it, never supply new inputs or reset its budget."""

    def __init__(self, home, work, *, endpoint_override=None, retain=None):
        self._work = copy.deepcopy(work)
        _validate_read(self._work)
        _check_local_inputs(home)
        expected = self._work["account"]
        if dotenv_get(env_path(home), ACCOUNT_VAR) != expected:
            raise AdminError("An identical configured account is required.", 2)
        st = state(home)
        url = (check_endpoint(endpoint_override, True) if endpoint_override else
               (st["registration"] or {}).get("url"))
        self._channel = _ReadChannel(home, url, dotenv_get(env_path(home), KEY_VAR), st, self._work["maxCalls"])
        self._lock = threading.Lock()
        self._retain = retain
        self._status, self._index, self._retries = "ACTIVE", 0, 0
        self._pages, self._summaries = _Pages(), []

    def report(self):
        with self._lock:
            return {"status": self._status, "backendCalls": self._channel.spent, "maxCalls": self._channel.limit,
                    "retries": self._retries, "completedReads": self._index, "requestedReads": len(self._work["calls"]),
                    "evidence": copy.deepcopy(self._summaries)}

    def stop_local(self):
        with self._lock:
            if self._status == "ACTIVE":
                self._status = "LOCAL_RESULT_UNAVAILABLE"

    def execute(self):
        while self.step() == "ACTIVE":
            pass
        return self.report()

    def step(self):
        """Serialize authorization, dispatch and validation. Every failure closes the gate before unlock."""
        with self._lock:
            if self._status != "ACTIVE":
                return self._status
            channel = self._channel
            self._status = "LOCAL_FAILURE"  # also terminal if a callback or unexpected exception escapes
            try:
                if not channel.bound:
                    report = qualify(channel.home, channel.url, channel._key, channel._state,
                                     self._work["account"], channel=channel)
                    if not report["ready"]:
                        self._status = report["binding"] if report["binding"] != "unknown" else "CATALOG_REFUSED"
                        return self._status
                else:
                    self._advance()
                self._status = "COMPLETE" if self._index == len(self._work["calls"]) else "ACTIVE"
            except RpcFailure as fail:
                self._status = fail.status
            except urllib.error.HTTPError as err:
                self._status = f"HTTP_{err.code}"
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
                self._status = "TRANSPORT_FAILURE"
            except (AdminError, OSError, RecursionError):
                self._status = "LOCAL_FAILURE"
            return self._status

    def _advance(self):
        call = self._work["calls"][self._index]
        name = call["name"]
        args = self._pages.next or call["arguments"]
        channel = self._channel
        while True:
            result = channel.dispatch(name, args)
            error = parse_tool_error(result)
            if not error:
                break
            codes = [error["code"], *(p.get("code") for p in error["problems"])]
            if "FORBIDDEN" in codes:
                raise RpcFailure("FORBIDDEN", "Access refused.")
            if (self._work.get("stopOnError", True) or self._retries or not all(c == "RATE_LIMITED" for c in codes)
                    or channel.spent >= channel.limit):
                raise RpcFailure("TOOL_ERROR", "Read refused or unsuccessful.")
            time.sleep(self._work["retryAfterSeconds"])
            self._retries += 1
        payload = _payload(result)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        summary = {"name": name, "retrievedAt": stamp, "call": channel.spent}
        if name == "query":
            try:
                summary["rows"] = self._pages.accept(call, args, payload)
            except ValueError as err:
                raise RpcFailure("INCOMPLETE_PAGE", str(err)) from err
            summary["from"] = args["from"]
            summary["more"] = self._pages.next is not None
        else:
            summary["matches"] = _schema_evidence(name, call, payload)
        if self._retain:
            self._retain({**summary, "account": channel.bound, "arguments": copy.deepcopy(args), "payload": payload})
        self._summaries.append(summary)
        if self._pages.next is None:
            self._index += 1
            self._pages = _Pages()


def cmd_read(args):
    try:
        path = Path(args.file)
        _regular(path)
        if path.stat().st_size > 1024 * 1024:
            raise AdminError("The approved read file exceeds 1 MiB.", 2)
        work = json.loads(path.read_text(), object_pairs_hook=_unique_object)
    except (OSError, ValueError, RecursionError):
        raise AdminError("Cannot read an unambiguous JSON request.", 2)
    folder = Path(args.evidence_dir) if args.evidence_dir else None

    def retain(record):
        write_private(folder / f"call-{record['call']:03d}.json", json.dumps(record) + "\n")

    owner = ReadRun(runtime_home(args.home), work, endpoint_override=args.endpoint_override,
                    retain=retain if folder else None)
    if args.dry_run:
        say("Validated the read inputs locally. No qualification or reads performed.")
        return 0
    if folder:
        try:
            folder.mkdir(mode=0o700)
        except OSError:
            raise AdminError("Choose a new evidence directory under a private existing parent.", 2)
    report = owner.execute()
    say(json.dumps(report, indent=2 if args.json else None))
    return 0 if report["status"] == "COMPLETE" else 1


# --------------------------------------------------------------------- policy
def load_policy(path: Path = POLICY_PATH) -> dict:
    policy = json.loads(path.read_text())
    if (policy.get("mode") != "deny-by-default" or policy.get("read_only") is not True
            or not isinstance(policy.get("allow"), list) or not isinstance(policy.get("deny_patterns"), list)
            or not isinstance(policy.get("deny", []), list)):
        raise AdminError("Policy file does not satisfy the deny-by-default read-only schema.")
    return policy


def classify(names: list[str], policy: dict, require_verified: bool = True) -> dict:
    """Policy classification only (spec 225): deny wins; an allow entry counts only with verified=true.

    `require_verified=False` keeps the name-only behaviour for importers whose policy has no
    `verified` field (scripts/netapi.py); it returns no `unverified` bucket.
    """
    allow = {e["name"] for e in policy["allow"] if not require_verified or e.get("verified") is True}
    unverified = {e["name"] for e in policy["allow"] if require_verified and e.get("verified") is not True}
    deny_names = {e["name"] for e in policy.get("deny", [])}
    deny = [re.compile(p, re.I) for p in policy["deny_patterns"]]
    out = {"allowed": [], "denied": [], "unverified": [], "unlisted": []}
    for name in names:
        if name in deny_names or any(p.search(name) for p in deny):
            out["denied"].append(name)          # deny names and patterns win over the allowlist
        elif name in allow:
            out["allowed"].append(name)
        elif name in unverified:
            out["unverified"].append(name)      # listed but not verified: never reported as approved
        else:
            out["unlisted"].append(name)        # deny by default until an admin allowlists it
    if not require_verified:
        del out["unverified"]
    return out


def read_only_readiness(classified: dict) -> dict:
    """Read-only readiness from a classification (spec 225). Separate from connectivity and policy.

    Ready only when every advertised tool is a verified read tool. An advertised write-capable tool
    (for example `mutate` on an administrator key) or any unknown or unverified tool means not ready:
    without DefenseClaw the policy is enforced by instructions, not by a technical gate.
    """
    reasons = []
    missing = sorted(set(READ_TOOLS) - set(classified["allowed"]))
    if missing:
        reasons.append("missing verified read tools (" + ", ".join(missing) + ")")
    if classified["denied"]:
        reasons.append("write-capable tool advertised (" + ", ".join(classified["denied"]) +
                       "): use a key without mutate")
    if classified["unverified"]:
        reasons.append("unverified allowlist entries advertised: " + ", ".join(classified["unverified"]))
    if classified["unlisted"]:
        reasons.append("unknown tools advertised: " + ", ".join(classified["unlisted"]))
    return {"read_only_ready": not reasons, "reasons": reasons,
            "enforcement": "instructions only (DefenseClaw blocks, if any, are not verified by this check)"}


def cmd_policy_check(args) -> int:
    policy = load_policy(Path(args.policy) if args.policy else POLICY_PATH)
    if args.documented:
        names = list(DOCUMENTED_TOOLS)
    elif args.tools_file:
        data = json.loads(Path(args.tools_file).read_text())
        data = data.get("tools", data) if isinstance(data, dict) else data
        names = [t["name"] if isinstance(t, dict) else str(t) for t in data]
    elif args.live:
        st, _, key, url = diagnose_state(args)
        if offline_finding(st, key):
            raise AdminError("Unsafe or incomplete registration. Run diagnose.")
        try:
            names = [t.get("name", "") for t in list_tools(url, key, extra_headers(st["registration"]))]
        except (urllib.error.URLError, OSError) as err:
            raise AdminError(f"Cannot list tools: {type(err).__name__}")
        except RpcFailure as fail:
            raise AdminError(f"Cannot list tools: {fail.status}: {fail.detail}")
    else:
        raise AdminError("Provide --documented, --tools-file FILE or --live.", 2)
    result = classify(names, policy)
    result["readiness"] = read_only_readiness(result)
    if args.json:
        say(json.dumps(result, indent=2))
    else:
        for bucket in ("allowed", "denied", "unverified", "unlisted"):
            say(f"{bucket}: {', '.join(result[bucket]) or '-'}")
        r = result["readiness"]
        say(f"read-only ready: {'yes' if r['read_only_ready'] else 'no'}" +
            ("" if r["read_only_ready"] else " (" + "; ".join(r["reasons"]) + ")"))
        say(f"enforcement: {r['enforcement']}")
        blocked = result["denied"] + result["unverified"] + result["unlisted"]
        if blocked:
            say("If DefenseClaw is enabled, block anything not allowlisted:")
            for name in blocked:
                say(f"  defenseclaw tool block {name}")
        say("Note: without DefenseClaw this policy is enforced by agent instructions, not a hard per-tool gate.")
    return 0


# ------------------------------------------------------------------------ cli
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="runtime home (default ~/.openclaw)")
    common.add_argument("--dry-run", action="store_true", help="preview only; write nothing")
    common.add_argument("--json", action="store_true")
    p = argparse.ArgumentParser(prog="cisco-iq-enable.sh", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    host_help = "regional (default) or global (https://iq.cisco.com/mcp with X-IQ-Region)"
    s = sub.add_parser("enable", parents=[common]); s.add_argument("--account", help="expected Cisco IQ account id for this binding (spec 225)"); s.add_argument("--region"); s.add_argument("--host", help=host_help); s.add_argument("--key-stdin", action="store_true"); s.set_defaults(fn=cmd_enable)
    s = sub.add_parser("update", parents=[common]); s.add_argument("--account", help="expected Cisco IQ account id for this binding (spec 225)"); s.add_argument("--region"); s.add_argument("--host", help=host_help); s.set_defaults(fn=cmd_update)
    s = sub.add_parser("rotate", parents=[common]); s.add_argument("--key-stdin", action="store_true"); s.set_defaults(fn=cmd_rotate)
    s = sub.add_parser("disable", parents=[common]); s.add_argument("--purge-credential", action="store_true"); s.set_defaults(fn=cmd_disable)
    s = sub.add_parser("status", parents=[common]); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("diagnose", parents=[common]); s.add_argument("--live", action="store_true"); s.add_argument("--no-tool-probe", action="store_true", help="with --live: skip the read-only describe probe"); s.add_argument("--endpoint-override", help="loopback http(s) URL for tests"); s.set_defaults(fn=cmd_diagnose)
    s = sub.add_parser("explain-error", parents=[common]); s.add_argument("--file", required=True, help="captured MCP tool result (JSON)"); s.add_argument("--seen", help="JSON list of earlier [code, at] pairs"); s.add_argument("--request", help="the original query body (JSON): checks that suggestedRequest keeps its scope")
    s.add_argument("--approved-account", help="account in the reviewed original request")
    s.add_argument("--bound-account", help="account proven by the same runtime session")
    s.add_argument("--remaining-calls", type=int)
    s.add_argument("--allow-projection-repair", action="store_true", help="already approved for this request")
    s.add_argument("--stop-on-error", action="store_true")
    s.set_defaults(fn=cmd_explain_error)
    s = sub.add_parser("explain-coverage", parents=[common]); s.add_argument("--file", required=True, help="saved asset with coverages and their source expanded (JSON)"); s.add_argument("--as-of", help="UTC date YYYY-MM-DD (default: today)"); s.set_defaults(fn=cmd_explain_coverage)
    s = sub.add_parser("lint-query", parents=[common]); s.add_argument("--file", required=True, help="structured query body (JSON)"); s.set_defaults(fn=cmd_lint_query)
    s = sub.add_parser("read", parents=[common], help="run one approved, bounded read sequence")
    s.add_argument("--file", required=True, help="operator-approved JSON request")
    s.add_argument("--evidence-dir", help="new private folder for raw page evidence")
    s.add_argument("--endpoint-override", help="loopback test URL")
    s.set_defaults(fn=cmd_read)
    s = sub.add_parser("qualify", parents=[common]); s.add_argument("--expect-account"); s.add_argument("--endpoint-override", help="loopback http(s) URL for tests"); s.set_defaults(fn=cmd_qualify)
    s = sub.add_parser("policy-check", parents=[common]); s.add_argument("--documented", action="store_true", help="classify the documented tool set (discover, describe, query, mutate)"); s.add_argument("--tools-file"); s.add_argument("--live", action="store_true"); s.add_argument("--policy"); s.add_argument("--endpoint-override"); s.set_defaults(fn=cmd_policy_check)
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        reject_secret_args(argv)
        args = build_parser().parse_args(argv)
        if args.cmd in ("status", "diagnose", "policy-check") and config_override_conflict(runtime_home(args.home)):
            raise AdminError("The configuration is outside the selected installation.")
        if args.cmd in ("enable", "update", "rotate", "disable"):
            _check_local_inputs(runtime_home(args.home), getattr(args, "account", None))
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
