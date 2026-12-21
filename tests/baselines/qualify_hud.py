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
import time

import pytest
from baseline_test_tls import loopback_certificate

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'tests/n2n'),str(ROOT/'mcp-servers/protocol-mcp'),str(ROOT)]
from bgp.federation.protected_owner import write_private
from bgp.federation.protected_service import OperatorBridge
from test_named_baseline_288 import make_lab, ENGINEER


async def exercise(root,opts,patch):
    fixture=make_lab(root,patch,clock=lambda:time.time_ns()//1000000)
    state=fixture.owner.directory
    subject=lambda name:fixture.owner.session(fixture.members[name]['cookie'])['principal']['subject']
    write_private(state/'baselines/blue.daily.window.json',dict(schema=1,runner=subject('author'),
        recipients=[subject('alice')],expires_ms=fixture.now+300000,runtime_ms=5000,max_age_ms=300000,
        max_rules=16,retention_ms=600000,severity=['critical','high','medium'],plan=dict(
            id='daily',tenant='blue',targets=['edge'],interval_ms=86400000,start_ms=fixture.now,
            rate_per_minute=1,concurrency=1,notify=['new','resolved','changed','expired'])))
    suggestions=None
    if opts.gguf:
        from qualify_model import generate
        import shutil
        assert opts.gguf.is_absolute() and opts.gguf.is_file()
        response=generate(shutil.which('llama-completion'),opts.gguf)
        suggestions=dict(response,model='local-gguf')
        assert [item['requirement'] for item in suggestions['items']]==['Require SSH version 2','Disable HTTP']
        path=state/'baselines/blue.json'
        data=json.loads(path.read_bytes())
        data['evidence'][0]['facts']['http.enabled']=False
        path.write_text(json.dumps(data))
    (root/'netclaw-hud').mkdir(mode=0o700)
    write_private(root/'netclaw-hud/installation.json',{'schemaVersion':1,'installationId':fixture.iid})
    write_private(state/'protected-profile.json',{'schemaVersion':1,'role':'border','identity':fixture.service.identity})
    write_private(state/'protected-operator.env',('NETCLAW_PROTECTED_OPERATOR_TOKEN='+secrets.token_urlsafe(32)+'\n').encode())
    pin=loopback_certificate(root,write_private)
    async def no_analysis_grants(_):
        return {'grants':[]}
    fixture.service.analysis_grants=no_analysis_grants
    bridge=OperatorBridge(fixture.service,state,fixture.iid)
    await bridge.start()
    try:
        server=await asyncio.create_subprocess_exec('node',str(Path(__file__).with_suffix('.mjs')),str(root),fixture.iid,
                                                    stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE)
        try:
            origin=(await asyncio.wait_for(server.stdout.readline(),20)).decode().strip()
            if not origin.startswith('https://127.0.0.1:'):
                raise RuntimeError('HUD did not start')
            client=await asyncio.create_subprocess_exec(opts.browser_python,str(Path(__file__).with_name('exercise_hud.py')),
                                                       stdin=asyncio.subprocess.PIPE)
            try:
                await asyncio.wait_for(client.communicate(json.dumps([origin,pin,ENGINEER,opts.screenshots,suggestions]).encode()),120)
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


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser-python',required=True)
    parser.add_argument('--screenshots')
    parser.add_argument('--gguf',type=Path,help='Optional installed local model for the two synthetic requirements')
    args=parser.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as monkey:
        asyncio.run(exercise(Path(directory).resolve(),args,monkey))
