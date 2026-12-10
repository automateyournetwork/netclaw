"""Platform push-notification fallback for a disconnected NCFED edge node
(feature 066, US3/T031/FR-011). Sends via Firebase Cloud Messaging for **every**
platform, including iOS — Firebase relays to APNs internally using the APNs auth
key uploaded to the Firebase project, so the Border never speaks Apple's raw
HTTP/2 API. See send_push_notification() for why (spec 103, decision 2026-08-10).

Status: the FCM path is **verified against a real device** — delivered to the
enrolled Android on 2026-08-10 16:56. A direct-to-APNs implementation used to
live here and was removed unexecuted: it required the raw APNs device token,
while the client registers an FCM registration token, so it could only ever have
returned `BadDeviceToken`.

Middle tier of three. Live WebSocket delivery is preferred (FederationService.
push_to_edge); if the device is disconnected this runs; if this also fails the
content is queued and replayed on next connect (edge_queue.py). No tier is
load-bearing alone — a phone with no working push transport still loses nothing.
"""

import base64
import hashlib
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Optional

import httpx

logger = logging.getLogger("n2n.push_notify")

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_fcm_token_cache: dict = {"token": None, "expires_at": 0.0}


def _b64url(data: bytes) -> bytes:
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def _fcm_service_account() -> Optional[dict]:
    path = os.environ.get("FCM_SERVICE_ACCOUNT_JSON")
    if not path or not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


async def _fcm_access_token(sa: dict) -> str:
    """Exchanges the service account's RS256-signed JWT assertion for a
    short-lived OAuth2 access token (Google's JWT Bearer flow) — cached
    until shortly before expiry."""
    now = time.time()
    if _fcm_token_cache["token"] and now < _fcm_token_cache["expires_at"] - 60:
        return _fcm_token_cache["token"]
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    iat = int(now)
    exp = iat + 3600
    claims = _b64url(json.dumps({
        "iss": sa["client_email"],
        "scope": FCM_SCOPE,
        "aud": sa["token_uri"],
        "iat": iat,
        "exp": exp,
    }, separators=(",", ":")).encode())
    signing_input = header + b"." + claims
    key = serialization.load_pem_private_key(sa["private_key"].encode(), password=None)
    signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    assertion = signing_input + b"." + _b64url(signature)

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(sa["token_uri"], data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion.decode(),
        })
        resp.raise_for_status()
        data = resp.json()
    _fcm_token_cache["token"] = data["access_token"]
    _fcm_token_cache["expires_at"] = now + data.get("expires_in", 3600)
    return _fcm_token_cache["token"]


def _preview(content: dict) -> str:
    if content.get("content_type") != "text":
        return f"[{content.get('content_type')}] new message"
    return str(content.get("content", ""))[:200]


# --- Spec 211 F-022: Border-signed push data -------------------------------
#
# The phone used to put a foreground push's `data` straight into its feed and
# approvals. A push is only as trustworthy as whoever holds the Firebase sender
# credential, which is not the same thing as the enrolled Border. Every data
# payload is therefore signed with a Border push-signing key (ECDSA P-256 /
# SHA-256). The phone learns that key only over the authenticated edge
# WebSocket (`border.push_signing` in the in2n/enroll and in2n/hello replies)
# and refuses content whose signature, member binding, freshness or nonce does
# not check out. See specs/211-security-audit/evidence/F-022-push-signing.txt.
#
# Signing input (identical in lib/ncfed/push_signature.dart):
#   b"netclaw.ncfed.push/v1\x00" ||
#   for each signed field name, in ascending code-point order:
#     u32be(len(utf8(name))) || utf8(name) || u32be(len(utf8(value))) || utf8(value)
# The signed field set is named by `ncfed_push_fields` (itself signed), so the
# signature never depends on extra keys a push transport may add.

PUSH_SIG_CONTEXT = b"netclaw.ncfed.push/v1\x00"
PUSH_SIG_ALGORITHM = "ecdsa-p256-sha256"
PUSH_META_PREFIX = "ncfed_push_"
PUSH_FIELD_SIG = "ncfed_push_sig"
PUSH_META_FIELDS = ("ncfed_push_v", "ncfed_push_ts", "ncfed_push_nonce",
                    "ncfed_push_member", "ncfed_push_kid", "ncfed_push_fields")
PUSH_MAX_SKEW_SECONDS = 300
# FCM rejects a message whose payload exceeds 4096 bytes (data + notification).
# The notification preview is at most 200 characters, so the data block keeps a
# fixed budget well below the limit, signature included.
FCM_DATA_BUDGET = 3072
FCM_MESSAGE_LIMIT = 4096
_FIELD_NAME = re.compile(r"^[a-z0-9_]{1,64}$")


