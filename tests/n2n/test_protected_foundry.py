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


# --- spec 245: Chat Completions in (from DefenseClaw), Responses API out ---------------------------
CAPTURED = {'model': 'gpt-oss-120b', 'max_completion_tokens': 50,     # exactly what DefenseClaw 1.0.4 sent
            'messages': [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'hello'}],
            'tools': [{'type': 'function', 'function': {'name': 'approved__subnet_calculator',
                       'parameters': {'type': 'object', 'properties': {'cidr': {'type': 'string'}}}}}]}


def chat_fence(tmp_path):
    return foundry.ChatResponsesFence(tmp_path / 'chat/provider.sqlite', operation_id=str(uuid.uuid4()),
                                      expires_at_ms=NOW + 300000, model='gpt-oss-120b', clock_ms=lambda: NOW)


def test_captured_defenseclaw_request_translates_exactly():
    out = foundry.chat_to_responses(CAPTURED)
    assert out == {'model': 'gpt-oss-120b', 'store': False, 'max_output_tokens': 50,
                   'input': [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'hello'}],
                   'tools': [{'type': 'function', 'name': 'approved__subnet_calculator',
                              'parameters': {'type': 'object', 'properties': {'cidr': {'type': 'string'}}}}]}


def test_tool_round_trip_translates():
    chat = dict(CAPTURED, messages=CAPTURED['messages'] + [
        {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'call_1', 'type': 'function',
         'function': {'name': 'approved__subnet_calculator', 'arguments': '{"cidr":"10.0.0.0/24"}'}}]},
        {'role': 'tool', 'tool_call_id': 'call_1', 'content': '{"hosts":254}'}],
        tool_choice={'type': 'function', 'function': {'name': 'approved__subnet_calculator'}})
    out = foundry.chat_to_responses(chat)
    assert out['input'][2] == {'type': 'function_call', 'call_id': 'call_1', 'name': 'approved__subnet_calculator',
                               'arguments': '{"cidr":"10.0.0.0/24"}'}
    assert out['input'][3] == {'type': 'function_call_output', 'call_id': 'call_1', 'output': '{"hosts":254}'}
    assert out['tool_choice'] == {'type': 'function', 'name': 'approved__subnet_calculator'}


def test_response_translation_text_and_tool_calls():
    text = foundry.responses_to_chat({'object': 'response', 'id': 'r', 'status': 'completed', 'model': 'gpt-oss-120b',
        'output': [{'type': 'reasoning', 'summary': []}, {'type': 'message', 'content': [{'type': 'output_text', 'text': 'ok'}]}],
        'usage': {'input_tokens': 5, 'output_tokens': 2, 'total_tokens': 7}}, 'gpt-oss-120b')
    assert text['choices'][0] == {'index': 0, 'message': {'role': 'assistant', 'content': 'ok'}, 'finish_reason': 'stop'}
    assert text['usage'] == {'prompt_tokens': 5, 'completion_tokens': 2, 'total_tokens': 7}
    call = foundry.responses_to_chat({'object': 'response', 'status': 'completed', 'output': [
        {'type': 'function_call', 'call_id': 'c1', 'name': 'f', 'arguments': '{}'}]}, 'm')
    assert call['choices'][0]['finish_reason'] == 'tool_calls'
    assert call['choices'][0]['message']['tool_calls'] == [{'id': 'c1', 'type': 'function', 'function': {'name': 'f', 'arguments': '{}'}}]
    cut = foundry.responses_to_chat({'object': 'response', 'status': 'incomplete', 'incomplete_details': {'reason': 'max_output_tokens'},
                                     'output': []}, 'm')
    assert cut['choices'][0]['finish_reason'] == 'length'


@pytest.mark.parametrize('output', [
    [{'type': 'web_search_call'}], [{'type': 'mcp_call'}], [{'type': 'code_interpreter_call'}],
    [{'type': 'message', 'content': [{'type': 'input_image'}]}], [{'type': 'function_call', 'name': 'f'}]])
def test_unknown_response_output_is_refused(output):
    with pytest.raises(provider.ProviderRefused) as e:
        foundry.responses_to_chat({'object': 'response', 'status': 'completed', 'output': output}, 'm')
    assert e.value.code == 'upstream_shape_refused'


