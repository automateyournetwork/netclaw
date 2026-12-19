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
