"""Spec 211 regressions for rag-mcp: F-008 (URL SSRF incl. redirects and
resolved addresses), F-010 (backslash intake names), F-011 (snapshot size cap)
and F-016 (local credential files). Live parts use a real http.server on
127.0.0.1; nothing leaves the host."""
import http.server
import importlib
import sys
import threading
from pathlib import Path, PureWindowsPath

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "rag-mcp"))

from ingestion import url_fetcher  # noqa: E402
from ingestion.path_policy import ingest_path_refusal, resolve_for_ingest  # noqa: E402
from ingestion.url_fetcher import FetchError, address_refusal, fetch, filename_for_url  # noqa: E402


@pytest.fixture(autouse=True)
def clean_policy_env(monkeypatch):
    for name in ("RAG_URL_ALLOW_PRIVATE", "RAG_URL_ALLOWED_NETS", "RAG_INGEST_ALLOWED_ROOTS",
                 "RAG_URL_ALLOW_PROXY"):
        monkeypatch.delenv(name, raising=False)
    for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def fixture_server():
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            port = self.server.server_address[1]
            if self.path == "/secret":
                body = b"INTERNAL-ONLY token=abc123"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            targets = {
                "/to-metadata": "http://169.254.169.254/latest/meta-data/",
                "/to-loopback-name": f"http://localhost:{port}/secret",
                "/to-other-loopback": f"http://127.0.0.2:{port}/secret",
                "/to-self": f"http://127.0.0.1:{port}/secret",
                "/to-file": "file:///etc/passwd",
            }
            if self.path in targets:
                self.send_response(302)
                self.send_header("Location", targets[self.path])
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", hits
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------- F-008 policy
@pytest.mark.parametrize("address", [
    "169.254.169.254", "169.254.170.2", "fd00:ec2::254", "100.100.100.200",
    "169.254.1.1", "fe80::1", "0.0.0.0", "::", "224.0.0.1", "ff02::1",
])
def test_metadata_link_local_and_non_routable_always_refused(address, monkeypatch):
    monkeypatch.setenv("RAG_URL_ALLOW_PRIVATE", "true")
    assert address_refusal(address)


@pytest.mark.parametrize("address", [
    "2002:a9fe:a9fe::1",                       # 6to4 wrapping 169.254.169.254
    "64:ff9b::a9fe:a9fe",                      # NAT64 wrapping 169.254.169.254
    "2001:0:4136:e378:8000:63bf:5601:5601",    # Teredo, client 169.254.169.254 (obfuscated)
])
def test_ipv4_embedded_in_ipv6_is_judged_by_its_ipv4(address, monkeypatch):
    monkeypatch.setenv("RAG_URL_ALLOW_PRIVATE", "true")
    assert address_refusal(address) == "cloud metadata service"


def test_environment_proxy_needs_explicit_opt_in(fixture_server, monkeypatch):
    base, hits = fixture_server
    monkeypatch.setenv("RAG_URL_ALLOWED_NETS", "127.0.0.1/32")
    monkeypatch.setenv("HTTP_PROXY", base)  # the fixture doubles as the proxy
    with pytest.raises(FetchError, match="RAG_URL_ALLOW_PROXY"):
        fetch(f"{base}/secret", timeout=3)
    assert hits == []
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")  # bypassed proxy: direct, fully checked
    assert fetch(f"{base}/secret", timeout=3)[0].startswith(b"INTERNAL-ONLY")
    monkeypatch.delenv("NO_PROXY")
    monkeypatch.setenv("RAG_URL_ALLOW_PROXY", "true")
    with pytest.raises(FetchError):  # the fixture is not a real proxy: 404 on the absolute URL
        fetch(f"{base}/secret", timeout=3)
    assert hits[-1].startswith("http://")  # the request really went through the proxy


@pytest.mark.parametrize("address", ["127.0.0.1", "::1", "10.1.2.3", "172.16.0.9",
                                     "192.168.1.1", "fd12:3456::1", "100.64.0.1",
                                     "::ffff:127.0.0.1"])
def test_private_needs_operator_opt_in(address, monkeypatch):
    assert "RAG_URL_ALLOW_PRIVATE" in address_refusal(address)
    monkeypatch.setenv("RAG_URL_ALLOW_PRIVATE", "true")
    assert address_refusal(address) is None


def test_public_allowed_and_explicit_net_overrides(monkeypatch):
    assert address_refusal("93.184.215.14") is None
    assert address_refusal("2606:4700::1111") is None
    monkeypatch.setenv("RAG_URL_ALLOWED_NETS", "10.9.0.0/16, not-a-net")
    assert address_refusal("10.9.1.1") is None
    assert address_refusal("10.8.1.1")


def test_every_resolved_address_is_checked(monkeypatch):
    monkeypatch.setattr(url_fetcher, "_resolve_host", lambda host, port: ["93.184.215.14", "10.0.0.5"])
    with pytest.raises(FetchError, match="10.0.0.5"):
        fetch("https://mixed.example/doc")


