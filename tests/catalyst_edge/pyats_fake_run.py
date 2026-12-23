"""Run the real AEtest script against a FAKE device, inside a pyATS venv (not pytest; see test_pyats_member.py).

  <pyats venv python> tests/catalyst_edge/pyats_fake_run.py <results.json>

Proves, without a switch: the lean install imports, the generated testbed loads, AEtest collects and runs every check, and the
JSON result file is written. `connect` is swapped for a fake; everything else is the production code path.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "deploy/catalyst-edge"), str(ROOT / "mcp-servers/catalyst-edge-mcp"), str(Path(__file__).parent)]
out = sys.argv[1]
os.environ["EDGE_RESULTS_FILE"] = out
os.environ.setdefault("C9K_USERNAME", "fake")
os.environ.setdefault("C9K_PASSWORD", "fake")
ctx = Path(tempfile.mkdtemp()) / "ctx.json"
import pyats_fixtures as fx
ctx.write_text(json.dumps({"host": "127.0.0.1", "feeds": fx.FEEDS}))
os.environ["EDGE_CONTEXT_FILE"] = str(ctx)

from pyats import aetest
from pyats.topology import loader
import pyats_engine
from pyats_tests import edge_checks, checks

checks.tcp_open = lambda host, port, timeout=4.0: True        # no network in the harness
checks.ev_reachability.__globals__["tcp_open"] = checks.tcp_open


class FakeDev:
    def execute(self, cmd):
        return fx.GOOD.get(cmd, "% Invalid input detected at '^' marker.\n")

    def disconnect(self):
        pass


edge_checks.connect = lambda testbed: FakeDev()
tb_file = Path(tempfile.mkdtemp()) / "tb.yaml"
tb_file.write_text(json.dumps(pyats_engine.testbed_for("127.0.0.1")))
tb = loader.load(str(tb_file))                                  # the generated testbed must load with %ENV{} credentials
dev = tb.devices["cat9300"]
assert dev.os == "iosxe" and dev.credentials["default"]["username"] == "fake", "testbed did not resolve"
print("testbed ok:", dev.connections.cli.protocol, dev.connections.cli.ip, str(dev.connections.get("defaults", {}).get("class")))
r = aetest.main(testable=edge_checks, testbed=tb, runinfo_dir=tempfile.mkdtemp())
print("aetest result:", r)
