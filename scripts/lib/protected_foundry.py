"""Operation-bound Microsoft Foundry forwarding over the OpenAI Responses API (spec 244, issue #472 7.2).

Same durable fence as protected_provider (one dispatch claim per distinct request, never released,
no replay after an unknown outcome, cached answers for retries) with a Responses-API request policy
and a fixed upstream:

- The upstream host is pinned when the proxy is built, from the operator's reviewed profile, never
  from a request or an environment variable. It must be a Foundry or Azure OpenAI host.
- The path is fixed: POST https://<host>/openai/v1/responses. The key goes in `api-key`.
- The deployment (for example `model-router`) is pinned in the fence; a request naming any other
  model is refused before it is forwarded.
- `store` must be explicitly false, so nothing is retained server-side. Server-side state and
  provider-executed tools are refused: `previous_response_id`, `conversation`, `background`,
  stored `prompt`, `include`, streaming, and every tool type except `function`. A provider-run
  tool (web search, file search, code interpreter, remote MCP, image generation, computer use)
  would let the provider reach systems the guard cannot see.
"""
import http.client
import json
import re
import ssl
import time

from protected_provider import (MAX_RESPONSE, UPSTREAM_TIMEOUT, ProviderFence, ProviderProxy,
                                ProviderRefused, ProviderResponse, canonical, require)

HOST = re.compile(r'^[a-z0-9][a-z0-9-]{1,62}\.(openai\.azure\.com|services\.ai\.azure\.com|cognitiveservices\.azure\.com)$')
DEPLOYMENT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
PATH = '/openai/v1/responses'
ALLOWED_FIELDS = frozenset(('model', 'input', 'instructions', 'tools', 'tool_choice', 'max_output_tokens',
                            'temperature', 'top_p', 'parallel_tool_calls', 'text', 'reasoning', 'truncation',
                            'metadata', 'store', 'stream'))
TOOL_TYPES = frozenset(('function',))


def validate_host(host):
    require(isinstance(host, str) and HOST.fullmatch(host) is not None, 'foundry_host_refused', 503)
    return host


class ResponsesFence(ProviderFence):
    def _check_model(self, model):
        require(isinstance(model, str) and DEPLOYMENT.fullmatch(model) is not None, 'model_not_qualified')

    def _check_request(self, request):
        require(isinstance(request, dict) and set(request) <= ALLOWED_FIELDS, 'request_fields_refused')
        require(request.get('model') == self.model, 'model_substitution', 403)
        require(type(request.get('max_output_tokens')) is int and 0 < request['max_output_tokens'] <= 4096,
                'token_limit_refused', 403)
        require(request.get('store') is False, 'server_side_storage_refused', 403)
        require(request.get('stream', False) is False, 'streaming_refused')
        value = request.get('input')
        require((isinstance(value, str) and value) or (isinstance(value, list) and 0 < len(value) <= 256), 'input_required')
        tools = request.get('tools', [])
        require(isinstance(tools, list) and len(tools) <= 64, 'tools_invalid')
        for tool in tools:
            require(isinstance(tool, dict) and tool.get('type') in TOOL_TYPES, 'provider_tool_refused', 403)
        choice = request.get('tool_choice')
        require(choice is None or choice in ('auto', 'none', 'required')
                or (isinstance(choice, dict) and choice.get('type') == 'function'), 'provider_tool_refused', 403)


