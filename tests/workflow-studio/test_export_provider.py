"""Private stdio contracts. Add --live DIRECTORY LABEL to test the actual local MCPs."""
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import export_provider as export, mcp_lab, onboarding, subnet_provider
from workflow_studio.bgp import Refused

CSV = b'alias,status\r\nprivate-one,up\r\nprivate-two,"down, reason"\r\n'


def listing(provider):
    tools = [dict(name=tool, inputSchema=dict(type="object", properties={}))
             for tool in sorted(export.INVENTORY[provider])]
    return dict(name=provider, version="4.1.2", tools=tools)


class ExportContracts(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(os.umask, os.umask(0o077))
        self.directory = Path(temporary.name).resolve()
        self.root = self.directory / "onboarding-mcp"
        self.root.mkdir()
        for provider in export.INVENTORY:
            (self.root / (provider + ".json")).write_text(json.dumps(export.APPROVED_SCHEMAS[provider]))
        self.csv = self.directory / "studio-exports" / "fabric.csv"
        self.csv.parent.mkdir()
        self.csv.write_bytes(CSV)
        self.runtime = self.mock(patch.object(subnet_provider, "_runtime", return_value="a"*64))
        self.real_schema = onboarding.schema
        self.schema = self.mock(patch.object(onboarding, "schema", return_value=export.APPROVED_SCHEMAS[export.ANALYSIS]))
        self.launch = self.mock(patch.object(asyncio, "create_subprocess_exec", side_effect=self.start))
        self.provider = export.ANALYSIS
        self.listing = listing(self.provider)
        self.markers, self.homes = [], []
        self.change = lambda rows: None

    def mock(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def result(self):
        self.provider = export.RESULT
        self.listing = listing(self.provider)
        self.schema.return_value = export.APPROVED_SCHEMAS[self.provider]

    def start(self, *args, env, cwd, **kwargs):
        self.homes.append(cwd)
        self.assertEqual(cwd.parent, self.root)
        self.assertEqual(env["HOME"], str(cwd))
        self.assertEqual(env["TMPDIR"], str(cwd))
        self.assertFalse({"ANALYSIS_EXTRA_ROOTS", "NETCLAW_RESULTS_DIR", "NETCLAW_RESULT_MAX_SCAN"} & env.keys())
        self.assertEqual(args, (str(self.root / "env/bin/python"), "-I", "-B", str(cwd / "server.py")))
        self.assertEqual({p.name for p in cwd.glob("*.py")}, set(export.PINS[self.provider]))
        self.assertTrue(all((cwd / k).read_bytes() == data
                            for k, data in export._sources(self.provider).items()))
        items = list(cwd.rglob("*.csv"))
        if items:
            self.assertEqual(self.provider, export.ANALYSIS)
            self.assertEqual(items, [cwd / ".openclaw/analysis/reviewed.csv"])
            self.assertEqual(items[0].read_bytes(), CSV)
            self.assertNotIn("fabric", str(items[0].relative_to(cwd)))
        proc = Mock()
        proc.wait = AsyncMock(return_value=0)
        return proc

    def exchange(self):
        listing = self.listing
        init = dict(protocolVersion="2025-06-18", capabilities=dict(tools={}),
                    serverInfo=dict(name=listing["name"], version=listing["version"]))
        replies = [init, None, dict(tools=listing["tools"][:1], nextCursor="more"),
                   dict(tools=listing["tools"][1:])]

        def wire(reader, writer, method, params, *args):
            if replies:
                return replies.pop(0)
            self.assertEqual(method, "tools/call")
            self.assertEqual(params["arguments"], {})
            home = self.homes[-1]
            status = dict(operation="analysis_status", data=dict(sandbox_locked=True, datasets_loaded=1,
                          max_rows_per_table=export.MAX_ROWS + 1))
            table = dict(table="reviewed", source=str(home / ".openclaw/analysis/reviewed.csv"),
                         rows=2, columns=["alias", "status"], bytes=len(CSV))
            datasets = dict(operation="analysis_datasets", data=dict(count=1, datasets=[table]))
            limits = dict(operation="result_status", store=str(home / ".openclaw/results"),
                          limits=dict(inline_budget_chars=15000, max_page_records=500, max_scan_records=2_000_000))
            objects = {"analysis_status": status, "analysis_datasets": datasets, "result_status": limits}
            self.change(objects)
            value = objects[params["name"]]
            if params["name"] == "analysis_status":
                return dict(content=[dict(type="text", text=json.dumps(value))])
            return dict(structuredContent=value)

        return AsyncMock(side_effect=wire)

    def read(self, op=export.ROWS, arg="fabric"):
        pin = export.binding(self.directory, op, arg)
        with patch.object(mcp_lab, "exchange", self.exchange()) as wire:
            result = export.read(self.directory, op, arg, pin, self.markers)
        requests = [call.args[2:4] for call in wire.await_args_list]
        self.assertEqual(requests[2:4], [("tools/list", {}), ("tools/list", {"cursor": "more"})])
        self.assertEqual(requests[4:], [("tools/call", dict(name=k, arguments={})) for k in export.TOOLS[op]])
        self.assertEqual([m["tool"] for m in self.markers], list(export.TOOLS[op]))
        self.assertTrue(all(m["provider"] == self.provider and m["calls"] == 1 for m in self.markers))
        self.assertFalse(self.homes[-1].exists())
        return result

    def test_isolated_csv_counts_and_limits(self):
        with patch.dict(os.environ, ANALYSIS_EXTRA_ROOTS="/private", NETCLAW_RESULTS_DIR="/private",
                        NETCLAW_RESULT_MAX_SCAN="0"):
            result = self.read()
            self.assertEqual(result, dict(kind="dataset", rows=2, columns=2))
            for private in ("private-", "alias", "fabric", str(self.directory)):
                self.assertNotIn(private, json.dumps([result, self.markers]))
            self.result()
            self.markers.clear()
            self.csv.unlink()
            self.assertEqual(self.read(export.LIMITS, ""), dict(kind="limits", inline=15000, page=500, scan=2000000))
        self.assertNotEqual(self.homes[0], self.homes[1])

    def test_discovery_only_never_reads_exports(self):
        with patch.object(export, "_csv", side_effect=AssertionError), \
                patch.object(mcp_lab, "exchange", self.exchange()) as wire:
            self.assertEqual(export.discover(self.directory, self.provider), self.listing)
            self.assertEqual(wire.await_count, 4)
            self.assertFalse(self.homes[0].exists())
        with self.assertRaises(Refused):
            export.discover(self.directory, "../unreviewed")
        self.assertEqual(self.launch.await_count, 1)

    def test_pagination_stops_on_loop_or_page_budget(self):
        meta = dict(protocolVersion="2025-06-18", capabilities=dict(tools={}),
                    serverInfo=dict(name=self.provider, version="4.1.2"))
        for cursors in (["same", "same"], list("abcdefgh"), ["x"*513]):
            replies = [meta, None] + [dict(tools=[], nextCursor=value) for value in cursors]
            with patch.object(mcp_lab, "exchange", AsyncMock(side_effect=replies)), self.assertRaises(Refused):
                export.discover(self.directory, self.provider)

    def test_timeout_has_no_retry_or_partial_markers(self):
        pin = export.binding(self.directory, export.ROWS, "fabric")
        with patch.object(mcp_lab, "exchange", AsyncMock(side_effect=asyncio.TimeoutError("private"))):
            with self.assertRaises(Refused) as failure:
                export.read(self.directory, export.ROWS, "fabric", pin, self.markers)
            self.assertNotIn("private", str(failure.exception))
        self.assertEqual(self.launch.await_count, 1)
        self.assertFalse(self.markers)
        self.assertFalse(self.homes[0].exists())

    def test_schema_mismatch_stops_before_first_call(self):
        original = deepcopy(self.listing)
        for change in (lambda s: s.update(name=export.RESULT), lambda s: s.update(version="4.2.0"),
                       lambda s: s["tools"].pop(), lambda s: s["tools"].append(s["tools"][0]),
                       lambda s: s["tools"][0]["inputSchema"].update(required=["path"]),
                       lambda s: s["tools"][0]["inputSchema"].update(properties={"sql": {}})):
            self.listing = deepcopy(original)
            change(self.listing)
            with self.assertRaises(Refused):
                self.read()
        self.listing = original
        self.schema.return_value = dict(digest="f"*64)
        with self.assertRaises(Refused):
            self.read()
        self.assertFalse(self.markers)
        self.assertTrue(all(not home.exists() for home in self.homes))

    def test_unreviewed_schema_cannot_authorize_itself(self):
        # Use the real schema fingerprint. A valid but unreviewed schema for a
        # tool we never call must prevent setup, offline binding and dispatch.
        with patch.object(onboarding, "schema", self.real_schema):
            for op, arg in ((export.ROWS, "fabric"), (export.LIMITS, "")):
                if op == export.LIMITS:
                    self.result()
                provider = self.provider
                drift = next(t for t in self.listing["tools"] if t["name"] not in export.TOOLS[op])
                drift["inputSchema"]["properties"]["changed"] = dict(type="string")
                observed = onboarding.schema(self.listing)
                candidate = dict(version=observed["version"], digest=observed["digest"])
                self.assertNotEqual(candidate, export.APPROVED_SCHEMAS[provider])
                with self.assertRaises(Refused):
                    export._pin(self.listing)
                pin = export.binding(self.directory, op, arg)
                with patch.object(mcp_lab, "exchange", self.exchange()) as wire, self.assertRaises(Refused):
                    export.read(self.directory, op, arg, pin, self.markers)
                self.assertFalse(any(c.args[2] == "tools/call" for c in wire.await_args_list))
                path = self.root / (provider + ".json")
                for replacement in (candidate, dict(export.APPROVED_SCHEMAS[provider], version="4.2.0")):
                    path.write_text(json.dumps(replacement))
                    with self.assertRaises(Refused):
                        export.binding(self.directory, op, arg)
                self.assertFalse(self.markers)

    def test_private_regular_approved_label_only(self):
        for op, label in ((export.ROWS, "../fabric"), (export.ROWS, "/tmp/fabric"), (export.ROWS, "fabric.csv"),
                          (export.ROWS, "fabric\n"), (export.ROWS, "a"*33), (export.ROWS, ""),
                          (export.LIMITS, "private"), ("analysis_query", "fabric"), ("result_list", "")):
            with self.assertRaises(Refused):
                export.binding(self.directory, op, label)
        for path in (self.directory, self.root, self.csv.parent, self.csv):
            mode = path.stat().st_mode
            path.chmod(mode | 0o040)
            with self.assertRaises(Refused):
                self.read()
            path.chmod(mode)
        other = self.directory / "private.csv"
        self.csv.rename(other)
        for create in (lambda: self.csv.symlink_to(other), lambda: os.link(other, self.csv),
                       lambda: os.mkfifo(self.csv)):
            create()
            with self.assertRaises(Refused):
                self.read()
            self.csv.unlink()
        self.launch.assert_not_called()

    def test_offline_binding_detects_changed_bytes_source_and_environment(self):
        pin = export.binding(self.directory, export.ROWS, "fabric")
        self.assertEqual(pin, export.binding(self.directory, export.ROWS, "fabric"))
        self.csv.write_bytes(CSV.replace(b"one", b"six"))
        with self.assertRaises(Refused):
            export.read(self.directory, export.ROWS, "fabric", pin, self.markers)
        self.csv.write_bytes(CSV)
        self.runtime.return_value = "b"*64
        with self.assertRaises(Refused):
            export.read(self.directory, export.ROWS, "fabric", pin, self.markers)
        with patch.dict(export.PINS[export.ANALYSIS], {"server.py": "0"*64}), self.assertRaises(Refused):
            self.read()
        self.launch.assert_not_called()

    def test_csv_shape_encoding_and_caps(self):
        for raw in (b"", b"alias,status\n", b"alias,\na,b\n", b"a,A\na,b\n", b"a,b\n1\n", b"a,b\n1,2,3\n",
                    b"#fields\tbad\n1\n", b"a\n\x00\n", b"a\n\xff\n", b'a,b\n"unclosed,quote\n',
                    b"a\n" + b"b\n"*(export.MAX_ROWS+1), b"a"*(export.MAX_BYTES+1),
                    (",".join("col"+str(i) for i in range(export.MAX_COLUMNS+1)) + "\n").encode()):
            self.csv.write_bytes(raw)
            with self.assertRaises(Refused):
                self.read()
        self.launch.assert_not_called()

    def test_bad_counts_headers_sandbox_or_incomplete_results(self):
        for mutate in (lambda d: d["analysis_status"]["data"].update(sandbox_locked=False),
                       lambda d: d["analysis_status"]["data"].update(datasets_loaded=2),
                       lambda d: d["analysis_status"].update(notes=["private"]),
                       lambda d: d["analysis_datasets"].update(truncated=True),
                       lambda d: d["analysis_datasets"]["data"]["datasets"][0].update(source="private"),
                       lambda d: d["analysis_datasets"]["data"]["datasets"][0].update(rows=1),
                       lambda d: d["analysis_datasets"]["data"]["datasets"][0].update(columns=["a", "b"])):
            self.change = mutate
            with self.assertRaises(Refused) as error:
                self.read()
            self.assertNotIn("private", str(error.exception))
            self.assertFalse(self.markers)
        self.assertTrue(all(not home.exists() for home in self.homes))

    def test_result_limit_types_and_scope(self):
        self.result()
        for key in ("max_scan_records", "max_page_records", "inline_budget_chars"):
            for value in (True, 0, -1, 1.2, "private", 2**53):
                self.change = lambda d: d["result_status"]["limits"].update({key: value})
                with self.assertRaises(Refused):
                    self.read(export.LIMITS, "")
        self.change = lambda d: d["result_status"].update(store="/private")
        with self.assertRaises(Refused):
            self.read(export.LIMITS, "")
        self.assertFalse(self.markers)


def live(directory, label):
    check = unittest.TestCase()
    for op, arg in ((export.ROWS, label), (export.LIMITS, "")):
        snapshot = export.discover(directory, export.PROVIDERS[op])
        check.assertEqual(set(t["name"] for t in snapshot["tools"]), export.INVENTORY[snapshot["name"]])
        markers = []
        pin = export.binding(directory, op, arg)
        data = export.read(directory, op, arg, pin, markers)
        check.assertEqual([m["tool"] for m in markers], list(export.TOOLS[op]))
        print(op, json.dumps(data, sort_keys=True), "verified")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--live":
        os.umask(0o077)
        live(Path(sys.argv[2]), sys.argv[3])
    else:
        unittest.main()
