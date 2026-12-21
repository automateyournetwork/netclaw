#!/usr/bin/env python3
"""Validate a private evidence installation offline. Never connects, installs or grants permission."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/'mcp-servers/reachability-mcp/reachability'
sys.path.insert(0,str(ENGINE.parent))


def pin(baseline=False):
    from reachability.evidence_contract import digest
    directory=ROOT/'mcp-servers/baseline-mcp/baselines' if baseline else ENGINE
    paths=sorted(directory.glob('*.py'))
    if not paths or directory.resolve()!=directory or any(p.is_symlink() or p.stat().st_mode & 0o022 for p in paths):
        raise ValueError('unsafe_source')
    schema='netclaw.baselines.engine.v1' if baseline else 'netclaw.reachability.engine.v1'
    return digest({'schema':schema,
                   'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}})


def verify(file,role,member=None,baseline=False):
    from reachability.evidence_runtime import Dispatcher,read_profile,validate_client
    from reachability import evidence_contract as contract
    check=contract.check
    if baseline:
        sys.path.insert(0,str(ROOT/'mcp-servers/baseline-mcp'))
        from baselines.providers import Contract
        contract=Contract(contract)
    doc=read_profile(file,contract=contract)
    stamp=time.time_ns()//1000000
    check(doc['expires_ms']>stamp)
    if role!='standalone':
        import re
        import uuid
        check(not baseline or doc.get('baseline_sha256')==pin(True))
        check(str(uuid.UUID(doc['subject']))==doc['subject'] and doc.get('engine_sha256')==pin()
              and doc['id']+'.json'==file.name and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}',doc['id']))
    providers=set()
    live=doc['mode']=='adaptive'
    if role=='border':
        check(not (file.parent/(doc['id']+'.clients.json')).exists())
    elif live:
        client=Dispatcher(doc,file.parent)
    check((role=='member')==bool(member))
    bindings={}
    for b in doc['bindings']:
        bindings[(b['resource'],b['capability'])]=b
        if role=='standalone':
            check('member' not in b)
        if b['adapter']=='archive':
            continue
        if role!='standalone':
            check('member' in b)
        if not live or role=='border' or (member and b['member']!=member):
            continue
        provider=client.clients['clients'][b['integration']]
        check((provider['transport']=='managed-pyats')==(b['adapter']=='pyats'))
        validate_client(provider)
        providers.add(b['integration'])
    check(not member or providers)
    stale=0
    for item in doc['archive']:
        q=contract.check_demand(doc,item['query'])
        when=item['observed_ms']
        contract.observation(item,bindings[(q['resource'],q['capability'])],q,when,doc['limits']['age_ms'])
        check(when<=stamp)
        stale+=int(stamp-when>doc['limits']['age_ms'])
    return dict(valid=True,role=role,mode=doc['mode'],resources=len(doc['resources']),bindings=len(bindings),
                local_providers=len(providers),observations=len(doc['archive']),stale=stale,tool_calls=0,
                permissions_checked=False)


def example_replay():
    """Generate a synthetic local exercise whose observation can never prove delivery."""
    from reachability.evidence_contract import demand,profile
    now=time.time_ns()//1000000
    packet=dict(source='192.0.2.12',destination='203.0.113.51',protocol='tcp',destination_port=443)
    binding=dict(resource='edge',capability='route.lookup',adapter='archive',integration='example',
                 tool='read_fact',commands=0,tools=1)
    doc=dict(schema=1,id='example',subject='example',tenant='example',vrf='BLUE',entry='edge',
             expires_ms=now+900000,mode='replay',flows=[packet],bindings=[binding],archive=[],
             limits=dict(devices=0,commands=0,tools=0,seconds=10,tokens=8000,age_ms=900000),
             resources={'edge':dict(platform='iosxe',context='router',controls=[])})
    query=demand(doc,'edge','route.lookup',packet)
    doc['archive'].append(dict(query=query,integration='example',tool='read_fact',capture='example-1',
        classification='simulation',quality='complete',observed_ms=now,
        fact=dict(disposition='via',protocol='static',prefix='203.0.113.0/24',
                  paths=[dict(interface='GigabitEthernet2',next_hop='198.51.100.1')])))
    return profile(doc)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    how=parser.add_mutually_exclusive_group(required=True)
    how.add_argument('--engine-sha256',action='store_true')
    how.add_argument('--baseline-sha256',action='store_true')
    parser.add_argument('--baseline',action='store_true',help='check a baseline resource profile')
    how.add_argument('--example-replay',action='store_true',help='print a synthetic 15-minute replay profile')
    how.add_argument('--check',type=Path,metavar='ABSOLUTE_FILE')
    parser.add_argument('--role',choices=('standalone','border','member'),default='standalone')
    parser.add_argument('--member',help='local member identity, required only with --role member')
    args=parser.parse_args()
    try:
        if args.baseline and not args.check:
            parser.error('--baseline needs --check')
        if args.example_replay:
            print(json.dumps(example_replay(),indent=2))
        elif args.engine_sha256 or args.baseline_sha256:
            print(pin(args.baseline_sha256))
        else:
            print(json.dumps(verify(args.check,args.role,args.member,args.baseline),sort_keys=True))
        return 0
    except Exception:
        print('{"valid":false,"reason":"private_profile_or_registration_refused"}')
        return 2


if __name__=='__main__':
    sys.exit(main())
