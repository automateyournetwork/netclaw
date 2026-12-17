"""Tines MCP settings, from the environment.

    TINES_TENANT            the tenant domain (example-tenant-1234.tines.com) or https:// URL
    TINES_API_TOKEN         a Tines API key (personal or tenant); sent as "Authorization: Bearer", never in a URL
    TINES_TEAM_ID           the team new stories go to, and the default team for listings
    TINES_ALLOW_WRITES      true to allow creating, importing and updating stories (default false)
    TINES_ALLOW_RUN         true to allow running stories (default false)
    TINES_ALLOWED_TEAM_IDS  comma-separated team IDs writes and runs may touch (default: TINES_TEAM_ID only)
    TINES_RUN_STORY_IDS     comma-separated story IDs that may be run (empty = any story in an allowed team)
    TINES_TIMEOUT           seconds per request (default 30)
    TINES_MAX_CHARS         answers are cut to this many characters of JSON (default 100000)

TINES_TOKEN (the name used by the tines-story command) is still read when TINES_API_TOKEN is unset.

Reads are always available. Writes and runs need their switch AND confirm=true on the call; without
confirm the tool returns a preview of exactly what would be sent and changes nothing.
"""
import os
from dataclasses import dataclass, field
from functools import lru_cache

from ._compat import Targets, env, flag


def _ids(value):
    out = []
    for part in (value or "").replace(";", ",").split(","):
        part = part.strip()
        if part:
            if not part.isdigit():
                raise ValueError(f"not a numeric Tines ID: {part!r}")
            out.append(int(part))
    return tuple(out)


@dataclass(frozen=True)
class Settings:
    timeout: int = 30
    max_chars: int = 100_000
    allow_writes: bool = False
    allow_run: bool = False
    team_id: int | None = None
    allowed_team_ids: tuple = field(default_factory=tuple)
    run_story_ids: tuple = field(default_factory=tuple)

    def write_teams(self):
        """Teams writes and runs may touch: TINES_ALLOWED_TEAM_IDS, else TINES_TEAM_ID, else none."""
        if self.allowed_team_ids:
            return self.allowed_team_ids
        return (self.team_id,) if self.team_id else ()


@lru_cache
def get_settings() -> Settings:
    e = os.environ
    team = env("TINES_TEAM_ID")
    return Settings(
        timeout=int(env("TINES_TIMEOUT") or 30),
        max_chars=int(env("TINES_MAX_CHARS") or 100_000),
        allow_writes=flag(e.get("TINES_ALLOW_WRITES"), default=False),
        allow_run=flag(e.get("TINES_ALLOW_RUN"), default=False),
        team_id=_ids(team)[0] if team else None,
        allowed_team_ids=_ids(env("TINES_ALLOWED_TEAM_IDS")),
        run_story_ids=_ids(env("TINES_RUN_STORY_IDS")),
    )


def tenant_url(value):
    """https://<tenant> from a bare domain or URL; no path, no trailing slash."""
    value = (value or "").strip().rstrip("/")
    if not value:
        return ""
    if not value.startswith(("https://", "http://")):
        value = "https://" + value
    if value.startswith("http://"):
        raise ValueError("TINES_TENANT must use https://")
    host = value[len("https://"):].split("/")[0]
    if not host or any(c in host for c in "@?#\\ "):
        raise ValueError("TINES_TENANT must be a tenant domain such as example-tenant-1234.tines.com")
    return "https://" + host


def _env_target():
    tenant = env("TINES_TENANT", "TINES_DOMAIN")
    if not tenant:
        return None
    return {"url": tenant_url(tenant), "token": env("TINES_API_TOKEN", "TINES_TOKEN")}


TARGETS = Targets("tines", _env_target)
