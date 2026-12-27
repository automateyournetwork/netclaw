"""Jev (api.typesafe.ai) is reachable through the tunnel only when the owner configured a key; the key is never read out."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import catalyst_edge_rebuild as rb  # noqa: E402


def test_the_jev_host_is_allowed_only_when_a_key_is_configured(tmp_path):
    (tmp_path / "with").write_text("A=1\nJEV_API_KEY=abc\n")
    (tmp_path / "alias").write_text("TYPESAFE_API_KEY=abc\n")
    (tmp_path / "empty").write_text("JEV_API_KEY=\n")
    assert rb.optional_hosts(tmp_path / "with") == [rb.JEV_HOST] == rb.optional_hosts(tmp_path / "alias")
    assert rb.optional_hosts(tmp_path / "empty") == [] and rb.optional_hosts(tmp_path / "missing") == []


def test_allowed_hosts_never_contains_the_key_and_keeps_the_base_list(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "optional_hosts", lambda p=None: [rb.JEV_HOST])
    hosts = rb.allowed_hosts()
    assert rb.JEV_HOST in hosts and all(h in hosts for h in rb.BASE_HOSTS) and not any("abc" == h for h in hosts)
