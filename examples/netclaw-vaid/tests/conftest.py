# Adapted from https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
# Copyright the VAID authors (Solara Associates). Licensed under the Apache License, Version 2.0;
# see ../../LICENSE and NOTICE. Modified for NetClaw (spec 237).
import sys
from pathlib import Path

import pytest

EXAMPLE_ROOT = Path(__file__).resolve().parent.parent
if str(EXAMPLE_ROOT) not in sys.path:
    sys.path.insert(0, str(EXAMPLE_ROOT))

from netclaw_checkout import NetClawUnavailable, load_protected_contract  # noqa: E402


@pytest.fixture(scope="session")
def netclaw_contract():
    """The real, in-repository NetClaw ``protected_contract`` module. Skips the whole
    session's NetClaw-dependent tests (rather than failing them) if its code
    cannot be imported (for example 'cryptography' is missing)."""
    try:
        return load_protected_contract()
    except NetClawUnavailable as exc:
        pytest.skip(f"NetClaw code unavailable: {exc}")
