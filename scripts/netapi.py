#!/usr/bin/env python3
"""Administrator tooling for the NetAPI remote MCP integration (spec 217).

Stdlib only. The shipped registration is keyless (public endpoint). This tool
switches the RUNTIME registration to the account endpoint with an optional
NETAPI_TOKEN and back, and diagnoses the connection with initialize and
tools/list only (it never calls a NetAPI tool).

The private writer, dotenv handling, redaction and policy classifier are the
ones reviewed for Cisco IQ (scripts/cisco_iq.py, spec 191), imported, not copied.

Secrets: the token is only read from stdin or a no-echo prompt, written only to
the private .env (0600), and every printed string passes through redact().
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import stat
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cisco_iq import (  # noqa: E402  (reviewed helpers, spec 191)
    AdminError, SECRET_FLAG, _parse_body, classify, config_path, dotenv_get, dotenv_set,
    env_path, load_config, load_policy, redact, register_secret, runtime_home, say, write_private,
)

SERVER_KEY = "netapi-mcp"
TOKEN_VAR = "NETAPI_TOKEN"
PUBLIC_URL = "https://mcp.netapi.com/mcp/public"
ACCOUNT_URL = "https://mcp.netapi.com/mcp"
AUTH_TEMPLATE = "Bearer ${" + TOKEN_VAR + "}"
REPO_ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = REPO_ROOT / "config" / "netapi-policy.json"
FREE_TOOLS = {"check_compromised", "search_new_domains", "tld_stats", "domain_rank", "top_websites",
              "top_1m", "registrar_info", "dns_provider_info", "list_zones"}
FINDINGS = ("NOT_ENABLED", "WRONG_TRANSPORT", "TOKEN_UNSET", "ENV_PERMISSIONS",
            "TRANSPORT_FAILURE", "AUTH_FAILURE", "ZERO_TOOLS", "OK")


def public_registration() -> dict:
    return {"url": PUBLIC_URL, "transport": "streamable-http"}


def account_registration() -> dict:
    return {"url": ACCOUNT_URL, "transport": "streamable-http",
            "headers": {"Authorization": AUTH_TEMPLATE},
            "env": {TOKEN_VAR: "${" + TOKEN_VAR + "}"}}


def mode_of(reg) -> str:
    if reg is None:
        return "absent"
    if reg == public_registration():
        return "public"
    if reg == account_registration():
        return "account"
    return "custom"


def backup(path: Path) -> Path | None:
    """Private 0600 copy plus a digest-only journal (never values)."""
    if not path.exists():
        return None
    stamp = time.strftime("%Y%m%dT%H%M%S")
    dest = path.with_name(f"{path.name}.netapi-{stamp}.bak")
    n = 0
    while dest.exists():
        n += 1
        dest = path.with_name(f"{path.name}.netapi-{stamp}-{n}.bak")
    data = path.read_text()
    write_private(dest, data)
    write_private(dest.with_name(dest.name + ".state.json"),
                  json.dumps({"backup_sha256": hashlib.sha256(data.encode()).hexdigest(),
                              "source": path.name}) + "\n")
    return dest


def state(home: Path) -> dict:
    cfgp, env = config_path(home), env_path(home)
    reg = (load_config(cfgp).get("mcpServers") or {}).get(SERVER_KEY)
    token = dotenv_get(env, TOKEN_VAR)
    register_secret(token)
    mode = stat.S_IMODE(env.stat().st_mode) if env.exists() and not env.is_symlink() else None
    return {"config_path": str(cfgp), "env_path": str(env), "registration": reg,
            "mode": mode_of(reg), "token_set": bool(token), "env_mode": mode}


def read_token(args) -> str | None:
    if getattr(args, "token_stdin", False):
        token = sys.stdin.read().strip("\r\n")
    elif sys.stdin.isatty() and getattr(args, "prompt", False):
        token = getpass.getpass("NetAPI API token (hidden): ").strip()
    else:
        return None
    if not token:
        raise AdminError("No token supplied.", 2)
    if any(c in token for c in ("\r", "\n", "\0", " ")):
        raise AdminError("Token must be single-line text without spaces.", 2)
    register_secret(token)
    return token


def write_registration(home: Path, reg: dict) -> Path:
    cfgp = config_path(home)
    cfg = load_config(cfgp)
    if cfgp.exists() and "mcpServers" not in cfg:
        raise AdminError(f"{cfgp.name} has no mcpServers container; refusing to guess its layout.")
    cfg.setdefault("mcpServers", {})[SERVER_KEY] = reg
    write_private(cfgp, json.dumps(cfg, indent=2) + "\n")
    return cfgp


# ------------------------------------------------------------------ commands
def cmd_status(args) -> int:
    st = state(runtime_home(args.home))
    out = {"mode": st["mode"], "endpoint": (st["registration"] or {}).get("url"),
           "transport": (st["registration"] or {}).get("transport"),
           "token_set": st["token_set"],
           "env_mode": oct(st["env_mode"]) if st["env_mode"] is not None else None,
           "config_path": st["config_path"], "env_path": st["env_path"]}
    if args.json:
        say(json.dumps(out, indent=2))
    else:
        for k, v in out.items():
            say(f"{k:12}: {v}")
    return 0


def cmd_account(args) -> int:
    home = runtime_home(args.home)
    env = env_path(home)
    args.prompt = not args.dry_run and dotenv_get(env, TOKEN_VAR) is None
    token = read_token(args)
    say("NetAPI account mode")
    say(f"  endpoint : {ACCOUNT_URL}")
    say(f"  header   : Authorization: {AUTH_TEMPLATE}   (resolved at runtime, never written)")
    say(f"  env file : {env}  ({TOKEN_VAR}: {'will be set' if token else 'unchanged'})")
    say(f"  config   : {config_path(home)}")
    if args.dry_run:
        say("Dry run: nothing written.")
        return 0
    if token is None and dotenv_get(env, TOKEN_VAR) is None:
        raise AdminError("No token stored. Run: printf '%s' \"$TOKEN\" | scripts/integrations/netapi-enable.sh account --token-stdin", 2)
    if token is not None:
        bak = backup(env)
        dotenv_set(env, TOKEN_VAR, token)
        if bak:
            say(f"  backup   : {bak.name} (private)")
    write_registration(home, account_registration())
    say("Account mode enabled. Reload the OpenClaw MCP runtime, then run: scripts/integrations/netapi-enable.sh diagnose --live")
    return 0


def cmd_public(args) -> int:
    home = runtime_home(args.home)
    env = env_path(home)
    say("NetAPI public (keyless) mode")
    say(f"  endpoint : {PUBLIC_URL}")
    if args.dry_run:
        say("Dry run: nothing written" + (" (token would be purged)." if args.purge_token else "."))
        return 0
    write_registration(home, public_registration())
    if args.purge_token and dotenv_get(env, TOKEN_VAR) is not None:
        backup(env)
        dotenv_set(env, TOKEN_VAR, None)
        say(f"  {TOKEN_VAR} removed from the private env file.")
    say("Public mode enabled. Reload the OpenClaw MCP runtime.")
    return 0


def rpc(url: str, payload: dict, token: str | None, timeout: float = 15.0):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": "2025-06-18", "User-Agent": "netclaw-netapi-diagnose/1"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return _parse_body(resp.read(), resp.headers.get("Content-Type", ""))


def list_tools(url: str, token: str | None) -> tuple[str | None, list[dict]]:
    """initialize, notifications/initialized, tools/list. No tool is ever called."""
    init = rpc(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                     "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "netclaw-netapi-diagnose", "version": "1"}}}, token)
    try:
        rpc(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, token)
    except urllib.error.HTTPError as err:
        if err.code not in (202, 400, 404, 405):
            raise
    body = rpc(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, token)
    tools = ((body or {}).get("result") or {}).get("tools")
    return ((init or {}).get("result") or {}).get("protocolVersion"), (tools if isinstance(tools, list) else [])


def finding(status: str, detail: str, hints=None) -> dict:
    assert status in FINDINGS
    return {"status": status, "detail": redact(detail), "hints": [redact(h) for h in (hints or [])]}


def cmd_diagnose(args) -> int:
    home = runtime_home(args.home)
    st = state(home)
    reg = st["registration"] or {}
    token = dotenv_get(env_path(home), TOKEN_VAR) if st["mode"] == "account" else None
    if st["mode"] == "absent":
        result = finding("NOT_ENABLED", "No netapi-mcp registration found.",
                         ["Run: scripts/install.sh --add netapi   (or scripts/integrations/netapi-enable.sh public)"])
    elif reg.get("transport") != "streamable-http":
        result = finding("WRONG_TRANSPORT", "Registration lacks transport: streamable-http; OpenClaw would try legacy SSE.",
                         ["Run: scripts/integrations/netapi-enable.sh public"])
    elif st["mode"] == "account" and not token:
        result = finding("TOKEN_UNSET", f"Account mode but {TOKEN_VAR} is not set in the private env file.",
                         ["printf '%s' \"$TOKEN\" | scripts/integrations/netapi-enable.sh account --token-stdin",
                          "or return to keyless: scripts/integrations/netapi-enable.sh public"])
    elif st["mode"] == "account" and st["env_mode"] is not None and st["env_mode"] & 0o077:
        result = finding("ENV_PERMISSIONS", f"Env file mode is {oct(st['env_mode'])}; expected 0600.",
                         [f"chmod 600 {st['env_path']}"])
    elif not args.live:
        result = finding("OK", f"Offline checks passed ({st['mode']} mode). No network check was performed; use --live.")
    else:
        try:
            version, tools = list_tools(reg["url"], token)
            names = {t.get("name") for t in tools}
            if not names:
                result = finding("ZERO_TOOLS", "Connected but the server lists no tools.")
            else:
                extra = "" if FREE_TOOLS <= names else " (some free tools missing)"
                result = finding("OK", f"Connected ({st['mode']} mode, protocol {version}); "
                                       f"{len(names)} tool(s){extra}: {', '.join(sorted(names))}")
        except urllib.error.HTTPError as err:
            if err.code in (401, 403):
                result = finding("AUTH_FAILURE", f"HTTP {err.code} from the account endpoint.",
                                 ["The token may be wrong, expired or revoked.",
                                  "Return to keyless with: scripts/integrations/netapi-enable.sh public"])
            elif err.code == 429:
                result = finding("TRANSPORT_FAILURE", "HTTP 429: rate limit reached for this client IP.",
                                 ["Wait; do not retry in a loop. Anonymous limits are per IP, shared behind NAT."])
            else:
                result = finding("TRANSPORT_FAILURE", f"HTTP {err.code} from the endpoint.")
        except (urllib.error.URLError, OSError, TimeoutError) as err:
            result = finding("TRANSPORT_FAILURE", f"Cannot reach endpoint: {type(err).__name__}.")
    report = {"mode": st["mode"], "endpoint": reg.get("url"), **result}
    if args.json:
        say(json.dumps(report, indent=2))
    else:
        say(f"status   : {report['status']}")
        say(f"mode     : {report['mode']}")
        say(f"endpoint : {report['endpoint']}")
        say(f"detail   : {report['detail']}")
        for h in report["hints"]:
            say(f"  hint   : {h}")
    return 0 if report["status"] == "OK" else 1


def cmd_policy_check(args) -> int:
    policy = load_policy(Path(args.policy) if args.policy else POLICY_PATH)
    if args.tools_file:
        data = json.loads(Path(args.tools_file).read_text())
        data = data.get("tools", data) if isinstance(data, dict) else data
        names = [t["name"] if isinstance(t, dict) else str(t) for t in data]
    elif args.live:
        home = runtime_home(args.home)
        st = state(home)
        url = (st["registration"] or {}).get("url") or PUBLIC_URL
        token = dotenv_get(env_path(home), TOKEN_VAR) if st["mode"] == "account" else None
        try:
            names = [t.get("name", "") for t in list_tools(url, token)[1]]
        except (urllib.error.URLError, OSError) as err:
            raise AdminError(f"Cannot list tools: {type(err).__name__}")
    else:
        raise AdminError("Provide --tools-file FILE or --live.", 2)
    result = classify(names, policy, require_verified=False)   # netapi policy has no verified field
    if args.json:
        say(json.dumps(result, indent=2))
    else:
        for bucket in ("allowed", "denied", "unlisted"):
            say(f"{bucket}: {', '.join(result[bucket]) or '-'}")
        for name in result["denied"] + result["unlisted"]:
            say(f"  defenseclaw tool block {SERVER_KEY} {name}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="runtime home (default ~/.openclaw)")
    common.add_argument("--dry-run", action="store_true", help="preview only; write nothing")
    common.add_argument("--json", action="store_true")
    p = argparse.ArgumentParser(prog="netapi-enable.sh", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", parents=[common]); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("account", parents=[common]); s.add_argument("--token-stdin", action="store_true"); s.set_defaults(fn=cmd_account)
    s = sub.add_parser("public", parents=[common]); s.add_argument("--purge-token", action="store_true"); s.set_defaults(fn=cmd_public)
    s = sub.add_parser("diagnose", parents=[common]); s.add_argument("--live", action="store_true"); s.set_defaults(fn=cmd_diagnose)
    s = sub.add_parser("policy-check", parents=[common]); s.add_argument("--tools-file"); s.add_argument("--live", action="store_true"); s.add_argument("--policy"); s.set_defaults(fn=cmd_policy_check)
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        for token in argv:
            if SECRET_FLAG.match(token):
                raise AdminError("Secrets are never accepted as arguments. Use --token-stdin or the hidden prompt.", 2)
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
