"""SolarWinds MCP settings, from the environment.

One Orion server (its SWIS endpoint) per installation:

    SOLARWINDS_HOST          the main Orion server: a name or address, without https:// (host:port also works)
    SOLARWINDS_PORT          the SWIS port (default 17774)
    SOLARWINDS_USERNAME      a read-only Orion account, HTTP Basic. A Windows (AD) account needs its domain:
                             DOMAIN\\user
    SOLARWINDS_PASSWORD      its password
    SOLARWINDS_CA_BUNDLE     the PEM that signs the SWIS certificate (empty = system CAs). SWIS ships with a
                             self-signed certificate: export it to a PEM file and point this at it
    SOLARWINDS_VERIFY_TLS    false only as a last resort, e.g. in a lab (shown by solarwinds_health)

Tunables: SOLARWINDS_TIMEOUT (seconds per request, default 120), SOLARWINDS_QUERY_MAX_ROWS (the largest
TOP n / max_rows solarwinds_query accepts, default 5000), SOLARWINDS_QUERY_MAX_CHARS (solarwinds_query
answers are cut to this many characters of JSON, default 200000).
"""
import os
from dataclasses import dataclass
from functools import lru_cache

from ._compat import Targets, env, flag


@dataclass(frozen=True)
class Settings:
    sw_timeout: int = 120            # seconds per SWIS request
    query_max_rows: int = 5000       # the largest TOP n / max_rows solarwinds_query accepts
    query_max_chars: int = 200000    # solarwinds_query answers are cut to this many characters of JSON


@lru_cache
def get_settings() -> Settings:
    e = os.environ
    return Settings(
        sw_timeout=int(e.get("SOLARWINDS_TIMEOUT") or 120),
        query_max_rows=int(e.get("SOLARWINDS_QUERY_MAX_ROWS") or 5000),
        query_max_chars=int(e.get("SOLARWINDS_QUERY_MAX_CHARS") or 200000),
    )


def _env_target():
    host = env("SOLARWINDS_HOST")
    if not host:
        return None
    return {"host": host, "port": int(env("SOLARWINDS_PORT") or 17774),
            "username": env("SOLARWINDS_USERNAME"), "password": env("SOLARWINDS_PASSWORD"),
            "ca_bundle": env("SOLARWINDS_CA_BUNDLE"), "verify_tls": flag(os.environ.get("SOLARWINDS_VERIFY_TLS"))}


TARGETS = Targets("solarwinds", _env_target)


def swis_url(target):
    """The SWIS JSON endpoint of a target (https://host:port/SolarWinds/InformationService/v3/Json)."""
    host = str(target.get("host") or "").strip().rstrip("/")
    host = host.split("://", 1)[-1]
    if not host:
        return ""
    if ":" not in host.rsplit("]", 1)[-1]:   # no port given in host (IPv6 literals are written [..])
        host = f"{host}:{int(target.get('port') or 17774)}"
    return f"https://{host}/SolarWinds/InformationService/v3/Json"


def verify(target):
    """The value for requests' verify=: the CA bundle path, True (system CAs) or False."""
    return (target.get("ca_bundle") or True) if flag(target.get("verify_tls")) else False
