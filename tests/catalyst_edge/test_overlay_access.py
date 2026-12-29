"""A transfer receipt alone cannot prove that Edge can import an IOx overlay."""
import hashlib
import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location("edge_installer", Path(__file__).resolve().parents[2] / "scripts/catalyst_edge.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class Console:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.sent = []
        self.sh = self

    def sendall(self, cmd):
        self.sent.append(cmd)

    def _read(self, seconds):
        return next(self.replies)


def test_overlay_digest_only_for_local_regular_code(tmp_path):
    code = tmp_path / "chart.py"
    code.write_bytes(b"pass\n")
    assert installer.overlay_digest(tmp_path, code.name) == hashlib.sha256(code.read_bytes()).hexdigest()
    (tmp_path / "link.py").symlink_to(code)
    for bad in ("link.py", "../chart.py", "edge.env", "x;foo.py", "absent.js"):
        with pytest.raises(ValueError):
            installer.overlay_digest(tmp_path, bad)


def test_overlay_requires_app_shell_and_readback():
    digest = "b" * 64
    cli = Console("switch#", "printf 'EDGE-%s' CONSOLE\nswitch#")
    assert not installer.verify_overlay(cli, "chart.py", digest)
    assert len(cli.sent) == 2
    for reply in ("", "EDGE-READABLE-other", "echo EDGE-READABLE-" + digest, "EDGE-READABLE-" + digest):
        cli = Console("#", "EDGE-CONSOLE\r\n", reply + "\r\n", "switch#")
        assert installer.verify_overlay(cli, "chart.py", digest) == (reply == "EDGE-READABLE-" + digest)
        assert cli.sent[-1] == "exit\n"
