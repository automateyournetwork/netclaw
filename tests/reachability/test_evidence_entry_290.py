"""Same supported CLI and MCP surfaces. No caller-selected collection source in the MCP schema."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from reachability.evidence_import import archived_read
from reachability.evidence_contract import demand, ObservationError
from test_reachability_mcp_262 import server
from test_broker_290 import FLOW,settings,bind
from test_adaptive_290 import site
from test_evidence_runtime_290 import configured,save

TOOLS=Path(server.__file__).parent
WORDS='from 192.0.2.12 to 203.0.113.51 tcp 443 tenant acme vrf BLUE'


def replay(tmp_path):
    doc=site()
    stamp=time.time_ns()//1000000
    doc['expires_ms']=stamp+600000
    for row in doc['archive']:
        row['observed_ms']=stamp
    folder=tmp_path.resolve()
    folder.chmod(0o700)
    return save(folder/'authorized.json',doc)


def test_same_replay_from_cli_and_mcp(tmp_path,monkeypatch):
    path=replay(tmp_path)
    monkeypatch.setenv('REACHABILITY_EVIDENCE_PROFILE',str(path))
    monkeypatch.setenv('REACHABILITY_REQUESTER','alice')
    monkeypatch.setenv('REACHABILITY_BIGIP','must-never-connect')
    monkeypatch.setenv('REACHABILITY_SNAPSHOT','never-read')
    assert server.sources()=={'evidence_profile':True}
    out=server.analyze_flow(request=WORDS,visual='html')
    assert out['result']['verdict']=='ALLOWED' and out['result']['budget']['commands']==0
    assert 'Evidence' in out['visual']['content'] and not out['memory_facts'] and str(path) not in str(out)
    base=[sys.executable,str(TOOLS/'analyze.py'),'--output','json',WORDS]
    env={k:v for k,v in os.environ.items() if k not in ('REACHABILITY_SOURCE_PROFILES',)}
    cli=subprocess.run(base,capture_output=True,env=env,check=True)
    assert json.loads(cli.stdout)['targeting']==out['result']['targeting']
    for tail in (['--testbed','ignored'],['--active-authorization','no'],['--remembered','missing']):
        denied=subprocess.run(base+tail,capture_output=True,env=env)
        assert denied.returncode==2 and json.loads(denied.stdout)['outcome']=='collection_refused'
    for opts in (dict(active_authorization='not-applicable'),dict(remembered=[]),dict(source_device='fw')):
        assert server.analyze_flow(request=WORDS,**opts)['outcome']=='collection_refused'
    assert server.analyze_flow(request=WORDS.replace('443',''))['outcome']=='clarification'
    assert server.analyze_flow(request=WORDS.replace('acme','foreign'),tenant='acme')['outcome']=='invalid_request'
    assert server.analyze_flow(request=WORDS,port=22)['outcome']=='invalid_request'
    monkeypatch.setenv('REACHABILITY_REQUESTER','mallory')
    assert server.analyze_flow(request=WORDS)['outcome']=='collection_refused'
    monkeypatch.setenv('REACHABILITY_EVIDENCE_PROFILE',str(path)+'-missing')
    assert server.analyze_flow(request=WORDS)['outcome']=='collection_refused'


def test_actual_client_to_reachability_to_provider(tmp_path):
    from mcp.client import Client
    from mcp.client.stdio import StdioServerParameters,stdio_client
    doc,p,registry,c=configured(tmp_path)
    async def run():
        params=StdioServerParameters(command=sys.executable,args=[str(TOOLS/'server.py')],
            env=dict(REACHABILITY_REQUESTER='alice',REACHABILITY_EVIDENCE_PROFILE=str(p)))
        with open(os.devnull,'w') as errors:
            async with Client(stdio_client(params,errlog=errors),read_timeout_seconds=30) as client:
                listing=await client.list_tools()
                analyze=next(t for t in listing.tools if t.name=='reachability_analyze')
                assert 'evidence_profile' not in analyze.input_schema['properties']
                response=await client.call_tool('reachability_analyze',{'request':WORDS})
                return response.structured_content
    data=asyncio.run(run())
    assert data['outcome']=='result' and data['result']['verdict']=='INDETERMINATE'
    assert data['result']['targeting']['accounting']['confirmed_commands']==2
    assert data['result']['budget']['device_queries']==1 and str(p) not in str(data)


def test_operator_import_same_capture_only_and_timestamp_never_refreshed():
    doc=settings()
    bind(doc,adapter='pyats',tool='pyats_run_show_command')
    q=demand(doc,'edge','route.lookup',FLOW)
    cmd='show ip route vrf BLUE 203.0.113.51'
    raw=('Routing Table: BLUE\nRouting entry for 203.0.113.51/32\n'
         '  Known via "static", distance 1, metric 0\n  Routing Descriptor Blocks:\n'
         '  * 198.51.100.1, via Port-channel1.500\n'
         '      Route metric is 0, traffic share count is 1\n')
    parsed={'routing_table':'BLUE','entry':{'203.0.113.51/32':{
        'ip':'203.0.113.51','mask':'32','known_via':'static','distance':'1','metric':'0',
        'paths':{'0':{'metric':'0','share_count':'1'}}}}}
    ctx=dict(device='edge',capture_id='ios1',command=cmd)
    env=dict(integration='operational',tool='pyats_run_show_command',capture='ios1',observed_ms=1,query=q,
             record=dict(ctx,parsed=True,status='completed',output=parsed),
             raw=dict(ctx,output=raw),parser_version='25.2')
    item=archived_read(doc,q,env,now_ms=1000)
    assert item['fact']['reconciliation']=='recovered' and item['observed_ms']==1
    assert 'Routing Table' not in str(item)
    for changed in [dict(env,raw=dict(env['raw'],capture_id='different')),dict(env,query=dict(q,vrf='x')),
                    dict(env,record=dict(env['record'],command='show version')),dict(env,observed_ms=1001)]:
        with pytest.raises(ObservationError):
            archived_read(doc,q,changed,now_ms=1000)


def test_all_original_criteria_and_actual_test_references():
    import re
    root=TOOLS.parents[1]
    source=(root/'docs/REACHABILITY.md').read_text()
    mapped=(root/'specs/290-authorized-evidence/criteria.md').read_text()
    official=re.findall(r'^\| (AC\d\d) \| (.*?) \|',source,re.M)
    local=re.findall(r'^\| (AC\d\d) \| (.*?) \| (.*) \|$',mapped,re.M)
    assert [k for k,_,_ in local]==[f'AC{n:02d}' for n in range(1,83)]
    assert [(k,text) for k,text,_ in local]==official
    for _,_,description in local:
        refs=re.findall(r'\(\.\./\.\./(tests/[\w/]+\.py)\)',description)
        assert refs and all((root/p).is_file() and 'def test_' in (root/p).read_text() for p in refs)


def test_administrative_check_never_calls_a_provider(tmp_path):
    doc,p,registry,c=configured(tmp_path)
    utility=TOOLS.parents[1]/'scripts/reachability-profile.py'
    def invoke():
        return subprocess.run([sys.executable,str(utility),'--check',str(p)],capture_output=True,text=True)
    report=invoke()
    assert report.returncode==0 and json.loads(report.stdout)['tool_calls']==0
    assert str(p) not in report.stdout and 'alice' not in report.stdout and not (p.parent/'evidence-journal.db').exists()
    registry['clients']['memory']['sha256']='0'*64
    save(c,registry)
    assert invoke().returncode==2


def test_cli_revoked_during_projection_is_withheld(tmp_path, monkeypatch, capsys):
    from reachability import adaptive
    path=replay(tmp_path)
    original=adaptive.project

    def revoke(result):
        answer=original(result)
        path.chmod(0o644)
        return answer

    monkeypatch.setattr(adaptive,'project',revoke)
    code=server.cli.main(['--evidence-profile',str(path),'--requester','alice','--output','json',WORDS])
    assert code==2
    channel=capsys.readouterr()
    assert not channel.err and json.loads(channel.out)=={
        'outcome':'collection_refused','reason':'evidence_profile_refused'}


def test_guide_replay_is_offline_and_has_an_explicit_gap(tmp_path):
    tool=TOOLS.parents[1]/'scripts/reachability-profile.py'
    folder=tmp_path.resolve()
    folder.chmod(0o700)
    sample=subprocess.run([sys.executable,str(tool),'--example-replay'],capture_output=True,check=True)
    doc=json.loads(sample.stdout)
    path=save(folder/'example.json',doc)
    check=subprocess.run([sys.executable,str(tool),'--check',str(path)],capture_output=True,check=True)
    assert json.loads(check.stdout)['stale']==0
    report=subprocess.run([sys.executable,str(TOOLS/'analyze.py'),'--evidence-profile',str(path),
                           '--requester','example','--output','json',
                           'from 192.0.2.12 to 203.0.113.51 tcp 443'],capture_output=True,check=True)
    answer=json.loads(report.stdout)
    assert answer['verdict']=='INDETERMINATE' and len(answer['evidence'])==1
    assert answer['budget']['commands']==answer['budget']['tool_calls']==0
    assert answer['targeting']['facts'][0]['classification']=='simulation'
    assert not answer['root_causes']
