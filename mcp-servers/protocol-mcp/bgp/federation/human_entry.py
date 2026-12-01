"""Read persistent role evidence before opening a human-facing service."""
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys


def document(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError('invalid_role_record')

    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('ambiguous_role_record')
        return result

    record = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if not isinstance(record, dict):
        raise ValueError('invalid_role_record')
    return record


def installation_role(home, *, installation=None, require_owner=False, require_profile=False, named_group=False):
    home = Path(home).absolute()
    state = home / 'netclaw-federation'
    if require_owner:
        for entry in (home, home / 'n2n', state, home / 'netclaw-hud', home / '.setup'):
            if entry.is_symlink():
                raise ValueError('invalid_role_directory')
            if entry.exists():
                info = entry.stat()
                if info.st_uid != os.getuid() or info.st_mode & 0o022:
                    raise ValueError('unowned_role_directory')
    roles = set()
    profile = None
    profile_path = state / 'protected-profile.json'
    if os.path.lexists(profile_path):
        profile = document(profile_path)
        roles.add(profile['role'])
        if installation and profile['identity']['installation_id'] != installation:
            raise ValueError('installation_mismatch')
    for name in ('services', 'risk-input'):
        path = home / '.setup' / (name + '.json')
        if os.path.lexists(path):
            entry = document(path)
            role = entry['role'] if name == 'services' else entry['claw']['role']
            roles.add('standalone' if role == 'focused' else role)
    role_file = state / 'protected-role.json'
    if os.path.lexists(role_file):
        role_record = document(role_file)
        roles.add(role_record['role'])
        if installation and role_record.get('installation_id') != installation:
            raise ValueError('installation_mismatch')
    ordinary = state / 'ordinary-cloud.json'
    if os.path.lexists(ordinary):
        record = document(ordinary)
        if installation and record.get('installationId') != installation:
            raise ValueError('installation_mismatch')
        roles.add(record['role'])
    if os.path.lexists(home / 'n2n/keys/protected/enrollment.json'):
        roles.add('member')
    env_path = home / '.env'
    if os.path.lexists(env_path):
        if env_path.is_symlink() or not env_path.is_file() or env_path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError('invalid_role_record')
        for raw in env_path.read_text().splitlines():
            match = re.match(r'^\s*(?:export\s+)?N2N_ROLE\s*=\s*(.*?)\s*$', raw)
            if match:
                roles.add(match[1].split('#', 1)[0].strip().strip("'\x22"))
    dbpath = home / 'n2n/federation.db'
    persisted = None
    if os.path.lexists(dbpath):
        if dbpath.is_symlink() or not stat.S_ISREG(dbpath.stat().st_mode):
            raise ValueError('invalid_role_record')
        db = sqlite3.connect(dbpath.as_uri() + '?mode=ro', uri=True)
        try:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='risk'").fetchone():
                row = db.execute('SELECT role FROM risk WHERE id=1').fetchone()
                persisted = row[0] if row else 'standalone'
        finally:
            db.close()
        if persisted is not None:
            roles.add(persisted)
    if require_profile:
        if not profile or profile.get('schemaVersion') != 1 or profile.get('role') != 'border':
            raise ValueError('protected_border_profile_required')
        from .protected_contract import validate_binding
        validate_binding(profile['identity'],'border')
    if require_owner:
        if persisted != 'border' or os.path.lexists(ordinary):
            raise ValueError('protected_border_required')
        ha_marker = os.path.lexists(state / 'ha-required.json')
        if named_group:
            if not ha_marker or not profile or profile.get('schemaVersion') != 2 or profile.get('access') != {'mode': 'named-local'}:
                raise ValueError('named_group_required')
        elif ha_marker or profile and (profile['schemaVersion'] != 1 or 'access' in profile):
            raise ValueError('standalone_border_required')
    if roles - {'member', 'border', 'standalone', 'single'} or len(roles - {'single', 'standalone'}) > 1:
        raise ValueError('inconsistent_role')
    if require_owner and roles != {'border'}:
        raise ValueError('standalone_border_required')
    if 'member' in roles:
        return 'member'
    if 'border' in roles and roles != {'border'}:
        raise ValueError('inconsistent_role')
    return 'border' if 'border' in roles else 'standalone'


if __name__ == '__main__':
    try:
        if installation_role(sys.argv[1]) == 'member' or os.environ.get('N2N_ROLE') == 'member':
            raise ValueError('member_has_no_human_entry')
    except (KeyError, TypeError, ValueError, OSError, sqlite3.Error):
        sys.exit('human_entry_refused')
