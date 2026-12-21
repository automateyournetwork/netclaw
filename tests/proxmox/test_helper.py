"""Offline tests for scripts/lib/external-binary.sh (spec 286, FR-002/FR-003, SC-002)."""
import json
import os
import unittest

from common import ASSET, RELEASE_URL, TOP, VERSION, Case, build_tarball


class HelperTest(Case):
    def install(self, **env):
        return self.call("extbin_install proxmox", **env)

    def refused(self, result, code, text):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(text, result.stderr)
        self.assert_nothing_installed()

    def test_success_installs_and_records(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        root = self.proxmox_root() / "bin"
        self.assertTrue(os.access(root / VERSION / "rust-proxmoxmcp", os.X_OK))
        self.assertEqual(os.readlink(root / "current"), f"{VERSION}/rust-proxmoxmcp")
        info = json.loads((root / "installed.json").read_text())
        self.assertEqual((info["id"], info["version"]), ("proxmox", VERSION))
        self.assertEqual(info["cosign"]["version"], "3.1.3")
        self.assertEqual(self.call("extbin_current proxmox").stdout.strip(), VERSION)
        self.assertEqual(self.call("extbin_current other").stdout.strip(), "")
        self.assertEqual([p.name for p in self.runtime.glob(".extbin*")], [])

    def test_downloads_only_the_pinned_https_release(self):
        self.install()
        self.assertEqual(sorted(self.curl_urls()), sorted(f"{RELEASE_URL}/{ASSET}{s}" for s in ("", ".sha256", ".cosign.bundle")))

    def test_cosign_called_with_pinned_identity_after_hash_checks(self):
        self.install()
        log = (self.logs / "cosign.log").read_text()
        self.assertIn("verify-blob --bundle", log)
        self.assertIn("--certificate-oidc-issuer https://token.actions.githubusercontent.com", log)
        self.assertIn("mecmcp/", log)

    def test_unsupported_platform_refused_before_network(self):
        for field, value in (("FAKE_UNAME_S", "Darwin"), ("FAKE_UNAME_M", "aarch64")):
            result = self.install(**{field: value})
            self.refused(result, 2, "supports linux x86_64 only")
            self.assertEqual(self.curl_urls(), [])

    def test_empty_pin_refused_before_network(self):
        pins = json.loads(self.pins.read_text())
        pins["servers"]["proxmox"]["sha256"] = ""
        self.pins.write_text(json.dumps(pins))
        self.refused(self.install(), 2, "no sha256")
        self.assertEqual(self.curl_urls(), [])

    def test_shipped_pin_file_is_well_formed(self):
        from common import REAL_PINS
        pin = json.loads(REAL_PINS.read_text())["servers"]["proxmox"]
        self.assertRegex(pin["version"], r"^\d+\.\d+\.\d+$")
        self.assertRegex(pin["signature"]["identityRegexp"], "mecmcp")

    def test_tarball_sha_mismatch_vs_pin(self):
        self.publish(pin_sha="0" * 64)
        self.refused(self.install(), 3, "does not match the pin")
        self.assertNotIn("verify-blob", (self.logs / "cosign.log").read_text() if (self.logs / "cosign.log").exists() else "")

    def test_published_sha_mismatch(self):
        self.publish(published_sha="1" * 64)
        self.refused(self.install(), 3, "published .sha256")

    def test_cosign_failure(self):
        self.refused(self.install(FAKE_COSIGN_FAIL="1"), 3, "signature verification failed")

    def test_old_cosign_without_fallback_fetch_is_not_used(self):
        # cosign 2.x on PATH: the helper must try the pinned fallback (not in the fake release) and fail closed.
        self.refused(self.install(FAKE_COSIGN_VERSION="2.4.0"), 3, "no usable cosign")

    def test_download_failure(self):
        (self.release / f"{ASSET}.cosign.bundle").unlink()
        self.refused(self.install(), 4, "download failed")

    def test_unsafe_tar_members(self):
        cases = {
            "absolute": ("/tmp/nc286-evil", {}),
            "dotdot": (f"{TOP}/../../evil", {}),
            "symlink": (f"{TOP}/link", {"type": b"2", "linkname": "../../../etc/passwd"}),
            "hardlink": (f"{TOP}/hard", {"type": b"1", "linkname": "/etc/passwd"}),
        }
        for label, (name, attrs) in cases.items():
            with self.subTest(label):
                real = self.publish(tarball_kwargs={"extra": [(name, attrs, b"x")]})
                self.assertTrue(real)
                result = self.install()
                self.refused(result, 5, "extraction refused")
                self.assertFalse(os.path.exists("/tmp/nc286-evil"))

    def test_missing_binary_member(self):
        self.publish(tarball_kwargs={"with_binary": False, "extra": [(f"{TOP}/README", {}, b"x")]})
        self.refused(self.install(), 5, "binary not found")

    def test_wrong_version_reported(self):
        from common import FAKE_BINARY
        self.publish(tarball_kwargs={"binary_text": FAKE_BINARY.replace(VERSION, "1.0.0")})
        self.refused(self.install(), 5, "does not report pinned version")

    def test_failure_keeps_previous_install(self):
        self.assertEqual(self.install().returncode, 0)
        before = sorted(str(p) for p in self.runtime.rglob("*"))
        self.publish(published_sha="2" * 64)
        self.assertEqual(self.install().returncode, 3)
        self.assertEqual(sorted(str(p) for p in self.runtime.rglob("*")), before)
        self.assertEqual(self.call("extbin_current proxmox").stdout.strip(), VERSION)

    def test_failed_promotion_restores_previous_install(self):
        from common import executable
        self.assertEqual(self.install().returncode, 0)
        before = {str(p): (os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None)
                  for p in self.runtime.rglob("*")}
        # Reinstall the same version, failing the last rename (installed.json) after the swap began.
        executable(self.bin / "mv", '#!/bin/sh\ncase "$*" in *bin/installed.json*) exit 1;; esac\nexec /bin/mv "$@"\n')
        result = self.install()
        self.assertEqual(result.returncode, 5, result.stderr)
        self.assertIn("previous installation restored", result.stderr)
        after = {str(p): (os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None)
                 for p in self.runtime.rglob("*")}
        self.assertEqual(after, before)

    def test_malformed_pin_and_bad_id(self):
        self.assertEqual(self.call("extbin_install '../x'").returncode, 2)
        pins = json.loads(self.pins.read_text())
        pins["servers"]["proxmox"]["repo"] = "evil/../x"
        self.pins.write_text(json.dumps(pins))
        self.refused(self.install(), 2, "malformed")

    def test_temp_dir_is_private_and_output_has_no_environment(self):
        result = self.install(SECRET_TOKEN="do-not-print-me")
        self.assertNotIn("do-not-print-me", result.stdout + result.stderr)
        self.assertEqual(self.mode(self.proxmox_root() / "bin" / "installed.json") & 0o077, 0)

    def test_cosign_fallback_fetch_checks_hash(self):
        fake = b"fake-cosign"
        (self.release / "cosign-linux-amd64").write_bytes(fake)
        import hashlib
        pins = json.loads(self.pins.read_text())
        pins["tools"]["cosign"]["fallbackSha256"] = hashlib.sha256(fake).hexdigest()
        self.pins.write_text(json.dumps(pins))
        path_without_cosign = {"FAKE_COSIGN_VERSION": "2.4.0"}  # too old, so the pinned fetch is used
        result = self.call("extbin_cosign", **path_without_cosign)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip().endswith("tools/cosign-3.1.7"))
        pins["tools"]["cosign"]["fallbackSha256"] = "0" * 64
        self.pins.write_text(json.dumps(pins))
        (self.runtime / "tools" / "cosign-3.1.7").unlink()
        self.assertEqual(self.call("extbin_cosign", **path_without_cosign).returncode, 3)


if __name__ == "__main__":
    unittest.main()
