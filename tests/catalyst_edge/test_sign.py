import importlib.util
import io
import shutil
import tarfile
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("catalyst_edge_sign", Path(__file__).resolve().parents[2] / "scripts/catalyst-edge/catalyst_edge_sign.py")
sign = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sign)


def test_manifest_is_sorted_ovf_style():
    mf = sign.build_manifest({"b": b"2", "a": b"1"}).decode().splitlines()
    assert mf[0].startswith("SHA256(a)= ") and mf[1].startswith("SHA256(b)= ")
    assert mf[0].endswith(sign.file_digest(b"1"))


def test_manifest_sha1_label():
    assert sign.build_manifest({"a": b"1"}, "sha1").decode().startswith("SHA1(a)= ")


def test_package_cert_layout_and_pem_check():
    pem = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    lines = sign.build_package_cert("abcd", pem).decode().splitlines()
    assert lines[0] == "SHA256(package.mf)= abcd" and lines[1] == "-----BEGIN CERTIFICATE-----"
    with pytest.raises(ValueError):
        sign.build_package_cert("abcd", "not a cert")


def test_package_yaml_is_docker_type():
    y = sign.build_package_yaml("netclaw_edge", "1.0", "rootfs.tar").decode()
    assert "type: docker" in y and "name: netclaw_edge" in y and "rootfs: rootfs.tar" in y


def test_tar_is_deterministic_and_flat():
    m = {"package.yaml": b"x", "rootfs.tar": b"y"}
    assert sign.make_tar(m) == sign.make_tar(m)
    names = tarfile.open(fileobj=io.BytesIO(sign.make_tar(m))).getnames()
    assert names == ["package.yaml", "rootfs.tar"]


def test_trust_anchor_info():
    assert sign.build_trust_anchor_info() == b"iox app root ca v1\n"


@pytest.mark.skipif(not shutil.which("openssl"), reason="openssl missing")
def test_end_to_end_sign_and_verify(tmp_path):
    d = tmp_path / "sig"
    pki = sign.ensure_lab_pki(d)
    assert oct(d.stat().st_mode & 0o777) == "0o700"
    assert oct(pki["key"].stat().st_mode & 0o777) == "0o600"
    sign._ssl("verify", "-CAfile", str(pki["ca_cert"]), str(pki["cert"]))
    mf = sign.build_manifest({"package.yaml": b"x"})
    sig = sign.sign_bytes(pki["key"], mf, "sha256")
    assert sign.verify_bytes(pki["cert"], mf, sig, "sha256", tmp_path)
    assert not sign.verify_bytes(pki["cert"], mf + b"x", sig, "sha256", tmp_path)
    # second call must not regenerate
    before = pki["key"].read_bytes()
    sign.ensure_lab_pki(d)
    assert pki["key"].read_bytes() == before
