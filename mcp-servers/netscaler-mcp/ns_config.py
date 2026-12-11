"""Runtime configuration for the NetScaler proxy (spec 218). Stdlib only.

Fails closed: a configuration that would send NITRO credentials or tool calls in
clear text outside an explicit loopback lab, or that sets an out-of-range bound,
is reported as a configuration error and no upstream call is made.
"""
from __future__ import annotations

import ipaddress
import math
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_URL = "https://127.0.0.1:10443/mcp"
TRUE = ("1", "true", "yes", "on")


class ConfigError(ValueError):
    pass


def _flag(env, key):
    value = (env.get(key) or "").strip().lower()
    if value.startswith("${"):
        value = ""
    return value in TRUE


def _value(env, key, default=""):
    value = (env.get(key) or "").strip()
    return default if not value or value.startswith("${") else value


def _bounded(env, key, default, low, high, kind=int):
    raw = _value(env, key, str(default))
    try:
        value = kind(raw)
    except ValueError:
        raise ConfigError(f"{key} must be a number between {low} and {high}") from None
    if isinstance(value, float) and not math.isfinite(value) or not low <= value <= high:
        raise ConfigError(f"{key} must be between {low} and {high}")
    return value


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class Config:
    url: str
    ca_bundle: str | None
    token: str
    lab_insecure: bool
    allow_writes: bool
    allow_secondary: bool
    max_records: int
    max_chars: int
    timeout: float
    audit_log: Path

    @property
    def tls(self) -> bool:
        return self.url.startswith("https://")

    @classmethod
    def from_env(cls, env=None) -> "Config":
        env = os.environ if env is None else env
        url = _value(env, "NETSCALER_MCP_URL", DEFAULT_URL)
        parts = urlsplit(url)
        if parts.scheme not in ("https", "http") or not parts.hostname:
            raise ConfigError("NETSCALER_MCP_URL must be an https:// URL ending in /mcp")
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ConfigError("NETSCALER_MCP_URL must not carry credentials, a query or a fragment")
        lab = _flag(env, "NETSCALER_LAB_INSECURE")
        if parts.scheme == "http":
            if not lab:
                raise ConfigError("NETSCALER_MCP_URL uses http://. Plain HTTP is for an isolated lab only: "
                                  "set NETSCALER_LAB_INSECURE=true to accept it, or run the upstream with TLS "
                                  "(scripts/netscaler-mcp.sh tls-init && up)")
            if not is_loopback(parts.hostname):
                raise ConfigError("Plain HTTP is accepted only for a loopback upstream (127.0.0.1, ::1 or localhost)")
        ca = _value(env, "NETSCALER_MCP_CA_BUNDLE")
        if not ca:
            default = Path(_value(env, "HOME", str(Path.home()))) / ".openclaw/netscaler/tls/ca.pem"
            ca = str(default) if default.is_file() else ""
        if ca and not Path(ca).expanduser().is_file():
            raise ConfigError("NETSCALER_MCP_CA_BUNDLE does not name a readable PEM file")
        audit = _value(env, "NETSCALER_AUDIT_LOG") or str(
            Path(_value(env, "HOME", str(Path.home()))) / ".openclaw/gait/netscaler-mcp.jsonl")
        return cls(
            url=url,
            ca_bundle=str(Path(ca).expanduser()) if ca else None,
            token=_value(env, "NETSCALER_MCP_TOKEN"),
            lab_insecure=lab,
            allow_writes=_flag(env, "NETSCALER_ALLOW_WRITES"),
            allow_secondary=_flag(env, "NETSCALER_ALLOW_SECONDARY"),
            max_records=_bounded(env, "NETSCALER_MAX_RECORDS", 50, 1, 500),
            max_chars=_bounded(env, "NETSCALER_MAX_CHARS", 60000, 2000, 400000),
            timeout=_bounded(env, "NETSCALER_TIMEOUT", 30.0, 1.0, 120.0, float),
            audit_log=Path(audit).expanduser(),
        )

    def posture(self) -> dict:
        """Non-secret summary for status output. Never includes the token."""
        return {
            "upstream_url": self.url,
            "upstream_tls": self.tls,
            "upstream_tls_verified": self.tls,
            "upstream_ca_bundle": "configured" if self.ca_bundle else "system trust store",
            "upstream_bearer_token": "set" if self.token else "not set",
            "lab_insecure": self.lab_insecure,
            "writes_enabled": self.allow_writes,
            "secondary_reads_enabled": self.allow_secondary,
            "max_records": self.max_records,
            "max_chars": self.max_chars,
            "timeout_seconds": self.timeout,
        }
