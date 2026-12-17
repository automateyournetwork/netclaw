"""Spec 235: reviewed ISE_MCP fixes (issue #473) apply cleanly and have the intended content."""
import json
from pathlib import Path
import pytest
from test_migrations import patcher, ROOT

MANIFEST = json.loads((ROOT/'config/fastmcp-external-patches.json').read_text())
needs_source = pytest.mark.skipif(not (ROOT/'mcp-servers/ISE_MCP').is_dir(), reason='ISE_MCP not installed')


def patched():
    out = {}
    for path, old, new in patcher.prepare(ROOT, 'ise', MANIFEST):
        out[path.name] = new
    for patch in MANIFEST['components']['ise']['patches']:
        p = ROOT/'mcp-servers/ISE_MCP'/patch['path']
        if p.name not in out:
            out[p.name] = p.read_text()  # already migrated
    return out


def test_manifest_covers_each_reported_defect():
    paths = {p['path'] for p in MANIFEST['components']['ise']['patches']}
    assert {'src/ise_mcp_server/tools/factory.py', 'src/ise_mcp_server/config/settings.py',
            'src/ise_mcp_server/api/client.py', 'src/ise_mcp_server/config/urls.json'} <= paths


@needs_source
def test_patched_content():
    files = patched()
    assert '{"response": result}' in files['factory.py']
    assert '_HOSTNAME_RE' in files['factory.py'] and 'fullmatch' in files['factory.py']
    assert 'ISE_VERIFY_SSL = ISE_VERIFY_SSL_RAW' in files['settings.py']
    assert '_tokens' not in files['client.py'] and 'has_capacity()' in files['client.py']
    urls = json.loads(files['urls.json'])
    text = json.dumps(urls)
    assert 'transport-gateway' not in text and 'nbarapp' not in text
    assert text.count('self.no_https_url') == 3  # still resolved per node by the factory


@needs_source
def test_get_by_id_tool_is_read_only_and_validated():
    files = patched()
    assert 'ers_get_by_id' in files['server.py'] and 'create_ers_get_by_id_function' in files['factory.py']
    factory = files['factory.py']
    assert '_ID_RE = re.compile(r"[A-Za-z0-9-]{1,64}")' in factory
    assert 'f"/ers/config/{resource}/{id}"' in factory and 'auto_paginate=False' in factory
    assert 'resource not in resources' in factory
