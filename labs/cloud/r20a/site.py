#!/usr/bin/env python3
"""Spec 209 T057: start, stop and bootstrap one R20A Border node (on a VM or on the Mac).

  site.py --node DIR edge-config --cert FILE --key FILE [--host 0.0.0.0]
  site.py --node DIR start COMPONENT...     detached, pid file + log per component (local runs)
  site.py --node DIR stop COMPONENT...      verified owner, waits for exit
  site.py --node DIR run COMPONENT          exec in the foreground (systemd units use this)
  site.py --node DIR units --out DIR [--user USER]   write systemd units for this node
  site.py --node DIR bootstrap              group node 0 only: etcd RBAC, rqlite cohort row, the
                                            quorum authority, owner account, R17 policy; then deletes
                                            the material. It resumes after its last finished step.
                                            Order (W0, 2026-12-06): etcd and store on every node;
                                            bootstrap (creates the authority, then stops at the owner
                                            step with authority_unavailable: no leader yet); border on
                                            every node; bootstrap again
  site.py --node DIR ready [--timeout S]    wait until the loopback HUD answers

Components: etcd, store (group only), border, hud, edge. Binaries come from <node>/bin or
NETCLAW_R20A_BIN; the NetClaw source from NETCLAW_R20A_REPO (default: this checkout).
"""
import argparse
import base64
import json
import os
import shutil
import signal
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(os.environ.get('NETCLAW_R20A_REPO', Path(__file__).resolve().parents[3]))
COMPONENTS = ('etcd', 'store', 'border', 'hud', 'edge')
MARKERS = {'etcd': '--data-dir', 'store': 'rqlited', 'border': 'bgp-daemon-v2.py', 'hud': 'hud.mjs', 'edge': 'edge.mjs'}
WORKSPACE_MARKER = 'workspace-runtime/worker.py'   # components workspace0, workspace1, ... (spec 210 T045)


def component(value):
    if value in COMPONENTS or (value.startswith('workspace') and value[9:].isdigit()):
        return value
    raise argparse.ArgumentTypeError(f'unknown component {value}')


def marker(name):
    return WORKSPACE_MARKER if name.startswith('workspace') else MARKERS[name]


