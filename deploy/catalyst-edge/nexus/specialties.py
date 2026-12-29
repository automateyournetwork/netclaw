"""Nexus iN2N members run fixed, evidence-only tasks. No model or CLI is needed."""

import re

SPECIALTIES = {
    "netbox": "nexus-netbox-inventory",
    "pyats": "nexus-pyats-verify",
    "cve": "nexus-cve-enrichment",
    "psirt": "nexus-psirt-advisories",
}
PROFILES = {name: ("nvd" if name == "cve" else name) for name in SPECIALTIES}
REQUEST = "verify-current-switch"
PORT = 1180


def name_for(device):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,40}", device):
        raise ValueError("Expected a bounded device name")
    return "nexus-" + device.lower().replace(".", "-").replace("_", "-")
