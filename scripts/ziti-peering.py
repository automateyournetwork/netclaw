#!/usr/bin/env python3
"""netclaw peering ziti: enroll this claw's OpenZiti identity and show the OpenZiti settings (spec 291).

  netclaw peering ziti enroll <jwt> [--home H]   enroll the identity; writes <home>/n2n/ziti/<jwt name>.json
  netclaw peering ziti status [--home H]         list enrolled identities and the OpenZiti settings in <home>/.env

The identity file holds a private key. It is written 0600 in a 0700 directory and is never printed.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = 'mcp-servers/protocol-mcp/requirements-ziti.txt'
SETTINGS = ('N2N_ZITI_IDENTITY', 'N2N_IN2N_ZITI_SERVICE', 'N2N_MESH_ZITI_SERVICE')


def default_home():
    return Path(os.environ.get('OPENCLAW_HOME') or Path.home() / '.openclaw').expanduser()


def identity_dir(home):
    return Path(home).expanduser().absolute() / 'n2n' / 'ziti'


def openziti():
    try:
        import openziti as sdk
    except ImportError:
        return None
    return sdk


def enroll(jwt, home, sdk=None):
    jwt = Path(jwt).expanduser()
    name = jwt.name[:-len('.jwt')] if jwt.name.endswith('.jwt') else jwt.name
    if not name or name.startswith('.'):
        raise ValueError('name the JWT file after the identity, for example border-myrisk.jwt')
    token = jwt.read_text().strip()
    folder = identity_dir(home)
    target = folder / (name + '.json')
    if target.exists() or target.is_symlink():
        raise ValueError('%s already exists; remove it first to enroll again' % target)
    sdk = sdk or openziti()
    if sdk is None:
        print('OpenZiti enrollment needs the openziti package. Install it, then run this again:\n\n'
              '    pip install -r %s\n' % (ROOT / REQUIREMENTS), file=sys.stderr)
        return 1
    # A JWT enrolls once, so make sure the identity can be saved before the controller spends it.
    for missing in reversed([folder, *folder.parents]):  # NetClaw refuses an n2n directory others can read
        if not missing.exists():
            missing.mkdir(mode=0o700)
            os.chmod(missing, 0o700)
    os.chmod(folder, 0o700)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w') as stream:
            identity = sdk.enroll(token)
            json.loads(identity)  # the SDK returns the identity JSON; refuse to write anything else
            stream.write(identity)
    except BaseException:
        target.unlink()
        raise
    print('Enrolled OpenZiti identity %s' % name)
    print('Identity file: %s' % target)
    print('Point the claw at it:\n\n    netclaw env set N2N_ZITI_IDENTITY=%s\n' % target)
    return 0


def env_settings(home):
    path = Path(home).expanduser() / '.env'
    found = {}
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return found
    for line in lines:
        key, sep, value = line.strip().removeprefix('export ').partition('=')
        if sep and key in SETTINGS:
            found[key] = value.strip().strip('"\'')
    return found


def status(home, sdk=None):
    folder = identity_dir(home)
    sdk = sdk or openziti()
    print('openziti package: %s' % (getattr(sdk, '__version__', 'installed') if sdk else
                                     'not installed (pip install -r %s)' % (ROOT / REQUIREMENTS)))
    files = sorted(folder.glob('*.json')) if folder.is_dir() else []
    print('identities in %s:%s' % (folder, '' if files else ' none'))
    for path in files:
        try:
            controller = json.loads(path.read_text()).get('ztAPI', '?')
        except (OSError, ValueError):
            controller = 'unreadable'
        print('  %-24s mode %o  controller %s' % (path.stem, path.stat().st_mode & 0o777, controller))
    found = env_settings(home)
    for key in SETTINGS:
        print('%s=%s' % (key, found.get(key, '(unset)')))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='netclaw peering ziti', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_subparsers(dest='action', required=True)
    enroll_parser = actions.add_parser('enroll', help='enroll an OpenZiti identity from its JWT')
    enroll_parser.add_argument('jwt')
    enroll_parser.add_argument('--home', default=None)
    status_parser = actions.add_parser('status', help='show enrolled identities and OpenZiti settings')
    status_parser.add_argument('--home', default=None)
    args = parser.parse_args(argv)
    home = Path(args.home).expanduser() if args.home else default_home()
    try:
        return enroll(args.jwt, home) if args.action == 'enroll' else status(home)
    except (OSError, ValueError) as error:
        print('netclaw peering ziti %s: %s' % (args.action, error), file=sys.stderr)
        return 1
    except Exception as error:  # zitilib raises a bare Exception(code, message) for a refused enrollment
        print('netclaw peering ziti %s: OpenZiti refused: %s' % (args.action, error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
