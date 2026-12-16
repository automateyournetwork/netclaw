#!/usr/bin/env python3
"""Validate or launch an already provisioned protected role; never creates a home."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
from protected_role import hashed, pairs, private_bytes, validate


def member_problem(cfg):
    """The bootstrap runs with -I -S. Load only the verified stdlib compatibility module."""
    if cfg['role'] != 'member' or cfg['runtime_kind'] != 'openclaw':
        return None
    path = Path(cfg['source_root']) / 'mcp-servers/protocol-mcp/bgp/federation/protected_openclaw.py'
    spec = importlib.util.spec_from_file_location('protected_openclaw', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = private_bytes(Path(cfg['home']) / 'netclaw-federation/protected-profile.json')
    hashed(raw, cfg['profile_sha256'])
    profile = json.loads(raw, object_pairs_hook=pairs)
    return module.compatibility_problem(profile['runtime'], profile['catalog'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--contract', required=True)
    parser.add_argument('action', choices=('validate', 'run'))
    args = parser.parse_args()
    try:
        cfg, environment = validate(args.contract)
        problem = member_problem(cfg)
        if problem:
            print(json.dumps(problem), file=sys.stderr)
            return 1
        if args.action == 'validate':
            print(json.dumps({'valid': True, 'installation_id': cfg['installation_id'],
                              'role': cfg['role'], 'control_only': cfg['control_only']}))
            return 0
        # Final validation precedes replacing this process. No caller environment,
        # arbitrary executable, shell, bootstrap or fallback home is inherited.
        os.chdir(cfg['home']); os.umask(0o077)
        executable = cfg['python']
        os.execve(executable, [executable, '-I', '-B', str(Path(cfg['source_root']) / 'scripts/federation-control.py'), 'run'], environment)
    except (ValueError, OSError, KeyError, TypeError, ImportError, RecursionError):
        print(json.dumps({'error': 'protected_role_refused'}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
