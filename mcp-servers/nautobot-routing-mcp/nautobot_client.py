"""Nautobot API client for routing protocol operations."""

from __future__ import annotations

import logging
import os
import ipaddress
import ssl
from typing import Any, Optional

import httpx
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)


def _validated_base_url(raw: str) -> str:
    """Spec 211 F-039: NAUTOBOT_URL must be a plain http(s) origin, never link-local."""
    value = raw.strip()
    parts = urlsplit(value)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("NAUTOBOT_URL must be an http:// or https:// URL with a host")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("NAUTOBOT_URL must not contain credentials, a query or a fragment")
    try:
        ip = ipaddress.ip_address(parts.hostname)
    except ValueError:
        ip = None
    if ip is not None and (ip.is_link_local or ip.is_multicast or ip.is_unspecified):
        raise ValueError("NAUTOBOT_URL must not target a link-local, multicast or unspecified address")
    if parts.scheme == "http" and not (parts.hostname == "localhost" or (ip is not None and ip.is_loopback)):
        logger.warning("NAUTOBOT_URL uses cleartext http:// to a non-loopback host; "
                       "the Nautobot API token is sent unencrypted. Use https://.")
    return value.rstrip("/")


class NautobotError(Exception):
    pass


class NautobotClient:
    def __init__(self):
        self.url = _validated_base_url(os.environ["NAUTOBOT_URL"])
        self.token = os.environ["NAUTOBOT_TOKEN"]
        verify = os.environ.get("NAUTOBOT_VERIFY_SSL", "true").lower() not in ("0", "false", "no")
        if not verify:
            # Spec 211 F-064: kept as an explicit operator opt-out for lab instances with
            # self-signed certificates; NAUTOBOT_CA_BUNDLE is the supported alternative.
            logger.warning("NAUTOBOT_VERIFY_SSL=false: TLS certificate verification is DISABLED "
                           "for %s. The API token can be intercepted; set NAUTOBOT_CA_BUNDLE "
                           "instead outside an isolated lab.", self.url)
        if verify and os.environ.get("NAUTOBOT_CA_BUNDLE"):
            verify = ssl.create_default_context(cafile=os.environ["NAUTOBOT_CA_BUNDLE"])
        timeout = int(os.environ.get("NAUTOBOT_TIMEOUT", "60"))

        self.http = httpx.AsyncClient(
            headers={
                "Authorization": f"Token {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            verify=verify,
            timeout=timeout,
        )

    async def graphql(self, query: str, variables: Optional[dict] = None) -> dict[str, Any]:
        body: dict[str, Any] = {"query": query}
        if variables:
            body["variables"] = variables
        try:
            resp = await self.http.post(f"{self.url}/api/graphql/", json=body)
        except (httpx.ConnectError, httpx.TimeoutException) as e:
            raise NautobotError(f"Nautobot unreachable: {e}")
        self._check(resp)
        data = resp.json()
        if "errors" in data:
            msgs = "; ".join(e.get("message", str(e)) for e in data["errors"])
            raise NautobotError(f"GraphQL error: {msgs}")
        return data.get("data", {})

    async def rest_get(self, endpoint: str, params: Optional[dict] = None) -> dict[str, Any]:
        return await self._rest("GET", endpoint, params=params)

    async def rest_post(self, endpoint: str, data: dict) -> dict[str, Any]:
        return await self._rest("POST", endpoint, json_body=data)

    async def rest_patch(self, endpoint: str, data: dict) -> dict[str, Any]:
        return await self._rest("PATCH", endpoint, json_body=data)

    async def rest_delete(self, endpoint: str) -> None:
        await self._rest("DELETE", endpoint)

    async def _rest(
        self, method: str, endpoint: str,
        params: Optional[dict] = None, json_body: Optional[dict] = None,
    ) -> dict[str, Any]:
        url = f"{self.url}/api/{endpoint.strip('/')}/"
        try:
            resp = await self.http.request(method, url, params=params, json=json_body)
        except (httpx.ConnectError, httpx.TimeoutException) as e:
            raise NautobotError(f"Nautobot unreachable: {e}")
        self._check(resp)
        if resp.status_code == 204:
            return {}
        return resp.json()

    def _check(self, resp: httpx.Response) -> None:
        if resp.status_code in (401, 403):
            raise NautobotError("Authentication failed. Verify NAUTOBOT_TOKEN.")
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text[:500]
            raise NautobotError(f"API error ({resp.status_code}): {detail}")
