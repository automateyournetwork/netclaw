#!/usr/bin/env python3
"""Capture reviewed RESTCONF leaf data for a private Border catalog template using member management."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'mcp-servers/protocol-mcp'))
from bgp.federation import protected_contract as c
from bgp.federation.human_entry import installation_role
from bgp.federation.named_change_adapter import capture_description
from bgp.federation.protected_owner import private_directory, private_file
from bgp.federation.protected_service import validate_profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', required=True, type=Path, help='Installed member runtime home')
    parser.add_argument('--request-file', required=True, type=Path, help='Private JSON containing device, interface and after')
    parser.add_argument('--output', required=True, type=Path, help='New file in a private directory')
    args = parser.parse_args()
    try:
        home = args.home.expanduser().resolve(strict=True)
        state = private_directory(home/'netclaw-federation')
        profile = validate_profile(c.decode(private_file(state/'protected-profile.json')))
        c.require(profile['role'] == 'member' and installation_role(home,installation=profile['identity']['installation_id'])
                  == 'member', 'protected_member_required', 403)
        request = c.decode(private_file(args.request_file.absolute(), 4096))
        c.exact(request,'device interface after')
        dest = args.output.absolute()
        private_directory(dest.parent)
        c.require(not os.path.lexists(dest), 'output_exists', 409)
        result = capture_description(state, profile['identity']['member_id'], **request)
        with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.description-capture-', mode='wb') as output:
            output.write(c.encode(result))
            output.flush()
            os.fsync(output.fileno())
            # Publish a completed 0600 result exactly once, without replacing an existing file.
            os.link(output.name, dest)
        print('Captured the existing description and strong ETag in the private output file.')
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(getattr(exc, 'code', 'capture_unavailable'), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
