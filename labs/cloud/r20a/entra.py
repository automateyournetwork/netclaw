#!/usr/bin/env python3
"""Spec 209 T059: the temporary Entra registration for the R20A matrix (stdlib + `az`).

  entra.py init-tenant FILE   record the expected dev tenant (from a private file, never argv)
  entra.py plan               print what `register` would create (no writes)
  entra.py register           app (certificate credential, group claims, two app roles,
                              redirect URIs), service principal, admin consent, groups
                              (operators, excluded, 200 overage groups) and three test users
  entra.py redirects          set the app's redirect URIs to redirect_uris() (adds the local ports)
  entra.py provider-config    write the HUD provider registration (kind entra) privately
  entra.py status             counts of R20A objects in the tenant (no identifiers printed)
  entra.py purge              delete and permanently purge every R20A object; verify zero

Every command first checks that `az` is signed in to the expected tenant recorded privately
(`<state>/tenant`); it refuses anywhere else. Identifiers, passwords and the certificate key
live only in NETCLAW_ENTRA_STATE (default ~/.local/share/netclaw/r20a-entra, mode 0700) and
are never printed. Objects carry `roadmap=R20A` and an expiry tag and an `r20a-` name prefix,
which is what `purge` and the watchdog match.
"""
import argparse
import base64
import datetime as dt
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
import re
from pathlib import Path

STATE = Path(os.environ.get('NETCLAW_ENTRA_STATE', Path.home() / '.local/share/netclaw/r20a-entra'))
GRAPH = 'https://graph.microsoft.com/v1.0'
GRAPH_APP = '00000003-0000-0000-c000-000000000000'   # Microsoft Graph's well-known application id
BASE = 'lobsternet.automateyournetwork.com'
HOSTS = ('r20a-local', 'r20a-ha', 'r20a-az', 'r20a-az-mr', 'r20a-mc')
# The local topologies serve their login origin on a loopback port (an unprivileged process cannot bind 443 on
# macOS): T1 on 48461, T2's login edge on 48462 (W0 tooling). Entra matches redirect URIs exactly, port included.
PORTS = {'r20a-local': 48461, 'r20a-ha': 48462}
SCOPES = 'openid profile email offline_access User.Read GroupMember.Read.All'
PREFIX = 'r20a-'
OVERAGE = 200        # plus the operators group: 201 memberships, past the ID token's 200-group limit
EXPIRY_DAYS = 14
ROLES = (('NetClaw.Operator', 'Operator for the R20A matrix'), ('NetClaw.Restricted', 'Restricted for the R20A matrix'))
USERS = ('member', 'nonmember', 'overage')


class EntraError(Exception):
    pass


def az(*args, body=None):
    cmd = ['az', *args]
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as tmp:
        if body is not None:
            json.dump(body, tmp)
    try:
        if body is not None:
            cmd += ['--body', '@' + tmp.name, '--headers', 'Content-Type=application/json']
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    finally:
        os.unlink(tmp.name)
    if run.returncode != 0:
        # Graph errors can echo identifiers: report only the error code.
        m = re.search(r'"code":\s*"([A-Za-z_.]+)"', run.stderr) or re.search(r'\(([A-Za-z_]+)\)', run.stderr)
        raise EntraError(f'{args[0]} {args[1] if len(args) > 1 else ""} failed ({m.group(1) if m else "error"})')
    return json.loads(run.stdout) if run.stdout.strip() else None


def graph(method, path, body=None, retries=1):
    # A just-created object can 404 for a few seconds while the directory replicates.
    for attempt in range(retries):
        try:
            return az('rest', '--method', method, '--url', GRAPH + path, body=body)
        except EntraError as err:
            if attempt == retries - 1 or 'NotFound' not in str(err) and 'ResourceNotFound' not in str(err):
                raise
            time.sleep(5)


def list_all(path):
    rows, url = [], path
    while url:
        page = graph('GET', url)
        rows += page['value']
        url = page.get('@odata.nextLink', '').replace(GRAPH, '') or None
    return rows


def private(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as out:
        out.write(data if isinstance(data, str) else json.dumps(data, indent=1))


def guard():
    expected = (STATE / 'tenant').read_text().strip() if (STATE / 'tenant').exists() else ''
    if not expected:
        raise EntraError('no expected tenant recorded; run init-tenant FILE first')
    current = subprocess.run(['az', 'account', 'show', '--query', 'tenantId', '-o', 'tsv'],
                             capture_output=True, text=True, check=False).stdout.strip()
    if current != expected:
        raise EntraError('az is not signed in to the recorded dev tenant; refusing')
    return expected


def tags(run_id):
    expiry = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=EXPIRY_DAYS)).strftime('%Y-%m-%dT%H:%MZ')
    return ['roadmap=R20A', f'run-id={run_id}', f'expiry={expiry}']


