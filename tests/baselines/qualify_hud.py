"""Opt-in local integration, uses the actual production HUD bundle and named bridge.

Run with the n2n suite interpreter. Supply a separate Playwright interpreter
and, optionally, an existing owner-private directory for synthetic screenshots.
"""
import argparse
import asyncio
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'tests/n2n'),str(ROOT/'mcp-servers/protocol-mcp'),str(ROOT)]
from bgp.federation.protected_owner import write_private
from bgp.federation.protected_service import OperatorBridge
from test_named_baseline_288 import make_lab, ENGINEER


def loopback_certificate(root):
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,'127.0.0.1')])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
          .not_valid_after(now+timedelta(minutes=15))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False)
          .sign(key,hashes.SHA256()))
    write_private(root/'cert.pem',cert.public_bytes(serialization.Encoding.PEM))
    write_private(root/'key.pem',key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                                   serialization.NoEncryption()))
    spki=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(hashlib.sha256(spki).digest()).decode('ascii')


async def exercise(root,opts,patch):
    fixture=make_lab(root,patch,clock=lambda:time.time_ns()//1000000)
    state=fixture.owner.directory
    (root/'netclaw-hud').mkdir(mode=0o700)
    write_private(root/'netclaw-hud/installation.json',{'schemaVersion':1,'installationId':fixture.iid})
    write_private(state/'protected-profile.json',{'schemaVersion':1,'role':'border','identity':fixture.service.identity})
    write_private(state/'protected-operator.env',('NETCLAW_PROTECTED_OPERATOR_TOKEN='+secrets.token_urlsafe(32)+'\n').encode())
    pin=loopback_certificate(root)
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
                await asyncio.wait_for(client.communicate(json.dumps([origin,pin,ENGINEER,opts.screenshots]).encode()),120)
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
    args=parser.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as monkey:
        asyncio.run(exercise(Path(directory).resolve(),args,monkey))
