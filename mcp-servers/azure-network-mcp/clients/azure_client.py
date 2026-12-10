"""Azure SDK client factory with DefaultAzureCredential and per-subscription client caching."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Optional

from azure.identity import DefaultAzureCredential, ClientSecretCredential
from azure.mgmt.network import NetworkManagementClient
from azure.mgmt.resource.subscriptions import SubscriptionClient
from azure.mgmt.dns import DnsManagementClient
from azure.core.exceptions import ClientAuthenticationError, HttpResponseError

from utils.constants import MAX_CONCURRENT_SUBSCRIPTIONS

logger = logging.getLogger("azure-network-mcp")


_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def check_subscription_id(sub_id: Optional[str], default: Optional[str] = None) -> str:
    """Validate a subscription id against shape and the optional operator allowlist."""
    if not sub_id:
        raise ValueError(
            "No subscription_id provided and AZURE_SUBSCRIPTION_ID is not set. "
            "Pass subscription_id parameter or set the AZURE_SUBSCRIPTION_ID environment variable."
        )
    sub_id = sub_id.strip()
    if not _GUID.fullmatch(sub_id):
        raise ValueError(f"subscription_id {sub_id!r} is not a subscription GUID")
    raw = os.environ.get("AZURE_ALLOWED_SUBSCRIPTION_IDS", "")
    allowed = {s.strip().lower() for s in raw.split(",") if s.strip()}
    if allowed:
        if default:
            allowed.add(default.strip().lower())
        if sub_id.lower() not in allowed:
            raise ValueError(f"subscription {sub_id} is not in AZURE_ALLOWED_SUBSCRIPTION_IDS")
    return sub_id


class AzureClientFactory:
    """Factory for Azure SDK clients with credential caching and concurrency limiting."""

    def __init__(self):
        self._credential: Optional[DefaultAzureCredential | ClientSecretCredential] = None
        self._network_clients: dict[str, NetworkManagementClient] = {}
        self._dns_clients: dict[str, DnsManagementClient] = {}
        self._subscription_client: Optional[SubscriptionClient] = None
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT_SUBSCRIPTIONS)
        self._default_subscription_id: Optional[str] = None

    def initialize(self) -> None:
        """Initialize credentials from environment variables."""
        tenant_id = os.environ.get("AZURE_TENANT_ID")
        client_id = os.environ.get("AZURE_CLIENT_ID")
        client_secret = os.environ.get("AZURE_CLIENT_SECRET")
        self._default_subscription_id = os.environ.get("AZURE_SUBSCRIPTION_ID")

        if tenant_id and client_id and client_secret:
            self._credential = ClientSecretCredential(
                tenant_id=tenant_id,
                client_id=client_id,
                client_secret=client_secret,
            )
            logger.info("Initialized with ClientSecretCredential (service principal)")
        else:
            self._credential = DefaultAzureCredential()
            logger.info("Initialized with DefaultAzureCredential (fallback chain)")

    def validate_credentials(self) -> bool:
        """Validate that credentials can authenticate."""
        if self._credential is None:
            self.initialize()
        try:
            self._credential.get_token("https://management.azure.com/.default")
            logger.info("Credential validation successful")
            return True
        except ClientAuthenticationError as e:
            logger.error(f"Credential validation failed: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during credential validation: {e}")
            return False

    @property
    def default_subscription_id(self) -> Optional[str]:
        return self._default_subscription_id

    def resolve_subscription_id(self, subscription_id: Optional[str] = None) -> str:
        """Resolve subscription ID from parameter or environment default.

        Spec 211 (Appendix C #8): the credential's Azure RBAC remains the primary scope,
        and multi-subscription queries stay the default. A caller-supplied id must be a
        subscription GUID, and when AZURE_ALLOWED_SUBSCRIPTION_IDS (comma-separated) is
        set, only those subscriptions and AZURE_SUBSCRIPTION_ID may be queried.
        """
        return check_subscription_id(subscription_id or self._default_subscription_id,
                                     self._default_subscription_id)

    def get_network_client(self, subscription_id: Optional[str] = None) -> NetworkManagementClient:
        """Get or create a NetworkManagementClient for the given subscription."""
        if self._credential is None:
            self.initialize()
        sub_id = self.resolve_subscription_id(subscription_id)
        if sub_id not in self._network_clients:
            self._network_clients[sub_id] = NetworkManagementClient(
                credential=self._credential,
                subscription_id=sub_id,
            )
        return self._network_clients[sub_id]

    def get_dns_client(self, subscription_id: Optional[str] = None) -> DnsManagementClient:
        """Get or create a DnsManagementClient for the given subscription."""
        if self._credential is None:
            self.initialize()
        sub_id = self.resolve_subscription_id(subscription_id)
        if sub_id not in self._dns_clients:
            self._dns_clients[sub_id] = DnsManagementClient(
                credential=self._credential,
                subscription_id=sub_id,
            )
        return self._dns_clients[sub_id]

    def get_subscription_client(self) -> SubscriptionClient:
        """Get or create a SubscriptionClient."""
        if self._credential is None:
            self.initialize()
        if self._subscription_client is None:
            self._subscription_client = SubscriptionClient(credential=self._credential)
        return self._subscription_client

    @property
    def semaphore(self) -> asyncio.Semaphore:
        """Concurrency semaphore for multi-subscription queries."""
        return self._semaphore


# Singleton instance
azure_client_factory = AzureClientFactory()
