#!/usr/bin/env python3
"""Seal or verify a committed named audit stream on a trusted witness with a separately pinned P-256 key."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'mcp-servers/protocol-mcp'))
from bgp.federation.audit import named_checkpoint, verify_named_checkpoint
from bgp.federation.protected_contract import ProtectedError, decode, encode
from bgp.federation.protected_owner import private_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gait-dir', type=Path, required=True, help='Verified copy of the installation or HA GAIT repository')
    parser.add_argument('--audience', required=True, help='JSON [installation,generation] or {cluster_id,generation}')
    commands = parser.add_subparsers(dest='action', required=True)
    seal = commands.add_parser('seal')
    seal.add_argument('--witness-key', required=True, type=Path)
    seal.add_argument('--output', required=True, type=Path)
    verify = commands.add_parser('verify')
    verify.add_argument('--witness-certificate', required=True, type=Path)
    verify.add_argument('--checkpoint', required=True, type=Path)
    args = parser.parse_args()
    try:
        audience = decode(args.audience, 512)
        if args.action == 'verify':
            result = verify_named_checkpoint(args.gait_dir, audience, decode(args.checkpoint.read_bytes(), 4096),
                                             args.witness_certificate.read_bytes())
        else:
            result = named_checkpoint(args.gait_dir, audience, private_file(args.witness_key.absolute(), 16384))
            with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_EXCL | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'wb') as out:
                out.write(encode(result))
                out.flush()
                os.fsync(out.fileno())
            result = result['head']
        print(encode(result).decode())
    except (ValueError, OSError) as exc:
        parser.exit(1, (exc.code if isinstance(exc, ProtectedError) else 'witness_unavailable')+'\n')


if __name__ == '__main__':
    main()