def test_non_http_scheme_refused():
    with pytest.raises(FetchError, match="only http and https"):
        fetch("file:///etc/passwd")


def test_loopback_fetch_refused_by_default_without_connecting(fixture_server):
    base, hits = fixture_server
    for url in (f"{base}/secret", base.replace("127.0.0.1", "localhost") + "/secret"):
        with pytest.raises(FetchError, match="loopback/private"):
            fetch(url, timeout=3)
    assert hits == []


def test_loopback_fetch_allowed_with_operator_opt_in(fixture_server, monkeypatch):
    base, hits = fixture_server
    monkeypatch.setenv("RAG_URL_ALLOW_PRIVATE", "true")
    assert fetch(f"{base}/secret", timeout=3) == (b"INTERNAL-ONLY token=abc123", "text/plain")
    # Same-policy redirects are still followed.
    assert fetch(f"{base}/to-self", timeout=3)[0].startswith(b"INTERNAL-ONLY")


@pytest.mark.parametrize("path,needle", [
    ("/to-metadata", "169.254.169.254"),
    ("/to-other-loopback", "127.0.0.2"),
    ("/to-file", "only http and https"),
])
def test_every_redirect_hop_is_rechecked(fixture_server, monkeypatch, path, needle):
    base, hits = fixture_server
    # Only the fixture itself is trusted; each hop must pass the policy again.
    monkeypatch.setenv("RAG_URL_ALLOWED_NETS", "127.0.0.1/32")
    with pytest.raises(FetchError, match=needle.replace(".", r"\.")):
        fetch(f"{base}{path}", timeout=3)
    assert hits == [path]


def test_redirect_to_metadata_refused_even_with_private_opt_in(fixture_server, monkeypatch):
    base, hits = fixture_server
    monkeypatch.setenv("RAG_URL_ALLOW_PRIVATE", "true")
    with pytest.raises(FetchError, match="cloud metadata"):
        fetch(f"{base}/to-metadata", timeout=3)


def test_connected_peer_is_rechecked_against_rebinding():
    class Stream:
        def get_extra_info(self, key):
            return ("127.0.0.1", 80) if key == "server_addr" else None

    class Response:
        extensions = {"network_stream": Stream()}

    with pytest.raises(FetchError, match="connected to 127.0.0.1"):
        url_fetcher._check_connected_peer("https://rebind.example/", Response())


# ---------------------------------------------------------------- F-010
@pytest.mark.parametrize("url", [
    "http://attacker.example/..\\..\\windows\\win.ini",
    "http://attacker.example/a/..%5c..%5cboot.ini",
    "http://attacker.example:8080/",
    "http://attacker.example/x/..",
])
def test_intake_name_is_a_single_portable_component(url):
    name = filename_for_url(url, "text/plain")
    assert "/" not in name and "\\" not in name and ":" not in name
    intake = PureWindowsPath("C:/Users/op/.openclaw/rag/intake/url-x")
    assert (intake / name).parent == intake
    assert name.startswith("url_")


# ---------------------------------------------------------------- F-016
@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    for rel, data in {
        ".ssh/id_rsa": "-----BEGIN OPENSSH PRIVATE KEY-----",
        ".docker/config.json": '{"auths": {"x": {"auth": "c2VjcmV0"}}}',
        ".config/gcloud/application_default_credentials.json": '{"private_key": "x"}',
        ".openclaw/openclaw.json": '{"token": "x"}',
        ".openclaw/workspace/output/report.md": "# report",
        "docs/guide.md": "# guide",
        "docs/.env": "A=1",
        "docs/server.key": "k",
        ".claude/.credentials.json": '{"claudeAiOauth": {"accessToken": "x"}}',
        ".config/github-copilot/apps.json": '{"github.com": {"oauth_token": "x"}}',
        ".codex/auth.json": '{"tokens": "x"}',
        ".netrc": "machine x login y password z",
        ".npmrc": "//registry.npmjs.org/:_authToken=x",
        ".pypirc": "[pypi]\npassword = x",
        ".git-credentials": "https://u:p@github.com",
        ".secretdir/report.md": "# looks like a document",
        "Library/Application Support/SomeApp/session.json": '{"token": "x"}',
        "Library/Keychains/login.keychain-db": "x",
        "notes/plain.md": "# plain",
    }.items():
        p = h / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data)
    (h / "docs/notes.md").symlink_to(h / ".ssh/id_rsa")
    (h / "docs/cfg.json").symlink_to(h / ".docker/config.json")
    (h / "docs/linkdir").symlink_to(h / ".secretdir")          # parent-directory symlink
    (h / "docs/notes-alias").symlink_to(h / "notes")           # benign parent symlink
    monkeypatch.setenv("HOME", str(h))
    return h


