"""Approval stability across additive manifests, drift and isolated provider changes."""
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import compatibility, controller, export_provider, graph, onboarding, packs, registry, studio
from workflow_studio.bgp import Refused

PEERS = "pyats-config-mgmt.prechange-bgp"
PORTS = "pyats-config-mgmt.prechange-management"
READ = f"power:{registry.STATUS} read:{PEERS}:power r:studio.report:power,read"
SCOPE = dict(routers=["R1"], mcp="offline", binding={"lab": "test"})


class ManifestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for name in (PEERS, PORTS):
            shutil.copyfile(packs.ROOT / (name + ".json"), self.root / (name + ".json"))
        for mock in (patch.object(packs, "ROOT", self.root), patch.object(controller, "verify")):
            mock.start()
            self.addCleanup(mock.stop)

    @contextmanager
    def reload(self):
        found = packs.discover(registry.CORE, strict=False)
        ops = {**registry.CORE, **{op: registry.CORE[b.handler] for op, b in found.items()}}
        with patch.object(registry, "PACKS", found), patch.object(registry, "OPERATIONS", ops):
            yield

    def make(self, text=READ, scope=SCOPE):
        tokens = text.split()
        return dict(tokens=tokens, scope=scope, graph=registry.compile_plan(tokens, self.root, scope))

    def test_add_unrelated_operation_changes_discovery_but_neither_graph_nor_approval(self):
        base = self.make(READ.replace(PEERS, "pyats-routing.bgp"))
        selected = self.make()
        before = studio.digest([base, selected])
        item = json.loads((self.root / (PORTS + ".json")).read_text())
        extra = "pyats-dynamic-test.test-only"
        (self.root / (extra + ".json")).write_text(json.dumps(dict(item, operation=extra)))
        with self.reload():
            self.assertIn(extra, onboarding.operations("pyats-dynamic-test"))
            self.assertEqual(registry.validate(selected, self.root), "exact")
            self.assertEqual(registry.validate(base, self.root), "exact")
            self.assertEqual(studio.digest([base, selected]), before)
            self.assertEqual(studio.digest([self.make(READ.replace(PEERS, "pyats-routing.bgp")), self.make()]), before)
            self.assertEqual(set(selected["graph"]["pins"]), {"pyats-routing", "pyats-config-mgmt", "cml-lab-lifecycle"})

    def test_manifest_removal_edit_and_malformed_sibling_are_isolated(self):
        spec = self.make()
        other = self.make(READ.replace(PEERS, PORTS))
        path = self.root / (PORTS + ".json")
        valid = path.read_text()
        for contents in (valid + " ", valid.replace("pyats-network.management", "pyats-routing.bgp"), "{}", None):
            if contents is None:
                path.unlink()
            else:
                path.write_text(contents)
            with self.reload():
                self.assertEqual(registry.validate(spec, self.root), "exact")
                with self.assertRaises(Refused):
                    registry.validate(other, self.root)
                if contents == "{}":
                    with self.assertRaises(Refused):
                        onboarding.bindings()

    def test_manifest_cannot_override_a_core_operation_or_inject_tools_arguments_or_code(self):
        source = self.root / (PEERS + ".json")
        item = json.loads(source.read_text())
        for updates in (dict(version=True), dict(version=2), dict(handler=PORTS),
                        dict(handler="pyats-state-compare.snapshot"), dict(command="show running-config"),
                        dict(tools=["bogus"]), dict(family="../module"), dict(operation="other.op")):
            with self.subTest(updates=updates), self.assertRaises(Refused):
                source.write_text(json.dumps(dict(item, **updates)))
                packs.discover(registry.CORE)
        source.write_text('{"handler":"bogus",' + json.dumps(item)[1:])
        with self.assertRaises(Refused):
            packs.discover(registry.CORE)
        source.unlink()
        for op in ("pyats-routing.bgp", "cml-admin.invented", "studio.report"):
            path = self.root / (op + ".json")
            path.write_text(json.dumps(dict(item, operation=op)))
            with self.assertRaises(Refused):
                packs.discover(registry.CORE)
            path.unlink()
        source.symlink_to(self.root / (PORTS + ".json"))
        with self.assertRaises(Refused):
            packs.discover(registry.CORE)

    def test_all_selected_authority_is_compared(self):
        case = self.make()
        for area, key in (("binding", "adapter"), ("binding", "manifest"), ("binding", "handler"),
                          ("binding", "command"), ("binding", "tools"), ("contract", "version"),
                          ("contract", "provider"), ("contract", "output"), ("contract", "effect")):
            other = deepcopy(case)
            other["graph"]["steps"][1][area][key] = "altered"
            with self.subTest(area=area, key=key), self.assertRaises(Refused):
                registry.validate(other, self.root)
        reader = registry.PACKS[PEERS].reader
        with patch.object(reader, "TOOLS", ("unreviewed",)), self.assertRaises(Refused):
            registry.validate(case, self.root)
        with patch.dict(graph.catalog()["pyats-config-mgmt"], sha256="0"*64), self.assertRaises(Refused):
            registry.validate(case, self.root)
        controller.verify.assert_not_called()

    def test_legacy_export_pins_cannot_be_mixed_or_extended(self):
        text = f"rows:{registry.ROWS}=table caps:{registry.LIMITS} r:studio.report:rows,caps"
        with patch.object(export_provider, "binding", return_value="c"*64):
            spec = self.make(text, None)
            refs = spec["graph"]["sources"]
            del refs["packs.py"]
            for release in (compatibility.V321, compatibility.V322):
                refs.update({"registry.py": release, "onboarding.py": compatibility.ONBOARDING[release]})
                before = studio.digest(spec)
                self.assertEqual(registry.validate(spec, self.root), "compatible")
                self.assertEqual(studio.digest(spec), before)
            for field in ("registry.py", "onboarding.py", "export_provider.py"):
                with patch.dict(refs, {field: "d"*64}), self.assertRaises(Refused):
                    registry.validate(spec, self.root)
            with patch.dict(refs, {"registry.py": compatibility.V321}), self.assertRaises(Refused):
                registry.validate(spec, self.root)
            with patch.dict(compatibility.CURRENT, {"onboarding.py": "d"*64}), self.assertRaises(Refused):
                registry.validate(spec, self.root)
        case = self.make()
        case["graph"]["sources"].pop("packs.py")
        case["graph"]["sources"]["registry.py"] = compatibility.V322
        with self.assertRaises(Refused):
            registry.validate(case, self.root)


if __name__ == "__main__":
    unittest.main()
