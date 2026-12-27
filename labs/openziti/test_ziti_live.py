"""Spec 291: the OpenZiti wrapper against a real OpenZiti network. Skips unless NETCLAW_ZITI_LAB=1.

Needs the lab from setup.sh, with border-a, border-b and member1 enrolled into one directory:

    for n in border-a border-b member1; do
      python3 scripts/ziti-peering.py enroll /tmp/zjwt/$n.jwt --home /tmp/zlab/$n
    done
    NETCLAW_ZITI_LAB=1 NETCLAW_ZITI_LAB_HOMES=/tmp/zlab pytest labs/openziti/test_ziti_live.py

ziti-sdk-py loads one identity per process, so each side runs in its own Python process.
"""
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.environ.get('NETCLAW_ZITI_LAB') != '1',
                                reason='live OpenZiti lab: set NETCLAW_ZITI_LAB=1 and NETCLAW_ZITI_LAB_HOMES')

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / 'mcp-servers' / 'protocol-mcp'
SERVICE = 'border-a-mesh'  # border-a binds it, border-b dials it, member1 has no policy on it


def identity(name):
    path = Path(os.environ.get('NETCLAW_ZITI_LAB_HOMES', '')) / name / 'n2n' / 'ziti' / (name + '.json')
    if not path.is_file():
        pytest.skip('enroll %s first (see the module docstring)' % name)
    return str(path)


def claw(name, code):
    """Start a Python process that runs ``code`` with ``name``'s OpenZiti identity."""
    env = dict(os.environ, N2N_ZITI_IDENTITY=identity(name), PYTHONPATH=str(PROTOCOL))
    prelude = 'import asyncio, sys\nfrom bgp.federation import ziti_transport\n'
    return subprocess.Popen([sys.executable, '-c', prelude + textwrap.dedent(code)], env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def finish(process, timeout=60):
    out, err = process.communicate(timeout=timeout)
    return process.returncode, out + err


BORDER_A = '''
    async def main():
        async def on_conn(reader, writer):
            print('PEER', writer.get_extra_info('peername')[0], flush=True)
            writer.write(await reader.readexactly(4)); await writer.drain(); writer.close()
            done.set()
        done = asyncio.Event()
        server = await ziti_transport.start_server(on_conn, %r)
        print('BOUND', flush=True)
        await asyncio.wait_for(done.wait(), 60)
        server.close()
    asyncio.run(main())
''' % SERVICE

DIAL = '''
    async def main():
        reader, writer = await ziti_transport.open_connection(%r)
        writer.write(b'ping'); await writer.drain()
        print('ECHO', await asyncio.wait_for(reader.readexactly(4), 30), flush=True)
    asyncio.run(main())
''' % SERVICE


def test_the_border_sees_the_caller_identity_name():
    border = claw('border-a', BORDER_A)
    try:
        assert border.stdout.readline().strip() == 'BOUND'
        time.sleep(2)  # the terminator reaches the router
        code, out = finish(claw('border-b', DIAL))
        assert code == 0 and "ECHO b'ping'" in out, out
        assert border.stdout.readline().strip() == 'PEER ziti-identity:border-b'
    finally:
        border.kill(); border.wait()


def test_an_identity_without_a_bind_policy_cannot_bind():
    code, out = finish(claw('member1', BORDER_A))
    error = out.strip().splitlines()[-1]  # what the operator sees, not the chained SDK error
    assert code != 0 and error.startswith('bgp.federation.ziti_transport.ZitiUnavailable'), out
    assert 'service not available (-18)' in error and 'Bind policy' in error, out


def test_an_identity_without_a_dial_policy_cannot_dial():
    code, out = finish(claw('member1', DIAL))
    assert code != 0 and 'ZitiUnavailable' in out and 'dial of %s failed' % SERVICE in out, out


def test_a_dial_with_nobody_bound_fails_on_the_first_read_not_in_the_dial():
    """FR-008: the dial can return before the far end is reached; the first read then fails or times out."""
    code, out = finish(claw('border-b', '''
        async def main():
            reader, writer = await ziti_transport.open_connection(%r)
            print('DIALED', flush=True)
            started = asyncio.get_running_loop().time()
            try:
                data = await asyncio.wait_for(reader.read(1), 15)
                print('READ', data, flush=True)
            except (ConnectionError, asyncio.TimeoutError) as error:
                print('FAILED', type(error).__name__, flush=True)
            print('SECONDS', round(asyncio.get_running_loop().time() - started, 1), flush=True)
        asyncio.run(main())
    ''' % SERVICE))
    assert code == 0, out
    assert 'DIALED' in out and ("READ b''" in out or 'FAILED' in out), out
