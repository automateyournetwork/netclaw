"""Spec 222: experimental work names no customer/partner and ships no secrets."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = [*(ROOT / "deploy/itential-gateway").rglob("*"), *(ROOT / "itential/gateway-services").rglob("*"),
         *(ROOT / "mcp-servers/netclaw-border-mcp").rglob("*"), *(ROOT / "specs/222-itential-gateway-border").rglob("*.md"),
         *(ROOT / "specs/230-slack-network-ops").rglob("*.md"),
         *(ROOT / "tests/itential-gateway").glob("*slack_ops*"),
         ROOT / "docs/NETCLAW-ON-ITENTIAL-GATEWAY.md"]
import hashlib

# Truncated SHA-256 of lower-cased words that must not appear (customer/partner names), so
# this guard does not itself name them.
BANNED = {"456f45fddc2e725c", "a7c0e2de6457cf22"}
WORD = re.compile(r"[a-z][a-z0-9]{2,30}")
SECRETS = re.compile(r"(nbt_[A-Za-z0-9]{8,}|sk-or-v1-[0-9a-f]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|BEGIN [A-Z ]*PRIVATE KEY)")


def texts():
    for p in FILES:
        if p.is_file() and "__pycache__" not in p.parts:
            yield p, p.read_text(errors="ignore")


def test_no_customer_or_partner_names():
    bad = [str(p.relative_to(ROOT)) for p, t in texts()
           if any(hashlib.sha256(w.encode()).hexdigest()[:16] in BANNED for w in set(WORD.findall(t.lower())))]
    assert not bad, bad


def test_no_secret_material():
    bad = [str(p.relative_to(ROOT)) for p, t in texts() if SECRETS.search(t)]
    assert not bad, bad


def test_device_service_is_show_only():
    play = (ROOT / "itential/gateway-services/device-show/show.yml").read_text()
    assert "show " in play and "assert" in play