def redirect_uris():
    origins = [f'https://{h}.{BASE}' for h in HOSTS] + [f'https://{h}.{BASE}:{port}' for h, port in PORTS.items()]
    return sorted(f'{o}/auth/sso/{p}' for o in origins for p in ('callback/entra', 'signed-out'))


def redirects(_args):
    """Bring a registered app's redirect URIs up to redirect_uris(), keeping the rest of its web settings."""
    guard()
    app = json.loads((STATE / 'ids.json').read_text())['app_object']
    web = (graph('GET', f'/applications/{app}?$select=web') or {}).get('web') or {}
    wanted = redirect_uris()
    graph('PATCH', f'/applications/{app}', {'web': {**web, 'redirectUris': wanted}})
    now = set(((graph('GET', f'/applications/{app}?$select=web') or {}).get('web') or {}).get('redirectUris') or [])
    missing = [u for u in wanted if u not in now]
    print(json.dumps({'redirect_uris': len(wanted), 'missing': len(missing),
                      'ports': sorted({u.split('/auth/')[0].rsplit(':', 1)[1] for u in wanted if u.count(':') == 2})}))
    if missing:
        raise EntraError(f'{len(missing)} redirect URIs did not apply')


def certificate():
    """A 14-day self-signed RSA certificate for the client assertion; the key never leaves STATE."""
    key, cert = STATE / 'client.key', STATE / 'client.pem'
    if not cert.exists():
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        old = os.umask(0o077)
        try:
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', str(EXPIRY_DAYS),
                            '-subj', '/CN=NetClaw R20A matrix', '-keyout', str(key), '-out', str(cert)],
                           check=True, capture_output=True)
        finally:
            os.umask(old)
    der = subprocess.run(['openssl', 'x509', '-in', str(cert), '-outform', 'DER'], check=True, capture_output=True).stdout
    return base64.b64encode(der).decode()


def app_body(run_id):
    return {
        'displayName': 'r20a-netclaw-matrix', 'signInAudience': 'AzureADMyOrg', 'tags': tags(run_id),
        'groupMembershipClaims': 'SecurityGroup',
        # Post-logout redirects must also be registered redirect URIs.
        'web': {'redirectUris': redirect_uris(),
                'logoutUrl': f'https://r20a-local.{BASE}/auth/sso/signed-out'},
        'appRoles': [{'allowedMemberTypes': ['User'], 'description': text, 'displayName': value,
                      'id': None, 'isEnabled': True, 'value': value} for value, text in ROLES],
        'keyCredentials': [{'type': 'AsymmetricX509Cert', 'usage': 'Verify', 'key': None,
                            'displayName': 'r20a-client-assertion'}],
    }


def plan(_args=None):
    print(json.dumps({'app': 'r20a-netclaw-matrix (certificate credential, SecurityGroup claims, '
                             f'{len(ROLES)} app roles, tags roadmap=R20A/run-id/expiry {EXPIRY_DAYS}d)',
                      'redirect_uris': redirect_uris(), 'consent': SCOPES,
                      'groups': ['r20a-operators', 'r20a-excluded', f'r20a-ovg-000..{OVERAGE - 1:03d}'],
                      'users': [PREFIX + u for u in USERS],
                      'memberships': {'member': 'operators + NetClaw.Operator role',
                                      'nonmember': 'excluded + NetClaw.Restricted role',
                                      'overage': f'operators + {OVERAGE} overage groups (201: overage claim)'}},
                     indent=1))


def batch(requests):
    """Graph $batch, 20 per call; returns responses in request order."""
    out = []
    for i in range(0, len(requests), 20):
        chunk = {str(n): dict(r, id=str(n)) for n, r in enumerate(requests[i:i + 20])}
        done = {}
        for _attempt in range(6):
            reply = graph('POST', '/$batch', {'requests': list(chunk.values())})
            retry = {}
            for r in reply['responses']:
                if r['status'] < 300 or r['status'] == 404 and chunk[r['id']]['method'] == 'DELETE':
                    done[r['id']] = r.get('body')
                elif r['status'] in (404, 429, 503) or r['status'] == 400 and 'does not exist' in json.dumps(r.get('body')):
                    retry[r['id']] = chunk[r['id']]       # replication delay or throttling
                else:
                    raise EntraError(f'batch step failed with {r["status"]}')
            if not retry:
                break
            chunk = retry
            time.sleep(5)
        else:
            raise EntraError('batch steps still failing after retries')
        out += [done[str(n)] for n in range(len(done))]
    return out


