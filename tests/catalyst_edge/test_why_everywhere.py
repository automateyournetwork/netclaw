"""Why? on EVERY card of /edge: the page, the extension registry and the explain endpoint must agree, so a new card cannot miss it."""
import re
import time

import card_ext
import explain_cards
import hud_page
from test_chat import signed

SCRIPT = re.compile(r"<script\b.*?</script>", re.S | re.I)


def page(tmp_path):
    c, rt, gw, inst = signed(tmp_path)
    r = c.get("/edge")
    assert r.status_code == 200
    return c, rt, r.text


def test_every_card_in_the_rendered_page_has_a_labelled_why_button(tmp_path):
    c, rt, text = page(tmp_path)
    cards = explain_cards.page_cards(text)
    html_only = SCRIPT.sub("", text)
    assert len(cards) == html_only.count('<div class="card'), "a card whose <h2> does not directly follow its opening tag cannot be given a Why? button"
    assert len(cards) >= 40
    assert [x["title"] for x in cards if not x["why"]] == []
    for h2 in re.findall(r"<h2[^>]*>.*?</h2>", html_only, re.S):
        if "whybtn" in h2:
            assert re.search(r"<button[^>]*class=whybtn[^>]*data-why=\"?[^\" >]+[^>]*aria-label=\"[^\"]+\"[^>]*>Why\?</button>", h2), h2   # labelled, not icon only


def test_every_extension_card_id_has_a_button_and_an_explain_target(tmp_path):
    c, rt, text = page(tmp_path)
    targets = {x["why"] for x in explain_cards.page_cards(text)}
    ids = set(card_ext.registry())
    assert len(ids) >= 17 and {"cdp", "stp", "hardware", "protocols", "vrf", "monitors", "tokens", "netflow", "qos", "qosq", "trends", "ioxapp",
                               "l2stability", "controlplane", "physical", "identity", "time"} <= ids
    on_dashboard = {c for c in ids if getattr(card_ext.registry()[c], "DASHBOARD", True) is not False}   # data-only cards (stptree) have no dashboard card
    assert on_dashboard <= targets, on_dashboard - targets
    for cid in sorted(ids):
        r = c.get(f"/edge/api/explain?card={cid}")
        assert r.status_code == 200, (cid, r.text)
        d = r.json()
        assert d["ok"] and d["card"] == cid and d["title"] and d["verdict"] and d["reason"] and "measured" in d and isinstance(d["would_change"], list), cid
        assert isinstance(d["commands"], list) and isinstance(d["findings"], list) and isinstance(d["values"], list), cid


def test_every_why_target_in_the_page_resolves_and_core_catalogue_is_complete(tmp_path):
    c, rt, text = page(tmp_path)
    cards = explain_cards.page_cards(text)
    ext_keys = set(card_ext.registry())
    for x in cards:
        r = c.get(f"/edge/api/explain?card={x['why']}")
        assert r.status_code == 200 and r.json()["ok"], (x["title"], x["why"], r.text[:200])
    core_in_page = {x["why"] for x in cards if x["why"] not in ext_keys and x["why"] in explain_cards.CORE}
    unmapped = {x["why"] for x in cards if x["why"] not in ext_keys} - set(explain_cards.CORE) - {"cpu", "memory", "temperature", "feeds", "security"}
    assert unmapped == set(), unmapped
    assert explain_cards.core_keys() <= {x["why"] for x in cards}, explain_cards.core_keys() - {x["why"] for x in cards}
    assert len(core_in_page) >= 18


def test_javascript_templates_and_late_cards_are_covered_too():
    src = hud_page.PAGE
    # every card the script draws carries its own button ...
    for m in re.finditer(r"""<div class="card[^"]*"[^>]*><h2>(.*?)</h2>""", src):
        if "'+" in m.group(0):
            assert "whybtn" in m.group(1), m.group(0)[:120]
    # ... and a guard adds one to anything that still lacks it (cards created later)
    assert "function whyEnsure" in src and "MutationObserver" in src and "whyEnsure();" in src


def test_ensure_why_is_idempotent_skips_scripts_and_keys_are_stable():
    frag = ('<div class="card c4" id=abcard><h2>A &middot; B <button class=ondemand>Check now</button></h2>x</div>'
            '<div class="card c4" data-cap=vitals.disk><h2>Disk</h2></div>'
            '<div class="card c4" id="ext_foo"><h2>Foo</h2></div>'
            '<script>const t=\'<div class="card c4"><h2>Js</h2></div>\';</script>')
    once = explain_cards.ensure_why(frag)
    assert explain_cards.ensure_why(once) == once
    assert once.count("data-why=") == 3 and 'data-why="abcard"' in once and 'data-why="vitals_disk"' in once and 'data-why="foo"' in once
    assert '<script>const t=\'<div class="card c4"><h2>Js</h2></div>\';</script>' in once       # script text untouched


def test_unknown_ids_still_404_and_bad_ids_400(tmp_path):
    c, rt, gw, inst = signed(tmp_path)
    assert c.get("/edge/api/explain?card=nosuchcard").status_code == 404
    assert c.get("/edge/api/explain?card=a b").status_code == 400
    assert c.get("/edge/api/explain").status_code == 400


def test_extension_explain_uses_the_cards_own_data_sentence_and_findings(tmp_path, monkeypatch):
    c, rt, gw, inst = signed(tmp_path)
    data = ({"available": True, "summary": "The container is running.", "uptime_s": 4000, "ports": ["a", "b"],
                                                "findings": [{"severity": "warning", "text": "Disk is 90% full", "evidence": "flash 90%"},
                                                             {"severity": "ok", "text": "Memory fine", "evidence": ""}]})
    monkeypatch.setattr(card_ext.registry()["ioxapp"], "collect", lambda rt_: data)      # a background poster may refresh the cache mid-test
    card_ext._CACHE["ioxapp"] = (time.time(), data)
    try:
        d = c.get("/edge/api/explain?card=ioxapp").json()
    finally:
        card_ext._CACHE.pop("ioxapp", None)
    assert d["verdict"] == "warn" and d["tone"] == "warn" and "Disk is 90% full" in d["reason"]
    assert [f["severity"] for f in d["findings"]] == ["warning", "ok"]
    labels = {v["label"]: v["value"] for v in d["values"]}
    assert labels["uptime_s"] == "4000" and labels["ports"].startswith("2 item(s)")
    assert d["measured_ago_s"] is not None and any("Resolve" in w for w in d["would_change"])


def test_extension_explain_of_an_unreadable_card_is_unknown_not_healthy(tmp_path, monkeypatch):
    c, rt, gw, inst = signed(tmp_path)
    bad = {"available": False, "error": "switch not reachable"}
    monkeypatch.setattr(card_ext.registry()["stp"], "collect", lambda rt_: bad)
    card_ext._CACHE["stp"] = (time.time(), bad)
    try:
        d = c.get("/edge/api/explain?card=stp").json()
    finally:
        card_ext._CACHE.pop("stp", None)
    assert d["verdict"] == "unknown" and "could not be read" in d["reason"] and "switch not reachable" in d["reason"]
    assert any(x.startswith("show ") for x in d["commands"])         # the names of what was read, from the card's own code
