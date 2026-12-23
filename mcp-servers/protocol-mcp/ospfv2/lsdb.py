"""
Link State Database - RFC 2328 section 12 (LSA handling), 13.1 (instance
comparison), 14 (aging).  One LSDB per area (this speaker has a single area).
"""

from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional

from .constants import *
from .lsa import LSA, LSAHeader


@dataclass
class LSDBEntry:
    lsa: LSA
    installed_at: float          # clock time of installation
    local: bool = False          # originated by this router


class LSDB:
    def __init__(self, clock):
        self.clock = clock
        self.entries: Dict[tuple, LSDBEntry] = {}

    def age_of(self, e: LSDBEntry) -> int:
        """Current LS age: age at installation + time since (14)."""
        return min(MAX_AGE, e.lsa.header.age + int(self.clock() - e.installed_at))

    def get(self, key) -> Optional[LSDBEntry]:
        return self.entries.get(key)

    def header_of(self, key) -> Optional[LSAHeader]:
        e = self.entries.get(key)
        return e.lsa.header.copy(age=self.age_of(e)) if e else None

    def install(self, lsa: LSA, local: bool = False) -> LSDBEntry:
        e = LSDBEntry(lsa, self.clock(), local)
        self.entries[lsa.key] = e
        return e

    def remove(self, key) -> None:
        self.entries.pop(key, None)

    def lsas(self) -> Iterator[LSDBEntry]:
        return iter(list(self.entries.values()))

    def headers(self) -> List[LSAHeader]:
        return [self.header_of(k) for k in list(self.entries)]

    def encode_lsa(self, key, extra_delay: int = 0) -> Optional[bytes]:
        e = self.entries.get(key)
        if not e:
            return None
        return e.lsa.encode(self.age_of(e) + extra_delay)

    def maxage_keys(self) -> List[tuple]:
        return [k for k, e in self.entries.items() if self.age_of(e) >= MAX_AGE]
