import importlib.util, json, pathlib, tarfile
S = importlib.util.spec_from_file_location("catclaw_kit", pathlib.Path(__file__).resolve().parents[2] / "scripts" / "catalyst-edge" / "catclaw_kit.py")
K = importlib.util.module_from_spec(S); S.loader.exec_module(K)


def test_pins_are_full_commit_ids_and_secret_names_are_refused():
    reviewed = json.loads((K.ROOT / "config/fastmcp-external-patches.json").read_text())["components"]
    commits = {item["directory"]: item["reviewed_commit"] for item in reviewed.values()}
    assert set(K.PINS) == {"mcp-nvd", "netbox-mcp-server", "subnet-calculator-mcp"}
    assert all(sha == commits[name] for name, (_, sha) in K.PINS.items())
    assert all(len(v[1]) == 40 and v[0].startswith("https://github.com/") for v in K.PINS.values())
    for bad in (".env", "a/.env.local", "x/server.key", "k.pem", "slack.env", "a/secret-token.txt"):
        assert K.SECRETISH.search(bad), bad
    for ok in ("scripts/catalyst_edge.py", "config/installer-sources.json", ".env.example".replace(".env.example", "env_notes.md")):
        assert not K.SECRETISH.search(ok), ok


def test_kit_files_exist_in_the_repository():
    for f in ("risk_bootstrap.py", "risk_init.py", "ps-shim"):
        assert (K.ROOT / "deploy/catalyst-edge" / f).is_file()


def test_kit_ships_local_pyats_lite_and_only_pinned_upstreams(tmp_path, monkeypatch):
    def fake_fetch(name, tmp):
        directory = pathlib.Path(tmp) / name
        directory.mkdir()
        (directory / "marker").write_text(name)
        return directory

    monkeypatch.setattr(K, "fetch_pinned", fake_fetch)
    monkeypatch.setattr(K, "tracked", lambda path: [path + "/server.py"] if path == "mcp-servers/pyats-lite-mcp" else [])
    assert K.main([str(tmp_path), "--no-hud"]) == 0
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["pinned_upstream"] == {name: pin[1] for name, pin in K.PINS.items()}
    with tarfile.open(tmp_path / "risk-src.tgz") as archive:
        assert set(archive.getnames()) == {
            "mcp-servers/pyats-lite-mcp/server.py",
            *(f"mcp-servers/{name}/marker" for name in K.PINS),
        }
