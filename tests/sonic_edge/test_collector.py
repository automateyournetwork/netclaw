import json
from pathlib import Path

from collector import collect_once, write_snapshot
from conftest import FIXTURES


def test_collect_from_fixtures(tmp_path):
    payload = collect_once(str(FIXTURES))
    assert payload["ok"] is True
    assert "SONiC" in payload["commands"]["version"]["stdout"]
    assert "Accton-AS7726-32X" in payload["commands"]["platform"]["stdout"]
    assert payload["commands"]["interfaces"]["ok"] is True
    assert payload["redis"]["STATE_DB:DEVICE_METADATA|localhost"]["ok"] is True
    out = tmp_path / "snapshot.json"
    write_snapshot(out, payload)
    loaded = json.loads(out.read_text())
    assert loaded["schema"] == 1
    assert Path(out).stat().st_mode & 0o777 == 0o644


def test_missing_fixture_is_an_error_not_an_empty_table(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    payload = collect_once(str(empty))
    assert payload["ok"] is False
    assert payload["commands"]["version"]["ok"] is False
    assert payload["commands"]["version"]["stdout"] == ""
