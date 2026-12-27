"""The rendered /edge page (core script + every extension card's JS + the startup strip) must be syntactically valid JavaScript.
A single slipped character in hud_page.py or an ext card silently kills the whole dashboard, and no Python test notices."""
import re
import shutil
import subprocess

import pytest

from test_why_everywhere import page

SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script>", re.S | re.I)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_every_script_on_the_rendered_edge_page_parses(tmp_path):
    c, rt, text = page(tmp_path)
    blocks = [b for b in SCRIPT.findall(text) if b.strip()]
    assert blocks, "the page has no script at all"
    for n, body in enumerate(blocks):
        f = tmp_path / f"block{n}.js"
        f.write_text("(async()=>{\n" + body + "\n})")
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, f"script block {n} does not parse:\n{r.stderr[:600]}"
