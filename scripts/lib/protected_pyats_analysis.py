"""Spec 251: the contract v3 device read. The pinned v1 adapter (`protected_pyats`), unchanged, with one
difference: the command may be any of the fixed read-only V3_SHOW_COMMANDS instead of only `show version`.

Each v3 step runs in its own one-operation child (`protected-analysis-tool-broker.py`), started after the
member's ledger claimed the step and the Border authorized it. v1/v2 and the named-device path never load
this module.
"""
import protected_pyats as base

# Must equal bgp.federation.protected_analysis.V3_SHOW_COMMANDS (a test checks this).
V3_SHOW_COMMANDS = ('show access-lists', 'show cdp neighbors', 'show interfaces', 'show inventory', 'show ip arp',
                    'show ip interface brief', 'show ip protocols', 'show ip route', 'show version')


# Spec 251: the Unicon 25.2 install manifests qualified for the v3 device read. The macOS arm64 one is the
# v1 adapter's own pin. The Linux x86_64 one (manylinux wheels) was compared with it on 2026-12-19: all 536
# .py files are byte-identical, and the 44 compiled modules are the same modules built for x86_64.
UNICON_MANIFESTS = frozenset({base.UNICON_SOURCE_SHA256,
                              "adc8ac4e010199f5ce4e2004c93728b9bf05e84d6bd402a7156a4c650654e830"})


def validate_native_policy(document, device_name):
    """`base.validate_native_policy` (plugin, versions, manifest) accepting either qualified manifest."""
    original = base.UNICON_SOURCE_SHA256
    try:
        for manifest in sorted(UNICON_MANIFESTS):
            base.UNICON_SOURCE_SHA256 = manifest
            try:
                return base.validate_native_policy(document, device_name)
            except base.ProtectedPyatsRefused as exc:
                if str(exc) != "native_dependency_source_changed":
                    raise
        raise base.ProtectedPyatsRefused("native_dependency_source_changed")
    finally:
        base.UNICON_SOURCE_SHA256 = original


def validate_arguments(arguments):
    if not isinstance(arguments, dict) or set(arguments) != base.ARGUMENT_KEYS:
        raise base.ProtectedPyatsRefused("exact_arguments_required")
    if (not isinstance(arguments["device_name"], str)
            or not 1 <= len(arguments["device_name"]) <= 200
            or arguments["command"] not in V3_SHOW_COMMANDS
            or type(arguments["timeout"]) is not int
            or not 1 <= arguments["timeout"] <= 120
            or type(arguments["retries"]) is not int
            or arguments["retries"] != 1):
        raise base.ProtectedPyatsRefused("unqualified_read")


def execute_once(server, arguments, **options):
    """`base.execute_once` with this module's argument policy. The child serves one call, so the swap
    cannot race another request; it is restored before returning."""
    validate_arguments(arguments)
    original = base.validate_arguments
    base.validate_arguments = validate_arguments
    try:
        return base.execute_once(server, arguments, **options)
    finally:
        base.validate_arguments = original
