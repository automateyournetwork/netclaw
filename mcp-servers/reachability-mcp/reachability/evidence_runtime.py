"""Private installation bindings for authorized evidence reads. No provider is discovered by probing."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import stat
import sys
import time
from urllib.parse import urlsplit

from .evidence_adapters import asa_command, check, ios_route
from .evidence_broker import Broker, Denied, Journal, Receipt, require
from . import evidence_contract as flow_contract
from .evidence_contract import digest, encode, fields, label, number
from .route_evidence import parse_command

MAX_REPLY = 65536
ROOT = Path(__file__).resolve().parents[3]
HEX = re.compile(r'[0-9a-f]{64}')
ENV = re.compile(r'[A-Z][A-Z0-9_]{0,79}')


def unique(pairs):
    value = dict(pairs)
    check(len(pairs)==len(value), 'duplicate_key')
    return value


def parse(text, limit=MAX_REPLY):
    check(isinstance(text, (bytes,str)) and 0<len(text)<=limit)
    result = json.loads(text,object_pairs_hook=unique)
    check(isinstance(result,dict) and len(encode(result))<=limit)
    return result


def private(path, limit=4194304):
    p = Path(path)
    info = p.parent.stat()
    check(p.is_absolute() and p.parent.resolve()==p.parent and info.st_uid==os.getuid()
          and not info.st_mode & 0o077, 'private_directory_required')
    fd = os.open(p,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as stream:
        state = os.fstat(fd)
        check(stat.S_ISREG(state.st_mode) and state.st_uid==os.getuid() and state.st_nlink==1
              and not state.st_mode & 0o077 and 0<state.st_size<=limit, 'private_file_required')
        data = stream.read(limit+1)
        check(len(data)==state.st_size and os.fstat(fd).st_mtime_ns==state.st_mtime_ns)
        return data


def read_profile(path, *, contract=flow_contract):
    try:
        return contract.profile(parse(private(path),4194304))
    except Exception:
        raise Denied('invalid_evidence_profile') from None


def _env(names):
    check(isinstance(names,list) and len(names)<=32)
    out = dict(PATH='/usr/bin:/bin', PYTHON_DOTENV_DISABLED='1', PYTHONNOUSERSITE='1')
    for name in names:
        check(isinstance(name,str) and ENV.fullmatch(name) and name not in out
              and not name.startswith(('LD_', 'DYLD_', 'PYTHON','NETCLAW_', 'PYATS_', 'REACHABILITY_'))
              and name not in ('HOME','BASH_ENV','ENV','SHELL','VIRTUAL_ENV','HTTP_PROXY','HTTPS_PROXY',
                               'ALL_PROXY','NO_PROXY','SSL_CERT_FILE','SSL_CERT_DIR'))
        out[name] = os.environ[name]
    return out


def _absolute(value):
    p = Path(value)
    check(p.is_absolute() and p.is_file() and not p.stat().st_mode & 0o022)
    return p


def credential_environment(client, testbed):
    """Restrict managed credentials to pinned testbed references and installer names."""
    names=client.get('credential_environment',[])
    check(isinstance(names,list) and len(names)<=3)
    selected={}
    for name in names:
        check(name in ('NETCLAW_USERNAME','NETCLAW_PASSWORD','NETCLAW_ENABLE_PASSWORD')
              and name not in selected and ('%ENV{'+name+'}').encode() in testbed
              and os.environ.get(name),'invalid_credential_reference')
        selected[name]=os.environ[name]
    return selected


def validate_client(c):
    transport = c.get('transport')
    if transport == 'stdio':
        fields(c,'transport python script sha256 environment')
        _absolute(c['python'])
        script = _absolute(c['script'])
        check(isinstance(c['sha256'],str) and HEX.fullmatch(c['sha256'])
              and hashlib.sha256(script.read_bytes()).hexdigest()==c['sha256'])
        _env(c['environment'])
    elif transport == 'https':
        fields(c,'transport url', 'ca token')
        url = c['url']
        check(isinstance(url,str) and re.fullmatch(r'https://[a-zA-Z0-9_.:-]+/[a-zA-Z0-9_./-]{1,160}',url)
              and '..' not in url)
        parsed = urlsplit(url)
        check(parsed.hostname and parsed.port!=0 and not parsed.username and not parsed.password)
        if 'ca' in c:
            private(c['ca'],1048576)
        if 'token' in c:
            check(re.fullmatch(rb'[!-~]{1,8192}',private(c['token'],8193).rstrip(b'\n')))
    else:
        check(transport=='managed-pyats')
        fields(c,'transport venv testbed sha256 known_hosts_sha256','credential_environment')
        venv = Path(c['venv']).resolve(strict=True)
        check(Path(c['venv']).is_absolute())
        _absolute(venv/'bin/python')
        check(parse(private(venv/'.netclaw-pyats-generation')) ==
              {'revision':'35c2fbbe58835133cc71aa203d1ffc25b71e544e'})
        testbed=private(c['testbed'])
        check(hashlib.sha256(testbed).hexdigest()==c['sha256'])
        credential_environment(c,testbed)
        check(isinstance(c['known_hosts_sha256'],str) and HEX.fullmatch(c['known_hosts_sha256']))


def memory_arguments(subject, q):
    prefix = 'baseline:' if q.get('direction')=='resource' else 'reachability:'
    return {'entity':prefix+digest([subject,q]), 'key':q['capability']}


def pyats_arguments(q, platform, seconds):
    cap = q['capability']
    if platform=='iosxe':
        check(cap=='route.lookup')
        address = q['flow']['destination' if q['direction']=='forward' else 'source']
        command = 'show ip route' + ('' if q['vrf']=='default' else ' vrf '+q['vrf']) + ' ' + address
        check(parse_command(command) == (q['vrf'],address))
        mode = 'route_evidence'
    else:
        check(platform=='asa' and cap in ('route.lookup','policy.binding','policy.acl'))
        check(cap=='route.lookup' or q['direction']=='forward')
        command = asa_command(cap,q['flow'],q['direction'],q['selectors'])
        mode = 'asa_evidence'
    check(seconds>=1)
    return {'device_name':q['resource'], 'command':command,'output_mode':mode,
            'timeout':min(int(seconds),30), 'retries':1}


def arguments(doc,b,q,seconds):
    if b['adapter']=='memory':
        return memory_arguments(doc['subject'],q)
    if b['adapter']=='pyats':
        return pyats_arguments(q,doc['resources'][q['resource']]['platform'],seconds)
    check(b['adapter']=='fact')
    return {'query':q,'max_commands':b['commands'],'max_tools':b['tools']}


def _response(result):
    check(result.is_error is False and len(result.content)<=1)
    data = result.structured_content
    if data is not None:
        check(isinstance(data,dict) and len(encode(data))<=MAX_REPLY)
        if set(data)=={'result'} and isinstance(data['result'],str):
            data=parse(data['result'])
    if result.content:
        part=result.content[0]
        check(part.type=='text')
        text=parse(part.text)
        check(data is None or encode(text)==encode(data),'ambiguous_tool_result')
        data=text
    check(data is not None)
    return data


def receipt(doc,b,q,args,data,now,*,contract=flow_contract):
    cap = q['capability']
    common = dict(query=q,integration=b['integration'],tool=b['tool'])
    if b['adapter']=='fact':
        fields(data,'item commands tools')
        item = data['item']
        count,tools = number(data['commands'],0,b['commands']), number(data['tools'],1,b['tools'])
    elif b['adapter']=='memory':
        fields(data,'success data')
        body = data['data']
        fields(body,'entity facts count')
        check(data['success'] is True and body['entity']==args['entity'] and isinstance(body['facts'],list)
              and len(body['facts'])==number(body['count'],0,1))
        if not body['facts']:
            item = dict(common, observed_ms=now,classification='historical',quality='unavailable',fact={},
                        capture='absent-'+digest([q,now]))
        else:
            row = body['facts'][0]
            fields(row,'id key value metadata valid_from')
            check(row['key']==cap)
            value=parse(row['value'],8192)
            fields(value,'observed_ms fact')
            item=dict(common, observed_ms=value['observed_ms'],classification='historical',quality='partial',
                      fact=value['fact'],capture='memory-'+digest([args,row['id'],value]))
        count,tools=0,1
    else:
        check(b['adapter']=='pyats' and data['status']=='completed' and data['device']==q['resource']
              and data['command']==args['command'] and number(data['attempts_made'],1,1)==1)
        cost = data['budget']
        for key,n in (('cli_used',1),('devices_used',1),('cli_reserved',0),('init_cli',0)):
            number(cost[key],n,n)
        if args['output_mode']=='route_evidence':
            target = q['flow']['destination' if q['direction']=='forward' else 'source']
            fact = ios_route(data, tenant=q['tenant'],device=q['resource'],vrf=q['vrf'],
                             address=target,now_ms=now,max_age_ms=doc['limits']['age_ms'])
            evidence = data['evidence']
            fact['reconciliation']='recovered' if evidence['quality']=='recovered' else 'corroborated'
            ctx = evidence['context']
            item = dict(common, observed_ms=ctx['observed_ms'], capture=ctx['invocation'],
                        classification='operational',quality='complete',fact=fact)
        else:
            check(data['scope']==digest(q))
            quality = 'partial' if cap=='policy.acl' and not data['fact']['effective'] else 'complete'
            item = dict(common,observed_ms=data['observed_ms'],capture=data['capture'],
                        classification='operational',quality=quality,fact=data['fact'])
        count,tools=1,1
    return Receipt(contract.observation(item,b,q,now,doc['limits']['age_ms']),count,tools)


async def _call(streams,b,args,seconds,recheck):
    from mcp.client import ClientSession
    async with ClientSession(*streams,read_timeout_seconds=seconds) as session:
        await session.initialize()
        listing = await session.list_tools()
        selected = [tool for tool in listing.tools if tool.name==b['tool']]
        check(listing.next_cursor is None and len(selected)==1)
        tool=selected[0]
        schema=tool.input_schema
        check(schema['type']=='object' and set(schema['properties'])==set(args)
              and set(schema.get('required',[]))<=args.keys())
        annotations=tool.annotations
        if b['adapter']!='memory':
            check(annotations and annotations.read_only_hint is True
                  and annotations.destructive_hint is not True)
        elif annotations:
            check(annotations.read_only_hint is not False and annotations.destructive_hint is not True)
        if b['adapter']=='fact':
            check(set(schema['required'])==set(args))
            for key in args:
                check(schema['properties'][key]['type']==('object' if key=='query' else 'integer'))
        require(recheck() is True,'evidence_denied')
        return _response(await session.call_tool(b['tool'],args,read_timeout_seconds=seconds))


async def _client(c,b,q,args,seconds,recheck,directory):
    validate_client(c)
    if c['transport']=='https':
        import httpx2
        from mcp.client.streamable_http import streamable_http_client
        ca = private(c['ca'],1048576).decode('ascii') if 'ca' in c else None
        ctx = ssl.create_default_context(cadata=ca)
        headers = {}
        if 'token' in c:
            headers['Authorization'] = 'Bearer '+private(c['token'],8193).decode('ascii').rstrip('\n')
        async def bounded(response):
            check(not response.is_redirect and int(response.headers.get('content-length',0))<=1048576)
        async with httpx2.AsyncClient(verify=ctx,trust_env=False,follow_redirects=False,
                                     event_hooks={'response':[bounded]},timeout=seconds,headers=headers) as http:
            async with streamable_http_client(c['url'],http_client=http,max_sse_event_size=1048576) as streams:
                return await _call(streams,b,args,seconds,recheck)
    from mcp.client.stdio import StdioServerParameters,stdio_client
    if c['transport']=='managed-pyats':
        python,script = sys.executable,ROOT/'scripts/pyats-stdio.py'
        env = dict(_env([]),PYATS_VENV=str(Path(c['venv']).resolve(strict=True)),PYATS_TESTBED_PATH=c['testbed'],
                   NETCLAW_TESTBED_MODE='static',PYATS_MCP_MAX_CLI='1',PYATS_MCP_MAX_DEVICES='1',
                   PYATS_MCP_MAX_PARALLEL='1',PYATS_MCP_CALL_TIMEOUT=str(min(300,seconds)),
                   PYATS_MCP_CONN_CACHE_TTL='0',PYATS_MCP_RESULT_MODE='structured',MCP_CALL_TIMEOUT=str(seconds),
                   NETCLAW_EVIDENCE_BINDING=encode(dict(query=q,args=args,known_hosts=c['known_hosts_sha256'],
                                                       testbed=c['sha256'])).decode(),
                   PYATS_MCP_ARTIFACTS_DIR=str(directory/'pyats-artifacts'))
        bed=private(c['testbed'])
        check(hashlib.sha256(bed).hexdigest()==c['sha256'])
        env.update(credential_environment(c,bed))
    else:
        python,script,env = c['python'],c['script'],_env(c['environment'])
    params=StdioServerParameters(command=python,args=['-E','-s','-B',str(script)],env=env,cwd=str(directory))
    with open(os.devnull,'w') as errors:
        async with stdio_client(params,errlog=errors) as streams:
            return await _call(streams,b,args,seconds,recheck)


class Dispatcher:
    """Bindings are owner configuration. No executable or endpoint comes from a demand."""

    def __init__(self,doc,directory,*,contract=flow_contract):
        self.contract = contract
        self.doc = doc
        self.directory=Path(directory)
        self.path = self.directory/(doc['id']+'.clients.json')
        self.clients = parse(private(self.path,262144),262144)
        self.rev = digest(self.clients)
        fields(self.clients,'schema subject tenant vrf clients')
        number(self.clients['schema'],1,1)
        check(all(doc[k]==self.clients[k] for k in ('subject','tenant','vrf')))
        entries=self.clients['clients']
        check(isinstance(entries,dict) and 0<len(entries)<=256)
        for name in entries:
            label(name)

    def current(self):
        return digest(parse(private(self.path,262144),262144))==self.rev

    def dispatch(self,b,q,seconds,recheck):
        check(self.contract.check_demand(self.doc,q)==q and b in self.doc['bindings'] and b['resource']==q['resource']
              and b['capability']==q['capability'] and self.doc['mode']=='adaptive' and self.current())
        c = self.clients['clients'][b['integration']]
        check((c['transport']=='managed-pyats')==(b['adapter']=='pyats'))
        args=arguments(self.doc,b,q,seconds)
        def current():
            return self.current() and recheck() is True
        data = asyncio.run(asyncio.wait_for(_client(c,b,q,args,seconds,current,self.directory),timeout=seconds))
        return receipt(self.doc,b,q,args,data,time.time_ns()//1000000,contract=self.contract)


def standalone(path,subject,*,budget=None,contract=flow_contract):
    path=Path(path)
    doc=read_profile(path,contract=contract)
    require(doc['subject']==subject and not any('member' in b for b in doc['bindings']), 'profile_denied')
    revision=digest(doc)
    provider=None
    journal=None
    if doc['mode']=='adaptive':
        provider=Dispatcher(doc,path.parent,contract=contract)
        journal=Journal(path.parent/'evidence-journal.db')

    def allowed(actor,b,q):
        return (actor==doc['subject'] and revision==digest(parse(private(path),4194304))
                and (provider is None or provider.current()))

    def invoke(b,q,remaining):
        return provider.dispatch(b,q,remaining,lambda: allowed(subject,b,q) and broker.remaining()>0)

    broker=Broker(doc,subject,authorize=allowed,invoke=invoke if provider else None,journal=journal,budget=budget,contract=contract)
    return broker
