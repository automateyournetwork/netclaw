"""Approval records for NetBox writes. The Border signs one for EXACTLY one plan hash, after a person approved and confirmed it on the
dashboard; the NetBox member only holds the public key (it can verify, it cannot create one). Single use, short expiry, fail closed.

The signing seed lives in <dir>/ed25519.seed (0600). The public key is <dir>/ed25519.pub (readable). A process running as the same Unix
user as the Border could read the seed: the protection is against the model, the skill and Slack acting by words, not against a
compromised process of the same user."""
import base64
import json
import os
import secrets
import time
from pathlib import Path

import ed25519_pure as ed

DEFAULT_DIR = "/var/lib/netclaw/netbox-approval"
TTL_S = 900   # signed before a cold member wakes and runs a model turn: minutes are normal. Single use and the exact plan hash still bind it.


class ApprovalSigner:
    def __init__(self, directory=None, clock=time.time):
        self.dir = Path(directory or os.environ.get("NETCLAW_NETBOX_APPROVAL_DIR") or DEFAULT_DIR)
        self.clock = clock

    def _seed(self) -> bytes:
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o755)
        f = self.dir / "ed25519.seed"
        if not f.exists():
            tmp = self.dir / "ed25519.seed.tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(secrets.token_bytes(32))
            os.replace(tmp, f)
        seed = f.read_bytes()
        pub = self.dir / "ed25519.pub"
        want = ed.public_key(seed).hex()
        if not pub.exists() or pub.read_text().strip() != want:
            pub.write_text(want + "\n")
            os.chmod(pub, 0o644)
        return seed

    def issue(self, plan: dict, approver: str, ttl_s: int = TTL_S) -> str:
        """base64 of {payload, sig} for exactly this plan (hash, device, kind)."""
        seed = self._seed()
        payload = {"v": 1, "hash": plan["hash"], "device": plan["device"], "kind": plan["kind"], "nonce": secrets.token_hex(12),
                   "exp": int(self.clock()) + int(ttl_s), "approver": str(approver)[:80]}
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return base64.b64encode(json.dumps({"p": raw.decode(), "s": ed.sign(seed, raw).hex()}, separators=(",", ":")).encode()).decode()
