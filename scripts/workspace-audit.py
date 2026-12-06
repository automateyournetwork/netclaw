#!/usr/bin/env python3
"""Project a bounded batch of committed workspace outcomes into the selected Border's GAIT."""
import json
import os
from pathlib import Path
import re
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'mcp-servers' / 'protocol-mcp'))
from bgp.federation import gait


def project(directory, row):
    if set(row) != {'event', 'ns', 'subject', 'action', 'resource', 'outcome', 'at'}:
        raise ValueError('unexpected audit fields')
    event = str(uuid.UUID(row['event']))
    if row['resource'] is not None and str(uuid.UUID(row['resource'])) != row['resource']:
        raise ValueError('invalid resource')
    if not re.fullmatch(r'(installation|group)/[a-f0-9-]{36}(/[a-f0-9-]{36})?', row['ns']):
        raise ValueError('invalid identity namespace')
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,200}', row['subject']) or type(row['at']) is not int:
        raise ValueError('invalid audit principal or time')
    if row['action'] not in ('create','read','lookup','list','cancel','revise','input','dispatch','invalid','import',
                             'team_knowledge','memory_capture','memory_expire','memory_list','memory_search','memory_correct','memory_erase','memory_export',
                             # spec 209 T034: retention and redaction outcomes
                             'retention_purge','memory_source_redacted','knowledge_delete','knowledge_expire','memory_retention_changed') or not re.fullmatch(r'[a-z_]{1,80}',row['outcome']):
        raise ValueError('invalid action or outcome')
    with gait._audit_lock(directory):
        ok, _ = gait.ensure_repo(directory)
        if not ok:
            raise RuntimeError('audit unavailable')
        # Spec 209 T034: an indexed lookup replaces `git log --grep`, which scanned all history.
        prior = [hit for hit in gait.lookup(event, directory) if hit['record'].get('event') == 'protected_workspace']
        if prior:
            return prior[-1]['commit']
        commit = gait._emit_unlocked('protected_workspace', actor=row['subject'], subject=event,
                                     target=row['resource'], gait_dir=directory, structured=row)
        if not commit:
            raise RuntimeError('audit incomplete')
        return commit


def main():
    os.umask(0o077)
    if len(sys.argv) != 2:
        raise ValueError('selected home required')
    home = Path(sys.argv[1])
    if not home.is_absolute() or home.resolve() != home:
        raise ValueError('unsafe home')
    directory = home / 'n2n' / 'gait'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.resolve() != directory or directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
        raise ValueError('unsafe audit directory')
    body=json.loads(sys.stdin.buffer.read(65537))
    if not isinstance(body,list) or not 1 <= len(body) <= 16:
        raise ValueError('invalid batch')
    print(json.dumps([{'event':row['event'],'commit':project(directory,row)} for row in body]))


if __name__=='__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, RuntimeError):
        sys.exit('Workspace audit projection unavailable')
