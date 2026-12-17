#!/usr/bin/env python3
"""Check one completed standalone calculator read against its trusted HUD result digest.

Run independently on each machine with a consistent, offline SQLite backup.
This verifier opens no live services and emits no principal, prompt, path or raw result.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'mcp-servers/protocol-mcp'))
from bgp.federation import protected_contract as c
from bgp.federation.protected_calculator import expected_summary, ollama_family
from bgp.federation.protected_openclaw import VERSION


def verify_read(row, side, operation_id, result_digest):
    """Trust comes from the independent HUD digest and the local snapshot of enrollment keys."""
    c.uuid_field(operation_id)
    c.digest_field(result_digest)
    c.require(side in ('border', 'member') and row['side'] == side and row['operation_id'] == operation_id)
    c.require(row['state'] == ('completed' if side == 'border' else 'acknowledged') and row['ack_pending'] == 0)
    if side == 'member':
        c.require(row['effect_claimed'] == row['effect_finished'] == 1)
    trust = c.decode(row['trust_snapshot'])
    approval = c.verify(row['approval'], trust['border'], c.APPROVAL)
    result = c.verify(row['receipt'], trust['member'], c.RESULT)
    ack = c.verify(row['ack'], trust['border'], c.ACK)
    c.require(approval['operation_id'] == operation_id)
    for who in ('border', 'member'):
        c.require(c.key_id(trust[who]) == approval[who]['key_id'])
    c.require(all(result[k] == approval[k] for k in
                  ('operation_id', 'approval_id', 'principal', 'border', 'member', 'model_profile')))
    c.require(all(ack[k] == result[k] for k in
                  ('operation_id', 'approval_id', 'attempt_id', 'receipt_id', 'border', 'member')))
    c.require(approval['principal']['issuer'] == 'local' and approval['principal']['roles'] == ['owner'])
    c.require(row['owner_subject'] == result['principal']['subject'] and row['attempt_id'] == result['attempt_id'])
    c.require(row['approval_digest'] == result['approval_sha256'] == c.digest(c.APPROVAL, approval))
    c.require(row['receipt_digest'] == ack['receipt_sha256'] == c.digest(c.RESULT, result) == result_digest)
    c.require(ollama_family(approval['model_profile']) in (4, 6))
    c.require(approval['model_profile']['runtime_version'] == VERSION)
    c.require(result['outcome'] == 'succeeded' and result['effect_status'] == 'finished' and not result['error_code'])
    c.require(all(result['audit_refs'].get(k) for k in ('approval', 'dispatch', 'effect', 'result')))
    call, tool = approval['tool_call'], result['output']['tool']
    c.require(result['tool_call_sha256'] == c.sha256(call) and result['tool_evidence_sha256'] == c.sha256(tool))
    c.require(tool['tool'] == call['tool'] and tool['arguments'] == call['arguments'])
    c.require(tool['independent_verification'] is True and type(tool['mcp_calls']) is int and tool['mcp_calls'] == 1)
    c.require(c.encode(tool['output']) == c.encode(expected_summary(call['tool'], call['arguments'])))
    usage = result['usage']
    c.require(c.encode([usage['inference_calls'], usage['tool_calls'], usage['provider_api_charges_microusd']])
              == c.encode([2, 1, 0]))
    return {'version': VERSION, 'approval_sha256': result['approval_sha256'],
            'receipt_sha256': result_digest, 'ack_sha256': c.digest(c.ACK, ack)}


def check(database, side, operation_id, result_digest):
    c.require(database.is_absolute() and database == database.resolve(strict=True))
    info = database.lstat()
    c.require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077)
    c.require(not any(os.path.lexists(str(database) + suffix) for suffix in ('-wal', '-journal', '-shm')))
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA trusted_schema=OFF')
        rows = db.execute('SELECT * FROM protected_operation WHERE side=? AND operation_id=? LIMIT 2',
                          (side, operation_id)).fetchall()
        c.require(len(rows) == 1)
        return verify_read(rows[0], side, operation_id, result_digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--side', required=True, choices=('border', 'member'))
    parser.add_argument('--operation-id', required=True)
    parser.add_argument('--result-digest', required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.database, args.side, args.operation_id, args.result_digest)))
    except (sqlite3.Error, OSError, KeyError, TypeError, ValueError, IndexError, RecursionError, OverflowError):
        print('Receipt verification failed. Preserve the original operation and check the offline backup, '
              'installation, operation ID and trusted result digest.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
