"""Offline bounded-subnet contracts. Pass --subnet DIRECTORY to exercise real stdio."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from bgp.federation import protected_calculator as calc
from bgp.federation.protected_runtime import RuntimeRefused
from workflow_studio import mcp_lab, subnet_provider as provider
from workflow_studio.bgp import Refused

V4 = "192.0.2.0/31"
V6 = "::/0"
CASES = {V4: "2", "0.0.0.0/0": "4294967296", "255.255.255.255/32": "1",
         "2001:db8::/127": "2", V6: str(2**128), "ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff/128": "1"}


def listing():
    return {"tools": [dict(name=tool, inputSchema={
        "type": "object", "required": ["cidr"], "properties": {"cidr": {"type": "string"}}})
        for tool in provider.TOOLS.values()]}


def response():
    return calc.expected_summary(provider.TOOLS[6], {"cidr": V6})


class SubnetContracts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name).resolve()
        self.root = self.directory / "subnet-mcp"
        self.source = self.root / provider.SOURCE
        self.source.parent.mkdir(parents=True, mode=0o700)
        self.root.chmod(0o700)
        patch_bytes = (ROOT / "scripts/patches/subnet-calculator-bounded.patch").read_bytes()
        raw = b"".join(line[1:] for line in patch_bytes.splitlines(True)[3:] if line[:1] in (b"+", b" "))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), calc.SUMMARY_SOURCE_SHA256)
        self.source.write_bytes(raw)
        self.source.chmod(0o600)
        self.schema = self.root / "schemas.sha256"
        self.schema.write_text(provider._schemas(listing()))
        self.schema.chmod(0o600)
        runtime = patch.object(provider, "_runtime", return_value="a" * 64)
        self.runtime = runtime.start()
        self.addCleanup(runtime.stop)

    def test_normalizes_prefixes_but_never_widens_a_host(self):
        self.assertEqual(provider.normalize("2001:0DB8:0000::/48"), "2001:db8::/48")
        for cidr in CASES:
            self.assertEqual(provider.normalize(cidr), cidr)
        for bad in (None, True, 1, {}, "", "192.0.2.1", "192.0.2.1/24", "192.0.2.0/255.255.255.0",
                    "0.0.0.0/00", "192.0.2.0/33", "2001:db8::1/48", "fe80::%eth0/64",
                    "::ffff:192.0.2.0/120", "::ffff:c000:200/120", "::/129", V4 + "\n", V4 + " extra"):
            with self.subTest(cidr=bad), self.assertRaises(Refused):
                provider.normalize(bad)

    def test_offline_binding_pins_target_and_runtime(self):
        with patch.object(provider, "_invoke") as launch:
            pin = provider.binding(self.directory, V4)
            self.assertEqual(pin, provider.binding(self.directory, V4))
            self.assertNotEqual(pin, provider.binding(self.directory, "192.0.2.2/31"))
            self.assertNotEqual(pin, provider.binding(self.directory, V6))
            self.runtime.return_value = "b" * 64
            with self.assertRaises(Refused):
                provider.read(self.directory, V4, pin, [])
            launch.assert_not_called()

    def test_tampered_source_and_untrusted_storage(self):
        pin = provider.binding(self.directory, V4)
        with patch.object(provider, "_invoke") as launch:
            self.schema.write_text("c" * 64)
            with self.assertRaises(Refused):
                provider.read(self.directory, V4, pin, [])
            self.source.write_bytes(b"wrong")
            with self.assertRaises(Refused):
                provider.binding(self.directory, V4)
            self.source.rename(self.root / "elsewhere")
            self.source.symlink_to(self.root / "elsewhere")
            with self.assertRaises(Refused):
                provider.binding(self.directory, V4)
            launch.assert_not_called()

    def test_private_manifest_is_revalidated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()
            manifest = path / "python.json"
            manifest.write_text("{}")
            manifest.chmod(0o600)
            with patch.object(provider, "_runtime", new=ORIGINAL_RUNTIME), self.assertRaises(ValueError):
                provider._runtime(path)

    def test_runtime_refusals_are_sanitized_for_chat(self):
        self.runtime.side_effect = RuntimeRefused("private-policy-code")
        for method, args in ((provider.binding, ()), (provider.read, ("x", []))):
            with self.subTest(name=method.__name__), self.assertRaises(Refused) as caught:
                method(self.directory, V4, *args)
            self.assertNotIn("private-policy-code", str(caught.exception))

    def test_discovery_checks_both_tools_and_exact_cidr_contract(self):
        for mutation in (lambda d: d.update(nextCursor="more"),
                         lambda d: d["tools"].pop(),
                         lambda d: d["tools"][0].update(name="other"),
                         lambda d: d["tools"][1]["inputSchema"].update(required=[]),
                         lambda d: d["tools"][1]["inputSchema"]["properties"].update(command={}),
                         lambda d: d["tools"][0]["inputSchema"]["properties"]["cidr"].update(type="integer")):
            data = listing()
            mutation(data)
            with self.assertRaises(Refused):
                provider._schemas(data)

    def test_exact_large_count_and_text_or_structured_response(self):
        for reply in (dict(content=[dict(type="text", text=json.dumps(response()))]),
                      dict(structuredContent=response()), dict(structuredContent=dict(result=response()))):
            result = provider._verified(provider.TOOLS[6], V6, reply)
            self.assertEqual(result["kind"], "subnet")
            self.assertEqual(result["cidr"], V6)
            self.assertEqual(result["address_count"], str(2**128))
            self.assertEqual(result["subnets_64"], str(2**64))
            self.assertIsNone(result["next_subnet"])
            self.assertIsNone(result["previous_subnet"])

    def test_schema_drift_prevents_call(self):
        proc = type("Wire", (), {"stdout": None, "stdin": None})()
        meta = {"serverInfo": {"name": "Subnet Calculator MCP"}, "capabilities": {"tools": {}},
                "protocolVersion": "2025-06-18"}
        altered = listing()
        altered["tools"][0]["inputSchema"]["title"] = "changed"
        with patch.object(mcp_lab, "exchange", AsyncMock(side_effect=[meta, None, altered])) as exchange:
            with self.assertRaises(Refused):
                asyncio.run(provider._exchange(proc, provider._schemas(listing()), provider.TOOLS[6], V6))
            self.assertEqual(exchange.await_count, 3)

    def test_call_and_marker(self):
        proc = type("Wire", (), {"stdout": None, "stdin": None})()
        meta = {"serverInfo": {"name": "Subnet Calculator MCP"}, "capabilities": {"tools": {}},
                "protocolVersion": "2025-06-18"}
        with patch.object(mcp_lab, "exchange", AsyncMock(side_effect=[
                meta, None, listing(), dict(structuredContent=response())])) as exchange:
            result, ms = asyncio.run(provider._exchange(proc, provider._schemas(listing()), provider.TOOLS[6], V6))
            self.assertEqual(exchange.await_count, 4)
            self.assertEqual(exchange.await_args.args[2:], ("tools/call", {
                "name": "subnet_calculator_v6", "arguments": {"cidr": V6}}, 3))
        providers = []
        with patch.object(provider, "_invoke", AsyncMock(return_value=(result, ms))) as invoke:
            pin = provider.binding(self.directory, V6)
            self.assertEqual(provider.read(self.directory, V6, pin, providers), result)
            invoke.assert_awaited_once()
        self.assertEqual(providers, [dict(provider="subnet-calc-mcp", tool="subnet_calculator_v6", calls=1, ms=ms)])

    def test_unconfirmed_or_corrupted_arithmetic_never_falls_back(self):
        pin = provider.binding(self.directory, V6)
        for bad in (dict(response(), address_count="2"), dict(response(), answer="private"),
                    dict(response(), family=True), dict(response(), prefix_length=False), {}):
            with self.assertRaises(ValueError):
                provider._verified(provider.TOOLS[6], V6, dict(structuredContent=bad))
        for error in (TimeoutError("private"), ValueError("private"), OSError("private")):
            providers = []
            with patch.object(provider, "_invoke", AsyncMock(side_effect=error)) as invoke:
                with self.assertRaises(Refused) as failure:
                    provider.read(self.directory, V6, pin, providers)
                self.assertNotIn("private", str(failure.exception))
                self.assertEqual(providers, [])
                invoke.assert_awaited_once()


ORIGINAL_RUNTIME = provider._runtime


def live(directory):
    check = unittest.TestCase()
    for cidr, count in CASES.items():
        pin = provider.binding(directory, cidr)
        events = []
        result = provider.read(directory, cidr, pin, events)
        check.assertEqual(result["address_count"], count)
        check.assertEqual(result["cidr"], cidr)
        check.assertEqual(len(events), 1)
        check.assertEqual(events[0]["tool"], provider.TOOLS[result["family"]])
        if result["family"] == 4:
            check.assertEqual(result["usable_count"], count if int(count) <= 2 else str(int(count) - 2))
        print(cidr, count, events[0]["tool"], "verified", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--subnet":
        live(Path(sys.argv[2]))
    else:
        unittest.main()
