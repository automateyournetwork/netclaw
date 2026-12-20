#!/usr/bin/env python3
# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Approve an active-verification plan (spec 276, AC51). Run by the approver, a person other than the requester,
outside the agent:

  approve_active.py --plan result.json --approver alice --requester netclaw-agent [--minutes 15] [--key-file KEY]
  approve_active.py --new-key KEY        # create a 0600 approval key (once, by the operator)

`--plan` takes a result (JSON from analyze.py --output json, or the MCP result) or the plan itself. The commands are
shown and must be confirmed by typing `approve`. The printed authorization is valid for that exact plan, that
requester, once, for at most 60 minutes.
"""
import argparse
import json
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from reachability import active  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--plan')
    p.add_argument('--approver')
    p.add_argument('--requester')
    p.add_argument('--minutes', type=int, default=15)
    p.add_argument('--key-file', default=os.environ.get('REACHABILITY_ACTIVE_KEY_FILE'))
    p.add_argument('--new-key', help='write a new random approval key to this path (0600) and exit')
    p.add_argument('--yes', action='store_true', help='skip the typed confirmation (for tests only)')
    a = p.parse_args(argv)
    if a.new_key:
        fd = os.open(a.new_key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(secrets.token_hex(32))
        print(f'approval key written to {a.new_key} (0600); give the analysis server REACHABILITY_ACTIVE_KEY_FILE')
        return 0
    if not (a.plan and a.approver and a.requester and a.key_file):
        p.error('--plan, --approver, --requester and --key-file (or REACHABILITY_ACTIVE_KEY_FILE) are required')
    doc = json.loads(Path(a.plan).read_text())
    doc = doc.get('result', doc)
    plan = doc.get('active_verification', {}).get('plan') if 'active_verification' in doc else doc
    if not plan or 'plan_hash' not in plan:
        print('no active-check plan in that file', file=sys.stderr)
        return 2
    print(f"flow: {plan['flow']}\nplan {plan['plan_hash'][:16]}: these commands send traffic from the devices named:")
    for i in plan['items']:
        print(f"  {i['device']}: {i['command']}   (analysis {i['analysis_status']})")
    if not a.yes and input('type approve to authorize exactly these commands once: ').strip() != 'approve':
        print('not approved', file=sys.stderr)
        return 1
    try:
        print(active.approve(plan, active.read_key(a.key_file), approver=a.approver, requester=a.requester, minutes=a.minutes))
    except active.AuthorizationError as exc:
        print(f'refused: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
