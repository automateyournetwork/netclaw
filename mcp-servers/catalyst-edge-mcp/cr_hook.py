"""Production change-request hook (FR-026): a write is applied only if an external CR system approves *that exact change*.

When NETCLAW_EDGE_MODE=production the change engine calls ``CrHook.check`` immediately before touching the switch. The hook:

* computes the change hash (SHA-256 over a canonical form of operation, target, NETCONF payload, CLI lines and expectations);
* POSTs a JSON request to NETCLAW_EDGE_CR_URL (https, port 443 only) through the egress proxy (the same CONNECT-only,
  allow-listed tunnel the Border uses for every outbound call; the CR host must be in NETCLAW_EDGE_EGRESS_ALLOW);
* signs the request: ``X-NetClaw-Signature: sha256=HMAC(secret, "<timestamp>.<nonce>." + body)`` with
  ``X-NetClaw-Timestamp`` and ``X-NetClaw-Nonce``;
* accepts only an HTTP 200 whose JSON body says ``{"status": "approved", "change_hash": <same hash>, "nonce": <same nonce>}``
  and whose ``X-NetClaw-Response-Signature`` is ``sha256=HMAC(secret, "resp.<nonce>." + raw body)``. An optional
  ``expires_at`` (epoch seconds) and ``cr_id`` are honoured/recorded.

Everything else fails closed: not configured, bad URL, proxy down, timeout, non-200, redirect, oversized or malformed body,
missing/incorrect response signature, a different hash or nonce, status other than "approved" (denied, pending, ...),
or an expired approval. The shared secret is never logged or audited.
"""
from __future__ import annotations
import hashlib, hmac, json, secrets, time
from urllib.parse import urlsplit

from policy import PolicyError

MAX_BODY = 65536


def change_hash(p) -> str:
    """Canonical hash of what will be applied (not the human-readable diff)."""
    canon = {"operation": p["operation"], "target": p["target"], "netconf": p.get("netconf") or "",
             "cli": list(p.get("cli") or []), "expect_present": list(p.get("expect_present") or []),
             "expect_absent": list(p.get("expect_absent") or [])}
    if p.get("cli_alt"):                       # the server-built CLI alternative is part of what is approved
        canon["cli_alt"] = list(p["cli_alt"])
    return hashlib.sha256(json.dumps(canon, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _httpx_post(proxy):
    def post(url, body, headers, timeout):
        import httpx
        with httpx.Client(proxy=proxy, timeout=timeout, follow_redirects=False, verify=True) as c:
            r = c.post(url, content=body, headers=headers)
            return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content[:MAX_BODY + 1]
    return post


class CrHook:
    def __init__(self, url="", secret=b"", proxy=None, timeout=10.0, edge_id="edge", post=None, clock=time.time,
                 nonce=lambda: secrets.token_hex(16)):
        self.url, self.secret, self.timeout, self.edge_id = url, secret, timeout, edge_id
        self.clock, self._nonce = clock, nonce
        self._post = post or _httpx_post(proxy)
        self.problem = self._config_problem()

    def _config_problem(self):
        if not self.url:
            return "NETCLAW_EDGE_CR_URL is not set"
        u = urlsplit(self.url)
        if u.scheme != "https" or not u.hostname or u.username or u.password or (u.port not in (None, 443)):
            return "NETCLAW_EDGE_CR_URL must be an https URL on port 443 without credentials"
        if len(self.secret) < 16:
            return "NETCLAW_EDGE_CR_SECRET must be at least 16 bytes"
        return None

    @property
    def configured(self) -> bool:
        return self.problem is None

    def __call__(self) -> bool:
        """The generic mode gate used by policy.writes_allowed: production writes are only possible with a usable hook.
        The real decision is per change, in ``check``."""
        return self.configured

    @classmethod
    def from_env(cls, env, audit_id="edge", post=None):
        from auth_backends import _read_secret
        try:
            secret = _read_secret(env, "NETCLAW_EDGE_CR_SECRET")
        except Exception:
            secret = b""
        proxy = env.get("NETCLAW_EDGE_CR_PROXY") or f"http://127.0.0.1:{env.get('NETCLAW_EDGE_PROXY_PORT', '3128')}"
        return cls(env.get("NETCLAW_EDGE_CR_URL", ""), secret, proxy, float(env.get("NETCLAW_EDGE_CR_TIMEOUT_S", "10")),
                   edge_id=audit_id, post=post)

    # -- decision --------------------------------------------------------------------------------------------------
    def check(self, p, session, h=None) -> dict:
        """Return {'cr_id', 'change_hash_prefix'} if approved; raise PolicyError otherwise (always fail closed)."""
        if self.problem:
            raise PolicyError("cr_unconfigured", f"Change-request hook is not usable: {self.problem}.")
        h = h or change_hash(p)
        now = int(self.clock())
        nonce = self._nonce()
        body = json.dumps({"edge_id": self.edge_id, "change_id": p["id"], "change_hash": h, "operation": p["operation"],
                           "target": p["target"], "protected": bool(p.get("protected")), "operator": p["operator"],
                           "approver": p.get("approver"), "requested_by": session["user"], "diff": str(p.get("diff", ""))[:4000],
                           "nonce": nonce, "timestamp": now}, sort_keys=True).encode()
        headers = {"content-type": "application/json", "x-netclaw-timestamp": str(now), "x-netclaw-nonce": nonce,
                   "x-netclaw-signature": "sha256=" + hmac.new(self.secret, f"{now}.{nonce}.".encode() + body, hashlib.sha256).hexdigest()}
        try:
            status, rh, raw = self._post(self.url, body, headers, self.timeout)
        except Exception:
            raise PolicyError("cr_unreachable", "The change-request system could not be reached; the change is not applied.") from None
        if status != 200 or len(raw) > MAX_BODY:
            raise PolicyError("cr_error", f"The change-request system answered HTTP {status}; the change is not applied.")
        want = "sha256=" + hmac.new(self.secret, f"resp.{nonce}.".encode() + raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, rh.get("x-netclaw-response-signature", "")):
            raise PolicyError("cr_bad_signature", "The change-request reply was not authentic; the change is not applied.")
        try:
            doc = json.loads(raw)
            ok = isinstance(doc, dict)
        except ValueError:
            ok = False
        if not ok:
            raise PolicyError("cr_error", "The change-request reply was malformed; the change is not applied.")
        if doc.get("nonce") != nonce or doc.get("change_hash") != h:
            raise PolicyError("cr_mismatch", "The change-request reply is for a different change; the change is not applied.")
        if doc.get("status") != "approved":
            raise PolicyError("cr_not_approved", f"Change request is {str(doc.get('status'))[:20]}, not approved; the change is not applied.")
        exp = doc.get("expires_at")
        if exp is not None and (not isinstance(exp, (int, float)) or exp <= self.clock()):
            raise PolicyError("cr_expired", "The change-request approval has expired; the change is not applied.")
        return {"cr_id": str(doc.get("cr_id", ""))[:64], "change_hash_prefix": h[:24]}
