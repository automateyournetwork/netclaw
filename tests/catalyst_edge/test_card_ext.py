"""card_ext: a feature drops in ext_<name>.py and becomes a card + a guarded read-only route; a broken one never breaks the page."""
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"
sys.path.insert(0, str(SRC))
import card_ext  # noqa: E402


def _install(tmp_path, monkeypatch, files):
    for name, body in files.items():
        (tmp_path / name).write_text(body)
    monkeypatch.setattr(card_ext, "__file__", str(tmp_path / "card_ext.py"))
    sys.path.insert(0, str(tmp_path))
    card_ext.reset()
    return lambda: (sys.path.remove(str(tmp_path)), [sys.modules.pop(n[:-3], None) for n in files], card_ext.reset())


GOOD = '''ID = "demo"
TITLE = "Demo <b>"
WIDTH = 4
HTML = '<div id="demo_body"></div>'
JS = "d => { document.getElementById('demo_body').textContent = d.value }"
def collect(rt):
    return {"available": True, "value": rt}
'''


def test_good_card_renders_html_and_js_and_collects(tmp_path, monkeypatch):
    undo = _install(tmp_path, monkeypatch, {"ext_demo.py": GOOD})
    try:
        assert 'id="ext_demo"' in card_ext.page_html() and "c4" in card_ext.page_html() and "&lt;b>" in card_ext.page_html()
        js = card_ext.page_js()
        assert '"demo":{every:30,render:(d => {' in js and "/edge/api/ext/" in js
        assert card_ext.collect("RT", "demo") == {"available": True, "value": "RT"}
        assert card_ext.collect("RT", "nope") is None
    finally:
        undo()


def test_broken_modules_are_skipped_and_reported_and_collect_errors_never_raise(tmp_path, monkeypatch):
    bad_syntax = "ID = 'x'\nthis is not python"
    no_js = 'ID = "nojs"\nTITLE = "t"\nJS = ""\ndef collect(rt): return {}\n'
    boom = GOOD.replace('ID = "demo"', 'ID = "boom"').replace('return {"available": True, "value": rt}', 'raise RuntimeError("device offline")')
    undo = _install(tmp_path, monkeypatch, {"ext_a.py": bad_syntax, "ext_b.py": no_js, "ext_boom.py": boom})
    try:
        assert set(card_ext.registry()) == {"boom"} and len(card_ext.problems()) == 2
        out = card_ext.collect("RT", "boom")
        assert out["available"] is False and "device offline" in out["error"]
    finally:
        undo()


def test_the_edge_page_and_route_are_wired(tmp_path):
    from test_chat import setup, login   # same fixtures the chat tests use
    c, rt, gw = setup(tmp_path)
    assert c.get("/edge/api/ext/demo").status_code in (401, 303)            # session guarded
    assert login(c, "admin").status_code == 303
    assert c.get("/edge/api/ext/does_not_exist").status_code == 404
    page = c.get("/edge").text
    assert "<!--EXT_CARDS-->" not in page and "/*EXT_JS*/" not in page and "const EXTC=" in page
