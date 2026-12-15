"""Small shared pieces: the upstream error type, settings helpers, secret redaction and the target.

NetClaw runs one Panorama per installation, so the target is always the one in the environment
(PANORAMA_HOST / PANORAMA_API_KEY). The Targets/targets names keep the tool code unchanged.
"""
import contextlib
import os
import re


class UpstreamError(Exception):
    """Panorama refused, failed or could not be reached."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def clean(value):
    """Strip one pair of surrounding quotes, as a shell or dotenv reader would."""
    value = (value or "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def flag(value, default=True):
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() not in ("0", "false", "no", "off")


def env(name, *fallbacks, default=""):
    """The first of name and its deprecated fallbacks that is set."""
    for key in (name, *fallbacks):
        value = clean(os.environ.get(key, ""))
        if value:
            return value
    return default


# ---------------------------------------------------------------- redaction (field names and values)

REDACTED = "<redacted>"
SECRET_WORDS = {"secret", "password", "passwd", "passphrase", "pwd", "community", "psk", "credential",
                "credentials", "token", "privatekey"}


def _words(key):
    key = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(key))
    return [w for w in re.split(r"[\s_\-.]+", key.lower()) if w]


def is_secret(key, not_secret=()):
    """True when a field name marks a secret. not_secret: lower-case names to show as they are."""
    words = _words(key)
    if not words or str(key).lower() in not_secret:
        return False
    return bool(SECRET_WORDS & set(words)) or words[-1] == "key" or "".join(words) in SECRET_WORDS


def redact(obj, not_secret=(), drop=()):
    """A copy of obj with secret-named fields replaced at any depth; fields named in drop are removed."""
    if isinstance(obj, dict):
        return {k: (REDACTED if is_secret(k, not_secret) and v not in (None, "", [], {})
                    else redact(v, not_secret, drop))
                for k, v in obj.items() if k not in drop}
    if isinstance(obj, list):
        return [redact(v, not_secret, drop) for v in obj]
    return obj


_VALUE = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
     "<redacted:private_key>"),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"), "<redacted:jwt>"),
    ("config_secret", re.compile(
        r"(?im)("
        r"^[ \t]*(?:enable |username \S+ (?:privilege \d+ |role \S+ )*)(?:password|secret)(?: \d(?= +\S))?"
        r"|^[ \t]*password(?: \d)?(?= +\S+[ \t]*$)"
        r"|\b(?:password|secret|key|key-string|md5) (?:0(?= +\S)|[5-9](?= +(?:\$|[0-9A-Fa-f]{4,}\b|\S{16,})))"
        r"|\bsnmp-server community"
        r"|\b(?:tacacs|radius)-server key(?: \d(?= +\S))?"
        r"|\bpre-shared-key(?: (?:local|remote))?(?: \d(?= +\S))?"
        r"|^[ \t]*key-string(?: \d(?= +\S))?"
        r"|\b(?:authentication|message-digest)-key \d+ md5(?: \d(?= +\S))?"
        r"|\bwpa-psk (?:ascii|hex)(?: \d(?= +\S))?"
        r") +(?!<redacted)(\S+)"),
     lambda m: f"{m.group(1)} <redacted:config_secret>"),
    ("hash", re.compile(r"\$(?:1|5|6|8|9)\$[A-Za-z0-9./]{2,16}\$[A-Za-z0-9./]{20,}"), "<redacted:hash>"),
]


def _scrub_text(text):
    if len(text) < 12:
        return text
    for _kind, pattern, repl in _VALUE:
        text = pattern.sub(repl, text)
    return text


def scrub(obj):
    """A copy of obj with secret-looking string values replaced, whatever the field is called."""
    if isinstance(obj, str):
        return _scrub_text(obj)
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [scrub(v) for v in obj]
    return obj


# ---------------------------------------------------------------- the one target

class TargetError(UpstreamError):
    def __init__(self, message):
        super().__init__(message, status=400)


class Targets:
    """The single Panorama of this installation, read from the environment on each call."""

    def __init__(self, name, env_target):
        self._env_target = env_target

    def names(self):
        return ["default"]

    def current_key(self):
        return "default"

    def resolve(self, name=None):
        target = self._env_target()
        if not target:
            raise TargetError("Panorama is not configured: set PANORAMA_HOST and PANORAMA_API_KEY")
        return {"name": "default", **target}

    def current(self):
        return self.resolve()


class targets:  # noqa: N801  (kept as a namespace so tool code reads the same)
    @staticmethod
    @contextlib.contextmanager
    def use(name):
        yield

    @staticmethod
    def in_context(fn):
        return fn
