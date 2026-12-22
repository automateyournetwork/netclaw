#!/usr/bin/env python3
"""Operator-only approval helper for Proxmox two-person change sets (spec 286, contracts/approve-helper.md).

Shows the server's stored preview verbatim (control characters neutralised), asks for a typed confirmation,
then calls the matching approve tool with the approver's own bearer token. The token comes only from a hidden
prompt or one stdin line: never an argument, environment variable or file, and it is never printed.
Exit: 0 approved, 1 cancelled, 2 usage/connection, 3 refused before approving (incl. no terminal), 4 outcome unknown,
5 server refused the approval. The typed confirmation is always read from the controlling terminal.
"""
from __future__ import annotations

import argparse
import getpass
import importlib.util
import ipaddress
import json
import os
import re
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_PORT = "30031"
AWAITING = "planned"  # mecmcp's name for "created, awaiting a second principal"
KINDS = {  # kind -> (preview tool, approve tool)
    "guest": ("get_proxmox_change_set", "approve_proxmox_change_set"),
    "firewall": ("get_firewall_change_set", "approve_firewall_change"),
    "ha": ("get_ha_rule_change_set", "approve_ha_rule_change"),
}
UNSAFE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f  ‪-‮⁦-⁩]")


class Exit(Exception):
    def __init__(self, code: int, message: str = ""):
        super().__init__(message)
        self.code, self.message = code, message


UNKNOWN = 4


def unknown_message(opts: argparse.Namespace, why: str) -> str:
    return (f"OUTCOME UNKNOWN ({why}): the approval may or may not have been recorded. Do not retry blindly; read the change set "
            f"with `proxmox-approve.sh {opts.kind} ...` (no approval is sent without your typed confirmation) or the {KINDS[opts.kind][0]} tool "
            f"for change set {neutralise(opts.change_set_id)}.")


def neutralise(text: str) -> str:
    """Show control and bidi characters as \\xNN / \\uNNNN; newline and tab stay."""
    return UNSAFE.sub(lambda m: f"\\x{ord(m[0]):02x}" if ord(m[0]) < 256 else f"\\u{ord(m[0]):04x}", text)


