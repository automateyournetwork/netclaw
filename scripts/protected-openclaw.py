#!/usr/bin/env python3
"""Show a protected calculator image plan or verify a private member packet without launching it.

Run with the isolated federation Python and -I -B. This checks local bindings only.
No image pull, global OpenClaw lookup, enrollment, signature, network call or state change.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'mcp-servers/protocol-mcp'))
sys.path.insert(0, str(ROOT / 'scripts/lib'))
from protected_role import private_bytes
from bgp.federation import protected_contract as contract, protected_openclaw as oc
from bgp.federation.protected_selection import check_member_bindings
from bgp.federation.protected_service import validate_profile


def preview(catalog, runtime):
    """Calculate a candidate revision in memory. Never transfer authority from an old packet."""
    from bgp.federation.protected_docker import revision_bindings

    contract.validate_catalog_entry(catalog)
    contract.require(len(catalog['model_profiles']) == 1)
    model = catalog['model_profiles'][0]
    contract.require(model['provider'] == 'ollama')
    contract.digest_field(model['profile_revision'])
    previous = model['runtime_version']
    revisions = set()
    for cfg in oc.selections(runtime):
        # Check the original shape and guard pin. Historical source hashes may differ.
        contract.require(cfg['model_profile'] == model)
        prior = revision_bindings(cfg)
        contract.require(prior['guard_policy_sha256'] == model['guard_policy_sha256'])
        plan = oc.image_plan(cfg['ollama']['family'])
        cfg['agent_image'] = plan['image_id']
        cfg['model_profile']['runtime_version'] = oc.VERSION
        revision = revision_bindings(cfg)['profile_revision']
        cfg['model_profile']['profile_revision'] = revision
        revisions.add(revision)
    contract.require(len(revisions) == 1)
    model.update(runtime_version=oc.VERSION, profile_revision=revisions.pop())
    check_member_bindings(catalog, runtime)
    return {'scope': 'unsigned_preview', 'detected_version': previous, 'image': plan,
            'profile_revision': model['profile_revision'],
            'action': ('Compare the original packet with trusted records. Review these changes in a separate '
                       'packet and verify it with --profile before requesting any new approval.')}


def check(path, *, preview_upgrade=False):
    packet = validate_profile(contract.decode(private_bytes(path)))
    contract.require(packet['role'] == 'member')
    if packet['schemaVersion'] == 1:
        contract.validate_binding(packet['border'], 'border')
    catalog, runtime = packet['catalog'], packet['runtime']
    contract.require(catalog['member'] == packet['identity'])
    problem = oc.compatibility_problem(runtime, catalog)
    if problem:
        return problem
    models = [m for m in catalog['model_profiles'] if m.get('runtime_kind') == 'openclaw']
    contract.require(bool(models))
    try:
        if preview_upgrade:
            return preview(catalog, runtime)
        check_member_bindings(catalog, runtime)
    except (OSError, ValueError, TypeError, KeyError, ImportError) as exc:
        # Local paths, environment values and underlying exception text stay private.
        code = getattr(exc, 'code', '')
        if code not in ('signed_execution_revision_changed', 'protected_image_version_mismatch',
                        'guard_configuration_changed', 'loaded_runtime_source_changed', 'execution_catalog_mismatch',
                        'local_docker_socket_required', 'ollama_operation_limits_changed'):
            code = 'protected_openclaw_binding_refused'
        return oc.diagnostic(models[0], code)
    return {'scope': 'local_bindings', 'verified': True,
            'versions': sorted({oc.display_version(m['runtime_version']) for m in models}),
            'selections': len(oc.selections(runtime))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--family', type=int, choices=(4, 6), help='Print the public Linux calculator image plan')
    group.add_argument('--profile', type=Path, help='Check an absolute path to a private member protected-profile.json')
    parser.add_argument('--preview-upgrade', action='store_true',
                        help='Show an unsigned in-memory calculator upgrade for --profile')
    args = parser.parse_args()
    if args.family and args.preview_upgrade:
        parser.error('--preview-upgrade requires --profile')
    if args.family:
        print(json.dumps(oc.image_plan(args.family)))
        return 0
    try:
        if not args.profile.is_absolute() or not os.path.isfile(args.profile):
            raise ValueError()
        result = check(args.profile, preview_upgrade=args.preview_upgrade)
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
        result = {'error': 'protected_profile_refused',
                  'action': 'Use the canonical absolute path to an owner-only OpenClaw member packet.'}
    if 'error' in result:
        print(json.dumps(result), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
