#!/usr/bin/env python3
"""Spec 209 T056: admin helper for the R20A Keycloak fixture (stdlib only).

Shared by `pytest -m keycloak` and the cloud matrix cells (`cell.mjs`). All private
material lives in the state directory (`NETCLAW_KC_STATE`, default
`~/.local/share/netclaw/r20a-keycloak`, mode 0700); nothing secret is printed except
file paths. Commands:

  init-secrets                         generate admin, client, probe and user secrets (0600)
  render [--redirect URI]... [--backchannel URL]
                                       render realm.template.json into the private import dir
  discovery                            the realm's OpenID configuration
  provider-config [--name NAME]        write a HUD provider registration (secret by file path)
  group add|remove USER GROUP          change a membership (revocation cases)
  enable|disable USER                  enable or disable a user
  logout USER                          end every session of USER (sends back-channel logout)
  rotate-key                           add a newer RS256 signing key
  probe-token USER [--keep-refresh]    groups in a fresh ID token from the probe client
  probe-refresh FILE                   whether a stored refresh token is still accepted
"""
import argparse
import base64
import json
import os
import secrets
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REALM = 'netclaw-r20a'
USERS = ('engineer', 'held', 'visitor')
STATE = Path(os.environ.get('NETCLAW_KC_STATE', Path.home() / '.local/share/netclaw/r20a-keycloak'))


def base_url():
    url = os.environ.get('NETCLAW_KEYCLOAK_URL')
    if not url:
        env = STATE / 'env'
        if env.exists():
            for line in env.read_text().splitlines():
                if line.startswith('NETCLAW_KEYCLOAK_URL='):
                    url = line.split('=', 1)[1]
    if not url or not url.startswith('https://'):
        sys.exit('NETCLAW_KEYCLOAK_URL (https) is not set; run kc.sh up')
    return url.rstrip('/')


def private_write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as out:
        out.write(data)
    os.replace(tmp, path)


def load_secrets():
    return json.loads((STATE / 'secrets.json').read_text())


def context():
    return ssl.create_default_context(cafile=str(STATE / 'tls' / 'ca.pem'))


def http(method, path, *, form=None, body=None, token=None, ok=(200, 201, 204)):
    headers = {}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    elif body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(base_url() + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, context=context(), timeout=30) as res:
            raw = res.read()
            status = res.status
    except urllib.error.HTTPError as err:
        raw, status = err.read(), err.code
    if status not in ok:
        raise RuntimeError(f'{method} {path.split("?")[0]} -> {status}')
    return json.loads(raw) if raw.strip() else None


def admin_token():
    s = load_secrets()
    reply = http('POST', '/realms/master/protocol/openid-connect/token',
                 form={'grant_type': 'password', 'client_id': 'admin-cli',
                       'username': s['admin_username'], 'password': s['admin_password']})
    return reply['access_token']


def admin(method, path, **kw):
    return http(method, f'/admin/realms/{REALM}' + path, token=admin_token(), **kw)


def user_id(name):
    rows = admin('GET', '/users?exact=true&username=' + urllib.parse.quote(name))
    if len(rows) != 1:
        sys.exit(f'unknown fixture user {name}')
    return rows[0]['id']


def group_id(name):
    rows = admin('GET', '/groups?exact=true&search=' + urllib.parse.quote(name))
    match = [g['id'] for g in rows if g['name'] == name]
    if len(match) != 1:
        sys.exit(f'unknown fixture group {name}')
    return match[0]


def claims(jwt):
    # Fixture inspection only: the probe reads its own token over pinned TLS. Border-side
    # verification (signature, audience, nonce) is exercised by sso-providers.js and the cells.
    payload = jwt.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))


def substitute(node, values):
    if isinstance(node, dict):
        return {k: substitute(v, values) for k, v in node.items()}
    if isinstance(node, list):
        return [substitute(v, values) for v in node]
    if isinstance(node, str) and node in values:
        return values[node]
    if isinstance(node, str) and '__' in node:
        raise SystemExit(f'unrendered placeholder {node}')
    return node


def cmd_init_secrets(_args):
    path = STATE / 'secrets.json'
    if path.exists():
        return
    token = lambda: secrets.token_urlsafe(32)
    data = {'admin_username': 'r20a-admin', 'admin_password': token(), 'client_secret': token(),
            'probe_secret': token(), 'passwords': {u: token() for u in USERS}}
    private_write(path, json.dumps(data, indent=1))


def cmd_render(args):
    s = load_secrets()
    values = {'__CLIENT_SECRET__': s['client_secret'], '__PROBE_SECRET__': s['probe_secret'],
              '__REDIRECT_URIS__': list(args.redirect),
              '__BACKCHANNEL_LOGOUT_URL__': args.backchannel or ''}
    for user in USERS:
        values[f'__PASSWORD_{user.upper()}__'] = s['passwords'][user]
        values[f'__EMAIL_{user.upper()}__'] = f'{user}@matrix.invalid'   # reserved TLD, never deliverable
    for uri in args.redirect + ([args.backchannel] if args.backchannel else []):
        if not uri.startswith('https://'):
            sys.exit('redirect and back-channel URLs must be https')
    realm = substitute(json.loads((HERE / 'realm.template.json').read_text()), values)
    private_write(STATE / 'import' / f'{REALM}-realm.json', json.dumps(realm))


