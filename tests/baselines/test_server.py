import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from mcp.client.client import Client
from mcp.client.stdio import stdio_client, StdioServerParameters

from samples import EDGE
from service_samples import data, version, ANSWERS, QUESTION

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/'mcp-servers/baseline-mcp/server.py'


def test_registered_stdio_read_only_workflow(tmp_path):
    folder=tmp_path.resolve()
    file=folder/'approved.json'
    file.write_text(json.dumps({'tenant':'blue','resources':[EDGE],'versions':[version()],
                                'evidence':[data(observed_ms=int(time.time()*1000)-10)]}))
    file.chmod(0o600)
    original=file.read_bytes()
    record=folder/'runtimes/records/baseline'
    record.parent.mkdir(parents=True)
    record.write_text(sys.executable)
    registration=json.loads((ROOT/'config/openclaw.json').read_text())['mcpServers']['baseline-mcp']
    command=registration['args'].copy()
    command[1]=str(ROOT/command[1])

    async def exercise():
        env={'PATH':os.environ['PATH'],'NETCLAW_BASELINE_SNAPSHOT':str(file),'PYTHON_DOTENV_DISABLED':'1'}
        env.update(NETCLAW_RUNTIME_ROOT=str(folder/'runtimes'),NETCLAW_RUNTIME_ENV=str(folder/'empty.env'))
        params=StdioServerParameters(command=sys.executable,args=command,env=env,cwd=folder)
        with tempfile.TemporaryFile(mode='w+') as log:
            async with Client(stdio_client(params,errlog=log),read_timeout_seconds=30) as client:
                tools=await client.list_tools()
                names={tool.name for tool in tools.tools}
                assert names=={'baseline_catalog','baseline_draft','baseline_resolve','baseline_prepare',
                               'baseline_validate','baseline_assess','baseline_discover'}
                for tool in tools.tools:
                    assert not {'tenant','path','actor','grant','approval','command','workflow'} & set(tool.input_schema['properties'])
                async def call(tool_id,**params):
                    answer=await client.call_tool('baseline_'+tool_id, params)
                    assert not answer.is_error
                    row=json.loads(''.join(v.text for v in answer.content if v.type=='text'))
                    assert 'raw' not in row and str(file) not in str(row)
                    assert row['authority']=='offline_preview'
                    return row
                catalog=await call('catalog')
                assert catalog['result']['resources']==['edge'] and 'ACME' not in json.dumps(catalog)
                draft=await call('draft',name='policy',request='Require SSH version 2')
                assert draft['result']['state']=='draft'
                suggestion=dict(model='agent',items=[{'line':18,'requirement':'Require SSH version 2'}])
                ai=await call('draft',name='policy',request='guide',suggestions=suggestion)
                assert ai['result']['origin_kind']=='model' and ai['result']['state']=='draft'
                assert ai['result']['sources']['rule-1']['line']==18
                denied=await call('draft',name='policy',request='guide',suggestions=dict(suggestion,approved=True))
                assert denied['outcome']=='refused' and file.read_bytes()==original
                resolved=await call('resolve',resource='edge')
                assert len(resolved['result']['rules'])==2
                ready=await call('prepare',request=QUESTION,answers=ANSWERS,targets=['edge'])
                assert ready['result']['validated'] and not ready['result']['authorized']
                ordinary=await call('prepare',request='Set SSH version 1',answers={},targets=['edge'])
                assert ordinary['result']['state']=='blocked' and not ordinary['result']['authorized']
                assert ordinary['result']['proposed']=={'ssh.version':1}
                validated=await call('validate',resource='edge',changes={'ssh.version':1})
                assert not validated['result']['satisfied']
                assessment=await call('assess',targets=['edge'])
                assert assessment['result']['coverage']['total']==1
                discovery=await call('discover',name='org',targets=['edge'])
                assert discovery['result']['state']=='draft'
                assert (await call('assess',targets=['other']))['outcome']=='refused'
                assert file.read_bytes()==original
                file.chmod(0o644)
                assert (await call('catalog'))['outcome']=='refused'
            env['N2N_PROTECTED_OPERATIONS']='1'
            protected=StdioServerParameters(command=sys.executable,args=command,env=env,cwd=folder)
            async with Client(stdio_client(protected,errlog=log),read_timeout_seconds=30) as client:
                assert (await call('catalog'))['code']=='protected_route_required'
    asyncio.run(exercise())


def test_protected_process_cannot_fall_back(tmp_path):
    import importlib.util
    spec=importlib.util.spec_from_file_location('offline_server_288',SCRIPT)
    server=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    assert server.preview('catalog',{},env={'N2N_PROTECTED_OPERATIONS':'1'})['code']=='protected_route_required'
    assert server.preview('catalog',{},env={})['code']=='snapshot_required'
    assert server.preview('execute',{},env={})['outcome']=='refused'