def _mcp():
    # By path: this script may run under `python3 -I`, which keeps its own directory off sys.path.
    spec = importlib.util.spec_from_file_location("proxmox_enable", Path(__file__).with_name("proxmox_enable.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.mcp


def check_url(url: str, allow_remote: bool) -> None:
    parts = urlparse(url)
    host = parts.hostname or ""
    try:
        loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if parts.scheme not in ("http", "https"):
        raise Exit(2, f"unsupported URL {url!r}")
    if loopback:
        return
    if not allow_remote:
        raise Exit(2, "refusing a non-loopback URL (the approval path is loopback-only; --allow-remote with https overrides)")
    if parts.scheme != "https":
        raise Exit(2, "a remote server needs an https:// URL")


def tool_args(opts: argparse.Namespace) -> dict:
    """The arguments rustproxmoxmcp 1.1.0 expects for this kind (optional fields omitted when unset)."""
    if opts.kind == "guest":
        return {"cluster": opts.cluster, "vmid": opts.vmid, "change_set_id": opts.change_set_id}
    if opts.kind == "ha":
        return {"cluster": opts.cluster, "change_set_id": opts.change_set_id, "rule": opts.rule}
    optional = {key: getattr(opts, key) for key in ("node", "vmid", "name") if getattr(opts, key) is not None}
    return {"cluster": opts.cluster, "change_set_id": opts.change_set_id, "scope": opts.scope, "object": opts.object, **optional}


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse quotes the offending value; it could be a mistyped secret
        raise Exit(2, "usage: proxmox-approve.sh [--url URL] [--token-stdin] guest|firewall|ha ... (see --help); bad arguments")


def parse(argv: list) -> argparse.Namespace:
    parser = Parser(prog="proxmox-approve.sh", description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=f"http://127.0.0.1:{os.environ.get('PROXMOX_MCP_PORT') or DEFAULT_PORT}/mcp")
    parser.add_argument("--token-stdin", action="store_true", help="read the token from stdin; the typed confirmation still comes from /dev/tty")
    parser.add_argument("--allow-remote", action="store_true")
    sub = parser.add_subparsers(dest="kind", required=True)
    guest = sub.add_parser("guest", help="destroy, restore and snapshot change sets")
    guest.add_argument("cluster")
    guest.add_argument("vmid", type=int)
    guest.add_argument("change_set_id")
    firewall = sub.add_parser("firewall")
    firewall.add_argument("cluster")
    firewall.add_argument("change_set_id")
    firewall.add_argument("--scope", required=True, choices=["cluster", "node", "guest"])
    firewall.add_argument("--object", required=True)
    firewall.add_argument("--node")
    firewall.add_argument("--vmid", type=int)
    firewall.add_argument("--name")
    ha = sub.add_parser("ha")
    ha.add_argument("cluster")
    ha.add_argument("change_set_id")
    ha.add_argument("--rule", required=True)
    return parser.parse_args(argv)


def call(rpc, url: str, token: str, session: str, request_id: int, name: str, arguments: dict) -> tuple[bool, str]:
    """One tools/call; returns (is_error, text). Transport and JSON-RPC errors raise Exit."""
    reply, _ = rpc(url, token, {"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                                "params": {"name": name, "arguments": arguments}}, session)
    if "error" in reply:
        raise Exit(5, f"server error: {neutralise(str(reply['error'].get('message', reply['error'])))}")
    result = reply.get("result", {})
    text = "".join(part.get("text", "") for part in result.get("content", []))
    return bool(result.get("isError")), text


def run(opts: argparse.Namespace) -> None:
    check_url(opts.url, opts.allow_remote)
    try:
        tty_in, tty_out = open("/dev/tty"), open("/dev/tty", "w")
    except OSError:
        raise Exit(3, "approval needs a person at a terminal (no controlling tty); nothing was approved") from None
    token = (sys.stdin.readline().strip() if opts.token_stdin else getpass.getpass("Approver token (hidden): ").strip())
    if not token:
        raise Exit(2, "no approver token given")
    rpc, (preview_tool, approve_tool), arguments = _mcp(), KINDS[opts.kind], tool_args(opts)
    try:
        _, session = rpc(opts.url, token, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "netclaw-proxmox-approve", "version": "1"}}})
        rpc(opts.url, token, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
        failed, text = call(rpc, opts.url, token, session, 2, preview_tool, arguments)
        if failed:
            raise Exit(3, f"cannot read the change set: {neutralise(text)}")
        try:
            stored = json.loads(text)
        except ValueError:
            raise Exit(3, "the server returned an unreadable change set")
        state, preview = str(stored.get("state", "")), str(stored.get("preview") or "")
        if state.lower() != AWAITING:
            raise Exit(3, f"change set is {neutralise(state) or 'in an unknown state'}, not awaiting approval")
        if not preview.strip():
            raise Exit(3, "the change set has no stored preview; refusing to approve blind")
        print(f"change set: {neutralise(opts.change_set_id)}\ntarget: {opts.kind} {neutralise(json.dumps(arguments))}\n"
              f"state: {neutralise(state)}\nplan digest: {neutralise(str(stored.get('expected_digest') or 'none'))}")
        print("----- stored preview (verbatim) -----", neutralise(preview), "----- end preview -----", sep="\n")
        sys.stdout.flush()
        phrase = f"approve {opts.change_set_id}"
        prompt = f'Type "{phrase}" to approve, anything else cancels: '
        tty_out.write(prompt)
        tty_out.flush()
        answer = tty_in.readline().rstrip("\r\n")
        tty_out.write("\n")
        if answer != phrase:
            raise Exit(1, "cancelled; nothing was approved")
        opts.sent = True  # from here an interruption or lost reply leaves the outcome unknown
        failed, text = call(rpc, opts.url, token, session, 3, approve_tool, arguments)  # never retried
        if failed:
            raise Exit(5, f"the server refused the approval: {neutralise(text)}")
        try:
            state = str(json.loads(text)["state"])
        except (ValueError, KeyError, TypeError):
            state = ""
        if state.lower() != "approved":
            raise Exit(UNKNOWN, unknown_message(opts, f"the reply did not confirm approval (state {neutralise(state) or 'missing'})"))
    except urllib.error.HTTPError as err:
        refused = err.code in (401, 403)  # definitely not approved
        raise Exit(5 if refused else UNKNOWN if opts.sent else 2,
                   f"server answered HTTP {err.code}" if refused or not opts.sent else unknown_message(opts, f"HTTP {err.code}"))
    except (urllib.error.URLError, OSError, ValueError) as err:
        raise Exit(UNKNOWN if opts.sent else 2,
                   unknown_message(opts, "the reply was lost") if opts.sent else f"cannot talk to {opts.url}: {neutralise(str(err))}")
    # The approve response does not name the approver; the server's audit trail and the change set carry it.
    print(f"receipt: change_set={neutralise(opts.change_set_id)} state={neutralise(state)} "
          f"at={datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} (approver identity is recorded by the server)")


def main(argv: list | None = None) -> int:
    """Entry point; returns the process exit code."""
    opts = None
    try:
        opts = parse(sys.argv[1:] if argv is None else argv)
        opts.sent = False
        run(opts)
    except Exit as stop:
        if stop.message:
            print(stop.message, file=sys.stderr)
        return stop.code
    except (EOFError, KeyboardInterrupt):
        if opts is not None and opts.sent:
            print(unknown_message(opts, "interrupted after the approval was sent"), file=sys.stderr)
            return UNKNOWN
        print("cancelled; nothing was approved", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