class Node:
    def __init__(self, path):
        self.dir = Path(path).absolute()
        self.site = json.loads((self.dir / 'site.json').read_text())
        self.secrets, self.home = self.dir / 'secrets', self.dir / 'home'
        self.ports = self.site['ports']
        self.group = self.site['mode'] == 'group'

    def bin(self, name):
        for base in (os.environ.get('NETCLAW_R20A_BIN'), self.dir / 'bin'):
            if base and (Path(base) / name).exists():
                return str(Path(base) / name)
        found = shutil.which(name)
        if not found:
            raise SystemExit(f'{name} binary not found')
        return found

    def node_bin(self):
        return os.environ.get('NETCLAW_R20A_NODE') or self.bin('node')

    def border_env(self):
        i, home = self.site['index'], str(self.home)
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'TMPDIR', 'LANG', 'PYTHONPATH')}
        env.update(HOME=home, NETCLAW_RUNTIME='openclaw', NETCLAW_INSTALLATION_ID=self.site['installationId'],
                   OPENCLAW_HOME=home, OPENCLAW_STATE_DIR=home, OPENCLAW_CONFIG_PATH=home + '/openclaw.json',
                   NETCLAW_RUNTIME_HOME=home, N2N_ROLE='border', N2N_ENABLED='true', N2N_RISK_NAME='r20a',
                   N2N_ENABLED_STACKS='in2n', N2N_BASE_DIR=home + '/n2n', N2N_GAIT_DIR=home + '/n2n/gait',
                   NETCLAW_DRY_RUN='true', NETCLAW_MESH_OPEN='false', N2N_PROTECTED_OPERATIONS='1',
                   N2N_DISPLAY_NAME=f'r20a-border{i}', BGP_LISTEN_HOST='127.0.0.1',
                   NETCLAW_ROUTER_ID=f'127.0.0.{i + 1}', NETCLAW_LOCAL_AS=str(65200 + i),
                   BGP_API_PORT=str(self.ports['bgpApi']), BGP_LISTEN_PORT=str(self.ports['bgp']),
                   N2N_INVENTORY_REFRESH_S='0', PYTHONDONTWRITEBYTECODE='1')
        return env

    def listen(self):
        """Spec 210 T044: the address this node binds. Peers advertise `address` (on NAT'd clouds the
        public address, which is not on the NIC); the node listens on `listen` (its private address or
        0.0.0.0). Without `listen` both are `address`, as before."""
        me = self.site['peers'][self.site['index']]
        return me.get('listen', me['address'])

    def local_address(self):
        """How processes on this node reach its own services without hairpinning through NAT."""
        me = self.site['peers'][self.site['index']]
        listen = self.listen()
        if listen == me['address']:
            return listen
        return '127.0.0.1' if listen in ('0.0.0.0', '::') else listen

    def etcd_args(self):
        i, s = self.site['index'], self.secrets
        me = self.site['peers'][i]
        url = lambda addr, port: f'https://{addr}:{port}'
        listen = self.listen()
        clients = sorted({url(listen, self.ports['etcdClient']), url('127.0.0.1', self.ports['etcdClient'])})
        return [self.bin('etcd'), '--name', f'v{i}', '--data-dir', str(self.dir / 'data/identity'),
                '--initial-cluster', ','.join(f'v{j}=' + url(p['address'], p['ports']['etcdPeer'])
                                              for j, p in enumerate(self.site['peers'])),
                '--initial-cluster-token', self.site['cluster']['cluster_id'], '--initial-cluster-state', 'new',
                '--listen-client-urls', ','.join(clients),
                '--advertise-client-urls', url(me['address'], self.ports['etcdClient']),
                '--listen-peer-urls', url(listen, self.ports['etcdPeer']),
                '--initial-advertise-peer-urls', url(me['address'], self.ports['etcdPeer']),
                '--cert-file', str(s / 'etcd-server.crt'), '--key-file', str(s / 'etcd-server.key'),
                '--trusted-ca-file', str(s / 'etcd-ca.crt'), '--client-cert-auth',
                '--peer-cert-file', str(s / 'etcd-peer.crt'), '--peer-key-file', str(s / 'etcd-peer.key'),
                '--peer-trusted-ca-file', str(s / 'etcd-peer-ca.crt'), '--peer-client-cert-auth',
                '--tls-min-version=TLS1.3', '--heartbeat-interval', '400', '--election-timeout', '4000',
                '--quota-backend-bytes', str(128 * 1024 * 1024), '--log-level', 'warn']

    def store_args(self):
        i, s = self.site['index'], self.secrets
        me = self.site['peers'][i]
        listen = self.listen()
        args = [self.bin('rqlited'), '-node-id', f'data{i}',
                '-http-addr', f'{listen}:{self.ports["rqApi"]}',
                '-raft-addr', f'{listen}:{self.ports["rqRaft"]}',
                *(['-http-adv-addr', f'{me["address"]}:{self.ports["rqApi"]}',
                   '-raft-adv-addr', f'{me["address"]}:{self.ports["rqRaft"]}'] if listen != me['address'] else []),
                '-http-ca-cert', str(s / 'store-api-ca.crt'), '-http-cert', str(s / 'store-api.crt'),
                '-http-key', str(s / 'store-api.key'), '-http-verify-client',
                '-node-ca-cert', str(s / 'store-peer-ca.crt'), '-node-cert', str(s / 'store-peer.crt'),
                '-node-key', str(s / 'store-peer.key'), '-node-verify-client', '-auth', str(s / 'rq-auth.json'),
                '-fk', '-raft-heartbeat-timeout', '2s', '-raft-election-timeout', '2s',
                '-raft-leader-lease-timeout', '1s']
        if i != 0 and not (self.dir / 'data/workspace/raft.db').is_file():
            first = self.site['peers'][0]
            args += ['-join', f'{first["address"]}:{first["ports"]["rqRaft"]}', '-join-as', 'enrollment',
                     '-join-attempts', '12', '-join-interval', '2s']
        return [*args, str(self.dir / 'data/workspace')]

    def command(self, name):
        if name in ('etcd', 'store') and not self.group:
            raise SystemExit(f'{name} runs only in a group')
        if name == 'etcd':
            return self.etcd_args(), None
        if name == 'store':
            return self.store_args(), None
        if name == 'border':
            return [sys.executable, '-B', str(REPO / 'scripts/federation-control.py'), 'run'], self.border_env()
        here = REPO / 'labs/cloud/r20a'
        if name == 'hud':
            return [self.node_bin(), str(here / 'hud.mjs'), '--node', str(self.dir), '--repo', str(REPO)], None
        if name == 'edge':
            if not (self.dir / 'edge.json').exists():
                raise SystemExit('run edge-config first')
            return [self.node_bin(), str(here / 'edge.mjs'), '--config', str(self.dir / 'edge.json')], None
        if name.startswith('workspace') and name[9:].isdigit():
            config = self.dir / 'workspace' / f'w{int(name[9:])}' / 'worker.json'
            if not config.is_file():
                raise SystemExit(f'{name}: the bundle provisioned no such workspace worker')
            env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'TMPDIR')}
            return [sys.executable, '-B', str(REPO / 'scripts/workspace-runtime/worker.py'), '--config', str(config)], env
        raise SystemExit(f'unknown component {name}')

    # -- local process control --
    def pidfile(self, name):
        return self.dir / 'run' / f'{name}.pid'

    def start(self, name):
        pid = self.pidfile(name)
        if pid.exists():
            raise SystemExit(f'{name}: a pid file exists; stop it first')
        args, env = self.command(name)
        (self.dir / 'run').mkdir(mode=0o700, exist_ok=True)
        (self.dir / 'data').mkdir(mode=0o700, exist_ok=True)
        with (self.dir / 'run' / f'{name}.log').open('ab') as log:
            child = subprocess.Popen(args, cwd=REPO, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                     start_new_session=True)
        pid.write_text(str(child.pid))

    def stop(self, name):
        pid = self.pidfile(name)
        if not pid.exists():
            return
        number = int(pid.read_text())
        ps = subprocess.run(['ps', '-o', 'command=', '-p', str(number)], capture_output=True, check=False)
        if ps.returncode == 0:
            if marker(name) not in ps.stdout.decode():
                raise SystemExit(f'{name}: pid {number} is not ours; refusing to signal it')
            os.kill(number, signal.SIGTERM)
            for _ in range(150):
                live = subprocess.run(['ps', '-o', 'stat=', '-p', str(number)], capture_output=True, check=False)
                if live.returncode or live.stdout.strip().startswith(b'Z'):
                    break
                time.sleep(0.2)
            else:
                os.kill(number, signal.SIGKILL)
        pid.unlink()

    def run(self, name):
        args, env = self.command(name)
        os.chdir(REPO)
        os.execve(args[0], args, env if env is not None else dict(os.environ))

    def units(self, out, user):
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        names = ['etcd', 'store'] if self.group else []
        workers = [f'workspace{k}' for k in range(self.site.get('workspaces', 0))]
        names += ['border', *workers, 'hud', 'edge']
        after = {'border': ['etcd'] if self.group else [], 'hud': ['border', *workers], 'edge': ['hud']}
        written = []
        for name in names:
            deps = ' '.join(f'r20a-{d}.service' for d in after.get(name, []))
            unit = '\n'.join([
                '[Unit]', f'Description=NetClaw R20A {name} ({self.site["run"]})',
                *([f'After={deps}', f'Wants={deps}'] if deps else []), '',
                '[Service]', f'User={user}', 'Type=simple',
                f'Environment=NETCLAW_R20A_REPO={REPO}',
                f'ExecStart={sys.executable} {Path(__file__).resolve()} --node {self.dir} run {name}',
                'Restart=on-failure', 'RestartSec=3', 'UMask=0077', 'NoNewPrivileges=yes',
                'PrivateTmp=yes', 'ProtectSystem=strict', f'ReadWritePaths={self.dir}',
                *(['AmbientCapabilities=CAP_NET_BIND_SERVICE', 'CapabilityBoundingSet=CAP_NET_BIND_SERVICE']
                  if name == 'edge' else ['CapabilityBoundingSet=']),
                '', '[Install]', 'WantedBy=multi-user.target', ''])
            path = out / f'r20a-{name}.service'
            path.write_text(unit)
            written.append(str(path))
        print(json.dumps({'units': written}))

    def edge_config(self, cert, key, host):
        for f in (cert, key):
            if not Path(f).is_absolute():
                raise SystemExit('edge certificate and key paths are absolute')
        config = {'listen': {'host': host, 'port': self.ports['edge']},
                  'upstream': {'host': '127.0.0.1', 'port': self.ports['hud']}, 'certFile': cert, 'keyFile': key}
        path = self.dir / 'edge.json'
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as out:
            json.dump(config, out)

    def ready(self, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{self.ports["hud"]}/api/runtime', timeout=2):
                    return True
            except urllib.error.HTTPError:
                return True   # any HTTP answer: the HUD is up (it refuses requests without its headers)
            except OSError:
                time.sleep(1)
        raise SystemExit('the loopback HUD did not answer')

    # -- group bootstrap on node 0 --
    def bootstrap(self):
        boot = self.secrets / 'bootstrap'
        if not self.group or self.site['index'] != 0 or not boot.is_dir():
            raise SystemExit('bootstrap runs once, on group node 0, while secrets/bootstrap exists')
        creds = json.loads((boot / 'credentials.json').read_text())
        home, pw = str(self.home), str(boot / 'owner.pw')
        owner = [sys.executable, '-B', str(REPO / 'scripts/protected-owner.py'), '--home', home]

        def owner_step(*step):
            out = subprocess.run([*owner, *step], capture_output=True, timeout=120, check=False)
            if out.returncode:
                raise SystemExit(f'{step[0]} failed: {out.stderr.decode()[-300:]}')
        steps = [('etcd-rbac', lambda: self._etcd_rbac(boot, creds)),
                 ('cohort', lambda: self._cohort(boot, creds)),
                 # The quorum authority's control record (the R09 bootstrap's second half). Without it
                 # every named-local operation, bootstrap-local first, refuses cluster_uninitialized.
                 ('authority', lambda: self._authority(creds)),
                 ('owner', lambda: owner_step('bootstrap-local', '--name', 'owner', '--display-name', 'R20A owner',
                                              '--password-file', pw)),
                 ('policy-seed', lambda: owner_step('resource-policy', 'seed', '--administrator', 'owner',
                                                    '--admin-password-file', pw, '--revision', '0')),
                 ('policy', lambda: owner_step('resource-policy', 'replace', '--administrator', 'owner',
                                               '--admin-password-file', pw, '--revision', '1',
                                               '--bindings-file', str(boot / 'bindings.json')))]
        # Each finished step is recorded, so a bootstrap stopped part way resumes after it instead of
        # repeating one-shot writes (etcd users, the cohort row) that would now be refused.
        for name, step in steps:
            marker = boot / f'done-{name}'
            if not marker.exists():
                step()
                marker.write_text('')
        shutil.rmtree(boot)
        print(json.dumps({'bootstrap': 'complete'}))

    def _authority(self, creds):
        sys.path[:0] = [str(REPO / 'mcp-servers/protocol-mcp')]
        from bgp.federation.ha.authority import Authority
        from bgp.federation.ha.config import verify_manifest
        from bgp.federation.ha.store import EtcdStore
        config = json.loads((self.home / 'netclaw-federation/ha-config.json').read_text())
        manifest = verify_manifest((self.secrets / 'manifest.json').read_bytes(),
                                   (self.secrets / 'anchor.crt').read_text(), expected_key_id=config['anchor_key_id'])
        etcd = config['etcd']
        store = EtcdStore([f'https://127.0.0.1:{self.ports["etcdClient"]}'], prefix=self.site['cluster']['prefix'],
                          ca=etcd['ca_file'], certificate=etcd['certificate_file'], private_key=etcd['private_key_file'],
                          username=etcd['username'], password=creds['borders'][etcd['username']])
        try:
            Authority(store, manifest, config['node_id']).bootstrap(create=True)
        finally:
            store.close()

    def _etcd_rbac(self, boot, creds):
        ctx = ssl.create_default_context(cafile=str(self.secrets / 'etcd-ca.crt'))
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.load_cert_chain(boot / 'etcd-admin.crt', boot / 'etcd-admin.key')
        url = f'https://127.0.0.1:{self.ports["etcdClient"]}/v3/'

        def call(path, value):
            req = urllib.request.Request(url + path, data=json.dumps(value).encode(),
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, context=ctx, timeout=5) as res:
                reply = json.load(res)
            if 'error' in reply:
                raise SystemExit(f'etcd {path} refused')
            return reply
        deadline = time.monotonic() + 60
        while True:
            try:
                call('kv/range', {'key': base64.b64encode(b'r20a-ready').decode()})
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise SystemExit('etcd did not become ready') from None
                time.sleep(0.5)
        prefix = self.site['cluster']['prefix'].encode()
        end = prefix[:-1] + bytes([prefix[-1] + 1])
        call('auth/user/add', {'name': 'root', 'password': creds['etcd_root']})
        call('auth/user/grant', {'user': 'root', 'role': 'root'})
        call('auth/role/add', {'name': 'ncfed-cluster'})
        call('auth/role/grant', {'name': 'ncfed-cluster', 'perm': {
            'permType': 'READWRITE', 'key': base64.b64encode(prefix).decode(), 'range_end': base64.b64encode(end).decode()}})
        for user, password in creds['borders'].items():
            call('auth/user/add', {'name': user, 'password': password})
            call('auth/user/grant', {'user': user, 'role': 'ncfed-cluster'})
        call('auth/enable', {})

    def _cohort(self, boot, creds):
        cohort = json.loads((boot / 'cohort.json').read_text())
        ctx = ssl.create_default_context(cafile=str(self.secrets / 'store-api-ca.crt'))
        ctx.load_cert_chain(boot / 'rq-operator.crt', boot / 'rq-operator.key')
        token = base64.b64encode(b'operator:' + creds['rq_admin'].encode()).decode()
        table = ('CREATE TABLE IF NOT EXISTS nc_workspace_cohort(singleton INTEGER PRIMARY KEY CHECK(singleton=1),'
                 'cohort_id TEXT NOT NULL,namespace TEXT NOT NULL)')
        body = [[table],
                ['INSERT INTO nc_workspace_cohort VALUES(1,?,?)', cohort['cohortId'], cohort['namespace']]]
        req = urllib.request.Request(f'https://{self.local_address()}:{self.ports["rqApi"]}/db/execute?transaction',
                                     data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json', 'Authorization': 'Basic ' + token})
        deadline = time.monotonic() + 60
        while True:
            try:
                with urllib.request.urlopen(req, context=ctx, timeout=5) as res:
                    reply = json.load(res)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise SystemExit('rqlite did not become ready') from None
                time.sleep(1)
        if any('error' in row for row in reply.get('results', [])):
            raise SystemExit('rqlite cohort bootstrap refused')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--node', required=True)
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('start', 'stop'):
        sub.add_parser(name).add_argument('components', nargs='+', type=component)
    sub.add_parser('run').add_argument('component', type=component)
    u = sub.add_parser('units')
    u.add_argument('--out', required=True)
    u.add_argument('--user', default='netclaw')
    e = sub.add_parser('edge-config')
    e.add_argument('--cert', required=True)
    e.add_argument('--key', required=True)
    e.add_argument('--host', default='0.0.0.0')  # the edge is the public listener
    sub.add_parser('bootstrap')
    r = sub.add_parser('ready')
    r.add_argument('--timeout', type=int, default=90)
    args = p.parse_args(argv)
    os.umask(0o077)
    node = Node(args.node)
    if args.cmd == 'start':
        for c in args.components:
            node.start(c)
    elif args.cmd == 'stop':
        for c in reversed(args.components):
            node.stop(c)
    elif args.cmd == 'run':
        node.run(args.component)
    elif args.cmd == 'units':
        node.units(args.out, args.user)
    elif args.cmd == 'edge-config':
        node.edge_config(args.cert, args.key, args.host)
    elif args.cmd == 'bootstrap':
        node.bootstrap()
    elif args.cmd == 'ready':
        node.ready(args.timeout)


if __name__ == '__main__':
    main()
