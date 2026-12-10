"""Local-file ingestion policy for rag_ingest (spec 211, F-016).

rag_ingest is reachable by the agent, so its file_path is untrusted input. Indexed
text is returned by rag_search, which would turn "ingest this file" into "read
this file" for credential stores. The parser's extension allowlist already
refuses id_rsa, .env and *.pem by name, but not JSON credential files
(~/.docker/config.json, gcloud application_default_credentials.json,
~/.openclaw/openclaw.json) or a document-named symlink to any secret.

The check runs on the fully resolved path, so a symlink (last component or any
parent) is judged by its target, and the caller parses exactly that path.
Ordinary documents outside hidden directories remain ingestible. With
RAG_INGEST_ALLOWED_ROOTS set (os.pathsep- or comma-separated directories) only
those roots are ingestible, including hidden ones the operator names; key/credential
file names and system trees stay refused everywhere.
"""

import os
import re
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

# Any hidden (dot) directory or file under $HOME is refused by default: that is where
# tools keep credentials (~/.ssh, ~/.aws, ~/.claude/.credentials.json, ~/.codex/auth.json,
# ~/.config/*/*.json, ~/.netrc, ~/.npmrc, ~/.pypirc, ~/.git-credentials ...), and an
# enumerated list always misses one. ~/Library holds app tokens and keychains and is not
# a document location either. Exceptions: the agent workspace under ~/.openclaw, the RAG
# data directory, and directories the operator names in RAG_INGEST_ALLOWED_ROOTS.
_HOME_ALLOWED_HIDDEN = (".openclaw/workspace",)
_HOME_REFUSED_DIRS = ("Library",)
# System trees that are never documents.
_SYSTEM_DIRS = ("/etc", "/private/etc", "/proc", "/sys", "/dev", "/var/run",
                "/private/var/run", "/run", "/var/db", "/private/var/db", "/root")
# Key and credential file names, refused anywhere (also inside allowed roots).
_SECRET_NAME = re.compile(
    r"^(\.?env(\..*)?|\.?netrc|\.?pgpass|\.?git-credentials|\.?npmrc|\.?pypirc"
    r"|\.?credentials(\.json)?|auth\.json|token(s)?\.json|application_default_credentials\.json"
    r"|id_(rsa|dsa|ecdsa|ed25519)(\..*)?"
    r"|.*\.(pem|key|p12|pfx|jks|keystore|kdbx|ppk|keychain|keychain-db))$",
    re.IGNORECASE,
)


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _roots(raw: str) -> List[Path]:
    out = []
    for item in re.split(r"[,%s]" % re.escape(os.pathsep), raw or ""):
        item = item.strip()
        if item:
            out.append(Path(item).expanduser().resolve())
    return out


def resolve_for_ingest(path: Path, data_dir: Path,
                       home: Optional[Path] = None,
                       allowed_roots: Optional[Iterable[Path]] = None
                       ) -> Tuple[Optional[Path], Optional[str]]:
    """(fully resolved path, refusal reason). Parse the returned path: it is the
    one that was judged, so a symlinked parent cannot be swapped in afterwards."""
    try:
        real = Path(path).expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        return None, None  # missing file: the parser reports NOT_FOUND
    data_dir = Path(data_dir).expanduser().resolve()
    if _within(real, data_dir):
        return real, None  # intake staging and retained sources (reindex)
    if _SECRET_NAME.match(real.name):
        return real, "credential or key file"
    for system in _SYSTEM_DIRS:
        if _within(real, Path(system)):
            return real, f"system path {system}"
    roots = list(allowed_roots) if allowed_roots is not None else _roots(
        os.environ.get("RAG_INGEST_ALLOWED_ROOTS", ""))
    if roots:
        if any(_within(real, Path(r)) for r in roots):
            return real, None
        return real, "outside RAG_INGEST_ALLOWED_ROOTS"
    home = (home or Path.home()).resolve()
    if _within(real, home):
        rel = real.relative_to(home)
        if any(_within(real, home / ok) for ok in _HOME_ALLOWED_HIDDEN):
            return real, None
        if any(part.startswith(".") for part in rel.parts):
            return real, "hidden path under the home directory (credential stores live there)"
        if rel.parts and rel.parts[0] in _HOME_REFUSED_DIRS:
            return real, f"~/{rel.parts[0]} (application data and keychains)"
    elif real.name.startswith("."):
        return real, "hidden file"
    return real, None


def ingest_path_refusal(path: Path, data_dir: Path,
                        home: Optional[Path] = None,
                        allowed_roots: Optional[Iterable[Path]] = None) -> Optional[str]:
    """Reason a local file may not be ingested, or None when it may."""
    return resolve_for_ingest(path, data_dir, home, allowed_roots)[1]
