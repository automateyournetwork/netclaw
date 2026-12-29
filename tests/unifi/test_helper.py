"""spec 305 T005/T006/T034: the unchanged spec 286 helper installs, refuses, upgrades and removes the `unifi` pin."""
import json
import os
import subprocess
import unittest
from unittest import mock

import common
from common import ASSET, TOP, VERSION, px

INSTALL_STEPS = common.ROOT / "scripts" / "lib" / "install-steps.sh"
NEW = "0.9.2"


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


def snapshot(root):
    """Every path under `root` with its link target or bytes."""
    return {str(p): (os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None)
            for p in root.rglob("*")}


class UpgradeTest(common.Case):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.call("extbin_install unifi").returncode, 0)
        self.bin_root = self.unifi_root() / "bin"

    def pin_version(self, version, binary_text=None):
        """Publish a synthetic release at `version` and re-pin unifi to it; return the asset name."""
        asset = f"rustunifimcp_{version}_amd64.tar.gz"
        with mock.patch.object(common, "TOP", f"rustunifimcp_{version}_amd64"):
            common.build_tarball(self.release / asset, binary_text=binary_text or common.FAKE_BINARY.replace(VERSION, version))
        real = px.sha256(self.release / asset)
        (self.release / f"{asset}.sha256").write_text(f"{real}  {asset}\n")
        (self.release / f"{asset}.cosign.bundle").write_text("{}")
        pins = json.loads(self.pins.read_text())
        pins["servers"]["unifi"].update(version=version, sha256=real)
        self.pins.write_text(json.dumps(pins))
        return asset

    def assert_old_version_runs(self):
        self.assertEqual(self.call("extbin_current unifi").stdout.strip(), VERSION)
        self.assertEqual(self.call(f"'{self.bin_root}/current' --version").stdout.strip(), f"rustunifimcp {VERSION}")

    def test_old_version_stays_current_until_the_new_one_passes_version(self):
        # The new binary records, while its --version check runs, what `current` points at and whether the old one is there.
        seen = self.logs / "seen"
        probe = (f"#!/bin/sh\n[ -x '{self.bin_root}/{VERSION}/rustunifimcp' ] && "
                 f"readlink '{self.bin_root}/current' > '{seen}'\necho 'rustunifimcp {NEW}'\n")
        self.pin_version(NEW, probe)
        done = self.call("extbin_upgrade unifi")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(seen.read_text().strip(), f"{VERSION}/rustunifimcp")
        self.assertEqual(os.readlink(self.bin_root / "current"), f"{NEW}/rustunifimcp")
        self.assertEqual(self.call("extbin_current unifi").stdout.strip(), NEW)
        self.assertFalse((self.bin_root / VERSION).exists())

    def test_failed_upgrade_leaves_the_previous_install_working(self):
        faults = {
            "bad checksum": (None, 3),
            "--version exits non-zero": ("#!/bin/sh\nexit 1\n", 5),
            "--version reports another version": (common.FAKE_BINARY, 5),
        }
        for label, (binary_text, code) in faults.items():
            with self.subTest(label):
                asset = self.pin_version(NEW, binary_text)
                if binary_text is None:
                    (self.release / f"{asset}.sha256").write_text(f"{'3' * 64}  {asset}\n")
                before = snapshot(self.runtime)
                done = self.call("extbin_upgrade unifi")
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                self.assertEqual(snapshot(self.runtime), before)
                self.assert_old_version_runs()

    def test_proxmox_and_unifi_entries_share_one_pin_file_without_disturbing_each_other(self):
        px.build_tarball(self.release / px.ASSET)
        real = px.sha256(self.release / px.ASSET)
        (self.release / f"{px.ASSET}.sha256").write_text(f"{real}  {px.ASSET}\n")
        (self.release / f"{px.ASSET}.cosign.bundle").write_text("{}")
        pins = json.loads(self.pins.read_text())
        pins["servers"]["proxmox"].update(version=px.VERSION, sha256=real)
        self.pins.write_text(json.dumps(pins))
        unifi, proxmox = self.unifi_root(), self.runtime / "proxmox"

        before = snapshot(unifi)
        self.assertEqual(self.call("extbin_install proxmox").returncode, 0)
        self.assertEqual(snapshot(unifi), before)

        before = snapshot(proxmox)
        self.pin_version(NEW)
        self.assertEqual(self.call("extbin_upgrade unifi").returncode, 0)
        self.assertEqual(snapshot(proxmox), before)
        self.assertEqual(self.call("extbin_current proxmox").stdout.strip(), px.VERSION)
        self.assertEqual(self.call("extbin_remove unifi --purge").returncode, 0)
        self.assertEqual(snapshot(proxmox), before)


class RemoveTest(common.ScriptCase):
    def test_remove_keeps_config_credentials_state_and_audit_unless_purged(self):
        sysroot = str(self.tmp / "sysroot")  # never look at this host's own system unit
        self.write_env()
        self.run_script("configure", UNIFI_SYSTEM_ROOT=sysroot)
        root = self.unifi_root()
        for name in ("tokens.json", "changesets.json", "audit.jsonl", "audit-hmac.key"):
            (root / name).write_text(name)
        kept = {path: data for path, data in snapshot(root).items() if not path.startswith(str(root / "bin"))}
        env_text = (self.runtime / ".env").read_text()
        self.run_script("remove", UNIFI_SYSTEM_ROOT=sysroot)
        self.assertFalse((root / "bin").exists())
        self.assertEqual(snapshot(root), kept)
        self.run_script("remove", "--purge", UNIFI_SYSTEM_ROOT=sysroot)
        self.assertFalse(root.exists())
        self.assertEqual((self.runtime / ".env").read_text(), env_text)


class InstallFunctionTest(common.Case):
    def run_install(self, **env):
        """Source install-steps.sh with stub loggers and run component_install_unifi."""
        script = ('log_step(){ echo "STEP $*"; }; log_info(){ echo "INFO $*"; }; log_warn(){ echo "WARN $*"; }; '
                  f'source "{INSTALL_STEPS}"; component_install_unifi')
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=self.env(**env),
                              cwd=common.ROOT, timeout=60)

    def test_installs_the_binary_and_prints_next_steps_only(self):
        done = self.run_install()
        self.assertEqual(done.returncode, 0, done.stderr)
        root = self.runtime / "unifi"
        self.assertTrue(os.access(root / "bin" / VERSION / "rustunifimcp", os.X_OK))
        self.assertIn("./scripts/integrations/unifi-enable.sh enable", done.stdout)
        self.assertIn("docs/UNIFI.md", done.stdout)
        self.assertEqual(sorted(p.name for p in root.iterdir()), ["bin"])  # no units, tokens or config
        self.assertFalse((self.home / ".config").exists())
        self.assertNotIn("BUILD-INFO", done.stdout)

    def test_build_info_mismatch_warns(self):
        self.publish(tarball_kwargs={"build_info": "binary_sha256=0\n"})
        done = self.run_install()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("WARN BUILD-INFO binary_sha256 does not match", done.stdout)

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
