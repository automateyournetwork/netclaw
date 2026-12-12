"""A loopback stand-in for the official NetScaler MCP server (spec 218 tests).

Same tool names and signatures as the pinned upstream image (discovery mode):
`discover_tool(query, top_k=0, category="")` and
`execute_tool(tool_name, arguments=None)`, both returning JSON text, served as
stateless Streamable HTTP at /mcp, optionally over TLS with a test CA.
"""
from __future__ import annotations

import datetime
import ipaddress
import socket
import threading
import time
from pathlib import Path


def make_tls(directory: Path, host: str = "127.0.0.1"):
    """Write ca.pem, server.crt, server.key (and other-ca.pem) for a loopback server."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    now = datetime.datetime.now(datetime.timezone.utc)

    def ca(name):
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
                .not_valid_after(now + datetime.timedelta(days=1))
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                             data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                             crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .sign(key, hashes.SHA256()))
        return key, cert

    ca_key, ca_cert = ca("netclaw-test-ca")
    _, other_cert = ca("unrelated-ca")
    key = ec.generate_private_key(ec.SECP256R1())
    try:
        san = x509.IPAddress(ipaddress.ip_address(host))
    except ValueError:
        san = x509.DNSName(host)
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)]))
            .issuer_name(ca_cert.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=5)).not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([san]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    directory.mkdir(parents=True, exist_ok=True)
    pem = serialization.Encoding.PEM
    (directory / "ca.pem").write_bytes(ca_cert.public_bytes(pem))
    (directory / "other-ca.pem").write_bytes(other_cert.public_bytes(pem))
    (directory / "server.crt").write_bytes(cert.public_bytes(pem))
    (directory / "server.key").write_bytes(key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                                              serialization.NoEncryption()))
    return directory


def build(nitro):
    from fastmcp import FastMCP
    server = FastMCP("NetScaler ADC MCP Server (mock)")

    @server.tool(name="discover_tool")
    def discover_tool(query: str, top_k: int = 0, category: str = "") -> str:
        return nitro.discover(query, top_k or 10, category)

    @server.tool(name="execute_tool")
    def execute_tool(tool_name: str, arguments: dict | None = None) -> str:
        return nitro.execute(tool_name, arguments)
    return server


class Running:
    def __init__(self, nitro, tls_dir: Path | None = None, token: str | None = None):
        import uvicorn
        app = build(nitro).http_app(path="/mcp", stateless_http=True)
        if token:
            inner = app

            async def guarded(scope, receive, send):
                if scope["type"] == "http":
                    headers = dict(scope.get("headers") or [])
                    if headers.get(b"authorization") != f"Bearer {token}".encode():
                        await send({"type": "http.response.start", "status": 401, "headers": []})
                        await send({"type": "http.response.body", "body": b""})
                        return
                await inner(scope, receive, send)
            app = guarded
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        kwargs = {}
        if tls_dir:
            kwargs = {"ssl_certfile": str(tls_dir / "server.crt"), "ssl_keyfile": str(tls_dir / "server.key")}
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error",
                                                    lifespan="on", **kwargs))
        self.scheme = "https" if tls_dir else "http"
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def url(self):
        return f"{self.scheme}://127.0.0.1:{self.port}/mcp"

    def __enter__(self):
        self.thread.start()
        deadline = time.time() + 15
        while not self.server.started and time.time() < deadline:
            time.sleep(0.05)
        assert self.server.started, "mock upstream did not start"
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=10)