def push_signing_input(fields: dict) -> bytes:
    """Canonical bytes signed for one push. `fields` is every signed field
    (str -> str), metadata included, signature excluded."""
    out = bytearray(PUSH_SIG_CONTEXT)
    for name in sorted(fields):
        if not _FIELD_NAME.match(name):
            raise ValueError(f"push field name {name!r} is not canonical")
        value = fields[name]
        if not isinstance(value, str):
            raise ValueError(f"push field {name!r} must be a string")
        for part in (name.encode("utf-8"), value.encode("utf-8")):
            out += len(part).to_bytes(4, "big") + part
    return bytes(out)


def _b64url_nopad(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _data_size(data: dict) -> int:
    return sum(len(k.encode()) + len(v.encode()) for k, v in data.items())


class PushSigner:
    """The Border's push-signing key: one ECDSA P-256 key under
    keys/push/push-signing.key (0600), created once. Kept separate from the
    TLS host credential, which rotates with ACME and serves another protocol."""

    def __init__(self, private_key):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        if not (isinstance(private_key, ec.EllipticCurvePrivateKey)
                and isinstance(private_key.curve, ec.SECP256R1)):
            raise ValueError("push-signing key must be ECDSA P-256")
        self._key = private_key
        self.spki = private_key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        self.key_id = hashlib.sha256(self.spki).hexdigest()

    @classmethod
    def generate(cls) -> "PushSigner":
        from cryptography.hazmat.primitives.asymmetric import ec
        return cls(ec.generate_private_key(ec.SECP256R1()))

    @classmethod
    def load_or_create(cls, keys_dir) -> "PushSigner":
        from cryptography.hazmat.primitives import serialization
        from . import certs
        directory = Path(keys_dir) / "push"
        directory.mkdir(mode=0o700, exist_ok=True)
        os.chmod(directory, 0o700)
        path = directory / "push-signing.key"
        if path.is_symlink():
            raise ValueError("push-signing key path must be a regular file")
        if path.exists():
            return cls(serialization.load_pem_private_key(path.read_bytes(), password=None))
        signer = cls.generate()
        pem = signer._key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()).decode()
        certs._write_secret(path, pem)
        return signer

    def descriptor(self) -> dict:
        """What the phone pins, delivered only over the authenticated edge WS."""
        return {"algorithm": PUSH_SIG_ALGORITHM, "key_id": self.key_id,
                "spki": base64.b64encode(self.spki).decode()}

    def sign(self, data: dict, member_id: str, *, now: Optional[float] = None,
             nonce: Optional[str] = None) -> dict:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        if not member_id or not isinstance(member_id, str):
            raise ValueError("a signed push must name its member")
        fields = {}
        for k, v in data.items():
            if k.startswith(PUSH_META_PREFIX):
                raise ValueError(f"content field {k!r} uses the reserved prefix")
            fields[k] = str(v)
        fields.update({
            "ncfed_push_v": "1",
            "ncfed_push_ts": str(int(time.time() if now is None else now)),
            "ncfed_push_nonce": nonce or secrets.token_hex(16),
            "ncfed_push_member": member_id,
            "ncfed_push_kid": self.key_id,
        })
        fields["ncfed_push_fields"] = ",".join(sorted([*fields, "ncfed_push_fields"]))
        signature = self._key.sign(push_signing_input(fields), ec.ECDSA(hashes.SHA256()))
        return {**fields, PUSH_FIELD_SIG: _b64url_nopad(signature)}


def fcm_data_budget(notification: dict) -> int:
    """Data bytes left once the notification block (JSON-escaped, so counted
    conservatively) and a fixed framing margin are taken from the FCM limit."""
    used = len(json.dumps(notification).encode())
    return max(0, min(FCM_DATA_BUDGET, FCM_MESSAGE_LIMIT - used - 256))


def build_push_data(content: dict, member_id: str, signer: PushSigner, *,
                    budget: int = FCM_DATA_BUDGET, **kw) -> dict:
    """The signed FCM data block. Content too large for the FCM budget is left
    out (`content_omitted`): the push is then a signed wake signal and the
    message arrives by replay over the live channel (spec 106)."""
    data = signer.sign({k: str(v) for k, v in content.items()}, member_id, **kw)
    if _data_size(data) <= budget:
        return data
    trimmed = {k: str(v) for k, v in content.items() if k != "content"}
    trimmed["content_omitted"] = "1"
    data = signer.sign(trimmed, member_id, **kw)
    if _data_size(data) > budget:
        raise ValueError("push metadata exceeds the FCM data budget")
    return data


