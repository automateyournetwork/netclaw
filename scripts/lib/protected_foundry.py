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
