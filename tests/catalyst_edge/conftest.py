import os as _os
_os.environ.setdefault('NETCLAW_EDGE_SCHED_START_DELAY_S', '5')      # production waits 10 minutes after an app start; the tests do not
_os.environ.setdefault('NETCLAW_EDGE_SCHED_JOB_GAP_S', '20')
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"))
# The provisioning modules (risk_init, risk_bootstrap) live with the image; no test file may rely on another one having added this path.
sys.path.append(str(pathlib.Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge"))
import pytest
from device import Transport, DeviceError


class FakeSwitch(Transport):
    def __init__(self):
        self.cfg = ["hostname cat9300"]
        self.snaps, self.calls = {}, []
        self.locked_by_other = False
        self.drop_after_apply = False
        self._cand = None
        self._confirmed_pending = False

    def run(self, command):
        self.calls.append(command)
        if self.drop_after_apply and "show running-config" in command:
            raise DeviceError("device_unreachable", "lost", True)
        if command.startswith("show running-config"):
            return "\n".join(self.cfg)
        if command == "show privilege":
            return "Current privilege level is 15"
        return ""

    def lock(self):
        if self.locked_by_other:
            raise DeviceError("locked", "locked", True)
        self.calls.append("lock")

    def unlock(self): self.calls.append("unlock")
    def edit_candidate(self, payload): self._cand = payload
    def commit_confirmed(self, t):
        self._before = list(self.cfg); self.cfg.append(self._cand); self._confirmed_pending = True
    def confirm(self): self._confirmed_pending = False
    def discard(self): self._cand = None
    def cancel_commit(self):
        self.cfg = list(self._before); self._confirmed_pending = False
    def snapshot(self, path): self.snaps[path] = list(self.cfg)
    def restore(self, path): self.cfg = list(self.snaps[path]); self.calls.append("restore")
    def apply_cli(self, lines):
        for l in lines:
            if l.startswith("no "):
                tgt = l[3:]
                self.cfg = [c for c in self.cfg if c != tgt]
            else:
                self.cfg.append(l)
        return ""


@pytest.fixture
def switch():
    return FakeSwitch()


@pytest.fixture
def audit(tmp_path):
    from audit import Audit
    return Audit(tmp_path / "audit")


def session(role="approver", user="developer", priv=15):
    return {"id": "s1", "user": user, "role": role, "privilege": priv}


import pytest as _pytest


@_pytest.fixture(autouse=True)
def _netbox_approval_dir(tmp_path, monkeypatch):
    """The Border's approval key lives under /var/lib/netclaw on a real box; tests get a private folder."""
    monkeypatch.setenv("NETCLAW_NETBOX_APPROVAL_DIR", str(tmp_path / "netbox-approval"))
