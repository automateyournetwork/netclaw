import importlib.util, pathlib
S = importlib.util.spec_from_file_location("catclaw_kit", pathlib.Path(__file__).resolve().parents[2] / "scripts" / "catalyst-edge" / "catclaw_kit.py")
K = importlib.util.module_from_spec(S); S.loader.exec_module(K)


def test_pins_are_full_commit_ids_and_secret_names_are_refused():
    assert len(K.PINS) == 4 and all(len(v[1]) == 40 and v[0].startswith("https://github.com/") for v in K.PINS.values())
    for bad in (".env", "a/.env.local", "x/server.key", "k.pem", "slack.env", "a/secret-token.txt"):
        assert K.SECRETISH.search(bad), bad
    for ok in ("scripts/catalyst_edge.py", "config/installer-sources.json", ".env.example".replace(".env.example", "env_notes.md")):
        assert not K.SECRETISH.search(ok), ok


def test_kit_files_exist_in_the_repository():
    for f in ("risk_bootstrap.py", "risk_init.py", "ps-shim"):
        assert (K.ROOT / "deploy/catalyst-edge" / f).is_file()
