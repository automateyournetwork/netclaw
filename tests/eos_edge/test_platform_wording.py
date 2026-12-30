"""The chat page's scripts use EOS words, through a hook: chat_app.py itself may not import device code."""

from eos import localize


def test_the_eos_profile_hands_the_chat_its_wording():
    from pathlib import Path

    app = Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"
    chat = (app / "chat_app.py").read_text()
    assert "from eos" not in chat and "import eos" not in chat
    assert 'getattr(rt, "nexus_wording", None)' in chat
    assert "rt.nexus_wording = localize" in (app / "nxos/app.py").read_text()
    assert localize("NexusClaw on NX-OS") == "AristaClaw on EOS"
