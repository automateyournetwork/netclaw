"""The FMG/FAZ API key goes in a Bearer header, never the JSON-RPC session field.

Regression: a key sent as `session` is an unknown session to the appliance, which
answers -11 "No permission for the resource" however the admin is configured.
"""
import asyncio
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'mcp-servers/fortinet-mcp'))
import httpx
from credentials import PlaneCredentials
from envelope import Plane
from transport import jsonrpc

TOKEN = 'fixture-api-key'


async def run():
    original = httpx.AsyncClient
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={'result': [{'status': {'code': 0}, 'data': []}]})

    transport = httpx.MockTransport(handler)
    jsonrpc.httpx.AsyncClient = lambda **kw: original(transport=transport, **kw)
    try:
        for plane in (Plane.MANAGER, Plane.ANALYZER):
            client = jsonrpc.JsonRpcClient(PlaneCredentials(plane, 'https://fixture.invalid', TOKEN, True))
            await client.call('get', '/dvmdb/adom/root/device')
    finally:
        jsonrpc.httpx.AsyncClient = original

    assert len(seen) == 2
    for req in seen:
        assert req.headers.get('authorization') == f'Bearer {TOKEN}', req.headers
        body = json.loads(req.content)
        assert 'session' not in body, body
        assert TOKEN not in req.content.decode(), 'token leaked into the request body'
        assert str(req.url) == 'https://fixture.invalid/jsonrpc'
    print('PASS: manager and analyzer send the API key as a Bearer header, not a session')


if __name__ == '__main__':
    asyncio.run(run())