@pytest.mark.parametrize('change,expected', [
    ({'model': 'other'}, 'model_substitution'),
    ({'stream': True}, 'streaming_refused'),
    ({'max_completion_tokens': 9999}, 'token_limit_refused'),
    ({'max_tokens': 10}, 'token_limit_refused'),                         # both limits at once
    ({'messages': []}, 'messages_required'),
    ({'tools': [{'type': 'web_search'}]}, 'provider_tool_refused'),
    ({'tools': [{'type': 'function', 'function': {'name': 'f', 'x': 1}}]}, 'provider_tool_refused'),
    ({'messages': [{'role': 'user', 'content': [{'type': 'image_url', 'image_url': 'x'}]}]}, 'chat_content_refused'),
    ({'messages': [{'role': 'function', 'content': 'x'}]}, 'chat_message_refused'),
    ({'response_format': {'type': 'json_object'}}, 'request_fields_refused'),
    ({'tool_choice': {'type': 'web_search'}}, 'provider_tool_refused'),
])
def test_chat_policy_refuses_before_forward(tmp_path, change, expected):
    seen = []

    async def upstream(value):
        seen.append(value)
        return provider.ProviderResponse(200, b'{}')
    proxy = foundry.ChatResponsesProxy(chat_fence(tmp_path), KEY, HOST, upstream=upstream)
    result = run(proxy.process(provider.canonical(dict(CAPTURED, **change))))
    assert seen == [] and code(result) == expected


