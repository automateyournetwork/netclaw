#!/usr/bin/env python3
"""Install a checksum-pinned component binary without invoking it or devices."""
import argparse
import grp
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import re
import tarfile
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


class ArtifactError(ValueError):
    """A refusal with a fixed message: no URL, credential or download detail."""


def owner_only_writable(info):
    """True when no account but the owner can write the file or directory.

    Other-write always fails. Group-write passes only for a user private group,
    the Debian and Ubuntu default where the umask is 002: the group holds no
    account but the owner. This is the rule of Debian's OpenSSH user-group-modes
    patch, plus a check that no other account has the group as its primary group.
    """
    if info.st_mode & 0o002:
        return False
    if not info.st_mode & 0o020:
        return True
    try:
        owner = pwd.getpwuid(info.st_uid)
        group = grp.getgrgid(info.st_gid)
    except KeyError:
        return False
    accounts = set(group.gr_mem)
    accounts.update(entry.pw_name for entry in pwd.getpwall() if entry.pw_gid == group.gr_gid)
    if owner.pw_gid == group.gr_gid:
        accounts.add(owner.pw_name)
    return accounts == {owner.pw_name}


def artifact_for(component, system=None, machine=None):
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    machine = {"aarch64": "arm64", "amd64": "x86_64", "x64": "x86_64"}.get(machine, machine)
    if component in ("uv", "gtrace"):
        pins = json.loads((ROOT / "config/installer-sources.json").read_text())
        item = pins["archives"][component].get(f"{system}-{machine}")
        if not item:
            raise ArtifactError("No qualified archive for this platform")
        return item
    manifest = json.loads((ROOT / 'tests/contract-suites.json').read_text())
    # The existing manifest is the reviewed source of binary pins.
    suites = manifest['suites']
    entries = [suites.get(component, {})] if isinstance(suites, dict) else [s for s in suites if s.get('id') == component]
    for suite in entries:
        for artifact in suite.get('artifacts', []):
            if artifact['platform'] == f'{system}-{machine}':
                return artifact
    raise ArtifactError('No qualified binary for this platform')


def install(artifact, destination, opener=urllib.request.urlopen):
    if not re.fullmatch(r"[0-9a-f]{64}", artifact["sha256"]) or not artifact["url"].startswith("https://"):
        raise ArtifactError("Invalid artifact pin")
    destination = Path(os.path.abspath(destination))
    for ancestor in reversed([destination.parent, *destination.parent.parents]):
        if ancestor.is_symlink() or (ancestor.exists() and not ancestor.is_dir()):
            raise ArtifactError('Unsafe destination ancestor')
    if destination.is_symlink() or (destination.exists() and not destination.is_file()):
        raise ArtifactError('Unsafe destination')
    if destination.exists():
        if hashlib.sha256(destination.read_bytes()).hexdigest() == artifact['sha256']:
            return 'already_verified'
        # Never replace an unrecognized binary on a shared legacy checkout.
        raise ArtifactError('Existing binary differs from the selected pin; choose a fresh destination')
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix='.artifact-', dir=destination.parent)
    try:
        digest = hashlib.sha256()
        size = 0
        with os.fdopen(fd, 'wb') as output, opener(artifact['url'], timeout=60) as response:
            if hasattr(response, "geturl") and not response.geturl().startswith("https://"):
                raise ArtifactError("Insecure redirect")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > 256 * 1024 * 1024:
                    raise ArtifactError('Artifact exceeds size limit')
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        if digest.hexdigest() != artifact['sha256']:
            raise ArtifactError('Artifact checksum mismatch')
        os.chmod(temporary, 0o700)
        # Hard-link is atomic and refuses a destination that appeared meanwhile.
        os.link(temporary, destination, follow_symlinks=False)
        return 'installed_verified'
    finally:
        Path(temporary).unlink(missing_ok=True)


def install_archive(component, artifact, directory, opener=urllib.request.urlopen):
    """Verify the complete release before reading only the named regular files."""
    directory = Path(os.path.abspath(directory))
    for path in (directory, *directory.parents):
        if path.is_symlink():
            raise ArtifactError("Unsafe install path")
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    info = directory.stat()
    if info.st_uid != os.getuid():
        raise ArtifactError(f"Install directory {directory} is not owned by the current user")
    if not owner_only_writable(info):
        raise ArtifactError(f"Install directory {directory} is writable by other accounts; "
                            f"remove that with: chmod go-w '{directory}'")
    expected = {"uv": ("uv", "uvx"), "gtrace": ("gtrace",)}[component]
    prefix = Path(artifact["url"]).name.removesuffix(".tar.gz") + "/" if component == "uv" else ""
    with tempfile.TemporaryDirectory(dir=directory) as work:
        archive = Path(work) / "release.tar.gz"
        install(artifact, archive, opener)
        pending = []
        with tarfile.open(archive, "r|gz") as tar:
            seen = set()
            for member in tar:
                if member.name not in {prefix + name for name in expected}:
                    continue  # No archive-supplied path is ever extracted.
                if member.name in seen or not member.isreg() or not 0 < member.size <= 256 * 1024 * 1024:
                    raise ArtifactError("Invalid release member")
                seen.add(member.name)
                name = member.name[len(prefix):]
                source, target = Path(work) / name, directory / name
                with tar.extractfile(member) as stream, source.open("xb") as out:
                    while chunk := stream.read(1024 * 1024):
                        out.write(chunk)
                source.chmod(0o700)
                if target.is_symlink():
                    raise ArtifactError("Unsafe executable")
                if target.exists():
                    if (not target.is_file() or not owner_only_writable(target.stat()) or
                            target.stat().st_uid != os.getuid() or not os.access(target, os.X_OK) or
                            target.stat().st_size != member.size or target.read_bytes() != source.read_bytes()):
                        raise ArtifactError("Existing binary differs")
                else:
                    pending.append((source, target))
            if len(seen) != len(expected):
                raise ArtifactError("Missing release member")
        for source, target in pending:
            os.link(source, target, follow_symlinks=False)
    return "installed_verified" if pending else "already_verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=['k8s', 'uv', 'gtrace'])
    parser.add_argument('--destination', required=True)
    args = parser.parse_args()
    try:
        item = artifact_for(args.component)
        if args.component == "k8s":
            result = install(item, args.destination)
        else:
            result = install_archive(args.component, item, args.destination)
        print(args.component, item["sha256"], result)
        return 0
    except ArtifactError as error:
        print(f'Pinned artifact installation failed: {error}', file=sys.stderr)
        return 1
    except Exception:
        # HTTP errors can include private proxy/credential URLs; never echo them.
        print('Pinned artifact installation failed; check platform, destination and trusted download access.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
