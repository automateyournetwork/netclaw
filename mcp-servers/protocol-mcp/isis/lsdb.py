"""Level-2 link-state database (ISO 10589 §7.3.15-7.3.16 comparison rules)."""

from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple

from .constants import *
from .pdu import Lsp, build_lsp, with_lifetime
from .tlv import LspEntry

NEWER, SAME, OLDER = 1, 0, -1


@dataclass
class LsdbEntry:
    lsp_id: bytes
    seq: int
    checksum: int
    lifetime: int          # remaining lifetime when stored
    stored_at: float
    flags: int
    tlvs: List[Tuple[int, bytes]]
    raw: bytes             # wire image (lifetime stale; use ``wire(now)``)
    own: bool = False
    purged_at: Optional[float] = None

    def remaining(self, now: float) -> int:
        if self.purged_at is not None:
            return 0
        return max(0, int(self.lifetime - (now - self.stored_at)))

    def wire(self, now: float) -> bytes:
        return with_lifetime(self.raw, self.remaining(now))

    def header(self, now: float) -> LspEntry:
        return LspEntry(self.remaining(now), self.lsp_id, self.seq, self.checksum)


def compare(a_seq: int, a_life: int, b_seq: int, b_life: int) -> int:
    """Compare LSP ``a`` against ``b`` (ISO 10589 §7.3.16.1).

    NEWER means ``a`` is more recent.  Higher sequence number wins; with equal
    sequence numbers a zero remaining lifetime (purge) is newer.
    """
    if a_seq != b_seq:
        return NEWER if a_seq > b_seq else OLDER
    if a_life == 0 and b_life != 0:
        return NEWER
    if b_life == 0 and a_life != 0:
        return OLDER
    return SAME


class LSDB:
    def __init__(self) -> None:
        self.entries: Dict[bytes, LsdbEntry] = {}

    def get(self, lsp_id: bytes) -> Optional[LsdbEntry]:
        return self.entries.get(lsp_id)

    def compare_header(self, h: LspEntry, now: float) -> Optional[int]:
        """Compare an advertised header to our copy: None if we have none."""
        e = self.entries.get(h.lsp_id)
        if e is None:
            return None
        return compare(h.seq, h.lifetime, e.seq, e.remaining(now))

    def install(self, lsp: Lsp, now: float, own: bool = False) -> LsdbEntry:
        e = LsdbEntry(lsp.lsp_id, lsp.seq, lsp.checksum, lsp.remaining_lifetime, now,
                      lsp.flags, lsp.tlvs, lsp.raw, own,
                      now if lsp.remaining_lifetime == 0 else None)
        self.entries[lsp.lsp_id] = e
        return e

    def purge(self, lsp_id: bytes, now: float) -> Optional[LsdbEntry]:
        """Turn an entry into a purge: header only, lifetime 0 (§7.3.16.4)."""
        e = self.entries.get(lsp_id)
        if e is None:
            return None
        raw = build_lsp(lsp_id, e.seq, 0, b"", e.flags)
        e.raw, e.tlvs, e.lifetime, e.stored_at, e.purged_at = raw, [], 0, now, now
        e.checksum = int.from_bytes(raw[24:26], "big")
        return e

    def age(self, now: float) -> List[bytes]:
        """Age the database.  Returns ids newly purged (to be flooded).

        Expired entries become purges; purges are discarded after
        ZeroAgeLifetime (ISO 10589 §7.3.16.4).
        """
        newly = []
        for lid, e in list(self.entries.items()):
            if e.purged_at is not None:
                if now - e.purged_at >= ZERO_AGE_LIFETIME and not e.own:
                    del self.entries[lid]
                continue
            if e.remaining(now) == 0:
                self.purge(lid, now)
                newly.append(lid)
        return newly

    def sorted_ids(self) -> List[bytes]:
        return sorted(self.entries)

    def __iter__(self) -> Iterator[LsdbEntry]:
        for k in self.sorted_ids():
            yield self.entries[k]

    def __len__(self) -> int:
        return len(self.entries)
