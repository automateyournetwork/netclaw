"""Panorama MCP settings, from the environment.

The server holds a PAN-OS API key, never a password: keygen.py turns a password typed at a hidden
prompt into the key. The Panorama:

    PANORAMA_HOST           https://<panorama name>; use the name the certificate was issued for
    PANORAMA_API_KEY        the PAN-OS API key; sent in the X-PAN-KEY header, never in a URL
    PANORAMA_KEY_USER       optional: the account the key belongs to, shown by panorama_health
    PANORAMA_CA_BUNDLE      the PEM that signs Panorama's certificate (empty = system CAs)
    PANORAMA_VERIFY_TLS     false only as a last resort (shown by panorama_health)

PANOS_HOSTNAME and PANOS_API_KEY (the settings of the earlier Panorama integration) are still read
when the new names are unset; they will be removed in a later release.
"""
import os
from dataclasses import dataclass
from functools import lru_cache

from ._compat import Targets, clean, env, flag


@dataclass(frozen=True)
class Settings:
    pan_timeout: int = 60           # seconds per request
    pan_log_timeout: int = 120      # seconds a log query may take in all
    pan_report_timeout: int = 300   # a month of URL data can take minutes
    pan_rate: float = 2.0           # requests started per second (spare the management plane)
    pan_concurrency: int = 2        # requests in flight at once
    policy_cache_seconds: int = 300 # rules and objects of every device group (one read per device group to refresh)
    state_cache_seconds: int = 60   # firewalls, device groups, template stacks
    # Audit comments: read from config logs. Changes before audit_required_since aren't flagged.
    audit_required_since: str = ""  # YYYY-MM-DD[ HH:MM] when Panorama began requiring audit comments
    audit_ticket_regex: str = r"\b(change request|CR|CHG|INC|RITM|REQ)\s*[-–#:]?\s*\d+"
    audit_max_pages: int = 20       # config-log pages of 500 rows read per call (10,000 rows)


@lru_cache
def get_settings() -> Settings:
    e = os.environ
    return Settings(
        pan_timeout=int(e.get("PANORAMA_TIMEOUT") or 60),
        pan_log_timeout=int(e.get("PANORAMA_LOG_TIMEOUT") or 120),
        pan_report_timeout=int(e.get("PANORAMA_REPORT_TIMEOUT") or 300),
        pan_rate=float(e.get("PANORAMA_RATE") or 2),
        pan_concurrency=int(e.get("PANORAMA_CONCURRENCY") or 2),
        policy_cache_seconds=int(e.get("PANORAMA_POLICY_CACHE_SECONDS") or 300),
        state_cache_seconds=int(e.get("PANORAMA_STATE_CACHE_SECONDS") or 60),
        audit_required_since=clean(e.get("PANORAMA_AUDIT_REQUIRED_SINCE", "")),
        audit_ticket_regex=e.get("PANORAMA_AUDIT_TICKET_REGEX") or Settings.audit_ticket_regex,
        audit_max_pages=int(e.get("PANORAMA_AUDIT_MAX_PAGES") or 20),
    )


def _env_target():
    host = env("PANORAMA_HOST", "PANOS_HOSTNAME")
    if not host:
        return None
    if not host.startswith("http"):
        host = "https://" + host
    return {"host": host, "api_key": env("PANORAMA_API_KEY", "PANOS_API_KEY"),
            "key_user": env("PANORAMA_KEY_USER"), "ca_bundle": env("PANORAMA_CA_BUNDLE"),
            "verify_tls": flag(os.environ.get("PANORAMA_VERIFY_TLS"))}


TARGETS = Targets("panorama", _env_target)


def verify_tls(target):
    """False only when the target switches certificate checking off."""
    return flag(target.get("verify_tls"))


def verify(target):
    """What requests gets as verify=: the CA bundle, the system CAs, or False."""
    return (target.get("ca_bundle") or True) if verify_tls(target) else False