def verify_push_data(data: dict, spki_der: bytes, member_id: str, *,
                     now: Optional[float] = None,
                     max_skew: int = PUSH_MAX_SKEW_SECONDS) -> dict:
    """Reference verifier (the phone's is push_signature.dart). Returns the
    signed content fields without metadata; raises ValueError otherwise."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    names = str(data.get("ncfed_push_fields", "")).split(",")
    if (names != sorted(set(names)) or not set(PUSH_META_FIELDS) <= set(names)
            or PUSH_FIELD_SIG in names or any(n not in data for n in names)):
        raise ValueError("unsigned or malformed push")
    fields = {n: data[n] for n in names}
    if fields["ncfed_push_v"] != "1" or fields["ncfed_push_member"] != member_id:
        raise ValueError("push not for this member")
    if fields["ncfed_push_kid"] != hashlib.sha256(spki_der).hexdigest():
        raise ValueError("unknown push key")
    ts = int(fields["ncfed_push_ts"])
    if abs((time.time() if now is None else now) - ts) > max_skew:
        raise ValueError("stale push")
    sig = base64.urlsafe_b64decode(data[PUSH_FIELD_SIG] + "=" * (-len(data[PUSH_FIELD_SIG]) % 4))
    key = serialization.load_der_public_key(spki_der)
    try:
        key.verify(sig, push_signing_input(fields), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        raise ValueError("bad push signature") from None
    return {k: v for k, v in fields.items() if not k.startswith(PUSH_META_PREFIX)}


async def send_fcm(token: str, content: dict, *, member_id: str, signer: PushSigner) -> dict:
    """Sends one FCM v1 data+notification message. `content` is the same
    dict push_to_edge would have delivered over n2n/edge/message; the data
    block carries it signed by the Border (spec 211, F-022)."""
    sa = _fcm_service_account()
    if not sa:
        raise RuntimeError("FCM_SERVICE_ACCOUNT_JSON not configured")
    notification = {"title": "NetClaw", "body": _preview(content)}
    data = build_push_data(content, member_id, signer, budget=fcm_data_budget(notification))
    access_token = await _fcm_access_token(sa)
    project_id = sa["project_id"]
    message = {
        "message": {
            "token": token,
            "notification": notification,
            "data": data,
        }
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send",
            headers={"Authorization": f"Bearer {access_token}"},
            json=message)
        resp.raise_for_status()
        return resp.json()


def _looks_like_raw_apns_token(token: str) -> bool:
    """A raw APNs device token is hex, 64 chars (older) or 160 (newer). An FCM
    registration token is much longer and contains ':' plus non-hex characters."""
    t = token.strip()
    if len(t) not in (64, 160):
        return False
    try:
        int(t, 16)
    except ValueError:
        return False
    return True


async def send_push_notification(member: dict, content: dict, *,
                                 signer: Optional[PushSigner] = None) -> dict:
    """Sends one push via FCM, whatever the device's platform.

    **Every platform goes through FCM, including iOS** (decision 2026-08-10,
    spec 103). Firebase relays to APNs internally using the APNs auth key
    uploaded to the Firebase project's Cloud Messaging config, so the Border
    never talks to Apple's raw API.

    Why not direct-to-APNs: the client registers
    `FirebaseMessaging.instance.getToken()`, which is an **FCM registration
    token**, not the raw APNs device token that
    `https://api.push.apple.com/3/device/{token}` requires — posting one to the
    other returns `BadDeviceToken`. Confirmed empirically: the enrolled iPhone
    had `push_platform='apns'` with a 142-char `<instanceID>:APA91b…` FCM token.
    Rather than add a second delivery mechanism (and put ~60 lines of never-
    executed ES256/JWT code into production), iOS consolidates onto the FCM path
    that was already a dependency of this feature and already verified working
    against a real device.

    `platform='apns'` is still accepted so a device enrolled before that decision
    keeps working without re-registering — its token is an FCM token regardless.
    A genuinely raw APNs token is rejected loudly rather than being sent to FCM,
    which would otherwise fail as an opaque vendor error.
    """
    platform = member.get("push_platform")
    token = member.get("push_token")
    if signer is None:
        # Spec 211 F-022: never emit an unsigned data payload.
        raise RuntimeError("push-signing key unavailable; refusing an unsigned push")
    member_id = member.get("member_id")
    if not platform or not token:
        raise RuntimeError(f"{member_id} has no registered push token")
    if platform not in ("fcm", "apns"):
        raise RuntimeError(f"unsupported push platform {platform!r}")
    if _looks_like_raw_apns_token(token):
        raise RuntimeError(
            f"{member_id} registered a raw APNs device token, but this Border "
            f"delivers iOS pushes via FCM (spec 103, decision A). The client must "
            f"register FirebaseMessaging.instance.getToken(), not getAPNSToken().")
    if platform == "apns":
        logger.info("%s registered as 'apns'; delivering via FCM (its token is an "
                    "FCM registration token). Harmless — see send_push_notification.",
                    member_id)
    return await send_fcm(token, content, member_id=member_id, signer=signer)
