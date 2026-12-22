"""Opt-in local integration, uses the actual production HUD bundle and named bridge.

Run with the n2n suite interpreter. Supply a separate Playwright interpreter
and, optionally, an existing owner-private directory for synthetic screenshots.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile

import pytest
from named_hud_tls import loopback_certificate

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'tests/n2n'),str(ROOT/'mcp-servers/protocol-mcp'),str(ROOT)]
from bgp.federation.protected_owner import write_private
from bgp.federation.protected_service import OperatorBridge
from test_named_reachability_290 import make_lab, ENGINEER


async def exercise(root,opts,patch):
    def standards():
        from test_baseline_providers_288 import setup, routing_replay, activate
        fixture=setup(root,patch,hud=True)
        policy,_=routing_replay(fixture)
        activate(fixture,policy(next_hop='198.51.100.20'))
        return fixture
    fixture=await asyncio.to_thread(standards) if opts.standards else make_lab(root,patch,hud=True)
    service=fixture.b
    state=fixture.pair.owner.directory
    iid=fixture.pair.owner.installation_id
    (root/'netclaw-hud').mkdir(mode=0o700)
    write_private(root/'netclaw-hud/installation.json',{'schemaVersion':1,'installationId':iid})
    write_private(state/'protected-profile.json',{'schemaVersion':1,'role':'border','identity':service.identity})
    write_private(state/'protected-operator.env',('NETCLAW_PROTECTED_OPERATOR_TOKEN='+secrets.token_urlsafe(32)+'\n').encode())
    pin=loopback_certificate(root,write_private)
    async def no_analysis_grants(_):
        return {'grants':[]}
    service.analysis_grants=no_analysis_grants
    bridge=OperatorBridge(service,state,iid)
    await bridge.start()
    try:
        server=await asyncio.create_subprocess_exec('node',str(Path(__file__).with_suffix('.mjs')),str(root),iid,
                                                    stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE)
        try:
            origin=(await asyncio.wait_for(server.stdout.readline(),20)).decode().strip()
            if not origin.startswith('https://127.0.0.1:'):
                raise RuntimeError('HUD did not start')
            client=await asyncio.create_subprocess_exec(opts.browser_python,str(Path(__file__).with_name('exercise_reachability_hud.py')),
                                                       stdin=asyncio.subprocess.PIPE)
            try:
                await asyncio.wait_for(client.communicate(json.dumps([origin,pin,ENGINEER,opts.screenshots,opts.standards]).encode()),120)
                if client.returncode:
                    raise RuntimeError('Browser qualification failed')
            finally:
                if client.returncode is None:
                    client.kill()
                    await client.wait()
        finally:
            server.stdin.close()
            if server.returncode is None:
                try:
                    await asyncio.wait_for(server.wait(),5)
                except TimeoutError:
                    server.kill()
                    await server.wait()
    finally:
        await bridge.close()
    if opts.standards:
        assert not fixture.effects and not fixture.claims
        print('Approved standards blocked the synthetic route recommendation without additional reads')
        return
    assert len(fixture.effects)==len(fixture.claims)==4, 'expected two signed reads per authorized flow'
    print('Authenticated browser passed with four signed MCP reads and four fresh permits')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser-python',required=True)
    parser.add_argument('--screenshots')
    parser.add_argument('--standards',action='store_true')
    args=parser.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as monkey:
        asyncio.run(exercise(Path(directory).resolve(),args,monkey))