@pytest.mark.parametrize("rel", [
    ".ssh/id_rsa", ".docker/config.json", ".config/gcloud/application_default_credentials.json",
    ".openclaw/openclaw.json", "docs/.env", "docs/server.key", "docs/notes.md", "docs/cfg.json",
    ".claude/.credentials.json", ".config/github-copilot/apps.json", ".codex/auth.json",
    ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".secretdir/report.md",
    "docs/linkdir/report.md", "Library/Application Support/SomeApp/session.json",
    "Library/Keychains/login.keychain-db",
])
def test_credential_files_refused(home, tmp_path, rel):
    assert ingest_path_refusal(home / rel, tmp_path / "rag", home=home)


@pytest.mark.parametrize("rel", ["docs/guide.md", ".openclaw/workspace/output/report.md",
                                 "docs/notes-alias/plain.md"])
def test_ordinary_documents_still_allowed(home, tmp_path, rel):
    assert ingest_path_refusal(home / rel, tmp_path / "rag", home=home) is None


def test_data_dir_and_allowed_roots(home, tmp_path):
    data = home / ".openclaw" / "rag"
    (data / "intake").mkdir(parents=True)
    staged = data / "intake" / "upload.md"
    staged.write_text("# staged")
    assert ingest_path_refusal(staged, data, home=home) is None
    assert ingest_path_refusal(home / "docs/guide.md", data, home=home,
                               allowed_roots=[tmp_path / "elsewhere"]) == "outside RAG_INGEST_ALLOWED_ROOTS"


def test_credential_names_refused_outside_home_and_inside_allowed_roots(home, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    for name in (".credentials.json", "credentials.json", ".netrc", "auth.json", "x.keychain-db",
                 ".hidden-notes.md"):
        (outside / name).write_text("x")
        assert ingest_path_refusal(outside / name, tmp_path / "rag", home=home), name
    # An operator-named root may contain a hidden directory, but key names stay refused.
    root = home / ".kb"
    root.mkdir()
    (root / "design.md").write_text("# design")
    (root / ".env").write_text("A=1")
    assert ingest_path_refusal(root / "design.md", tmp_path / "rag", home=home,
                               allowed_roots=[root]) is None
    assert ingest_path_refusal(root / ".env", tmp_path / "rag", home=home, allowed_roots=[root])


def test_resolved_path_is_what_gets_parsed(home, tmp_path):
    real, refusal = resolve_for_ingest(home / "docs/notes-alias/plain.md", tmp_path / "rag", home=home)
    assert refusal is None and real == (home / "notes/plain.md").resolve()


def test_system_paths_refused(tmp_path):
    hosts = Path("/etc/hosts")
    if hosts.exists():
        assert ingest_path_refusal(hosts, tmp_path)


# ---------------------------------------------------------------- server wiring
@pytest.fixture(scope="module")
def server(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("RAG_DATA_DIR", str(tmp_path_factory.mktemp("rag-211")))
        yield importlib.import_module("rag_mcp_server")


def test_rag_ingest_refuses_credential_store(server, home):
    result = server._do_ingest(str(home / ".docker/config.json"))
    assert result["error"]["code"] == "PATH_REFUSED"
    result = server._do_ingest(str(home / "docs/cfg.json"))
    assert result["error"]["code"] == "PATH_REFUSED"


def test_rag_ingest_parses_the_judged_resolved_path(server, home, monkeypatch):
    seen = []

    def parse(path, *args):
        seen.append(Path(path))
        raise server.IngestError("PARSE_FAILED", "stop")
    monkeypatch.setattr(server, "parse_file", parse)
    server._do_ingest(str(home / "docs/notes-alias/plain.md"))
    assert seen == [(home / "notes/plain.md").resolve()]
    result = server._do_ingest(str(home / "docs/linkdir/report.md"))
    assert result["error"]["code"] == "PATH_REFUSED" and len(seen) == 1


def test_rag_snapshot_oversize_refused_before_scrub(server, monkeypatch):
    monkeypatch.setattr(server.config, "MAX_DOC_MB", 1)
    called = []
    monkeypatch.setattr(server, "scrub", lambda text: called.append(1) or (text, {}))
    result = server._do_snapshot("big", "A" * (1024 * 1024 + 1), "test")
    assert result["error"]["code"] == "SIZE_LIMIT_EXCEEDED"
    result = server._do_snapshot("big", "\u00e9" * (600 * 1024), "test")  # 1.2 MB encoded
    assert result["error"]["code"] == "SIZE_LIMIT_EXCEEDED"
    assert called == []


def test_rag_ingest_url_refuses_metadata(server):
    result = server._do_ingest_url("http://169.254.169.254/latest/meta-data/")
    assert result["error"]["code"] == "FETCH_FAILED"
    assert "cloud metadata" in result["error"]["message"]
