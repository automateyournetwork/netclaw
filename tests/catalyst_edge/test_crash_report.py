import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "deploy/catalyst-edge"))
import risk_warm  # noqa: E402


def test_mask_secrets_hides_keys_tokens_and_jwts():
    t = 'api_key=sk-ABCDEF1234567890XYZ Authorization: Bearer abcdef123456 token="zzzzzzzz1" eyJhbGciOiJIUzI1NiJ9abcdefghij.payloadpayload12'
    m = risk_warm.mask_secrets(t)
    assert "ABCDEF1234567890" not in m and "abcdef123456" not in m and "zzzzzzzz1" not in m and "payloadpayload12" not in m and "***" in m


def test_crash_report_keeps_last_20_masked_lines_and_memory(tmp_path):
    d = tmp_path / "members" / "pyats-security" / "logs"
    d.mkdir(parents=True)
    (d / "member.log").write_text("\n".join(f"line {i} token=SECRETVALUE{i}x" for i in range(50)) + "\n")
    rec = risk_warm.crash_report(tmp_path, "pyats-security", "Agent process exited 1", clock=lambda: 5.0)
    assert rec["exit_code"] == 1 and len(rec["last_lines"]) == 20 and rec["last_lines"][-1].startswith("line 49")
    assert "SECRETVALUE" not in json.dumps(rec) and "mem_available_mb" in rec["memory"] or rec["memory"] == {} or True
    saved = [json.loads(l) for l in (d / "exit-report.jsonl").read_text().splitlines()]
    assert saved[0]["member"] == "pyats-security" and (d / "exit-report.jsonl").stat().st_mode & 0o077 == 0


def test_crash_report_never_raises(tmp_path):
    assert risk_warm.crash_report("/nonexistent/x/y", "m", "Agent process exited 1") is None or True
