#!/usr/bin/env python3
"""Trusted local identity administration on a standalone or HA Risk Border."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'mcp-servers/protocol-mcp'))
from bgp.federation.human_entry import installation_role
from bgp.federation.protected_owner import OwnerAuthority, private_file, private_directory
from bgp.federation.protected_contract import ProtectedError, decode


def secret(prompt, path):
    if path:
        return private_file(Path(path).absolute(), 2048).decode().removesuffix('\n')
    if not sys.stdin.isatty():
        raise ProtectedError('private_credential_file_required')
    return getpass.getpass(prompt + ': ')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', '--runtime-home', dest='home')
    cmds = parser.add_subparsers(dest='command', required=True)
    cmds.add_parser('init').add_argument('--display-name',required=True)
    for name in ('ticket','revoke'):
        cmds.add_parser(name)
    bootstrap = cmds.add_parser('bootstrap-local')
    bootstrap.add_argument('--name',required=True)
    bootstrap.add_argument('--display-name',required=True)
    bootstrap.add_argument('--password-file')
    bootstrap.add_argument('--claim-ticket-file')
    for name in ('add','disable','revoke-account','enroll-custodian','rotate-custodian','revoke-custodian','restrict','allow','audit','flush-audit'):
        cmd = cmds.add_parser(name)
        cmd.add_argument('--administrator', required=True)
        cmd.add_argument('--admin-password-file')
        if name not in ('restrict','allow','audit','flush-audit'):
            cmd.add_argument('--name',required=True)
        if name == 'add':
            cmd.add_argument('--display-name',required=True)
            cmd.add_argument('--password-file')
            cmd.add_argument('--admin', action='store_true')
        if name in ('enroll-custodian','rotate-custodian'):
            cmd.add_argument('--output',required=True,type=Path,help='New file in a private directory for the custodian factor')
        if name == 'audit':
            cmd.add_argument('--after',default=0,type=int)
    person = cmds.add_parser('attest-person', help='Record an independently verified human and their credential custody')
    person.add_argument('--administrator', required=True)
    person.add_argument('--admin-password-file')
    person.add_argument('--name', required=True)
    person.add_argument('--person-id', required=True, help='Stable organization-issued person UUID shared by all login aliases')
    policy = cmds.add_parser('resource-policy', help='Manage scoped resource policy at this trusted Border')
    policy.add_argument('action', choices=('seed','read','nominate','accept','remove','restore','replace'))
    policy.add_argument('--administrator', required=True)
    policy.add_argument('--admin-password-file')
    policy.add_argument('--revision', type=int, help='Expected current revision. Initial seed requires 0.')
    policy.add_argument('--target', help='Immutable subject UUID for nomination or removal')
    policy.add_argument('--bindings-file', type=Path, help='Private JSON array for replace')
    catalog = cmds.add_parser('resource-catalog', help='Publish or withdraw an inventory-bound change template')
    catalog.add_argument('action', choices=('publish','remove'))
    catalog.add_argument('--administrator', required=True)
    catalog.add_argument('--admin-password-file')
    catalog.add_argument('--plan-id', required=True)
    catalog.add_argument('--revision', type=int, required=True)
    catalog.add_argument('--template-file', type=Path, help='Private JSON template required for publication')
    cmd = cmds.add_parser('open-recovery')
    cmd.add_argument('--name',required=True)
    cmd.add_argument('--reason',required=True,help='Incident reference or non-sensitive recovery reason')
    cmd.add_argument('--scope',required=True,choices=['restore-admin'])
    cmd.add_argument('--factor-file')
    cmd.add_argument('--output',required=True,type=Path)
    cmd = cmds.add_parser('restore-admin')
    cmd.add_argument('--name',required=True)
    cmd.add_argument('--grant-file')
    cmd.add_argument('--password-file')
    args = parser.parse_args()
    output = None
    group_store = None
    try:
        if args.home:
            home = Path(args.home).expanduser().absolute()
            installation = decode(private_file(home / 'netclaw-hud/installation.json'))['installationId']
        else:
            from bgp.federation.runtime import selected
            runtime = selected()
            home, installation = runtime.home, runtime.installation
        if not installation:
            raise ProtectedError('installation_uninitialized')
        profile_path = home / 'netclaw-federation/protected-profile.json'
        legacy = args.command in ('init','ticket','revoke')
        try:
            profile = decode(private_file(profile_path)) if os.path.lexists(profile_path) else {}
            group = profile.get('schemaVersion') == 2 and profile.get('access') == {'mode': 'named-local'}
            if group:
                if legacy:
                    raise ProtectedError('legacy_owner_disabled', 403)
                from bgp.federation.ha.factory import management_identity
                a = management_identity(home, installation)
                group_store = a.authority.store
            else:
                def current_border():
                    installation_role(home, installation=installation, require_owner=True, require_profile=not legacy)
                current_border()
                a = OwnerAuthority(home / 'netclaw-federation',installation,check_role=current_border)
        except (ValueError, TypeError, KeyError, sqlite3.Error, OSError):
            raise ProtectedError('standalone_border_required', 403) from None
        cmd = args.command
        if hasattr(args,'output'):
            private_directory(args.output.absolute().parent)
            output = os.fdopen(os.open(args.output,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600),'w')
        if cmd == 'init':
            result = {'principal':a.init(args.display_name),'installation_id':installation}
        elif cmd == 'ticket':
            result = {'ticket':a.ticket(),'expires_in_seconds':600}
        elif cmd == 'revoke':
            result = a.revoke()
        elif cmd == 'bootstrap-local':
            existing = False
            if not group and a.db_path.exists():
                with a.locked() as db:
                    if a.local.enabled(db):
                        raise ProtectedError('already_initialized',409)
                    existing = bool(db.execute('SELECT 1 FROM owner_meta WHERE id=1').fetchone())
            ticket = secret('Unspent owner ticket',args.claim_ticket_file) if existing or args.claim_ticket_file else None
            result = a.local.bootstrap(args.name,args.display_name,secret('New password',args.password_file),ticket)
        elif cmd == 'open-recovery':
            result = a.local.open_recovery(args.name,secret('Custodian factor',args.factor_file),args.reason)
        elif cmd == 'restore-admin':
            result = a.local.restore(secret('Recovery grant',args.grant_file),args.name,secret('New administrator password',args.password_file))
        else:
            session = a.local.authenticate(args.administrator,secret('Administrator password',args.admin_password_file))
            try:
                if cmd == 'attest-person':
                    result = a.local.attest_person(session['cookie'], args.name, args.person_id)
                elif cmd == 'resource-catalog':
                    if (args.action == 'publish') != (args.template_file is not None):
                        raise ProtectedError('invalid_catalog_request')
                    template = decode(private_file(args.template_file.absolute(), 48 * 1024)) if args.template_file else None
                    result = a.local.publish_catalog(session['cookie'], args.plan_id, template, args.revision)
                elif cmd == 'resource-policy':
                    change = {'action':args.action}
                    if args.revision is not None:
                        change['revision'] = args.revision
                    if args.target is not None:
                        change['target'] = args.target
                    if args.bindings_file is not None:
                        change['bindings'] = decode(private_file(args.bindings_file.absolute(), 48 * 1024))
                    result = a.local.resource_policy(session['cookie'], change)
                elif cmd == 'audit':
                    result = a.local.events(session['cookie'],args.after)
                elif cmd == 'flush-audit':
                    if group:
                        from bgp.federation.ha.identity_delivery import flush_gait
                        result = flush_gait(a,session['cookie'],home)
                    else:
                        from bgp.federation.local_audit_delivery import flush
                        result = flush(a,session['cookie'],home)
                else:
                    result = a.local.administer(session['cookie'],'revoke' if cmd=='revoke-account' else cmd,
                        name=getattr(args,'name',''),display=getattr(args,'display_name',''),
                        password=secret('New password',args.password_file) if cmd=='add' else '',admin=getattr(args,'admin',False))
            finally:
                try: a.logout(session['cookie'],session['csrf_token'])
                except ProtectedError: pass  # The action may have revoked its own session.
        if output is not None:
            field = 'grant' if cmd == 'open-recovery' else 'factor'
            output.write(result.pop(field)+'\n')
            output.flush()
            os.fsync(output.fileno())
            result['credential_written'] = True
        print(json.dumps(result))
        return 0
    except (ProtectedError, OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        print(json.dumps({'error':getattr(exc,'code','owner_unavailable')}),file=sys.stderr)
        return 1
    finally:
        if output is not None:
            output.close()
        if group_store is not None:
            group_store.close()


if __name__ == '__main__':
    raise SystemExit(main())
