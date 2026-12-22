"""Installation-selected private inputs. No agent-supplied paths, refs or transports."""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat
import subprocess

from .evidence import MAX_AGE, resource, validate
from .policy import definition, revision
from .schema import Error, decode, fields, ident, integer, require, sequence


def private_json(path):
    path = Path(path)
    try:
        require(path.is_absolute() and path == path.resolve(strict=True), 'private_source_required')
        directory = path.parent.stat()
        require(directory.st_uid == os.getuid() and not directory.st_mode & 0o077, 'private_source_required')
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            info = os.fstat(f.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                    and not info.st_mode & 0o077 and info.st_size <= 524288, 'private_source_required')
            return decode(f.read(524289))
    except (OSError,RuntimeError):
        raise Error('private_source_required') from None


def source(data, *, offline=False):
    fields(data,'tenant resources evidence','approved_references git_commit max_age_ms resource_limit inherit'
           + (' versions' if offline else ''))
    tenant = ident(data['tenant'])
    resources = [resource(r) for r in sequence(data['resources'],64)]
    index = {r['id'] for r in resources}
    require(all(r['tenant']==tenant for r in resources) and len(index)==len(resources), 'invalid_population')
    rows = [validate(item) for item in sequence(data['evidence'],512)]
    require(all(r['tenant']==tenant and r['resource'] in index for r in rows), 'invalid_population')
    refs = [ident(v) for v in sequence(data.get('approved_references',[]),64)]
    require(type(data.get('inherit',False)) is bool, 'invalid_publication')
    if tenant == 'organization':
        require(not resources and not refs and not data.get('inherit'), 'private_scope')
    result = {'tenant':tenant,'resources':resources,'evidence':rows,'approved_references':refs,
              'inherit':data.get('inherit',False),'resource_limit':integer(data.get('resource_limit',32),1,64),
              'max_age_ms':integer(data.get('max_age_ms',MAX_AGE),1,86400000)}
    if 'git_commit' in data:
        result['git_commit'] = _commit(data['git_commit'])
    if offline:
        versions = []
        for row in sequence(data.get('versions',[]),64):
            fields(row,'tenant version definition')
            require(row['tenant'] == tenant or row['tenant']=='organization' and result['inherit'], 'invalid_publication')
            require(revision(row['definition'],row['tenant'])==row, 'revision_mismatch')
            versions.append(row)
        result['versions'] = versions
    return result


def _commit(oid):
    require(isinstance(oid,str) and re.fullmatch(r'[0-9a-f]{40}(?:[0-9a-f]{24})?',oid), 'pinned_commit_required')
    return oid


def git_definition(path, commit):
    """Read a single pinned blob from a trusted local mirror, without checkout or fetching."""
    path = Path(path)
    _commit(commit)
    def git(*args):
        return subprocess.run(['git','--no-replace-objects','-C',str(path),*args], check=True,
                              env={'PATH':os.defpath, 'GIT_CONFIG_GLOBAL':os.devnull, 'GIT_CONFIG_NOSYSTEM':'1',
                                   'GIT_ALLOW_PROTOCOL':'','GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1',
                                   'GIT_OPTIONAL_LOCKS':'0'},timeout=3,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout
    try:
        require(path.is_absolute() and path == path.resolve(strict=True) and path.stat().st_uid==os.getuid()
                and not path.stat().st_mode & 0o077 and (path/'.git').is_dir()
                and not (path/'.git').is_symlink(), 'private_repository_required')
        require(git('cat-file','-t',commit).strip()==b'commit', 'invalid_revision')
        entry = git('ls-tree','-z',commit,'--','baseline.json')
        require(re.fullmatch(rb'100644 blob [0-9a-f]{40,64}\tbaseline.json\x00',entry), 'invalid_git_entry')
        oid = entry.split(b'\t',1)[0].split()[-1].decode('ascii')
        integer(int(git('cat-file','-s',oid)),1,65536)
        return definition(decode(git('cat-file','blob',oid),65536))
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
        raise Error('git_sync_failed') from None
