#!/usr/bin/env python3
"""Show or write the shared retention policy (spec 209 FR-016, FR-017).

    retention-config.py show  [--home DIR]
    retention-config.py write [--home DIR] [--days N] [--conversations N] [--memory N]
                              [--audit N] [--knowledge N] [--audit-export directory|none]
                              [--audit-directory PATH]

The file is <home>/netclaw-federation/retention.json, 0600. It is validated
with the same rules the Border and the HUD apply before it is written, so the
installer can never leave an invalid policy behind. Every value is a whole
number of days from 1 to 3650 (audit at least 7). The default is 90 days, with
audit exported to <home>/netclaw-federation/audit-archive before any audit
prune. `--audit-export none` turns off local audit pruning only.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'protocol-mcp'))

from bgp.federation import retention


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=('show', 'write'))
    parser.add_argument('--home', default=os.environ.get('OPENCLAW_STATE_DIR') or str(Path.home() / '.openclaw'))
    parser.add_argument('--days', type=int, help='apply to every store unless a per-store value is given')
    for store in retention.STORES:
        parser.add_argument(f'--{store}', type=int)
    parser.add_argument('--audit-export', choices=('directory', 'none'), default='directory')
    parser.add_argument('--audit-directory')
    args = parser.parse_args(argv)
    state = Path(args.home) / 'netclaw-federation'
    if args.action == 'show':
        policy, alarms = retention.evaluate(state)
        print(json.dumps({'policy': policy.as_dict() if policy else None, 'alarms': alarms}, indent=2))
        return 1 if policy is None else 0
    if not state.is_dir():
        print(f'retention: {state} does not exist; install the Border first', file=sys.stderr)
        return 2
    base = args.days if args.days is not None else retention.DEFAULT_DAYS
    days = {store: getattr(args, store) if getattr(args, store) is not None else base for store in retention.STORES}
    audit = {'export': args.audit_export}
    if args.audit_export == 'directory' and args.audit_directory:
        audit['directory'] = str(Path(args.audit_directory).resolve())
    try:
        target = retention.write(state, {'schemaVersion': 1, 'days': days, 'audit': audit})
    except retention.RetentionConfigInvalid as error:
        print(f'retention: {error}', file=sys.stderr)
        return 1
    print(f'retention: wrote {target}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
