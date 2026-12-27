"""Fletcher checksum, ISO 8473 Annex C (as required by ISO 10589 §7.3.11).

Modulo-255 Fletcher over the octets, two check octets X,Y placed at a given
offset so that the running sums C0 and C1 over the whole region are both 0.
For an LSP the region starts at the LSP ID (octet 12 of the PDU) so the
Remaining Lifetime may change in flight without invalidating the checksum;
the checksum field is then at offset 12 of that region (ISO 10589 §9.8).
"""

from typing import Tuple


def _sums(data: bytes) -> Tuple[int, int]:
    c0 = c1 = 0
    for b in data:
        c0 += b
        c1 += c0
    return c0 % 255, c1 % 255


def fletcher_verify(data: bytes) -> bool:
    """True when the region (with its checksum octets in place) verifies."""
    return _sums(data) == (0, 0)


def fletcher_generate(data: bytes, offset: int) -> bytes:
    """Return two checksum octets for ``data`` with the field at ``offset``.

    ``data`` must have zeros at ``offset``..``offset+1``.  Result per
    ISO 8473 Annex C.4 (with L = len, n = offset + 1 as 1-based position):
        X = -C1 + (L-n)*C0 ; Y = C1 - (L-n+1)*C0   (mod 255), 0 -> 255.
    """
    if data[offset:offset + 2] != b"\x00\x00":
        raise ValueError("checksum field must be zeroed before generation")
    c0, c1 = _sums(data)
    length = len(data)
    n = offset + 1
    x = (-c1 + (length - n) * c0) % 255
    y = (c1 - (length - n + 1) * c0) % 255
    if x == 0:
        x = 255
    if y == 0:
        y = 255
    return bytes((x, y))
