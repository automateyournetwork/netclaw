import io
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "mcp-servers/protocol-mcp"))
from bgp.federation import gateway  # noqa: E402


def test_exit_reason_names_the_cause_without_echoing_stderr():
    f = io.BytesIO(b"secret=sk-abc123 RuntimeError: Error: No response to initialize line 280")
    out = gateway._exit_reason(1, f)
    assert "tool server did not start" in out and "sk-abc123" not in out and "secret" not in out


def test_exit_reason_reports_a_signal_kill_and_unknown_text_stays_silent():
    assert "signal 9" in gateway._exit_reason(-9, io.BytesIO(b"")) and "memory" in gateway._exit_reason(-9, io.BytesIO(b""))
    assert gateway._exit_reason(1, io.BytesIO(b"something unrecognised")) == ""
    assert "network error" in gateway._exit_reason(1, io.BytesIO(b"TypeError: fetch failed"))
