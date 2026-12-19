"""Spec 244: Foundry Responses-API guard. No provider calls; loopback fixtures only."""
import asyncio
import json
from pathlib import Path
import sys
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import protected_provider as provider  # noqa: E402
import protected_foundry as foundry  # noqa: E402

KEY = 'foundry-private-fixture-never-a-real-key'
HOST = 'nc472fixture.openai.azure.com'
NOW = 1800000000000


def request(**over):
    value = {'model': 'model-router', 'input': 'fixture', 'max_output_tokens': 64, 'store': False}
    value.update(over)
    return value


def fence_at(tmp_path, model='model-router'):
    return foundry.ResponsesFence(tmp_path / 'owned/provider.sqlite', operation_id=str(uuid.uuid4()),
                                  expires_at_ms=NOW + 300000, model=model, clock_ms=lambda: NOW)


def proxy_with(tmp_path, seen, body=b'{"id":"resp_1","model":"gpt-5-nano-2025-08-07","output":[]}', status=200):
    async def upstream(value):
        seen.append(value)
        return provider.ProviderResponse(status, body)
    return foundry.ResponsesProxy(fence_at(tmp_path), KEY, HOST, upstream=upstream)


def run(coro):
    return asyncio.run(coro)


def code(response):
    return json.loads(response.body)['error']['code']


def test_retries_reuse_one_upstream_call(tmp_path):
    seen = []
    proxy = proxy_with(tmp_path, seen)
    out = [run(proxy.process(provider.canonical(request()))) for _ in range(3)]
    assert len(seen) == 1 and all(r.status == 200 and r.body == out[0].body for r in out)


@pytest.mark.parametrize('change,expected', [
    ({'model': 'gpt-4o'}, 'model_substitution'),
    ({'store': True}, 'server_side_storage_refused'),
    ({'store': None}, 'server_side_storage_refused'),
    ({'stream': True}, 'streaming_refused'),
    ({'max_output_tokens': 5000}, 'token_limit_refused'),
    ({'max_output_tokens': True}, 'token_limit_refused'),
    ({'input': ''}, 'input_required'),
    ({'input': []}, 'input_required'),
    ({'previous_response_id': 'resp_x'}, 'request_fields_refused'),
    ({'background': True}, 'request_fields_refused'),
    ({'conversation': 'c'}, 'request_fields_refused'),
    ({'include': ['file_search_call.results']}, 'request_fields_refused'),
    ({'prompt': {'id': 'p'}}, 'request_fields_refused'),
    ({'tools': [{'type': 'web_search_preview'}]}, 'provider_tool_refused'),
    ({'tools': [{'type': 'mcp', 'server_url': 'https://x'}]}, 'provider_tool_refused'),
    ({'tools': [{'type': 'code_interpreter'}]}, 'provider_tool_refused'),
    ({'tools': [{'type': 'file_search'}]}, 'provider_tool_refused'),
    ({'tool_choice': {'type': 'web_search_preview'}}, 'provider_tool_refused'),
])
def test_policy_refuses_before_forward(tmp_path, change, expected):
    seen = []
    proxy = proxy_with(tmp_path, seen)
    body = request(**change)
    if 'store' in change and change['store'] is None:
        body.pop('store')
    result = run(proxy.process(provider.canonical(body)))
    assert seen == [] and code(result) == expected


def test_function_tools_are_allowed(tmp_path):
    seen = []
    proxy = proxy_with(tmp_path, seen)
    tool = {'type': 'function', 'name': 'subnet_calculator', 'parameters': {'type': 'object', 'properties': {}}}
    result = run(proxy.process(provider.canonical(request(tools=[tool], tool_choice='auto'))))
    assert result.status == 200 and len(seen) == 1


def test_call_limit_and_unknown_outcome(tmp_path):
    seen = []
    proxy = proxy_with(tmp_path, seen)
    run(proxy.process(provider.canonical(request(input='one'))))
    run(proxy.process(provider.canonical(request(input='two'))))
    assert code(run(proxy.process(provider.canonical(request(input='three'))))) == 'provider_call_limit'

    async def boom(value):
        raise ConnectionError()
    p2 = foundry.ResponsesProxy(fence_at(tmp_path / 'b'), KEY, HOST, upstream=boom)
    assert code(run(p2.process(provider.canonical(request(input='x'))))) == 'upstream_outcome_unknown'
    assert code(run(p2.process(provider.canonical(request(input='y'))))) == 'prior_upstream_outcome_unknown'


