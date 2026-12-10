"""Bounded HTTP/2 negotiation for local HTTPS appliances using optional curl."""

import ipaddress
import shutil
import subprocess
import tempfile
from functools import lru_cache
from urllib.parse import urlparse


class LocalRedirect(Exception):
    """A 3xx answer; the caller applies its destination policy before following."""

    def __init__(self, status: str, location: str):
        super().__init__(f"HTTP {status} redirect to {location}")
        self.status = status
        self.location = location


def _local_https(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return host == "localhost" or host.endswith((".local", ".lan", ".home.arpa", ".internal"))


@lru_cache(maxsize=1)
def _http2_curl():
    exe = shutil.which("curl")
    if exe:
        result = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=5)
        if any("HTTP2" in line.split() for line in result.stdout.splitlines() if line.startswith("Features:")):
            return exe
    return None


def fetch_local_https(url, timeout, max_bytes, verify_ssl, pinned=None):
    """Return None when the ordinary HTTP transport should handle the URL.

    Redirects are never followed here: a 3xx raises LocalRedirect so the caller
    re-applies its destination policy to the next hop. `pinned` is the address
    the caller already validated; curl connects to it rather than re-resolving.
    """
    if not _local_https(url):
        return None
    exe = _http2_curl()
    if not exe:
        return None
    # --disable must be first to keep ~/.curlrc from changing transport policy.
    # Keep the decoded body on a pipe: Content-Length and --max-filesize alone
    # cannot cap a compressed response or chunked response on older curl builds.
    args = [exe, "--disable", "--globoff", "--silent", "--http2", "--compressed",
            "--proto", "=https", "--proto-redir", "=https", "--noproxy", "*",
            "--max-time", str(timeout), "--max-filesize", str(max_bytes),
            "--write-out", "%{stderr}%{response_code}\\n%{content_type}\\n%{redirect_url}"]
    if not verify_ssl:
        args.append("--insecure")
    parsed = urlparse(url)
    if pinned and parsed.hostname:
        try:
            ip = ipaddress.ip_address(pinned)
        except ValueError:
            ip = None
        if ip is not None and parsed.hostname != str(ip):
            target = f"[{ip}]" if ip.version == 6 else str(ip)
            args.extend(["--resolve", f"{parsed.hostname}:{parsed.port or 443}:{target}"])
    with tempfile.TemporaryFile() as metadata:
        with subprocess.Popen([*args, "--", url], stdout=subprocess.PIPE, stderr=metadata) as proc:
            try:
                body = proc.stdout.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise ValueError(f"Document exceeds the {max_bytes}-byte download limit")
            except BaseException:
                proc.kill()
                raise
            code = proc.wait()
        metadata.seek(0)
        status, media, location = (metadata.read(8192).decode(errors="replace").split("\n") + ["", ""])[:3]
    if code == 63:
        raise ValueError(f"Document exceeds the {max_bytes}-byte download limit")
    if code:
        raise ValueError(f"Local HTTPS fetch failed (curl exit {code})")
    if status[:1] == "3":
        raise LocalRedirect(status, location.strip())
    if status[:1] != "2":
        raise ValueError(f"Local HTTPS fetch returned HTTP {status}")
    return body, media.split(";")[0].strip().lower()
