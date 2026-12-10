"""Explicit installation-scoped lab attribution; no user/session authority."""
from contextlib import contextmanager
import uuid
from pathlib import Path

from .protected_contract import READ_ONLY_TOOLS, exact, require, uuid_field

OWNER_DATABASE = 'protected-owner.sqlite'


def validate_access(value):
    """`{'mode':'open-lab'}`, or with the explicit `protected_execution:'read-only'` opt-in (spec 209 FR-005)."""
    require(isinstance(value, dict), 'unsupported_access_mode')
    exact(value, 'mode protected_execution' if 'protected_execution' in value else 'mode')
    require(value['mode'] == 'open-lab', 'unsupported_access_mode')
    require(value.get('protected_execution', 'read-only') == 'read-only', 'unsupported_access_mode')
    return value


def read_only_execution(access):
    return isinstance(access, dict) and access.get('protected_execution') == 'read-only'


def require_no_identity_store(state_dir):
    """Open-lab is exclusive with named, SSO and owner modes (spec 209 FR-005, A-02).

    Any owner identity database means this installation has carried identities;
    it must be archived before the Border can run unauthenticated."""
    require(not (Path(state_dir) / OWNER_DATABASE).exists(), 'open_lab_conflict', 409)


def require_lab_execution(read_only, tools):
    """Protected execution in open-lab needs the opt-in, and only read-only tools."""
    require(read_only, 'open_lab_execution_disabled', 403)
    require(all(tool in READ_ONLY_TOOLS for tool in tools), 'open_lab_tool_refused', 403)


def lab_principal(installation_id):
    uuid_field(installation_id)
    return {'issuer': 'open-lab',
            'subject': str(uuid.uuid5(uuid.UUID(installation_id), 'netclaw.open-lab.operator')),
            'display_name': 'Unauthenticated lab operator', 'roles': ['lab-operator']}


class OpenLabAccess:
    """Used only by an explicitly configured Border behind its private bridge."""
    open_lab = True

    def __init__(self, installation_id, *, read_only_execution=False):
        self.installation_id = installation_id
        self.principal = lab_principal(installation_id)
        self.read_only_execution = read_only_execution

    @contextmanager
    def authorize(self, context):
        require(context == {'access_mode': 'open-lab', 'installation_id': self.installation_id},
                'lab_context_refused', 403)
        yield dict(self.principal, roles=list(self.principal['roles']))
