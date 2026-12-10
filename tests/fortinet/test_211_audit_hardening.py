"""Spec 211 security-audit regressions for fortinet-mcp. Runs with NO appliance.

Appendix D: audit() message redaction and value-pattern redaction.
F-045: whitespace-only env vars are not a configured plane.
F-060: diamond-shaped group graphs expand every branch; only true cycles flag.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "mcp-servers", "fortinet-mcp"))

_AUDIT = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
os.environ["FORTINET_AUDIT_LOG"] = _AUDIT.name

import credentials  # noqa: E402
from envelope import Outcome, Plane, _redact_text, emit  # noqa: E402
from planes import manager  # noqa: E402
from transport.jsonrpc import JsonRpcError  # noqa: E402

FAILURES: list[str] = []
SECRETS = ("hunter2", "s3cr3t-token-value", "eyJhbGciOiJIUzI1NiJ9abc", "k-998877665544")


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"  PASS  {name}")
    else:
        FAILURES.append(f"{name}: {detail}")
        print(f"  FAIL  {name} — {detail}")


def records() -> list[dict]:
    with open(_AUDIT.name, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def test_message_and_values_redacted() -> None:
    open(_AUDIT.name, "w").close()
    emit(Plane.DEVICE, source="fgt", outcome=Outcome.REQUEST_FAILED, tool="t1",
         message="HTTP 401 from https://admin:hunter2@fgt.example/api/v2 "
                 "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9abc access_token=s3cr3t-token-value",
         scope={"device": "fw1", "vdom": "root", "authorization": "k-998877665544",
                "nested": {"url": "https://x:hunter2@h/"}})
    raw = open(_AUDIT.name, encoding="utf-8").read()
    leaked = [s for s in SECRETS if s in raw]
    check("no credential survives in the audit line", not leaked, f"leaked {leaked}: {raw}")
    rec = records()[0]
    check("non-secret context is kept", "fgt.example" in rec["message"] and rec["scope"]["device"] == "fw1",
          str(rec))
    check("authorization key redacted", rec["scope"]["authorization"] == "<redacted>", str(rec["scope"]))


def test_quoted_pair_shapes_redacted() -> None:
    """JSON-RPC error bodies and Python reprs: quoted keys, quoted values with
    spaces and escaped quotes are redacted whole (independent review, spec 211)."""
    cases = {
        '{"passwd": "hunter2"}': "hunter2",
        "{'access_token': 'abc123456'}": "abc123456",
        'password="my secret pw" then': "secret pw",
        '{"api_key": "a\\"b c", "adom": "root"}': "b c",
        "{'session': 'S\\'X Y'}": "X Y",
        "password = 'two words'": "two words",
        "url?access_token=s3cr3t&x=1": "s3cr3t",
    }
    for text, secret in cases.items():
        out = _redact_text(text)
        check(f"pair redacted: {text}", secret not in out and "<redacted>" in out, out)
    kept = '{"adom": "root", "device": "fw1"} then'
    check("non-secret pairs untouched", _redact_text(kept) == kept, _redact_text(kept))
    check("tail after a quoted secret kept", _redact_text('password="a b" rest').endswith(" rest"),
          _redact_text('password="a b" rest'))
    open(_AUDIT.name, "w").close()
    emit(Plane.MANAGER, source="fmg", outcome=Outcome.REQUEST_FAILED, tool="t2",
         message="JSON-RPC error {'access_token': 'abc123456', \"passwd\": \"hunter2\"} "
                 'password="my secret pw"')
    raw = open(_AUDIT.name, encoding="utf-8").read()
    check("audit message carries none of the review's leak shapes",
          not any(s in raw for s in ("abc123456", "hunter2", "secret pw")), raw)


def test_whitespace_env_not_configured() -> None:
    saved = {k: os.environ.get(k) for pair in credentials.PLANE_ENV.values() for k in pair}
    try:
        for host_var, token_var in credentials.PLANE_ENV.values():
            os.environ[host_var] = "   "
            os.environ[token_var] = "\t"
        check("whitespace-only vars are not a configured plane", credentials.configured_planes() == [],
              str(credentials.configured_planes()))
        host_var, token_var = credentials.PLANE_ENV[Plane.DEVICE]
        os.environ[host_var], os.environ[token_var] = "fgt.example", "tok"
        check("real values still count", credentials.configured_planes() == [Plane.DEVICE],
              str(credentials.configured_planes()))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class FakeClient:
    source = "fmg-fixture"

    def __init__(self, objects: dict) -> None:
        self.objects = objects
        self.calls: list[str] = []

    async def call(self, method: str, url: str, **params):
        self.calls.append(url)
        name = url.rsplit("/", 1)[-1]
        kind = url.rsplit("/", 2)[-2]
        entry = self.objects.get((kind, name))
        if entry is None:
            raise JsonRpcError("object does not exist")
        return [entry]


def _flags(node: dict) -> list[str]:
    found = [node["name"]] if node.get("cycle_or_depth_limit") else []
    for member in node.get("members", []):
        found += _flags(member)
    return found


def test_diamond_expands_both_branches() -> None:
    objects = {
        ("addressgrp", "GRP_A"): {"member": ["GRP_B", "GRP_C"]},
        ("addressgrp", "GRP_B"): {"member": ["GRP_D"]},
        ("addressgrp", "GRP_C"): {"member": ["GRP_D"]},
        ("addressgrp", "GRP_D"): {"member": ["h1"]},
        ("address", "h1"): {"subnet": "192.0.2.1/32"},
    }
    client = FakeClient(objects)
    result = asyncio.run(manager.resolve_object(client, "root", "GRP_A"))
    tree = result["data"]["object"]
    leaves = [m["members"][0]["members"][0].get("value") for m in tree["members"]]
    check("both branches of a diamond reach the shared subgroup's members",
          leaves == ["192.0.2.1/32", "192.0.2.1/32"], json.dumps(tree))
    check("diamond is not flagged as a cycle", _flags(tree) == [], str(_flags(tree)))
    check("shared group fetched once", client.calls.count(
        "/pm/config/adom/root/obj/firewall/addressgrp/GRP_D") == 1, str(client.calls))


def test_true_cycle_still_flagged() -> None:
    objects = {
        ("addressgrp", "GRP_A"): {"member": ["GRP_B"]},
        ("addressgrp", "GRP_B"): {"member": ["GRP_A"]},
    }
    result = asyncio.run(manager.resolve_object(FakeClient(objects), "root", "GRP_A"))
    check("a real cycle is still flagged", _flags(result["data"]["object"]) == ["GRP_A"],
          json.dumps(result["data"]))


if __name__ == "__main__":
    print("spec 211 — audit redaction, posture accuracy, group expansion")
    test_message_and_values_redacted()
    test_quoted_pair_shapes_redacted()
    test_whitespace_env_not_configured()
    test_diamond_expands_both_branches()
    test_true_cycle_still_flagged()
    os.unlink(_AUDIT.name)
    if FAILURES:
        print(f"\n{len(FAILURES)} FAILURE(S)")
        sys.exit(1)
    print("\nall passed")
