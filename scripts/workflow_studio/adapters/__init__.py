"""Explicit imports only. The selected module and its declared sources go into the plan."""
from types import MappingProxyType

from . import pyats_show_v1

READERS = MappingProxyType({
    "pyats-show-v1": pyats_show_v1,
})
