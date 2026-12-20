"""Spec 275 (issue #481: AC36): visual output with its evidence. Mermaid, SVG and a self-contained HTML report are
rendered from the result dictionary; device text is untrusted and is escaped in every format."""

import copy
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402

from reachability import render  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from test_reachability_core import NOW, req, two_routers  # noqa: E402
from test_reachability_netscaler_274 import ACL, snap as ns_snap  # noqa: E402


def blocked():
    def acl(n):
        n['nsacl']['nsacl'] = copy.deepcopy(ACL)
    return analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), ns_snap(a=acl), now_ms=NOW).as_dict()


def routed():
    return analyze(req(source='10.1.1.10', destination='10.2.2.10', port=22),
                   two_routers(r1_extra='S        10.2.2.0/24 [1/0] via 10.12.0.2\n', r2_extra='S        10.1.1.0/24 [1/0] via 10.12.0.1\n'),
                   now_ms=NOW).as_dict()


def test_mermaid_shows_hops_edges_decisions_and_the_root_cause():
    m = render.mermaid(blocked())
    assert m.startswith('flowchart LR\n') and 'BLOCKED' in m.splitlines()[1]
    assert re.search(r'p0h0\["R1<br/>forward"\]', m) and 'p0h0 -->|"Gi2 via 10.12.0.2"| p0h1' in m
    assert ':::drop' in m and 'root cause: NS1: extended ACL deny-clients priority 10 denies the flow' in m
    assert 'client-to-vip: vs-web BLOCKED' in m and m.count('subgraph') == m.count('\n  end')


def test_svg_is_well_formed_and_every_hop_carries_its_evidence():
    r = routed()
    s = render.svg(r)
    root = ET.fromstring(s)                                   # well-formed XML
    titles = [t.text for t in root.iter('{http://www.w3.org/2000/svg}title')]
    hops = [h for p in r['paths'] for h in p['hops']]
    assert len(titles) == len(hops) and all('evidence: ev' in t for t in titles)
    assert r['verdict'] == 'ALLOWED' and '#2e7d32' in s and 'forward-1' in s and 'return-' in s


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.attrs = [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += [k for k, _ in attrs]


def test_html_is_self_contained_script_free_and_lists_the_evidence():
    r = blocked()
    h = render.html(r)
    p = _Tags()
    p.feed(h)
    assert 'script' not in p.tags and not any(a.startswith('on') for a in p.attrs) and 'href' not in p.attrs and 'src' not in p.attrs
    assert "default-src 'none'" in h and 'Root causes' in h and 'Recommendations (advisory)' in h and 'nothing was changed' in h
    for e in r['evidence']:
        assert f'<td>{e["id"]}</td>' in h
    assert '<td>netscaler-acl</td>' in h and 'Load-balancer legs' in h


def test_untrusted_device_text_is_inert_in_every_format():
    r = routed()
    evil = '<script>alert(1)</script>"]:::x\n  click n_x "javascript:alert(1)"; %%{init}%% |pipe| `tick`'
    r['paths'][0]['hops'][0]['device'] = evil
    r['paths'][0]['hops'][0]['detail'] = evil
    r['paths'][0]['hops'][0]['egress'] = evil
    r['root_causes'] = [{'device': evil, 'statement': evil}]
    r['evidence'][0]['summary'] = evil
    m = render.mermaid(r)
    for line in m.splitlines():
        assert '<script' not in line and 'javascript' not in line.split('"')[0] and not line.strip().startswith('click')
        assert line.count('"') % 2 == 0                       # every label stays inside its quotes
    assert '%%{' not in m and '`' not in m
    ET.fromstring(render.svg(r))                              # still well-formed: nothing broke out of the text
    h = render.html(r)
    p = _Tags()
    p.feed(h)
    assert 'script' not in p.tags and '&lt;script&gt;' in h


def test_many_paths_are_capped_and_said_to_be_capped():
    r = routed()
    r['paths'] = [dict(r['paths'][0], id=f'forward-{i}') for i in range(render.MAX_PATHS + 5)]
    s = render.svg(r)
    assert s.count('<g><title>') == render.MAX_PATHS * len(r['paths'][0]['hops']) and '5 more path(s)' in s


def test_unknown_format_is_refused():
    with pytest.raises(ValueError):
        render.render(routed(), 'png')


def test_the_cli_and_server_offer_the_visual_formats(tmp_path, monkeypatch):
    import json
    import server
    snap = two_routers(r1_extra='S        10.2.2.0/24 [1/0] via 10.12.0.2\n', r2_extra='S        10.1.1.0/24 [1/0] via 10.12.0.1\n')
    snap['collected_ms'] = NOW
    path = tmp_path / 's.json'
    path.write_text(json.dumps(snap))
    for k in ('REACHABILITY_TESTBED', 'REACHABILITY_BIGIP', 'REACHABILITY_INVENTORY', 'REACHABILITY_CACHE', 'REACHABILITY_APIC',
              'REACHABILITY_NETSCALER', 'REACHABILITY_FMC', 'REACHABILITY_ISE'):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv('REACHABILITY_SNAPSHOT', str(path))
    out = server.analyze_flow(source='10.1.1.10', destination='10.2.2.10', protocol='tcp', port=22, visual='mermaid')
    assert out['outcome'] == 'result' and out['visual']['format'] == 'mermaid' and out['visual']['content'].startswith('flowchart LR')
    assert server.analyze_flow(source='10.1.1.10', destination='10.2.2.10', protocol='tcp', port=22, visual='gif')['outcome'] == 'invalid_request'
    import analyze as cli
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert cli.main(['--json', '--snapshot', str(path), '--output', 'svg',
                         '{"source":"10.1.1.10","destination":"10.2.2.10","protocol":"tcp","port":22}']) == 0
    ET.fromstring(buf.getvalue())
