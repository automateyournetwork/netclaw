"""Members the Border drives (spec 9000): CVE self-check, PSIRT, NetBox source of truth, on-box pyATS.

OWNER RULE: the Border is a Border. Every one of those calls is made by the real RISK member that dialed in to the Border
over pinned NCFED (iN2N), delegated through the Border: see member_delegate.py. This module used to compute them in-process
(NVD, KEV, NetBox REST, the pyATS http member); all of that was removed. Only a pure parser stays.
"""
from __future__ import annotations
from member_delegate import parse_version   # noqa: F401  (re-exported: the Border reading its own `show version`)
