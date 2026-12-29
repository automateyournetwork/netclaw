"""Protocol/lifecycle and migration acceptance; no appliance required."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import pytest

ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
bridge=load('pyats_bridge','scripts/pyats-stdio.py')
migration=load('pyats_migration','scripts/migrations/migrate-pyats-http.py')

@pytest.fixture
def rpc_server():
    seen=[]
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            message=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            seen.append((message,dict(self.headers)))
            if 'id' not in message:
                self.send_response(202);self.end_headers();return
            data=json.dumps({'jsonrpc':'2.0','id':message['id'],'result':{'echo':message['params']}}).encode()
            self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        def log_message(self,*args):pass
    server=HTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever);thread.start()
    yield f'http://127.0.0.1:{server.server_port}/mcp',seen
    server.shutdown();server.server_close();thread.join()

def test_rpc_forwarding_bypasses_proxy_and_preserves_schema(rpc_server,monkeypatch):
    url,seen=rpc_server
    monkeypatch.setenv('http_proxy','http://127.0.0.1:1');monkeypatch.setenv('no_proxy','')
    message={'jsonrpc':'2.0','id':7,'method':'tools/call','params':{'name':'pyats_pcall_show_command','arguments':{'device_names':['R1'],'command':'show version'}}}
    token = 'c' * 64
    assert bridge.forward(url,message,2,token)['result']['echo']==message['params']
    assert seen[0][0]==message
    assert bridge.forward(url,{'jsonrpc':'2.0','method':'notifications/initialized'},2,token) is None
    assert all(headers['Authorization'] == 'Bearer ' + token for _, headers in seen)


@pytest.mark.parametrize('session_token', [None, '', ' ', 'short-token'])
def test_managed_server_requires_its_own_session_token_before_loading_upstream(tmp_path, session_token):
    upstream = tmp_path / 'upstream.py'
    upstream.write_text('raise SystemExit("upstream imported")\n')
    env = dict(os.environ, PYATS_MCP_HTTP_HOST='0.0.0.0', PYATS_MCP_HTTP_TOKEN='unrelated')
    env.pop('NETCLAW_PYATS_HTTP_TOKEN', None)
    if session_token is not None:
        env['NETCLAW_PYATS_HTTP_TOKEN'] = session_token
    result = subprocess.run([sys.executable, str(ROOT/'scripts/pyats-managed.py'), '--upstream', str(upstream)],
                            env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert 'session bearer' in result.stderr
    assert 'upstream imported' not in result.stderr

def test_owned_process_cleanup():
    proc=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],start_new_session=True)
    bridge.stop_process(proc)
    assert proc.poll() is not None

def fixture_runtime(tmp_path):
    root=tmp_path/'repo';venv=tmp_path/'venv'
    for p in (root/'scripts/pyats-stdio.py',root/'mcp-servers/pyATS_MCP/pyats_mcp_server.py',venv/'bin/python'):
        p.parent.mkdir(parents=True,exist_ok=True);p.touch()
    path=tmp_path/'.env';original=b'OTHER=secret-placeholder\nPYATS_TESTBED_PATH=/private/testbed.yaml\nPYATS_MCP_SCRIPT=/old/server.py\n'
    path.write_bytes(original)
    return root,venv,path,original

def test_migration_preview_apply_idempotence_restore(tmp_path):
    root,venv,path,original=fixture_runtime(tmp_path)
    migration.migrate(path,root,venv);assert path.read_bytes()==original
    migration.migrate(path,root,venv,apply=True)
    changed=path.read_bytes();assert b'OTHER=secret-placeholder' in changed and b'PYATS_TESTBED_PATH=/private/testbed.yaml' in changed
    assert path.stat().st_mode & 0o777==0o600
    assert path.with_name('.env.pre-pyats-http').read_bytes()==original
    migration.migrate(path,root,venv,apply=True);assert path.read_bytes()==changed
    migration.migrate(path,root,venv,restore=True);assert path.read_bytes()==changed
    migration.migrate(path,root,venv,restore=True,apply=True);assert path.read_bytes()==original

def test_migration_refuses_symlinks_missing_runtime_and_existing_backup(tmp_path):
    root,venv,path,original=fixture_runtime(tmp_path)
    (venv/'bin/python').unlink()
    with pytest.raises(ValueError):migration.migrate(path,root,venv,apply=True)
    assert path.read_bytes()==original
    (venv/'bin/python').touch();backup=path.with_name('.env.pre-pyats-http');backup.write_text('older')
    with pytest.raises(FileExistsError):migration.migrate(path,root,venv,apply=True)
    assert path.read_bytes()==original
    backup.unlink();backup.symlink_to(path)
    with pytest.raises(ValueError):migration.migrate(path,root,venv,apply=True)

def test_managed_adoption_preserves_legacy_recovery_point(tmp_path):
    root,venv,path,original=fixture_runtime(tmp_path)
    migration.migrate(path,root,venv,apply=True)
    legacy_state=path.read_bytes()
    managed=venv/'upstream/pyats_mcp_server.py'
    managed.parent.mkdir();managed.touch()
    migration.migrate(path,root,venv,apply=True,upstream=managed)
    assert path.with_name('.env.pre-pyats-http').read_bytes()==original
    assert path.with_name('.env.pre-pyats-managed').read_bytes()==legacy_state
    migration.migrate(path,root,venv,apply=True,upstream=managed)
    migration.migrate(path,root,venv,apply=True,restore=True,upstream=managed)
    assert path.read_bytes()==legacy_state

def test_mcp_client_does_not_deadlock_on_chatty_server(tmp_path):
    server=tmp_path/'server.py'
    server.write_text('''import sys,json
sys.stderr.write("x"*200000);sys.stderr.flush()
for line in sys.stdin:
 m=json.loads(line)
 if 'id' in m:print(json.dumps({'jsonrpc':'2.0','id':m['id'],'result':{'content':[]}}),flush=True)
''')
    result=subprocess.run([sys.executable,str(ROOT/'scripts/mcp-call.py'),f'{sys.executable} {server}','test'],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)=={'content':[]}

@pytest.mark.parametrize('method,params', [
    ('tools/call', {'name':'pyats_run_show_command','arguments':{'device_name':'fixture','command':'show version'}}),
    ('tasks/get', {'taskId':'task-fixture'}),
    ('tasks/cancel', {'taskId':'task-fixture'}),
    ('tasks/update', {'taskId':'task-fixture','inputResponses':{}}),
])
def test_modern_task_metadata_and_routing_survive_stdio_bridge(rpc_server,method,params):
    url,seen=rpc_server
    params={**params,'_meta':{'io.modelcontextprotocol/protocolVersion':'2026-07-28',
            'io.modelcontextprotocol/clientCapabilities':{'extensions':{'io.modelcontextprotocol/tasks':{}}}}}
    message={'jsonrpc':'2.0','id':8,'method':method,'params':params}
    bridge.forward(url,message,2,'c' * 64)
    received,headers=seen[-1];headers={k.lower():v for k,v in headers.items()}
    assert received==message
    assert headers['mcp-protocol-version']=='2026-07-28'
    assert headers['mcp-method']==method
    assert headers['mcp-name']==params.get('taskId',params.get('name'))


def test_bridge_rejects_header_injection(rpc_server):
    url,seen=rpc_server
    with pytest.raises(ValueError,match='protocol'):
        bridge.forward(url,{'method':'tasks/get','params':{'_meta':{'io.modelcontextprotocol/protocolVersion':'2026-07-28\r\nX-Test: bad'}}},2,'c' * 64)
    assert not seen



def test_bounded_relay_routes_by_id_and_suppresses_notification_replies(monkeypatch):
    import io
    slow=threading.Event()
    entered=threading.Event()
    seen=[]
    def invoke(url,msg,timeout,token,**kwargs):
        seen.append((msg,kwargs))
        if msg.get("id")==1:
            entered.set()
            assert slow.wait(2)
        elif msg.get("id")==2:
            assert entered.wait(1)
        return {"jsonrpc":"2.0","id":msg.get("id"),"result":{}}
    messages=[
        {"jsonrpc":"2.0","method":"notifications/initialized"},
        *[{"jsonrpc":"2.0","method":"tools/call","id":i,"params":{"name":"pyats_run_show_command"}} for i in (1,2)]]
    class Responses(io.StringIO):
        def write(self,s):
            if '"id": 2' in s:
                slow.set()
            return super().write(s)
    out=Responses()
    monkeypatch.setattr(bridge,'forward',invoke)
    monkeypatch.setattr(sys,'stdin',io.StringIO(''.join(json.dumps(x)+'\n' for x in messages)))
    monkeypatch.setattr(sys,'stdout',out)
    monkeypatch.setenv("PYATS_MCP_MAX_PARALLEL","2")
    checks=[]
    bridge.relay("http://localhost",5,"token",lambda:checks.append(1))
    results=[json.loads(s) for s in out.getvalue().splitlines()]
    assert [r["id"] for r in results]==[2,1]
    assert all("result" in r for r in results)
    assert len(checks)==3


def test_relay_denies_mismatch_duplicate_and_expired(monkeypatch):
    import io
    released=threading.Event()
    started=threading.Event()
    seen=[]
    def forward(url,msg,timeout,token,**kwargs):
        seen.append(msg["id"])
        if msg["id"]==1:
            started.set()
            assert released.wait(2)
        return {"jsonrpc":"2.0","id":True,"result":{"sensitive":"must stay private"}}
    def check():
        if seen:
            released.set()
            raise ValueError("private binding")
    lines=''.join(json.dumps({"jsonrpc":"2.0","id":i,"method":"tools/call",
                              "params":{"name":"pyats_run_show_command"}})+'\n' for i in (1,1,2))
    out=io.StringIO()
    monkeypatch.setattr(bridge,"forward",forward)
    def requests():
        for index, line in enumerate(lines.splitlines(True)):
            if index:
                assert started.wait(1)
            yield line
    monkeypatch.setattr(sys,"stdin",requests())
    monkeypatch.setattr(sys,"stdout",out)
    monkeypatch.setenv("PYATS_MCP_MAX_PARALLEL","2")
    bridge.relay("http://localhost",5,"token",check)
    results=[json.loads(s) for s in out.getvalue().splitlines()]
    assert len(results)==3 and all("error" in r for r in results)
    assert "private" not in out.getvalue()
    assert seen.count(1)==1


def test_binding_covers_budget_and_reuse_settings(tmp_path):
    env={"NETCLAW_CHANGE_ROOT":str(tmp_path)}
    original=bridge.binding(env,Path(sys.executable),Path(__file__))
    for key in ("MAX_CLI","MAX_DEVICES","MAX_PARALLEL","REQUEST_SCOPE","BUDGET_DB",
                "CALL_TIMEOUT","CONN_CACHE_TTL","TESTBED_LAZY","RESULT_MODE"):
        assert bridge.binding({**env,"PYATS_MCP_"+key:"1"},Path(sys.executable),Path(__file__))!=original
