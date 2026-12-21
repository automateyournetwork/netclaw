"""Opt-in real client → managed pyATS MCP → Unicon SSH → simulated endpoint."""
import contextlib
import hashlib
import os
from pathlib import Path
import socket
import threading
import time

import paramiko
import pytest
import yaml

from reachability.evidence_broker import Denied
from reachability.evidence_contract import demand
from reachability.evidence_runtime import standalone, validate_client
from test_broker_290 import FLOW, bind, entry, settings
from test_evidence_runtime_290 import save

VENV=os.environ.get('PYATS_TEST_RUNTIME')
pytestmark=pytest.mark.skipif(not VENV,reason='opt in with a managed pyATS generation')


class SimulatedSwitch(paramiko.ServerInterface):
    def get_allowed_auths(self,username):
        return 'password'

    def check_auth_password(self,username,password):
        if username=='simulation' and password=='offline-fixture':
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_request(self,kind,chanid):
        return paramiko.OPEN_SUCCEEDED if kind=='session' else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_channel_pty_request(self,channel,*args):
        return True

    def check_channel_shell_request(self,channel):
        self.ready.set()
        return True


@contextlib.contextmanager
def endpoint(folder,platform,raw):
    commands=[]
    key=paramiko.RSAKey.generate(2048)
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    sock.listen(1)
    sock.settimeout(.5)
    port=sock.getsockname()[1]
    known=folder/'known_hosts'
    known.write_text(f'[127.0.0.1]:{port} {key.get_name()} {key.get_base64()}\n')
    known.chmod(0o600)
    ssh=dict(ip='127.0.0.1',port=port,protocol='ssh',
             ssh_options='-F /dev/null -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes '
                         '-o UserKnownHostsFile='+str(known))
    device=dict(os=platform,type='router' if platform=='iosxe' else 'firewall',
                credentials={'default':dict(username='simulation',password='offline-fixture')},
                custom=dict(tenant='acme',context='edge',vrf='BLUE'),
                connections={'defaults':{'class':'unicon.Unicon'},'ssh':ssh})
    refs=[]
    if platform=='iosxe':
        refs=['NETCLAW_USERNAME','NETCLAW_PASSWORD']
        device['credentials']['default']={'username':'%ENV{NETCLAW_USERNAME}','password':'%ENV{NETCLAW_PASSWORD}'}
    testbed=folder/'simulation.yaml'
    testbed.write_text(yaml.safe_dump(dict(devices={'edge':device})))
    testbed.chmod(0o600)
    stop=threading.Event()

    def serve():
        while not stop.is_set():
            try:
                conn,_=sock.accept()
                break
            except socket.timeout:
                continue
        else:
            return
        with conn,paramiko.Transport(conn) as transport:
            transport.add_server_key(key)
            server=SimulatedSwitch()
            server.ready=threading.Event()
            transport.start_server(server=server)
            channel=transport.accept(10)
            if not channel or not server.ready.wait(10):
                return
            channel.settimeout(.5)
            channel.sendall(b'\r\nedge#')
            line=b''
            while not stop.is_set():
                try:
                    part=channel.recv(1024)
                except socket.timeout:
                    continue
                if not part:
                    return
                for char in part:
                    if char not in (10,13):
                        line+=bytes([char])
                        continue
                    answer=line+b'\r\n'
                    if line:
                        commands.append(line.decode())
                        if line==b'exit':
                            return
                        answer+=raw.replace('\n','\r\n').encode()
                    channel.sendall(answer+b'edge#')
                    line=b''

    worker=threading.Thread(target=serve,daemon=True)
    worker.start()
    try:
        yield commands,dict(transport='managed-pyats',venv=str(Path(VENV).absolute()),testbed=str(testbed),
            sha256=hashlib.sha256(testbed.read_bytes()).hexdigest(),credential_environment=refs,
            known_hosts_sha256=hashlib.sha256(known.read_bytes()).hexdigest())
    finally:
        stop.set()
        worker.join(3)
        sock.close()


@pytest.mark.parametrize('platform,cap,command,raw',[
    ('iosxe','route.lookup','show ip route vrf BLUE 203.0.113.51',
     'Routing Table: BLUE\nRouting entry for 203.0.113.51/32\n'
     '  Known via "static", distance 1, metric 0\n  Routing Descriptor Blocks:\n'
     '  * 198.51.100.1, via Port-channel1.500\n'
     '      Route metric is 0, traffic share count is 1\n'),
    ('asa','policy.binding','show running-config access-group','access-group USERS in interface inside\n'),
    ('asa','policy.acl','show access-list USERS',
     'access-list USERS line 1 extended permit tcp host 192.0.2.12 host 203.0.113.51 eq 443 (hitcnt=1)\n')
])
def test_registered_ssh_adapter(tmp_path,platform,cap,command,raw,monkeypatch):
    monkeypatch.setenv('NETCLAW_USERNAME','simulation')
    monkeypatch.setenv('NETCLAW_PASSWORD','offline-fixture')
    folder=tmp_path.resolve()
    folder.chmod(0o700)
    resource=entry() if platform=='iosxe' else entry('asa',['policy','nat'],ingress='inside')
    doc=settings(expires_ms=time.time_ns()//1000000+120000,resources={'edge':resource})
    doc['limits']['seconds']=45
    bind(doc,cap,adapter='pyats',tool='pyats_run_show_command')
    selectors={} if platform=='iosxe' else {'interface':'inside'}
    if cap=='policy.acl':
        selectors['acl']='USERS'
    query=demand(doc,'edge',cap,FLOW,selectors=selectors)
    with endpoint(folder,platform,raw) as (commands,client):
        validate_client(client)
        save(folder/'alpha.clients.json',dict(schema=1,subject='alice',tenant='acme',vrf='BLUE',
                                              clients={'operational':client}))
        engine=standalone(save(folder/'profile.json',doc),'alice')
        try:
            item=engine.request(query)
        except Denied as error:
            pytest.fail(f'{error}, synthetic command log {commands}')
        assert engine.request(query)==item and engine.stats['confirmed_commands']==1
        assert item['quality']=='complete' and commands==[command]
        if platform=='iosxe':
            assert item['fact']['paths'][0]['next_hop']=='198.51.100.1'
        elif cap=='policy.binding':
            assert item['fact']['acl']=='USERS'
        else:
            assert item['fact']['decision']=='permit' and item['fact']['effective']
