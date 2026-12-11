"""URL fetching + depth-1 same-domain link discovery for rag-mcp (FR-004).

Two-phase protocol: preview (title + in-scope linked pages + scope token,
no ingestion) then ingest (single page, or linked pages with a valid echoed
scope token). The token makes the crawl-confirmation gate structural.
"""

import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import socket
import urllib.request
from typing import Dict, List, Optional, Tuple
from urllib.parse import urldefrag, urljoin, urlparse

from ingestion.local_https import LocalRedirect, fetch_local_https

# Per-process signing key: a scope token is only valid within the server
# process that issued the preview (a restart forces a fresh preview).
_SCOPE_KEY = os.environ.get("RAG_SCOPE_KEY") or secrets.token_hex(16)


class FetchError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def scope_token(url: str, linked_urls: List[str]) -> str:
    payload = url + "|" + "|".join(sorted(linked_urls))
    return hmac.new(_SCOPE_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]


def verify_scope_token(token: str, url: str, linked_urls: List[str]) -> bool:
    return hmac.compare_digest(token or "", scope_token(url, linked_urls))


# ---------------------------------------------------------------------------
# Destination policy (spec 211, F-008). rag_ingest_url is reachable by the agent,
# so a URL is untrusted input: without this an agent steered by prompt injection
# could read cloud metadata or host-local services into the searchable corpus.
#
# Public addresses are always allowed. Loopback and private (RFC 1918, ULA, CGNAT)
# addresses need the operator opt-in RAG_URL_ALLOW_PRIVATE=true -- the appliance
# OpenAPI path of spec 194. Link-local (including 169.254.169.254), cloud metadata,
# unspecified, multicast and reserved addresses are always refused unless a CIDR in
# RAG_URL_ALLOWED_NETS names them explicitly. The policy is applied after DNS
# resolution, to every address a name resolves to, on every redirect hop, and to
# the peer address actually connected (DNS-rebinding guard). Fetching through an
# environment proxy is refused unless RAG_URL_ALLOW_PROXY=true.
# ---------------------------------------------------------------------------
MAX_REDIRECTS = 10
_METADATA_ADDRESSES = frozenset(ipaddress.ip_address(a) for a in (
    "169.254.169.254", "169.254.170.2", "169.254.169.253", "100.100.100.200",
    "fd00:ec2::254", "fd00:ec2::23"))


_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _allowed_nets() -> List[ipaddress._BaseNetwork]:
    nets = []
    for item in os.environ.get("RAG_URL_ALLOWED_NETS", "").split(","):
        item = item.strip()
        if item:
            try:
                nets.append(ipaddress.ip_network(item, strict=False))
            except ValueError:
                continue  # an unparseable entry widens nothing
    return nets


def address_refusal(address: str) -> Optional[str]:
    """Why a destination address may not be fetched, or None when it may."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return "not an IP address"
    if ip.version == 6:
        # IPv6 forms that carry an IPv4 destination are judged by that destination:
        # mapped (::ffff:a.b.c.d), 6to4 (2002::/16), Teredo (2001::/32) and NAT64.
        embedded = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if embedded is None and ip in _NAT64:
            embedded = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        if embedded is not None:
            reason = address_refusal(str(embedded))
            if ip.ipv4_mapped or reason:
                return reason
    if any(ip.version == net.version and ip in net for net in _allowed_nets()):
        return None
    if ip in _METADATA_ADDRESSES:
        return "cloud metadata service"
    if ip.is_link_local:
        return "link-local"
    if ip.is_unspecified or ip.is_multicast:
        return "non-routable"
    shared = ip.version == 4 and ip in ipaddress.ip_network("100.64.0.0/10")
    if ip.is_loopback or ip.is_private or shared:
        if _truthy("RAG_URL_ALLOW_PRIVATE"):
            return None
        return "loopback/private (set RAG_URL_ALLOW_PRIVATE=true to ingest from intranet hosts)"
    if ip.is_reserved or not ip.is_global:
        return "non-global"
    return None


def _resolve_host(host: str, port: int) -> List[str]:
    try:
        return [str(ipaddress.ip_address(host))]
    except ValueError:
        pass
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({info[4][0] for info in infos})


def check_destination(url: str) -> List[str]:
    """Validate scheme and every resolved address of url; return the addresses."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise FetchError(f"Refusing to fetch {url}: only http and https URLs are supported")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        raise FetchError(f"Refusing to fetch {url}: invalid port")
    try:
        addresses = _resolve_host(parsed.hostname, port)
    except OSError as exc:
        raise FetchError(f"Could not resolve {parsed.hostname}: {exc}")
    if not addresses:
        raise FetchError(f"Could not resolve {parsed.hostname}")
    for address in addresses:
        reason = address_refusal(address)
        if reason:
            where = address if parsed.hostname == address else f"{parsed.hostname} -> {address}"
            raise FetchError(f"Refusing to fetch {url}: {where} is {reason}")
    return addresses


