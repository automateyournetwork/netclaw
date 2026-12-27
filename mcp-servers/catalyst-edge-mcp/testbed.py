"""Generate a pyATS testbed for the host switch at start time; credentials come from the environment, never disk (FR-024)."""
from __future__ import annotations
import os


def build_testbed(host=None, env=None):
    env = env if env is not None else os.environ
    host = host or env.get("C9K_HOST")
    if not host or not env.get("C9K_USERNAME") or not env.get("C9K_PASSWORD"):
        raise ValueError("C9K_HOST, C9K_USERNAME and C9K_PASSWORD must be set in the environment")
    return {"testbed": {"name": "edge-host-switch",
                        "credentials": {"default": {"username": "%ENV{C9K_USERNAME}", "password": "%ENV{C9K_PASSWORD}"}}},
            "devices": {"cat9300": {"os": "iosxe", "type": "switch",
                                    "connections": {"cli": {"protocol": "ssh", "ip": host, "port": 22,
                                                            "ssh_options": "-o StrictHostKeyChecking=accept-new"}}}}}