def test_credential_echo_and_redirect_refused(tmp_path):
    echo = proxy_with(tmp_path, [], body=('{"leak":"%s"}' % KEY).encode())
    assert code(run(echo.process(provider.canonical(request())))) == 'provider_credential_echo_refused'
    redirect = proxy_with(tmp_path / 'r', [], body=b'{}', status=302)
    assert code(run(redirect.process(provider.canonical(request())))) == 'upstream_redirect_refused'


@pytest.mark.parametrize('host', ['api.openai.com', 'evil.com', 'x.openai.azure.com.evil.com', 'a/b.openai.azure.com',
                                  'UPPER.openai.azure.com', '', None, 'x.openai.azure.com:8443'])
def test_host_must_be_a_foundry_host(tmp_path, host):
    with pytest.raises(provider.ProviderRefused) as e:
        foundry.ResponsesProxy(fence_at(tmp_path), KEY, host)
    assert e.value.code == 'foundry_host_refused'


@pytest.mark.parametrize('host', ['nc472.openai.azure.com', 'nc472.services.ai.azure.com', 'nc472.cognitiveservices.azure.com'])
def test_foundry_hosts_accepted(tmp_path, host):
    assert foundry.ResponsesProxy(fence_at(tmp_path), KEY, host).host == host


def test_deployment_name_is_validated(tmp_path):
    for bad in ('', '../x', 'a b', 'x' * 65, None):
        with pytest.raises(provider.ProviderRefused):
            fence_at(tmp_path / str(uuid.uuid4()), model=bad)


def test_anthropic_fence_is_refused_by_responses_proxy(tmp_path):
    fence = provider.ProviderFence(tmp_path / 'a/provider.sqlite', operation_id=str(uuid.uuid4()),
                                   expires_at_ms=NOW + 300000, clock_ms=lambda: NOW)
    with pytest.raises(provider.ProviderRefused) as e:
        foundry.ResponsesProxy(fence, KEY, HOST)
    assert e.value.code == 'responses_fence_required'


def test_route_is_responses_only(tmp_path):
    async def go():
        proxy = proxy_with(tmp_path, [])
        port = await proxy.start(port=0)
        try:
            body = provider.canonical(request())
            results = []
            for path in ('/v1/messages', '/v1/responses'):
                reader, writer = await asyncio.open_connection('127.0.0.1', port)
                writer.write((f'POST {path} HTTP/1.1\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode() + body)
                await writer.drain()
                raw = await reader.read()
                writer.close()
                results.append(int(raw.split()[1]))
            return results
        finally:
            await proxy.close()
    assert run(go()) == [404, 200]


def test_fixed_transport_uses_pinned_host_path_and_header(monkeypatch):
    calls = {}

    class FakeConn:
        def __init__(self, host, port, timeout, context):
            calls['host'], calls['port'] = host, port
            self.sock = type('S', (), {'settimeout': lambda self, s: None})()

        def connect(self):
            pass

        def request(self, method, path, body, headers):
            calls.update(method=method, path=path, headers=headers)

        def getresponse(self):
            class R:
                status = 200
                _done = False

                def isclosed(self):
                    return self._done          # like http.client after a Content-Length body

                def read1(self, n):
                    assert not self._done, 'read after the response closed'
                    self._done = True
                    return b'{}'

                def getheaders(self):
                    return [('content-type', 'application/json')]
            return R()

        def close(self):
            pass
    monkeypatch.setattr(foundry.http.client, 'HTTPSConnection', FakeConn)
    foundry._fixed_foundry(HOST, request(), KEY)
    assert calls['host'] == HOST and calls['port'] == 443
    assert calls['method'] == 'POST' and calls['path'] == '/openai/v1/responses'
    assert calls['headers']['api-key'] == KEY and 'Authorization' not in calls['headers']