def _fixed_foundry(host, request, api_key, timeout=UPSTREAM_TIMEOUT):
    """No proxy settings, URL parameters, extra auth headers or redirects."""
    validate_host(host)
    deadline = time.monotonic() + timeout
    connection = http.client.HTTPSConnection(host, 443, timeout=min(10, timeout), context=ssl.create_default_context())
    try:
        connection.connect()
        sock = connection.sock

        def remaining():
            seconds = deadline - time.monotonic()
            if seconds <= 0:
                raise TimeoutError()
            sock.settimeout(seconds)
        remaining()
        connection.request('POST', PATH, body=canonical(request), headers={
            'Content-Type': 'application/json', 'api-key': api_key,
            'User-Agent': 'netclaw-protected-foundry/1', 'Connection': 'close'})
        remaining()
        response = connection.getresponse()
        raw = bytearray()
        while not response.isclosed():   # a Content-Length body closes the socket after its last byte
            remaining()
            chunk = response.read1(min(65536, MAX_RESPONSE + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
            if len(raw) > MAX_RESPONSE:
                raise ProviderRefused('response_size_limit', 502)
        return ProviderResponse(response.status, bytes(raw), dict(response.getheaders()))
    finally:
        connection.close()


class ResponsesProxy(ProviderProxy):
    ROUTE = 'POST /v1/responses HTTP/1.1'

    def __init__(self, fence, api_key, host, **kwargs):
        require(isinstance(fence, ResponsesFence), 'responses_fence_required', 503)
        self.host = validate_host(host)
        super().__init__(fence, api_key, **kwargs)

    def _call_upstream(self, request):
        return _fixed_foundry(self.host, request, self._api_key, self.timeout)


# --- Chat Completions in, Responses API out (spec 245) -------------------------------------------
# DefenseClaw 1.0.4 inspects OpenAI Chat Completions and forwards them to its configured base_url
# (`POST /v1/chat/completions`, `max_completion_tokens`, function tools, no stream). It does not proxy
# the Responses API to a loopback fence (it blocks it as a private-address passthrough). So the fence
# accepts the inspected Chat Completions request, claims it in the durable ledger, and itself makes
# the Responses API call to Foundry. Translation is strict: anything it cannot map exactly is refused.

CHAT_FIELDS = frozenset(('model', 'messages', 'tools', 'tool_choice', 'max_completion_tokens', 'max_tokens',
                         'temperature', 'top_p', 'parallel_tool_calls', 'stream'))
_ROLES = ('system', 'developer', 'user', 'assistant', 'tool')


_NULL_ONLY = re.compile(r'(?:\s*null\s*)+')


def _text(content):
    if isinstance(content, str):
        return content
    require(isinstance(content, list) and content, 'chat_content_refused')
    parts = []
    for part in content:
        require(isinstance(part, dict) and part.get('type') == 'text' and isinstance(part.get('text'), str),
                'chat_content_refused')
        parts.append(part['text'])
    return ''.join(parts)


def chat_to_responses(chat):
    """An exactly mappable Chat Completions request as a Responses API request (store false)."""
    items = []
    for message in chat['messages']:
        role = message.get('role') if isinstance(message, dict) else None
        require(role in _ROLES, 'chat_message_refused')
        if role == 'tool':
            require(set(message) <= {'role', 'content', 'tool_call_id', 'name'} and isinstance(message.get('tool_call_id'), str),
                    'chat_message_refused')
            items.append({'type': 'function_call_output', 'call_id': message['tool_call_id'], 'output': _text(message['content'])})
            continue
        if role == 'assistant' and message.get('tool_calls'):
            require(set(message) <= {'role', 'content', 'tool_calls', 'name'}, 'chat_message_refused')
            # A tool-call turn's absent text can arrive as the literal string "null" (JSON null
            # stringified upstream of the guard). Forwarding it teaches the model to emit "null",
            # and it compounds turn by turn (spec 250 finding). Such a turn carries no text.
            text = _text(message['content']) if message.get('content') else ''
            if text and not _NULL_ONLY.fullmatch(text):
                items.append({'role': 'assistant', 'content': text})
            for call in message['tool_calls']:
                function = call.get('function') if isinstance(call, dict) else None
                require(isinstance(call, dict) and call.get('type', 'function') == 'function' and isinstance(call.get('id'), str)
                        and isinstance(function, dict) and isinstance(function.get('name'), str)
                        and isinstance(function.get('arguments'), str), 'chat_tool_call_refused')
                items.append({'type': 'function_call', 'call_id': call['id'], 'name': function['name'],
                              'arguments': function['arguments']})
            continue
        require(set(message) <= {'role', 'content', 'name'} and 'content' in message, 'chat_message_refused')
        items.append({'role': role, 'content': _text(message['content'])})
    out = {'model': chat['model'], 'input': items, 'store': False,
           'max_output_tokens': chat.get('max_completion_tokens', chat.get('max_tokens'))}
    for key in ('temperature', 'top_p', 'parallel_tool_calls'):
        if key in chat:
            out[key] = chat[key]
    if chat.get('tools'):
        tools = []
        for tool in chat['tools']:
            function = tool.get('function') if isinstance(tool, dict) else None
            require(isinstance(tool, dict) and tool.get('type') == 'function' and isinstance(function, dict)
                    and isinstance(function.get('name'), str) and set(function) <= {'name', 'description', 'parameters', 'strict'},
                    'provider_tool_refused', 403)
            tools.append({'type': 'function', **function})
        out['tools'] = tools
    choice = chat.get('tool_choice')
    if choice is not None:
        if isinstance(choice, dict):
            require(choice.get('type') == 'function' and isinstance((choice.get('function') or {}).get('name'), str),
                    'provider_tool_refused', 403)
            out['tool_choice'] = {'type': 'function', 'name': choice['function']['name']}
        else:
            out['tool_choice'] = choice
    return out


def responses_to_chat(response, model):
    """A completed Responses API result as one Chat Completions answer. Unknown output is refused."""
    require(isinstance(response, dict) and response.get('object') == 'response', 'upstream_shape_refused', 502)
    texts, calls = [], []
    for item in response.get('output') or []:
        kind = item.get('type') if isinstance(item, dict) else None
        if kind == 'reasoning':
            continue                      # reasoning is not forwarded to the agent
        if kind == 'message':
            for part in item.get('content') or []:
                require(isinstance(part, dict) and part.get('type') in ('output_text', 'refusal'), 'upstream_shape_refused', 502)
                texts.append(part.get('text') if part['type'] == 'output_text' else part.get('refusal', ''))
        elif kind == 'function_call':
            require(isinstance(item.get('call_id'), str) and isinstance(item.get('name'), str)
                    and isinstance(item.get('arguments'), str), 'upstream_shape_refused', 502)
            calls.append({'id': item['call_id'], 'type': 'function',
                          'function': {'name': item['name'], 'arguments': item['arguments']}})
        else:
            raise ProviderRefused('upstream_shape_refused', 502)
    status = response.get('status')
    reason = (response.get('incomplete_details') or {}).get('reason')
    finish = 'tool_calls' if calls else ('length' if status == 'incomplete' and reason == 'max_output_tokens' else 'stop')
    require(status in ('completed', 'incomplete'), 'upstream_shape_refused', 502)
    message = {'role': 'assistant', 'content': ''.join(t for t in texts if t) or None}
    if calls:
        message['tool_calls'] = calls
    usage = response.get('usage') or {}
    return {'id': response.get('id', 'foundry'), 'object': 'chat.completion', 'created': int(response.get('created_at') or 0),
            'model': response.get('model', model),
            'choices': [{'index': 0, 'message': message, 'finish_reason': finish}],
            'usage': {'prompt_tokens': usage.get('input_tokens', 0), 'completion_tokens': usage.get('output_tokens', 0),
                      'total_tokens': usage.get('total_tokens', 0)}}


class ChatResponsesFence(ResponsesFence):
    def _check_request(self, request):
        require(isinstance(request, dict) and set(request) <= CHAT_FIELDS, 'request_fields_refused')
        require(request.get('model') == self.model, 'model_substitution', 403)
        tokens = request.get('max_completion_tokens', request.get('max_tokens'))
        require(not ('max_completion_tokens' in request and 'max_tokens' in request), 'token_limit_refused', 403)
        require(type(tokens) is int and 0 < tokens <= 4096, 'token_limit_refused', 403)
        require(request.get('stream', False) is False, 'streaming_refused')
        require(isinstance(request.get('messages'), list) and 0 < len(request['messages']) <= 256, 'messages_required')
        require(isinstance(request.get('tools', []), list) and len(request.get('tools', [])) <= 64, 'tools_invalid')
        chat_to_responses(request)        # refuse anything that would not translate exactly, before any claim


class ChatResponsesProxy(ResponsesProxy):
    """Loopback Chat Completions for DefenseClaw; Responses API to the pinned Foundry host."""
    ROUTE = 'POST /v1/chat/completions HTTP/1.1'

    def __init__(self, fence, api_key, host, **kwargs):
        require(isinstance(fence, ChatResponsesFence), 'responses_fence_required', 503)
        super().__init__(fence, api_key, host, **kwargs)

    def _call_upstream(self, request):
        result = _fixed_foundry(self.host, chat_to_responses(request), self._api_key, self.timeout)
        if result.status != 200 or self._api_key.encode() in result.body:
            return result                  # errors pass through; an echoed key is refused by process()
        try:
            parsed = json.loads(result.body)
            body = canonical(responses_to_chat(parsed, request['model']))
        except ProviderRefused as exc:
            return ProviderResponse(exc.status, canonical({'error': {'type': 'netclaw_protected_upstream', 'code': exc.code}}))
        except ValueError:
            return ProviderResponse(502, canonical({'error': {'type': 'netclaw_protected_upstream', 'code': 'upstream_shape_refused'}}))
        return ProviderResponse(200, body, {'content-type': 'application/json'})