def test_chat_proxy_translates_through_fixed_transport(tmp_path, monkeypatch):
    sent = {}

    def fake(host, request, api_key, timeout=None):
        sent.update(host=host, request=request)
        return provider.ProviderResponse(200, json.dumps({'object': 'response', 'id': 'r', 'status': 'completed',
            'model': 'gpt-oss-120b', 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': 'hi'}]}],
            'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}).encode())
    monkeypatch.setattr(foundry, '_fixed_foundry', fake)
    proxy = foundry.ChatResponsesProxy(chat_fence(tmp_path), KEY, HOST)
    first = run(proxy.process(provider.canonical(CAPTURED)))
    again = run(proxy.process(provider.canonical(CAPTURED)))
    body = json.loads(first.body)
    assert first.status == 200 and body['object'] == 'chat.completion' and body['choices'][0]['message']['content'] == 'hi'
    assert again.body == first.body and sent['host'] == HOST and sent['request']['store'] is False
    assert proxy.fence.snapshot()['upstream_attempt_count'] == 1


def test_chat_proxy_refuses_upstream_key_echo_and_bad_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(foundry, '_fixed_foundry', lambda *a, **k: provider.ProviderResponse(200, ('{"x":"%s"}' % KEY).encode()))
    assert code(run(foundry.ChatResponsesProxy(chat_fence(tmp_path), KEY, HOST).process(provider.canonical(CAPTURED)))) == 'provider_credential_echo_refused'
    monkeypatch.setattr(foundry, '_fixed_foundry', lambda *a, **k: provider.ProviderResponse(200, b'{"object":"response","status":"completed","output":[{"type":"web_search_call"}]}'))
    assert code(run(foundry.ChatResponsesProxy(chat_fence(tmp_path / 'b'), KEY, HOST).process(provider.canonical(CAPTURED)))) == 'upstream_shape_refused'


def test_chat_proxy_route_is_chat_only(tmp_path):
    assert foundry.ChatResponsesProxy.ROUTE == 'POST /v1/chat/completions HTTP/1.1'
    with pytest.raises(provider.ProviderRefused):
        foundry.ChatResponsesProxy(fence_at(tmp_path), KEY, HOST)       # a plain Responses fence is refused


# --- spec 245: guard runner, provider foundry ------------------------------------------------------
import hashlib  # noqa: E402
import importlib.util  # noqa: E402


def guard_module():
    spec = importlib.util.spec_from_file_location('protected_guard_foundry', ROOT / 'scripts/protected-guard.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def foundry_home(tmp_path, env=None, model='openai/gpt-oss-120b'):
    home = provider.private_directory(tmp_path / 'guard')
    provider.private_write(home / 'guard.env', (env or 'FOUNDRY_API_KEY=' + KEY + '\nDEFENSECLAW_GATEWAY_TOKEN=fixture-token\n').encode())
    config = ('data_dir: ' + str(home) + '\nllm:\n  model: ' + model + '\n  api_key_env: DEFENSECLAW_LLM_KEY\n'
              '  base_url: http://127.0.0.1:18888\n  forward_custom_headers: false\n').encode()
    provider.private_write(home / 'config.yaml', config)
    return home, hashlib.sha256(config).hexdigest()


def test_runner_loads_foundry_key_under_its_own_name(tmp_path):
    module = guard_module()
    home, _ = foundry_home(tmp_path)
    values = module.load_guard_env(home, provider='foundry')
    assert set(values) == {'FOUNDRY_API_KEY', 'DEFENSECLAW_GATEWAY_TOKEN'}
    env = module.child_environment(home, values)
    assert KEY not in env.values() and env['DEFENSECLAW_LLM_KEY'] == 'netclaw-operation-proxy'
    with pytest.raises(provider.ProviderRefused, match='guard_env_invalid'):
        module.load_guard_env(home)                                     # an Anthropic runner refuses a Foundry env


def test_runner_refuses_mixed_or_same_credentials(tmp_path):
    module = guard_module()
    home, _ = foundry_home(tmp_path, env='FOUNDRY_API_KEY=same\nDEFENSECLAW_GATEWAY_TOKEN=same\n')
    with pytest.raises(provider.ProviderRefused, match='distinct_guard_credentials_required'):
        module.load_guard_env(home, provider='foundry')
    home2, _ = foundry_home(tmp_path / 'b', env='ANTHROPIC_API_KEY=x\nDEFENSECLAW_GATEWAY_TOKEN=y\n')
    with pytest.raises(provider.ProviderRefused, match='guard_env_invalid'):
        module.load_guard_env(home2, provider='foundry')


def test_runner_config_must_name_the_pinned_foundry_model(tmp_path):
    module = guard_module()
    home, pin = foundry_home(tmp_path)
    assert module.verify_config(home, pin, KEY, guard_model='openai/gpt-oss-120b') == pin
    with pytest.raises(provider.ProviderRefused, match='guard_model_mismatch'):
        module.verify_config(home, pin, KEY, guard_model='openai/other')
    with pytest.raises(provider.ProviderRefused, match='guard_model_mismatch'):
        module.verify_config(home, pin, KEY)                            # default stays the Anthropic model


def test_lab_guard_image_ships_the_foundry_module():
    text = (ROOT / 'labs/foundry/Dockerfile.guard').read_text()
    assert 'scripts/lib/protected_foundry.py' in text and 'guard.env' not in text.replace('Never include guard.env', '')


def test_null_only_tool_call_text_is_not_forwarded():
    """Spec 250: a tool-call turn whose text is the literal "null" carries no text upstream."""
    call = {'id': 'c1', 'type': 'function', 'function': {'name': 'subnet_calculator', 'arguments': '{"cidr":"10.0.0.0/24"}'}}
    chat = {'model': 'm', 'messages': [{'role': 'user', 'content': 'go'},
                                       {'role': 'assistant', 'content': 'null', 'tool_calls': [call]},
                                       {'role': 'tool', 'tool_call_id': 'c1', 'content': '{}'},
                                       {'role': 'assistant', 'content': 'nullnull null', 'tool_calls': [dict(call, id='c2')]},
                                       {'role': 'tool', 'tool_call_id': 'c2', 'content': '{}'},
                                       {'role': 'assistant', 'content': 'Checking the next subnet.', 'tool_calls': [dict(call, id='c3')]}]}
    items = foundry.chat_to_responses(chat)['input']
    assistant_text = [i['content'] for i in items if i.get('role') == 'assistant']
    assert assistant_text == ['Checking the next subnet.']
    assert [i['call_id'] for i in items if i.get('type') == 'function_call'] == ['c1', 'c2', 'c3']
    # Ordinary text containing the word is kept.
    chat['messages'][1]['content'] = 'The value was null in the last row.'
    assert 'The value was null in the last row.' in [i.get('content') for i in foundry.chat_to_responses(chat)['input']]
