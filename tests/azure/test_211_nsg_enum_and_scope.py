"""Spec 211 Appendix C #7 and #8 for azure-network-mcp.

#7: Azure SDK enums are (str, Enum) mixins, so str(member) is 'SecurityRuleDirection.INBOUND'
    and never equals 'Inbound'. The mapping must use the member value, or the inbound rule
    list is empty and the CIS inbound checks never fire.
#8: subscription ids are GUID-shaped and, when AZURE_ALLOWED_SUBSCRIPTION_IDS is set, scoped.

The azure suite installs no Azure SDK, so the SDK modules the server imports are stubbed
and the SDK enum shape is reproduced exactly. Real-SDK before/after evidence:
specs/211-security-audit/evidence/B-azure-live.txt.
"""
import enum
import sys
import types
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parents[2] / "mcp-servers" / "azure-network-mcp"


@pytest.fixture(scope="module")
def mods():
    stubs = {}
    for name in ("azure", "azure.identity", "azure.mgmt", "azure.mgmt.network",
                 "azure.mgmt.resource", "azure.mgmt.resource.subscriptions", "azure.mgmt.dns",
                 "azure.core", "azure.core.exceptions"):
        stubs[name] = sys.modules.get(name)
        if name not in sys.modules:
            sys.modules[name] = types.ModuleType(name)
    for attr in ("DefaultAzureCredential", "ClientSecretCredential"):
        setattr(sys.modules["azure.identity"], attr, type(attr, (), {}))
    sys.modules["azure.mgmt.network"].NetworkManagementClient = type("N", (), {})
    sys.modules["azure.mgmt.resource.subscriptions"].SubscriptionClient = type("S", (), {})
    sys.modules["azure.mgmt.dns"].DnsManagementClient = type("D", (), {})
    for attr in ("ClientAuthenticationError", "HttpResponseError", "ResourceNotFoundError",
                 "ServiceRequestError"):
        setattr(sys.modules["azure.core.exceptions"], attr, type(attr, (Exception,), {}))
    sys.path.insert(0, str(SERVER))
    from tools import nsg
    from compliance import cis_azure
    from clients import azure_client
    yield nsg, cis_azure, azure_client
    sys.path.remove(str(SERVER))
    for name, old in stubs.items():
        if old is None:
            sys.modules.pop(name, None)


class SecurityRuleDirection(str, enum.Enum):  # the SDK's exact shape
    INBOUND = "Inbound"
    OUTBOUND = "Outbound"


class SecurityRuleAccess(str, enum.Enum):
    ALLOW = "Allow"
    DENY = "Deny"


class SecurityRuleProtocol(str, enum.Enum):
    TCP = "Tcp"
    UDP = "Udp"
    ASTERISK = "*"


def _sdk_rule(port="3389", protocol=SecurityRuleProtocol.TCP, direction=SecurityRuleDirection.INBOUND):
    return types.SimpleNamespace(
        name="open", priority=100, direction=direction, access=SecurityRuleAccess.ALLOW,
        protocol=protocol, source_address_prefix="*", source_address_prefixes=[],
        source_port_range="*", destination_address_prefix="*", destination_address_prefixes=[],
        destination_port_range=port, description=None)


def test_sdk_enum_str_is_the_trap():
    assert str(SecurityRuleDirection.INBOUND) != "Inbound"


def test_mapping_uses_enum_values(mods):
    nsg, _, _ = mods
    rule = nsg._map_security_rule(_sdk_rule())
    assert (rule.direction, rule.access, rule.protocol) == ("Inbound", "Allow", "Tcp")
    # Unknown values arrive as plain strings and pass through unchanged.
    assert nsg._map_security_rule(_sdk_rule(direction="Inbound")).direction == "Inbound"


@pytest.mark.parametrize("port,protocol,cis", [("3389", SecurityRuleProtocol.TCP, "6.1"),
                                               ("22", SecurityRuleProtocol.TCP, "6.2"),
                                               ("*", SecurityRuleProtocol.UDP, "6.3")])
def test_cis_inbound_checks_fire_on_sdk_rules(mods, port, protocol, cis):
    nsg, cis_azure, _ = mods
    rules = [nsg._map_security_rule(_sdk_rule(port, protocol))]
    ids = {f.rule_id for f in cis_azure.run_all_checks(rules, "nsg-id", "nsg")}
    assert cis in ids, ids


def test_subscription_ids_are_guid_shaped_and_optionally_scoped(mods, monkeypatch):
    _, _, client = mods
    default = "11111111-1111-1111-1111-111111111111"
    other = "22222222-2222-2222-2222-222222222222"
    monkeypatch.delenv("AZURE_ALLOWED_SUBSCRIPTION_IDS", raising=False)
    assert client.check_subscription_id(other, default) == other  # default: RBAC is the scope
    for bad in ("../../providers/x", "sub?x=1", "", None):
        with pytest.raises(ValueError):
            client.check_subscription_id(bad, None)
    monkeypatch.setenv("AZURE_ALLOWED_SUBSCRIPTION_IDS", "33333333-3333-3333-3333-333333333333")
    assert client.check_subscription_id(default, default) == default
    with pytest.raises(ValueError, match="AZURE_ALLOWED_SUBSCRIPTION_IDS"):
        client.check_subscription_id(other, default)
