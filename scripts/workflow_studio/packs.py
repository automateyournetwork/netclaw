"""Reviewed, no-argument reads. No code or provider path is loaded from metadata."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType

from . import adapters, graph
from .bgp import Refused
from .graph import require

ROOT = Path(__file__).with_name("operations")
NAME = r"[a-z0-9][a-z0-9-]{0,95}\.[a-z0-9][a-z0-9-]{0,95}"


@dataclass(frozen=True)
class Binding:
    family: str
    handler: str
    manifest: str

    @property
    def reader(self):
        return adapters.READERS[self.family]

    @property
    def tools(self):
        return self.reader.TOOLS

    @property
    def output(self):
        return self.reader.HANDLERS[self.handler][1]

    def pin(self):
        reader = self.reader
        path = Path(reader.__file__)
        require(path.resolve(strict=True) == path and path.parent == Path(__file__).parent / "adapters",
                "Expected an installed Studio adapter.")
        return dict(family=self.family, handler=self.handler, manifest=self.manifest,
                    adapter=hashlib.sha256(path.read_bytes()).hexdigest(),
                    command=reader.HANDLERS[self.handler][0], tools=list(reader.TOOLS))


def _unique(items):
    require(len(dict(items)) == len(items), "Duplicate operation manifest field.")
    return dict(items)


def load(path, core):
    """One regular file per operation. No chaining, overriding built-ins or accepting dynamic tools."""
    op = path.stem
    require(re.fullmatch(NAME, op) and op not in core and op not in {graph.REPORT, graph.ADVICE, graph.ASSESS}
            and path.resolve(strict=True) == path and path.is_file() and path.stat().st_size <= 2048,
            "Invalid, linked or conflicting operation manifest.")
    data = path.read_bytes()
    item = json.loads(data.decode(), object_pairs_hook=_unique)
    require(isinstance(item, dict) and set(item) == {"operation", "family", "handler", "version"}
            and item["operation"] == op and type(item["version"]) is int and item["version"] == 1
            and isinstance(item["family"], str) and item["family"] in adapters.READERS
            and isinstance(item["handler"], str) and re.fullmatch(NAME, item["handler"]),
            "Unreviewed operation manifest.")
    binding = Binding(item["family"], item["handler"], hashlib.sha256(data).hexdigest())
    reader = binding.reader
    skill = graph.catalog().get(op.partition(".")[0])
    require(skill and skill["availability"] == "supported" and reader.PROVIDER in skill["servers"]
            and reader.DEPENDENCY in ("none", "status") and binding.handler in reader.HANDLERS
            and binding.handler.partition(".")[0] in graph.catalog() and binding.tools
            and len(binding.tools) == len(set(binding.tools)), "Operation provider or handler mismatch.")
    return binding


def discover(core, *, strict=True):
    valid = {}
    for path in sorted(ROOT.glob("*.json")):
        try:
            valid[path.stem] = load(path, core)
        except (OSError, ValueError, Refused, RecursionError, RuntimeError):
            # CI and catalog generation reject a broken release. An unrelated
            # manifest cannot lock operators out of an existing valid workflow.
            if strict:
                raise Refused("Invalid operation manifest. Review the installed operations.") from None
    return MappingProxyType(valid)


def selected(operation, binding, core):
    require(load(ROOT / (operation + ".json"), core) == binding, "Operation manifest changed. Refresh the checkout.")
    return binding.pin()
