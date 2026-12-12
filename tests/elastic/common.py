import contextlib
import io
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))
import elastic_mcp  # noqa: E402

CANARY = "dGVzdC1jYW5hcnktaWQ6dGVzdC1jYW5hcnkta2V5LTAxMjM0NTY3ODk="
KIBANA = "https://kibana.example.test"


def fixture_tools(name="tools-list-9.6.0-all.json"):
    return json.loads((HERE / "fixtures" / name).read_text())["tools"]


class Result:
    def __init__(self, rc, out, err):
        self.rc, self.out, self.err = rc, out, err

    @property
    def text(self):
        return self.out + self.err


def run(argv, stdin=None, home=None):
    """Run the CLI in-process. Returns captured output; clears registered secrets first."""
    elastic_mcp._known_secrets.clear()
    out, err = io.StringIO(), io.StringIO()
    old_in = sys.stdin
    sys.stdin = io.StringIO(stdin or "")
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = elastic_mcp.main(list(argv) + (["--home", str(home)] if home else []))
    finally:
        sys.stdin = old_in
    return Result(rc, out.getvalue(), err.getvalue())


def fixture_home(with_config=True):
    d = Path(tempfile.mkdtemp(prefix="elastic-"))
    if with_config:
        (d / "openclaw.json").write_text(json.dumps({"mcpServers": {"other": {"url": "https://x"}}}))
    return d


def enabled(*extra, kibana=KIBANA):
    home = fixture_home()
    r = run(["enable", "--kibana-url", kibana, "--key-stdin", *extra], CANARY, home)
    assert r.rc == 0, r.text
    return home


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)
