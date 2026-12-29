#!/usr/bin/env python3
"""Operator-only approval helper for UniFi two-person change sets (spec 305, contracts/approve-helper.md).

Shows the server's stored preview verbatim (control characters neutralised), asks for a typed confirmation,
then calls unifi_approve_change_set with expected_digest set to the plan_digest it printed with the approver's own bearer token. The token comes only from a hidden
prompt or one stdin line: never an argument, environment variable or file, and it is never printed.
Exit: 0 approved, 1 cancelled, 2 usage/connection, 3 refused before approving (incl. no terminal), 4 outcome unknown,
5 server refused the approval. The typed confirmation is always read from the controlling terminal.
"""
from __future__ import annotations

import argparse
import getpass
import http.client
import importlib.util
import ipaddress
import json
import os
import re
import sys
import time
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_PORT = "30033"
AWAITING = "planned"  # the server's name for "created, awaiting a second principal"
PREVIEW_TOOL, APPROVE_TOOL = "unifi_get_change_set", "unifi_approve_change_set"
UNSAFE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


class Exit(Exception):
    def __init__(self, code: int, message: str = ""):
        super().__init__(message)
        self.code, self.message = code, message


UNKNOWN = 4


def unknown_message(opts: argparse.Namespace, why: str) -> str:
    return (f"OUTCOME UNKNOWN ({why}): the approval may or may not have been recorded. Do not retry blindly; read the change set "
            f"with `unifi-approve.sh {neutralise(opts.controller)} ...` (no approval is sent without your typed confirmation) or the {PREVIEW_TOOL} tool "
            f"for change set {neutralise(opts.change_set_id)}.")


def neutralise(text: str) -> str:
    """Show control and bidi characters as \\xNN / \\uNNNN; newline and tab stay."""
    return UNSAFE.sub(lambda m: f"\\x{ord(m[0]):02x}" if ord(m[0]) < 256 else f"\\u{ord(m[0]):04x}", text)


def _mcp():
    # By path: this script may run under `python3 -I`, which keeps its own directory off sys.path.
    spec = importlib.util.spec_from_file_location("unifi_enable", Path(__file__).with_name("unifi_enable.py"))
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


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse quotes the offending value; it could be a mistyped secret
        raise Exit(2, "usage: unifi-approve.sh [--url URL] [--token-stdin] <controller> <change_set_id> (see --help); bad arguments")


def parse(argv: list) -> argparse.Namespace:
    """Parse the command line; the default URL reads UNIFI_MCP_PORT from this process's environment only."""
    parser = Parser(prog="unifi-approve.sh", description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=f"http://127.0.0.1:{os.environ.get('UNIFI_MCP_PORT') or DEFAULT_PORT}/mcp")
    parser.add_argument("--token-stdin", action="store_true", help="read the token from stdin; the typed confirmation still comes from /dev/tty")
    parser.add_argument("--allow-remote", action="store_true")
    parser.add_argument("controller")
    parser.add_argument("change_set_id")
    return parser.parse_args(argv)


def call(rpc, url: str, token: str, session: str, request_id: int, name: str, arguments: dict) -> tuple[bool, str]:
    """One tools/call; returns (is_error, text). Transport and JSON-RPC errors raise Exit."""
    reply, _ = rpc(url, token, {"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                                "params": {"name": name, "arguments": arguments}}, session)
    if not isinstance(reply, dict):
        raise ValueError("malformed reply")
    if "error" in reply:
        error = reply["error"]
        if not isinstance(error, dict) or not error.get("message"):
            raise ValueError("malformed error")  # no evidence of a refusal: after the approve call the outcome is unknown
        raise Exit(5, f"server error: {neutralise(str(error['message']))}")
    result = reply.get("result")
    content = result.get("content") if isinstance(result, dict) else None
    if not isinstance(result, dict) or not isinstance(content or [], list) or not all(isinstance(part, dict) for part in content or []):
        raise ValueError("malformed reply")  # after the approve call this is an unknown outcome, not a crash
    structured = result.get("structuredContent")
    text = json.dumps(structured) if isinstance(structured, dict) and not result.get("isError") else \
        "".join(str(part.get("text", "")) for part in content or [])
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
    rpc, arguments = _mcp(), {"controller": opts.controller, "change_set_id": opts.change_set_id}
    try:
        _, session = rpc(opts.url, token, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "netclaw-unifi-approve", "version": "1"}}})
        rpc(opts.url, token, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
        failed, text = call(rpc, opts.url, token, session, 2, PREVIEW_TOOL, arguments)
        if failed:
            raise Exit(3, f"cannot read the change set: {neutralise(text)}")
        try:
            stored = json.loads(text)
        except ValueError:
            raise Exit(3, "the server returned an unreadable change set")
        state, preview = str(stored.get("state", "")), str(stored.get("preview") or "")
        if state.lower() != AWAITING:
            raise Exit(3, f"change set is {neutralise(state) or 'in an unknown state'}, not awaiting approval")
        expires, digest = stored.get("expires_at_unix"), str(stored.get("plan_digest") or "")
        if not isinstance(expires, int) or isinstance(expires, bool) or expires <= time.time():
            raise Exit(3, "the change set has expired or has no readable expiry; nothing was approved")
        if not digest:
            raise Exit(3, "the change set has no plan digest; refusing to approve blind")
        if not preview.strip():
            raise Exit(3, "the change set has no stored preview; refusing to approve blind")
        print(f"change set: {neutralise(opts.change_set_id)}\ncontroller: {neutralise(str(stored.get('controller') or opts.controller))}\n"
              f"creator: {neutralise(str(stored.get('creator') or 'unknown'))}\nstate: {neutralise(state)}\n"
              f"expires: {datetime.fromtimestamp(expires, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\nplan digest: {neutralise(digest)}")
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
        failed, text = call(rpc, opts.url, token, session, 3, APPROVE_TOOL, {**arguments, "expected_digest": digest})  # never retried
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
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as err:  # IncompleteRead is not an OSError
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
