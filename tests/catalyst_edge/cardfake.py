"""Replay captured switch output (fixtures_cards/, real C9300-48T IOS XE 26.02.01 captures, serials/MACs scrubbed) as a fake runtime."""
import pathlib
import re
import sys

FIX = pathlib.Path(__file__).resolve().parent / "fixtures_cards"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"))


def slug(cmd):
    return re.sub(r"[^a-z0-9]+", "_", cmd.lower()).strip("_")[:90]


def fixture(name):
    return (FIX / (name + ".txt")).read_text()


class _T:
    def __init__(self, rt):
        self.rt = rt

    def run(self, cmd):
        self.rt.calls.append(cmd)
        if cmd in self.rt.over:
            v = self.rt.over[cmd]
            if isinstance(v, Exception):
                raise v
            return v if v.startswith("show ") else f"{cmd}\n{v}\ncat9300#"
        p = FIX / (slug(cmd) + ".txt")
        if p.exists():
            return p.read_text()
        return f"{cmd}\n\ncat9300#"        # an empty (but successful) answer


class _D:
    def __init__(self, rt):
        self.t = _T(rt)


class FakeRT:
    def __init__(self, over=None, env=None):
        self.over, self.calls, self.env = over or {}, [], env or {}

    def device(self):
        return _D(self)
