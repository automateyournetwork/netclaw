from pathlib import Path


def test_the_device_tools_have_time_to_start():
    """OpenClaw lists an MCP server's tools within 1.5 s unless requestTimeoutMs is set, and runs the turn without them when that passes."""
    text = (Path(__file__).resolve().parents[2] / "deploy/catalyst-edge/risk_init.py").read_text()
    entry = text[text.index('"catalyst-edge": {"transport"'):text.index("rfc = rfc_mcp_entry()")]
    assert '"requestTimeoutMs": 30_000' in entry