def cmd_discovery(_args):
    print(json.dumps(http('GET', f'/realms/{REALM}/.well-known/openid-configuration')))


def cmd_provider_config(args):
    s = load_secrets()
    secret_file = STATE / 'client-secret'
    private_write(secret_file, s['client_secret'])
    # Same shape the HUD's createSsoProvider() accepts (spec 205); the redirect URI comes from
    # the HUD origin, registered with the realm by `render --redirect`.
    config = {'id': args.name, 'kind': 'oidc', 'label': 'Keycloak (R20A matrix)',
              'issuer': f'{base_url()}/realms/{REALM}', 'clientId': 'netclaw-border',
              'clientSecretFile': str(secret_file), 'caFile': str(STATE / 'tls' / 'ca.pem'),
              'allow': {'groups': ['staff']}, 'resourceEntitlements': {'groups': ['staff', 'contractors']},
              'jit': True}
    out = STATE / f'provider-{args.name}.json'
    private_write(out, json.dumps(config, indent=1))
    print(json.dumps({'provider_config': str(out)}))


def cmd_group(args):
    path = f'/users/{user_id(args.user)}/groups/{group_id(args.group)}'
    admin('PUT' if args.op == 'add' else 'DELETE', path)


def cmd_enable(args, enabled):
    uid = user_id(args.user)
    admin('PUT', f'/users/{uid}', body={'enabled': enabled})


def cmd_logout(args):
    admin('POST', f'/users/{user_id(args.user)}/logout')


def cmd_backchannel(args):
    """Point the border client's back-channel logout at one login origin (one cell at a time)."""
    if not args.url.startswith('https://') or not args.url.endswith('/auth/sso/backchannel/keycloak'):
        sys.exit('back-channel URL must be https://<login origin>/auth/sso/backchannel/keycloak')
    rows = admin('GET', '/clients?clientId=netclaw-border')
    if len(rows) != 1:
        sys.exit('netclaw-border client missing')
    client = rows[0]
    client.setdefault('attributes', {})['backchannel.logout.url'] = args.url
    admin('PUT', f'/clients/{client["id"]}', body=client)


def cmd_rotate_key(_args):
    realm = admin('GET', '')
    admin('POST', '/components', body={
        'name': 'r20a-rotated-' + secrets.token_hex(4), 'providerId': 'rsa-generated',
        'providerType': 'org.keycloak.keys.KeyProvider', 'parentId': realm['id'],
        'config': {'priority': ['200'], 'enabled': ['true'], 'active': ['true'], 'algorithm': ['RS256']}})


def cmd_probe_token(args):
    s = load_secrets()
    reply = http('POST', f'/realms/{REALM}/protocol/openid-connect/token', form={
        'grant_type': 'password', 'client_id': 'netclaw-matrix-probe', 'client_secret': s['probe_secret'],
        'username': args.user, 'password': s['passwords'][args.user], 'scope': 'openid'})
    out = {'groups': sorted(claims(reply['id_token']).get('groups', []))}
    if args.keep_refresh:
        path = STATE / 'probe' / f'{args.user}.refresh'
        private_write(path, reply['refresh_token'])
        out['refresh_file'] = str(path)
    print(json.dumps(out))


def cmd_probe_refresh(args):
    s = load_secrets()
    token = Path(args.file).read_text().strip()
    try:
        http('POST', f'/realms/{REALM}/protocol/openid-connect/token', form={
            'grant_type': 'refresh_token', 'client_id': 'netclaw-matrix-probe',
            'client_secret': s['probe_secret'], 'refresh_token': token})
        refused = False
    except RuntimeError:
        refused = True
    print(json.dumps({'refused': refused}))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('init-secrets')
    r = sub.add_parser('render')
    r.add_argument('--redirect', action='append', default=[])
    r.add_argument('--backchannel')
    sub.add_parser('discovery')
    c = sub.add_parser('provider-config')
    c.add_argument('--name', default='keycloak')
    g = sub.add_parser('group')
    g.add_argument('op', choices=('add', 'remove'))
    g.add_argument('user', choices=USERS)
    g.add_argument('group')
    for name in ('enable', 'disable', 'logout'):
        sub.add_parser(name).add_argument('user', choices=USERS)
    sub.add_parser('rotate-key')
    sub.add_parser('backchannel').add_argument('url')
    t = sub.add_parser('probe-token')
    t.add_argument('user', choices=USERS)
    t.add_argument('--keep-refresh', action='store_true')
    sub.add_parser('probe-refresh').add_argument('file')
    args = p.parse_args(argv)
    {'init-secrets': cmd_init_secrets, 'render': cmd_render, 'discovery': cmd_discovery,
     'provider-config': cmd_provider_config, 'group': cmd_group,
     'enable': lambda a: cmd_enable(a, True), 'disable': lambda a: cmd_enable(a, False),
     'logout': cmd_logout, 'rotate-key': cmd_rotate_key, 'backchannel': cmd_backchannel, 'probe-token': cmd_probe_token,
     'probe-refresh': cmd_probe_refresh}[args.cmd](args)


if __name__ == '__main__':
    main()
