"""Builder tests and their data must never ship in an Edge install."""

from pathlib import Path

from nxos import app, answer
from runtime import Runtime


def test_no_embedded_qualification_or_historical_commands(env, operator):
    runtime = Runtime(env)
    portal = app.build_nexus(runtime, lambda request: operator, None, None, "offline")
    paths = {r.path for r in portal.routes}
    assert {"/edge", "/viz", "/edge/viz", "/edge/api/nexus", "/edge/api/compare"} <= paths
    forbidden = ("scenarios", "qualification", "replay.py")
    assert not any(token in path for path in paths for token in forbidden)
    root = Path(app.__file__).parent
    assert not any(
        token in p.name for p in root.rglob("*") if "__pycache__" not in p.parts for token in forbidden
    )
    for source in [root / "app.py", Path(answer.__file__), *app.STATIC.glob("*")]:
        assert "scenario" not in source.read_text().lower()
    assert "report" not in runtime.nexus_snapshot()