def group_body(name, run_id):
    return {'displayName': name, 'mailEnabled': False, 'securityEnabled': True,
            'mailNickname': name.replace('-', ''), 'description': ' '.join(tags(run_id))}


def register(args):
    tenant = guard()
    if (STATE / 'ids.json').exists():
        raise EntraError('already registered; purge first')
    run_id = args.run_id
    ids = {'run_id': run_id}
    private(STATE / 'ids.json', ids)       # written at each step so purge can always find the objects
    body = app_body(run_id)
    for role in body['appRoles']:
        role['id'] = str(uuid.uuid4())
    body['keyCredentials'][0]['key'] = certificate()
    app = graph('POST', '/applications', body)
    ids.update(app_object=app['id'], client_id=app['appId'], roles={r['value']: r['id'] for r in body['appRoles']})
    private(STATE / 'ids.json', ids)
    sp = graph('POST', '/servicePrincipals', {'appId': app['appId'], 'tags': tags(run_id)})
    ids['sp'] = sp['id']
    private(STATE / 'ids.json', ids)
    graph_sp = graph('GET', f"/servicePrincipals(appId='{GRAPH_APP}')")
    grant = graph('POST', '/oauth2PermissionGrants', {'clientId': sp['id'], 'consentType': 'AllPrincipals',
                                                      'resourceId': graph_sp['id'], 'scope': SCOPES}, retries=6)
    ids['grant'] = grant['id']
    private(STATE / 'ids.json', ids)
    names = ['r20a-operators', 'r20a-excluded'] + [f'r20a-ovg-{n:03d}' for n in range(OVERAGE)]
    groups = batch([{'method': 'POST', 'url': '/groups', 'headers': {'Content-Type': 'application/json'},
                     'body': group_body(n, run_id)} for n in names])
    ids['groups'] = {n: g['id'] for n, g in zip(names, groups, strict=True)}
    private(STATE / 'ids.json', ids)
    domain = next(d['id'] for d in graph('GET', '/domains')['value'] if d.get('isInitial'))
    passwords = {}
    ids['users'] = {}
    for user in USERS:
        password = secrets.token_urlsafe(18) + 'Aa1!'
        created = graph('POST', '/users', {
            'accountEnabled': True, 'displayName': f'R20A {user.title()}', 'mailNickname': PREFIX + user,
            'userPrincipalName': f'{PREFIX}{user}@{domain}', 'employeeType': 'roadmap=R20A',
            'passwordProfile': {'password': password, 'forceChangePasswordNextSignIn': False}})
        ids['users'][user] = created['id']
        passwords[user] = {'upn': f'{PREFIX}{user}@{domain}', 'password': password}
        private(STATE / 'ids.json', ids)
    private(STATE / 'test-users.json', passwords)
    g = ids['groups']
    member_of = [('member', g['r20a-operators']), ('nonmember', g['r20a-excluded']), ('overage', g['r20a-operators'])]
    member_of += [('overage', g[f'r20a-ovg-{n:03d}']) for n in range(OVERAGE)]
    batch([{'method': 'POST', 'url': f'/groups/{gid}/members/$ref', 'headers': {'Content-Type': 'application/json'},
            'body': {'@odata.id': f'{GRAPH}/directoryObjects/{ids["users"][u]}'}} for u, gid in member_of])
    for user, role in (('member', 'NetClaw.Operator'), ('nonmember', 'NetClaw.Restricted')):
        graph('POST', f'/servicePrincipals/{sp["id"]}/appRoleAssignedTo',
              {'principalId': ids['users'][user], 'resourceId': sp['id'], 'appRoleId': ids['roles'][role]}, retries=6)
    ids['tenant'] = tenant
    ids['registered_at'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    private(STATE / 'ids.json', ids)
    print(json.dumps({'registered': True, 'groups': len(ids['groups']), 'users': len(ids['users']),
                      'state': str(STATE)}))


def provider_config(args):
    guard()
    ids = json.loads((STATE / 'ids.json').read_text())
    g = ids['groups']
    config = {'id': 'entra', 'kind': 'entra', 'label': 'Microsoft Entra (R20A matrix)',
              'issuer': f'https://login.microsoftonline.com/{ids["tenant"]}/v2.0', 'clientId': ids['client_id'],
              'certificateFile': str(STATE / 'client.pem'), 'privateKeyFile': str(STATE / 'client.key'),
              'allow': {'tenants': [ids['tenant']], 'groups': [g['r20a-operators'], g['r20a-excluded']]},
              'resourceEntitlements': {'groups': [g['r20a-operators'], g['r20a-excluded']],
                                       'roles': [r for r, _ in ROLES]},
              'jit': True}
    out = STATE / 'provider-entra.json'
    private(out, config)
    print(json.dumps({'provider_config': str(out)}))


def r20a_objects():
    """Every R20A object in the tenant, found by name prefix and tag, not only by the stored ids."""
    apps = list_all("/applications?$filter=startswith(displayName,'r20a-')&$select=id,tags")
    groups = list_all("/groups?$filter=startswith(displayName,'r20a-')&$select=id&$top=999")
    users = list_all("/users?$filter=startswith(userPrincipalName,'r20a-')&$select=id")
    sps = list_all("/servicePrincipals?$filter=startswith(displayName,'r20a-')&$select=id")
    return {'applications': [a['id'] for a in apps if 'roadmap=R20A' in a.get('tags', [])],
            'servicePrincipals': [s['id'] for s in sps], 'groups': [g['id'] for g in groups],
            'users': [u['id'] for u in users]}


def membership(args):
    """Add or remove one R20A test user in one R20A group (the Entra revocation case). Tenant-guarded."""
    guard()
    ids = json.loads((STATE / 'ids.json').read_text())
    if args.user not in ids.get('users', {}) or args.group not in ids.get('groups', {}):
        raise EntraError('unknown R20A user or group')
    user, gid = ids['users'][args.user], ids['groups'][args.group]
    if args.action == 'remove':
        graph('DELETE', f'/groups/{gid}/members/{user}/$ref', retries=3)
    else:
        # graph() reports only the error code, so an existing membership (Request_BadRequest) is
        # recognised by asking the directory first rather than by matching the error text.
        found = graph('POST', f'/directoryObjects/{user}/checkMemberObjects', {'ids': [gid]}, retries=3)
        if gid not in (found or {}).get('value', []):
            graph('POST', f'/groups/{gid}/members/$ref', {'@odata.id': f'{GRAPH}/directoryObjects/{user}'}, retries=3)
    print(json.dumps({'membership': args.action, 'user': args.user, 'group': args.group}))


def status(_args):
    guard()
    print(json.dumps({k: len(v) for k, v in r20a_objects().items()}))


def purge(_args):
    guard()
    found = r20a_objects()
    order = (('servicePrincipals', 'servicePrincipals'), ('applications', 'applications'),
             ('users', 'users'), ('groups', 'groups'))
    for kind, path in order:
        reqs = [{'method': 'DELETE', 'url': f'/{path}/{oid}'} for oid in found[kind]]
        if reqs:
            batch(reqs)
    # Soft-deleted applications, groups and users are purged for good, so nothing lingers 30 days.
    for kind in ('microsoft.graph.application', 'microsoft.graph.group', 'microsoft.graph.user'):
        deleted = list_all(f'/directory/deletedItems/{kind}?$select=id,displayName')
        mine = [d['id'] for d in deleted if str(d.get('displayName', '')).lower().startswith(('r20a-', 'r20a '))]
        if mine:
            batch([{'method': 'DELETE', 'url': f'/directory/deletedItems/{oid}'} for oid in mine])
    left = {k: len(v) for k, v in r20a_objects().items()}
    if any(left.values()):
        raise EntraError(f'not zero after purge: {left}')
    for name in ('ids.json', 'test-users.json', 'provider-entra.json', 'client.key', 'client.pem'):
        (STATE / name).unlink(missing_ok=True)
    print(json.dumps({'verified_zero': True, **left}))


def init_tenant(args):
    value = Path(args.file).read_text().strip()
    if len(value) != 36:
        raise EntraError('the tenant file must hold one tenant id')
    private(STATE / 'tenant', value + '\n')
    guard()
    print(json.dumps({'tenant_recorded': True}))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('init-tenant').add_argument('file')
    sub.add_parser('plan')
    r = sub.add_parser('register')
    r.add_argument('--run-id', default='r20a-entra-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d'))
    sub.add_parser('provider-config')
    sub.add_parser('redirects')
    m = sub.add_parser('membership')
    m.add_argument('action', choices=('add', 'remove'))
    m.add_argument('user', choices=USERS)
    m.add_argument('group')
    sub.add_parser('status')
    sub.add_parser('purge')
    args = p.parse_args(argv)
    try:
        {'init-tenant': init_tenant, 'plan': plan, 'register': register, 'provider-config': provider_config,
         'redirects': redirects, 'membership': membership,
         'status': status, 'purge': purge}[args.cmd](args)
    except EntraError as err:
        print(f'entra: {err}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
