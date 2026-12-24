"""spec 305 T005/T006: the unchanged spec 286 helper installs, and refuses, the `unifi` pin."""
import json
import os
import subprocess
import unittest

import common
from common import ASSET, TOP, VERSION, px

INSTALL_STEPS = common.ROOT / "scripts" / "lib" / "install-steps.sh"


class HelperTest(common.Case):
    def install(self, **env):
        """Run `extbin_install unifi` against the fakes."""
        return self.call("extbin_install unifi", **env)

    def unifi_root(self):
        return self.runtime / "unifi"

    def assert_nothing_installed(self):
        self.assertFalse(self.unifi_root().exists(), list(self.runtime.rglob("*")))
        self.assertEqual([p.name for p in self.runtime.glob(".extbin*")], [])

    def refused(self, result, code, text):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(text, result.stderr)
        self.assert_nothing_installed()

    def test_success_installs_and_records(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        root = self.unifi_root() / "bin"
        self.assertTrue(os.access(root / VERSION / "rustunifimcp", os.X_OK))
        self.assertTrue((root / VERSION / "BUILD-INFO").is_file())
        self.assertEqual(os.readlink(root / "current"), f"{VERSION}/rustunifimcp")
        info = json.loads((root / "installed.json").read_text())
        self.assertEqual((info["id"], info["version"]), ("unifi", VERSION))
        self.assertEqual(self.call("extbin_current unifi").stdout.strip(), VERSION)

    def test_unsupported_platform_refused_before_network(self):
        for field, value in (("FAKE_UNAME_S", "Darwin"), ("FAKE_UNAME_M", "aarch64")):
            self.refused(self.install(**{field: value}), 2, "supports linux x86_64 only")
            self.assertEqual(self.curl_urls(), [])

    def test_empty_pin_refused_before_network(self):
        pins = json.loads(self.pins.read_text())
        pins["servers"]["unifi"]["sha256"] = ""
        self.pins.write_text(json.dumps(pins))
        self.refused(self.install(), 2, "no sha256")
        self.assertEqual(self.curl_urls(), [])

    def test_tarball_sha_mismatch_vs_pin(self):
        self.publish(pin_sha="0" * 64)
        self.refused(self.install(), 3, "does not match the pin")

    def test_published_sha_mismatch(self):
        self.publish(published_sha="1" * 64)
        self.refused(self.install(), 3, "published .sha256")

    def test_cosign_failure(self):
        self.refused(self.install(FAKE_COSIGN_FAIL="1"), 3, "signature verification failed")

    def test_unsafe_tar_members(self):
        cases = {
            "absolute": ("/tmp/nc305-evil", {}),
            "dotdot": (f"{TOP}/../../evil", {}),
            "symlink": (f"{TOP}/link", {"type": b"2", "linkname": "../../../etc/passwd"}),
            "hardlink": (f"{TOP}/hard", {"type": b"1", "linkname": "/etc/passwd"}),
        }
        for label, (name, attrs) in cases.items():
            with self.subTest(label):
                # build_tarball extras cannot carry link types, so add the member by rebuilding the tarball.
                self.publish()
                self.add_member(name, attrs)
                self.refused(self.install(), 5, "extraction refused")
                self.assertFalse(os.path.exists("/tmp/nc305-evil"))

    def add_member(self, name, attrs):
        """Rebuild the tarball with one hostile member and re-pin its hash."""
        import tarfile
        import io
        tarball = self.release / ASSET
        common.build_tarball(tarball)
        data = tarball.read_bytes()
        os.remove(tarball)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as old, tarfile.open(tarball, "w:gz") as new:
            for member in old.getmembers():
                new.addfile(member, old.extractfile(member))
            info = tarfile.TarInfo(name)
            info.size = 1 if not attrs else 0
            info.type = attrs.get("type", tarfile.REGTYPE)
            info.linkname = attrs.get("linkname", "")
            new.addfile(info, io.BytesIO(b"x") if info.size else None)
        real = px.sha256(tarball)
        (self.release / f"{ASSET}.sha256").write_text(f"{real}  {ASSET}\n")
        pins = json.loads(self.pins.read_text())
        pins["servers"]["unifi"]["sha256"] = real
        self.pins.write_text(json.dumps(pins))


class InstallFunctionTest(common.Case):
    def run_install(self, **env):
        """Source install-steps.sh with stub loggers and run component_install_unifi."""
        script = ('log_step(){ echo "STEP $*"; }; log_info(){ echo "INFO $*"; }; log_warn(){ echo "WARN $*"; }; log_error(){ echo "ERROR $*"; }; '
                  f'source "{INSTALL_STEPS}"; component_install_unifi')
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=self.env(**env),
                              cwd=common.ROOT, timeout=60)

    def test_installs_the_binary_and_prints_next_steps_only(self):
        done = self.run_install()
        self.assertEqual(done.returncode, 0, done.stderr)
        root = self.runtime / "unifi"
        self.assertTrue(os.access(root / "bin" / VERSION / "rustunifimcp", os.X_OK))
        self.assertIn("./scripts/unifi-enable.sh configure", done.stdout)
        self.assertIn("docs/UNIFI.md", done.stdout)
        self.assertEqual(sorted(p.name for p in root.iterdir()), ["bin"])  # no units, tokens or config
        self.assertFalse((self.home / ".config").exists())
        self.assertNotIn("BUILD-INFO", done.stdout)

    def test_build_info_mismatch_aborts(self):
        self.publish(tarball_kwargs={"build_info": "binary_sha256=0\n"})
        done = self.run_install()
        self.assertEqual(done.returncode, 3)
        self.assertIn("ERROR BUILD-INFO binary_sha256 does not match", done.stdout)

    def test_build_info_without_hash_warns(self):
        self.publish(tarball_kwargs={"build_info": "version=0.9.1\n"})
        done = self.run_install()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("WARN BUILD-INFO has no binary_sha256", done.stdout)

    def test_unsupported_platform_fails_before_any_download(self):
        done = self.run_install(FAKE_UNAME_S="Darwin")
        self.assertEqual(done.returncode, 2)
        self.assertIn("supports linux x86_64 only", done.stderr)
        self.assertEqual(self.curl_urls(), [])


if __name__ == "__main__":
    unittest.main()
