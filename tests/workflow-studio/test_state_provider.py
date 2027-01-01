"""Real state client and private files with an offline scripted MCP peer."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import cml, mcp_lab, mcp_provider, state_mcp as state, state_provider
from workflow_studio.bgp import Refused

PRIVATE = "private-fixture-only"


def learned(device):
    return dict(device=device, taken=1234.5, learned=dict(
        bgp=dict(info=dict(vrf={"default": {"neighbor": PRIVATE}}), exclude=["uptime"])))


def outcome(changes=0, errors=0):
    return dict(state="changed" if changes or errors else "unchanged",
                changes=[PRIVATE] * min(changes, 200), changes_total=changes,
                error_counters_up=[PRIVATE] * min(errors, 200), ignored_fields=["uptime"])


class Peer:
    def __init__(self, work, tool, reference, names):
        self.stdout = self.stdin = self
        self.close, self.wait, self.kill = Mock(), AsyncMock(return_value=0), Mock()
        self.writes, self.names, self.tool = [], names, tool
        self.meta = dict(protocolVersion="2025-06-18", capabilities={"tools": {}},
                         serverInfo=dict(name="pyats-mcp"))
        params = ["device_name", "name"] + (["features"] if tool == state.SNAPSHOT else [])
        self.listing = dict(tools=[
            dict(name=mcp_lab.LIST, inputSchema=dict(type="object", properties={})),
            dict(name=tool, inputSchema=dict(type="object", properties=dict.fromkeys(params, {}),
                                             required=params))])
        self.calls = [dict(status="completed", devices={name: dict(os="iosxe") for name in names})]
        self.files = []
        for name in names:
            path = work / "state" / f"{name}@{reference}.json"
            self.files.append(path)
            base = dict(status="completed", device=name, name=reference)
            if tool == state.SNAPSHOT:
                path.write_text(json.dumps(learned(name)))
                self.calls.append(dict(base, features=dict(bgp="saved"), taken=1234.5))
            else:
                self.calls.append(dict(base, overall="unchanged", results=dict(bgp=outcome())))

    def write(self, raw):
        self.writes.append(json.loads(raw))

    async def drain(self):
        pass

    async def readline(self):
        number = self.writes[-1]["id"]
        if number <= 2:
            value = self.meta if number == 1 else self.listing
        else:
            value = dict(content=[dict(type="text", text=json.dumps(self.calls[number - 3]))])
        return json.dumps(dict(jsonrpc="2.0", id=number, result=value)).encode() + b"\n"


class StateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.umask, os.umask(0o077))
        self.directory = Path(tmp.name).resolve()
        self.spec = dict(routers=["R1", "R2"], mcp="fixture", binding={"lab": "fixture"})
        self.reference = "test-ref"
        self.path = self.directory / "bgp-snapshots/test-ref.json"
        self.providers, self.peers = [], []
        self.change = lambda peer: None
        self.check = self.patch(patch.object(mcp_lab, "verify_runtime", return_value=self.directory))
        self.capacity = self.patch(patch.object(cml, "capacity", side_effect=lambda spec, _: len(spec["routers"])))
        self.launch = self.patch(patch.object(asyncio, "create_subprocess_exec", side_effect=self.start_peer))

    def patch(self, edit):
        self.addCleanup(edit.stop)
        return edit.start()

    def start_peer(self, *args, env, cwd, **kwargs):
        self.assertEqual(args[3], str(state.SERVER))
        self.assertEqual(json.loads(env["STUDIO_SCOPE"]), self.spec)
        self.assertEqual(env["HOME"], str(cwd))
        self.assertEqual(cwd.parent, self.directory)
        self.assertNotIn("PYATS_TESTBED_PATH", env)
        peer = Peer(cwd, args[-1], env["STUDIO_STATE_REF"], self.spec["routers"])
        self.peers.append(peer)
        self.change(peer)
        return peer

    def capture(self):
        return state.capture(self.directory, self.spec, self.reference, self.providers)

    def pin(self):
        return state.pin(self.directory, self.spec, self.reference)

    def compare(self, digest):
        return state.compare(self.directory, self.spec, self.reference, digest, self.providers)

    def test_six_devices_separate_processes_private_state_and_exact_calls(self):
        self.spec["routers"] = [f"R{i}" for i in range(6)]
        snapshot = self.capture()
        digest = self.pin()
        self.assertEqual(snapshot, dict(kind="snapshot", devices=6, digest=digest))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o400)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        before = self.path.read_bytes()

        def copies(peer):
            for name, file in zip(peer.names, peer.files):
                self.assertEqual(json.loads(file.read_bytes()), learned(name))
                self.assertEqual(file.stat().st_mode & 0o777, 0o400)
                self.assertNotEqual(file.parent, self.path.parent)

        self.change = copies
        result = self.compare(digest)
        self.assertEqual(result["devices"], 6)
        self.assertEqual(result["changed"] + result["errors"] + result["unknown"], 0)
        self.assertFalse(result["truncated"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.capacity.call_count, 2)
        self.assertEqual(self.check.call_count, 2)
        self.assertEqual(self.launch.await_count, 2)
        self.assertNotEqual(self.peers[0].files[0].parent, self.peers[1].files[0].parent)
        self.assertEqual([p["tool"] for p in self.providers],
                         [mcp_lab.LIST] + [state.SNAPSHOT] * 6 + [mcp_lab.LIST] + [state.COMPARE] * 6)
        self.assertNotIn(PRIVATE, json.dumps([snapshot, result, self.providers]))
        for peer in self.peers:
            peer.close.assert_called_once()
            self.assertFalse(peer.files[0].parent.exists())
            for name, message in zip(peer.names, peer.writes[4:], strict=True):
                args = dict(name=self.reference, device_name=name)
                if peer.tool == state.SNAPSHOT:
                    args.update(features=["bgp"])
                self.assertEqual(message["params"], dict(name=peer.tool, arguments=args))

    def test_comparison_preserves_errors_unknown_and_truncation_without_raw_data(self):
        digest = self.capture()["digest"]

        def changed(peer):
            peer.calls[1].update(overall="changed", results=dict(bgp=outcome(201, 3)))
            peer.calls[2].update(overall="incomplete", results=dict(bgp=dict(state="unknown", error=PRIVATE)))

        self.change = changed
        row = self.compare(digest)
        self.assertEqual((row["changed"], row["changes"], row["errors"], row["unknown"]), (1, 201, 3, 1))
        self.assertTrue(row["truncated"])
        self.assertNotIn(PRIVATE, json.dumps(row))
        self.assertTrue(state._outcome(dict(overall="changed", results=dict(bgp=outcome(errors=200))))["truncated"])
        self.change = lambda p: p.calls[1].update(overall="no_data", results=dict(bgp=dict(state="empty")))
        self.assertEqual(self.compare(digest)["unknown"], 1)

    def test_digest_ignores_timer_churn_but_binds_per_device_changes(self):
        digest = self.capture()["digest"]
        stable = self.compare(digest)["digest"]
        self.change = lambda p: p.calls[1]["results"]["bgp"].update(ignored_fields=[])
        self.assertEqual(self.compare(digest)["digest"], stable)
        results = []
        for index in [1, 2]:
            self.change = lambda p: p.calls[index].update(overall="changed", results=dict(bgp=outcome(errors=1)))
            row = self.compare(digest)
            self.assertEqual((row["changed"], row["errors"]), (1, 1))
            self.assertNotEqual(row["digest"], stable)
            results.append(row["digest"])
        self.assertNotEqual(*results)

    def test_invalid_scope_and_reference_before_read(self):
        for name in ("../escape", "bad/path", "a" * 33, ".a", "", "A", "a\n", None):
            with self.subTest(name=name), self.assertRaises(Refused):
                state.capture(self.directory, self.spec, name, self.providers)
        for names in ([], ["R1", "R1"], ["../R1"], ["a@b"], [f"R{i}" for i in range(7)]):
            self.spec["routers"] = names
            with self.assertRaises(Refused):
                self.capture()
        self.launch.assert_not_called()

    def test_no_overwrite_or_concurrent_claim(self):
        self.path.parent.mkdir(mode=0o700)
        with state._exclusive(self.path.parent), self.assertRaises(Refused):
            self.capture()
        self.capture()
        before = self.path.read_bytes()
        with self.assertRaises(Refused):
            self.capture()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.launch.await_count, 1)

    def test_duplicate_or_changed_scope_and_tamper_refused_before_device_call(self):
        digest = self.capture()["digest"]
        with self.assertRaises(Refused):
            self.compare("a" * 64)
        with patch.dict(self.spec, binding=dict(lab="other")), self.assertRaises(Refused):
            self.pin()
        with patch.dict(mcp_lab.PINS, other="unreviewed"), self.assertRaises(Refused):
            self.pin()
        self.path.chmod(0o600)
        with self.assertRaises(Refused):
            self.pin()
        self.path.write_bytes(self.path.read_bytes().replace(b"private-fixture", b"modified-fixture"))
        self.path.chmod(0o400)
        with self.assertRaises(Refused):
            self.compare(digest)
        self.assertEqual(self.launch.await_count, 1)

    def test_refuse_symlink_and_public_storage(self):
        target = self.directory / "somewhere"
        target.mkdir(mode=0o700)
        self.path.parent.symlink_to(target)
        with self.assertRaises(Refused):
            self.capture()
        self.path.parent.unlink()
        self.path.parent.mkdir()
        self.path.parent.chmod(0o755)
        with self.assertRaises(Refused):
            self.capture()
        self.path.parent.chmod(0o700)
        self.path.symlink_to(target / "absent-file")
        with self.assertRaises(Refused):
            self.capture()
        self.launch.assert_not_called()

    def test_no_partial_snapshot_or_diagnostic_leak(self):
        for invalid in (
            lambda p: p.calls[1].update(features={"bgp": "empty"}),
            lambda p: p.calls[2].update(status="error", error=PRIVATE),
            lambda p: p.calls[2].update(status="partial", failed={"bgp": PRIVATE}),
            lambda p: p.calls[2].update(name="unknown"),
            lambda p: p.calls[2].update(device="R1"),
            lambda p: p.calls[2].update(taken=4567.5),
            lambda p: p.calls[1].update(features={"bgp": "saved", "other": "saved"}),
            lambda p: p.files[1].unlink(),
            lambda p: p.files[1].write_text(json.dumps(dict(learned("R2"), learned=dict(bgp=dict(info={}, exclude=[]))))),
            lambda p: p.files[1].write_text(json.dumps(dict(learned("R2"), learned={"other": {}}))),
        ):
            self.change = invalid
            with self.assertRaises(Refused) as caught:
                self.capture()
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.assertFalse(self.path.exists())

    def test_transport_failures_and_unexpected_schema(self):
        for invalid in (
            lambda p: p.meta["serverInfo"].update(name="other"),
            lambda p: p.listing.update(nextCursor="more"),
            lambda p: p.listing["tools"].append(dict(name="other")),
            lambda p: p.listing["tools"][1]["inputSchema"]["properties"].update(cli={}),
            lambda p: p.calls[0]["devices"].pop("R1"),
            lambda p: p.calls[0]["devices"]["R2"].update(os="other"),
            lambda p: setattr(p, "readline", AsyncMock(side_effect=TimeoutError(PRIVATE))),
        ):
            self.change = invalid
            with self.assertRaises(Refused):
                self.capture()
            self.peers[-1].close.assert_called_once()
            self.assertFalse(self.path.exists())

    def test_ambiguous_changes_rejected(self):
        for patch_row in [dict(changes_total=True), dict(changes_total=2), dict(state="unsupported"),
                          dict(state="unchanged"), dict(ignored_fields=None), dict(changes=[1])]:
            reply = dict(overall="changed", results=dict(bgp={**outcome(1), **patch_row}))
            with self.assertRaises(Refused):
                state._outcome(reply)

    def test_capacity_failure_prevents_launch(self):
        self.capacity.side_effect = Refused("No capacity.")
        with self.assertRaises(Refused):
            self.capture()
        self.launch.assert_not_called()

    def test_adapter_exposes_only_requested_operation_with_exact_scope(self):
        work = self.directory / "work"
        work.mkdir()
        (work / "state").mkdir()
        sdk = Mock()
        server = sdk.MCPServer.return_value
        calls = {}

        def record(fn):
            calls[fn.__name__] = fn
            return fn

        server.tool.return_value = record
        upstream = SimpleNamespace(pyats_list_devices=AsyncMock(return_value="{}"),
                                   pyats_state_snapshot=AsyncMock(return_value="{}"),
                                   pyats_state_compare=AsyncMock(return_value="{}"))
        self.patch(patch.dict(sys.modules, {"mcp.server.mcpserver": sdk, "pyats_mcp_server": upstream}))
        self.patch(patch.object(mcp_provider, "testbed", return_value=work / "testbed.yaml"))
        self.patch(patch.object(Path, "cwd", return_value=work))
        self.patch(patch.object(sys, "path", sys.path.copy()))
        self.patch(patch.dict(os.environ, {}, clear=True))
        state_provider.serve(self.directory, self.spec, self.reference, state.SNAPSHOT)
        self.assertEqual(set(calls), {mcp_lab.LIST, state.SNAPSHOT})
        self.assertEqual(os.environ["PYATS_MCP_STATE_DIR"], str(work / "state"))
        with self.assertRaises(Refused):
            asyncio.run(calls[state.SNAPSHOT]("R1", self.reference, ["bgp"]))
        asyncio.run(calls[mcp_lab.LIST]())
        for device, ref, features in [("R2", self.reference, ["bgp"]), ("R1", "another", ["bgp"]),
                                      ("R1", self.reference, ["routing"]), ("R1", self.reference, ["bgp", "ospf"])]:
            with self.assertRaises(Refused):
                asyncio.run(calls[state.SNAPSHOT](device, ref, features))
        asyncio.run(calls[state.SNAPSHOT]("R1", self.reference, ["bgp"]))
        with self.assertRaises(Refused):
            asyncio.run(calls[state.SNAPSHOT]("R1", self.reference, ["bgp"]))
        upstream.pyats_state_snapshot.assert_awaited_once_with(device_name="R1", name=self.reference, features=["bgp"])
        calls.clear()
        state_provider.serve(self.directory, self.spec, self.reference, state.COMPARE)
        self.assertEqual(set(calls), {mcp_lab.LIST, state.COMPARE})
        asyncio.run(calls[mcp_lab.LIST]())
        path = work / "state" / "R1@test-ref.json"
        path.write_text(json.dumps(dict(learned("R1"), learned={"other": {}})))
        with self.assertRaises(Refused):
            asyncio.run(calls[state.COMPARE]("R1", self.reference))
        upstream.pyats_state_compare.assert_not_called()


if __name__ == "__main__":
    unittest.main()