def _proxy_for(url: str) -> Optional[str]:
    """The environment proxy httpx would use for url, if any."""
    proxies = urllib.request.getproxies_environment()
    host = urlparse(url).hostname or ""
    if not proxies or urllib.request.proxy_bypass_environment(host, proxies):
        return None
    return proxies.get(urlparse(url).scheme) or proxies.get("all")


def _check_connected_peer(url: str, resp, via_proxy: bool = False) -> None:
    """Refuse when the socket actually connected to a forbidden address."""
    stream = (getattr(resp, "extensions", None) or {}).get("network_stream")
    if stream is None or via_proxy:
        return  # no socket (test transport) or an operator-approved proxy is the peer
    peer = stream.get_extra_info("server_addr")
    if peer:
        reason = address_refusal(str(peer[0]))
        if reason:
            raise FetchError(f"Refusing to fetch {url}: connected to {peer[0]} ({reason})")


def _fetch_one(url: str, addresses: List[str], timeout: float, max_bytes: int,
               verify_ssl: bool):
    """One request, no redirects followed. Returns (body, type) or ('redirect', location)."""
    import httpx

    try:
        local = fetch_local_https(url, timeout, max_bytes, verify_ssl, pinned=addresses[0])
    except LocalRedirect as redirect:
        return "redirect", redirect.status, redirect.location
    if local is not None:
        return local
    options = {"verify": False} if not verify_ssl else {}
    # Through a proxy the proxy resolves and connects, so neither the rebinding check
    # nor the address policy can be enforced here: fail closed unless the operator
    # explicitly accepts the proxy as the egress control (RAG_URL_ALLOW_PROXY=true).
    via_proxy = _proxy_for(url) is not None
    if via_proxy and not _truthy("RAG_URL_ALLOW_PROXY"):
        raise FetchError(f"Refusing to fetch {url} through the environment proxy: the "
                         "destination cannot be verified. Set RAG_URL_ALLOW_PROXY=true to "
                         "accept the proxy as the egress control, or set NO_PROXY for this host.")
    with httpx.stream("GET", url, timeout=timeout, follow_redirects=False, **options) as resp:
        _check_connected_peer(url, resp, via_proxy)
        if resp.is_redirect:
            return "redirect", resp.status_code, resp.headers.get("location", "")
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        chunks, size = [], 0
        for chunk in resp.iter_bytes(chunk_size=min(65536, max_bytes + 1)):
            size += len(chunk)
            if size > max_bytes:
                raise FetchError(f"Document exceeds the {max_bytes}-byte download limit")
            chunks.append(chunk)
        return b"".join(chunks), content_type


def fetch(url: str, timeout: float = 30.0, max_bytes: int = 100 * 1024 * 1024,
          verify_ssl: bool = True) -> Tuple[bytes, str]:
    """Fetch under a decoded-byte cap, including chunked/compressed responses.

    Redirects are followed manually (at most MAX_REDIRECTS) so the destination
    policy is applied to every hop; with verify_ssl=False none are followed."""
    if max_bytes <= 0:
        raise FetchError("Document byte limit must be positive")
    current = url
    try:
        for _hop in range(MAX_REDIRECTS + 1):
            addresses = check_destination(current)
            result = _fetch_one(current, addresses, timeout, max_bytes, verify_ssl)
            if result[0] != "redirect":
                return result
            _, status, location = result
            if not verify_ssl:
                raise FetchError(f"Could not fetch {current}: HTTP {status} redirect refused "
                                 "because TLS verification is disabled for this call")
            if not location:
                raise FetchError(f"Could not fetch {current}: HTTP {status} without a Location")
            current = urldefrag(urljoin(current, location))[0]
        raise FetchError(f"Could not fetch {url}: more than {MAX_REDIRECTS} redirects")
    except FetchError:
        raise
    except Exception as exc:
        raise FetchError(f"Could not fetch {current}: {exc}")


def discover_links(html: str, base_url: str, max_pages: int) -> Dict:
    """Same-domain depth-1 links from a page. Returns
    {linked_pages: [{url, title?}], truncated: bool}."""
    from bs4 import BeautifulSoup

    return _discover_links(BeautifulSoup(html, "html.parser"), base_url, max_pages)


def _discover_links(soup, base_url: str, max_pages: int) -> Dict:
    base_host = urlparse(base_url).netloc
    base_clean = urldefrag(base_url)[0]

    seen, linked = set(), []
    truncated = False
    for a in soup.find_all("a", href=True):
        href = urldefrag(urljoin(base_url, a["href"]))[0]
        parsed = urlparse(href)
        if parsed.scheme not in ("http", "https"):
            continue
        if parsed.netloc != base_host:  # same-domain only
            continue
        if href == base_clean or href in seen:
            continue
        seen.add(href)
        if len(linked) >= max_pages:
            truncated = True
            break
        text = a.get_text(" ", strip=True)
        linked.append({"url": href, "title": text[:120] if text else None})
    return {"linked_pages": linked, "truncated": truncated}


def page_title(html: str, fallback: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    return fallback


def preview_html(html: str, base_url: str, max_pages: int) -> Dict:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else base_url
    links = _discover_links(soup, base_url, max_pages)
    scripts = len(soup.find_all("script"))
    for tag in soup(["head", "script", "style", "noscript", "svg"]):
        tag.decompose()
    text_chars = len(soup.get_text(" ", strip=True))
    thin = text_chars < 80
    spa_shell = thin and scripts > 0 and len(links["linked_pages"]) <= 1
    warning = None
    if spa_shell:
        warning = "Likely JavaScript application shell. Request the static documentation or OpenAPI JSON."
    elif thin:
        warning = "Very little visible text. Check that this page contains the intended document."
    return {**links, "title": title, "text_chars": text_chars, "thin": thin,
            "spa_shell": spa_shell, "warning": warning}


def filename_for_url(url: str, content_type: str) -> str:
    """Stable intake filename for a fetched URL."""
    parsed = urlparse(url)
    # Treat both separators as separators (F-010): on Windows a backslash in the URL
    # path would otherwise become a directory component of INTAKE_DIR / name. The
    # result is reduced to a portable character set (no ':' alternate streams).
    path = parsed.path.replace("\\", "/").rstrip("/")
    stem = (path.rsplit("/", 1)[-1] or parsed.hostname or "page").split("?")[0]
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem).lstrip(".")[:120] or "page"
    digest = hashlib.sha256(url.encode()).hexdigest()[:8]
    ext_map = {
        "text/html": ".html",
        "application/pdf": ".pdf",
        "text/plain": ".txt",
        "text/markdown": ".md",
    }
    ext = ext_map.get(content_type, "")
    if content_type == "application/json" or content_type.endswith("+json"):
        ext = ".json"
    elif content_type == "text/plain" and stem.lower().endswith(".json"):
        ext = ".json"
    if ext and not stem.lower().endswith(ext):
        stem += ext
    if "." not in stem:
        stem += ".html"
    return f"url_{digest}_{stem}"
