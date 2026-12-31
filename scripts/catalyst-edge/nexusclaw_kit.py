#!/usr/bin/env python3
"""Build a NexusClaw kit from a full reviewed Git commit.

The context contains committed regular files from required subtrees only.
Preserve archive checksums for delivery. Base images and package indexes can
change between builds, so record and deploy the resulting content IDs.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
EDGE = "mcp-servers/catalyst-edge-mcp"
PROTOCOL = "mcp-servers/protocol-mcp"
ADVISORY = "mcp-servers/cisco-psirt-mcp"
DEPLOY = "deploy/catalyst-edge"
NEXUS = DEPLOY + "/nexus"
EXACT = {
    "VERSION",
    EDGE + "/chat_ext.js",
    EDGE + "/chat_wake.js",
    ADVISORY + "/README.md",
    "config/installer-access.json",
    PROTOCOL + "/bgp-daemon-v2.py",
    PROTOCOL + "/requirements.txt",
    *(
        f"scripts/{k}.py"
        for k in ("runtime-selection", "component-launch", "federation-control", "in2n-profiles")
    ),
    *(DEPLOY + "/" + p for p in ("Dockerfile", "supervisord.conf", "entrypoint.sh", "make_selfsigned.py")),
    *(
        NEXUS + "/" + p
        for p in (
            "Dockerfile",
            "enroll.py",
            "member.py",
            "observe.py",
            "peer.py",
            "report.py",
            "specialties.py",
            "provider.py",
            "provider_tls.py",
            "verify_genie.py",
            "start.sh",
            "preflight.py",
            "requirements-genie.txt",
            "edge.env.example",
            "peer.env.example",
        )
    ),
}
DIRS = (EDGE, PROTOCOL + "/bgp", ADVISORY, DEPLOY + "/chat-dist", DEPLOY + "/viz-dist")
FORBIDDEN = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\.|$)|__pycache__|node_modules|tests?(?:/|$)|test_|.*(?:\.key|\.pem|\.pfx|\.log|\.sqlite|\.pyc|\.db|\.p12)$|.*scenario|.*replay\.py)"
)
TAGS = {"netclaw-edge": DEPLOY + "/Dockerfile", "nexusclaw-peer": NEXUS + "/Dockerfile"}
REQUIRED = {
    "netclaw-edge": {
        "opt/netclaw/catalyst-edge-mcp/nxos/" + p
        for p in (
            "app.py",
            "assessment.py",
            "clients.py",
            "delegation.py",
            "directory.py",
            "fabric_export.py",
            "hud.py",
            "traffic.py",
            "nexus-supervisor.conf",
            "static/layout.js",
            "static/index.html",
            "static/fabric.js",
            "static/observations.js",
            "static/delegation.js",
            "static/chat.js",
            "static/chat.css",
        )
    }
    | {
        "opt/netclaw/catalyst-edge-viz/nexus-viz.html",
        "opt/netclaw/catalyst-edge-mcp/server.py",
        "opt/netclaw/catalyst-edge-mcp/chat_ext.js",
        "opt/netclaw/catalyst-edge-mcp/chat_wake.js",
        "opt/netclaw/catalyst-edge-chat/chat-standard.html",
        "opt/netclaw/catalyst-edge-chat/canvas.html",
    },
    "nexusclaw-peer": {
        "opt/netclaw/" + p
        for p in (
            "peer.py",
            "member.py",
            "enroll.py",
            "observe.py",
            "report.py",
            EDGE + "/nxos/watch.py",
            EDGE + "/nxos/hud.py",
            EDGE + "/nxos/assessment.py",
            EDGE + "/nxos/advertise.py",
            EDGE + "/nxos/directory.py",
            PROTOCOL + "/bgp/federation/service.py",
        )
    },
}
MAX_IMAGE = 1024**3


def allowed(path):
    p = PurePosixPath(path)
    if not path or str(p) != path or p.is_absolute() or ".." in p.parts or FORBIDDEN.search(path):
        return False
    if path in EXACT:
        return True
    if not any(path.startswith(base + "/") for base in DIRS):
        return False
    if path.startswith(DEPLOY + "/"):
        return p.name == "LICENSE-canvas" or p.suffix in {".html", ".js", ".css", ".png", ".svg"}
    if path.startswith(EDGE + "/nxos/"):
        return p.suffix in {".py", ".html", ".css", ".js", ".svg"} or p.name == "nexus-supervisor.conf"
    return p.suffix == ".py" or p.name == "requirements.txt"


def git(*args, cwd=ROOT):
    return subprocess.check_output(["git", *args], cwd=cwd)


def stage(commit, dest, cwd=ROOT):
    if (
        not re.fullmatch(r"[a-f0-9]{40}", commit)
        or git("rev-parse", "--verify", commit + "^{commit}", cwd=cwd).strip() != commit.encode()
    ):
        raise ValueError("Use the full 40-character commit ID")
    objects = []
    tree = git("ls-tree", "-rz", commit, "--", *sorted(EXACT), *DIRS, cwd=cwd)
    for item in filter(None, tree.split(b"\0")):
        fields, name = item.split(b"\t", 1)
        mode, kind, oid = fields.split()
        path = name.decode("utf-8")
        # The operator guide sits beside the MCP implementation. Keep it out
        # of the runtime tree and still reject links, extra docs and fixtures.
        if path == EDGE + "/README.md" and kind == b"blob" and mode == b"100644":
            continue
        if not allowed(path) or kind != b"blob" or mode not in (b"100755", b"100644"):
            raise ValueError("Unexpected source entry " + path)
        objects.append((path, mode, oid))
    missing = EXACT - {k for k, _, _ in objects}
    if missing:
        raise ValueError("Missing inputs " + ", ".join(sorted(missing)))
    with subprocess.Popen(
        ["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=cwd
    ) as proc:
        for name, mode, oid in objects:
            proc.stdin.write(oid + b"\n")
            proc.stdin.flush()
            sha, kind, size = proc.stdout.readline().split()
            if sha != oid or kind != b"blob" or int(size) > 32 * 1024 * 1024:
                raise ValueError("Invalid source object")
            data = proc.stdout.read(int(size))
            if len(data) != int(size) or proc.stdout.read(1) != b"\n":
                raise ValueError("Short object read")
            p = dest / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            p.chmod(0o755 if mode == b"100755" else 0o644)
        proc.stdin.close()
        if proc.wait():
            raise ValueError("Could not read source")
    # The private parent remains 0700. Directories copied into the image
    # must allow its unprivileged service accounts to traverse the source.
    for folder in dest.rglob("*"):
        if folder.is_dir():
            folder.chmod(0o755)
    version = (dest / "VERSION").read_text().strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Unexpected version")
    return version


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else digest(f)


def digest(f):
    out = hashlib.sha256()
    for block in iter(lambda: f.read(1024 * 1024), b""):
        out.update(block)
    return out.hexdigest()


def inspect(path, name, version, commit):
    """Read the saved archive without loading or extracting it."""
    if not 0 < path.stat().st_size <= MAX_IMAGE:
        raise ValueError("Image exceeds the kit budget")
    directories = {}
    files = set()
    size = 0
    with tarfile.open(path) as tar:
        (image,) = json.load(tar.extractfile("manifest.json"))
        config = tar.extractfile(image["Config"]).read()
        meta = json.loads(config)
        labels = meta["config"]["Labels"]
        if (
            meta["architecture"] != "amd64"
            or meta["os"] != "linux"
            or image["RepoTags"] != [name + ":" + version]
            or labels["org.opencontainers.image.version"] != version
            or labels["org.opencontainers.image.revision"] != commit
        ):
            raise ValueError("Image tag or build metadata mismatch")
        config_id = "sha256:" + hashlib.sha256(config).hexdigest()
        layers = []
        for blob, diff_id in zip(image["Layers"], meta["rootfs"]["diff_ids"], strict=True):
            previous = size
            with tarfile.open(fileobj=tar.extractfile(blob), mode="r|*") as layer:
                for item in layer:
                    size += item.size
                    p = PurePosixPath(item.name)
                    if p.is_absolute() or ".." in p.parts:
                        raise ValueError("Invalid layer path")
                    entry = str(p)
                    if not entry.startswith("opt/netclaw/"):
                        continue
                    if item.isdir():
                        directories[entry] = item.mode
                    if FORBIDDEN.search(entry) or (not item.isdir() and not item.isfile()):
                        raise ValueError("Unexpected application entry " + entry)
                    if item.isfile():
                        if entry in REQUIRED[name] and (not item.size or not item.mode & 0o004):
                            raise ValueError("Service cannot read a required file or it is empty " + entry)
                        files.add(entry)
                        if "/nxos/" in entry and item.size < 4 * 1024 * 1024:
                            raw = layer.extractfile(item).read().lower()
                            if b"scenario" in raw or b"-----begin private key-----" in raw:
                                raise ValueError("Unexpected application contents in " + entry)
            layers.append(dict(id=diff_id, bytes=size - previous))
    for directory, mode in directories.items():
        if mode & 0o005 != 0o005:
            raise ValueError("Service cannot traverse " + directory)
    if not REQUIRED[name] <= files:
        raise ValueError("Missing application files " + str(REQUIRED[name] - files))
    return dict(
        id=config_id,
        tag=name + ":" + version,
        layer_bytes=size,
        application_files=len(files),
        layers=layers,
    )


def build(commit, output, builder):
    os.umask(0o077)
    output = Path(output).absolute()
    if output.exists() or output.is_symlink() or not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", builder):
        raise ValueError("Choose a new output path and an existing Buildx builder")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        context = Path(tmp) / "tree"
        kit = Path(tmp) / "kit"
        kit.mkdir()
        version = stage(commit, context)
        images = {}
        for name, dockerfile in TAGS.items():
            archive = kit / (name + ".tar")
            subprocess.run(
                [
                    "docker",
                    "buildx",
                    "build",
                    "--builder",
                    builder,
                    "--platform",
                    "linux/amd64",
                    "--provenance=false",
                    "--label",
                    "org.opencontainers.image.version=" + version,
                    "--label",
                    "org.opencontainers.image.revision=" + commit,
                    "-f",
                    dockerfile,
                    "-t",
                    name + ":" + version,
                    "--output",
                    "type=docker,dest=" + str(archive),
                    ".",
                ],
                cwd=context,
                check=True,
            )
            archive.chmod(0o600)
            images[name] = inspect(archive, name, version, commit)
        for name in ("preflight.py", "start.sh", "peer.env.example", "edge.env.example"):
            shutil.copy2(context / NEXUS / name, kit / name)
        shutil.copy2(context / EDGE / "nxos" / "collector.py", kit / "collector.py")
        shutil.copy2(context / EDGE / "nxos" / "fabric_export.py", kit / "fabric_export.py")
        # Preserve the provider's relative Cisco client imports. This archive
        # belongs on the management host, never in a member volume.
        provider = [
            context / NEXUS / f
            for f in (
                "provider.py",
                "provider_tls.py",
                "specialties.py",
                "verify_genie.py",
                "requirements-genie.txt",
            )
        ]
        with tarfile.open(kit / "provider.tar", "w") as tar:
            for src in sorted(provider + list((context / ADVISORY).rglob("*"))):
                if src.is_file():
                    entry = tar.gettarinfo(str(src), arcname=str(src.relative_to(context)))
                    entry.uid = entry.gid = entry.mtime = 0
                    entry.uname = entry.gname = ""
                    entry.mode = 0o600
                    with src.open("rb") as stream:
                        tar.addfile(entry, stream)
        for f in kit.iterdir():
            f.chmod(0o700 if f.suffix in (".py", ".sh") else 0o600)
        manifest = dict(
            profile="nxos",
            schema=1,
            version=version,
            source=commit,
            platform="linux/amd64",
            images=images,
            files={p.name: dict(sha256=checksum(p), bytes=p.stat().st_size) for p in sorted(kit.iterdir())},
        )
        (kit / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        sums = "".join(checksum(f) + "  " + f.name + "\n" for f in sorted(kit.iterdir()))
        (kit / "SHA256SUMS").write_text(sums)
        if output.exists() or output.is_symlink():
            raise ValueError("Output appeared during build")
        kit.rename(output)
        print(f"Verified NexusClaw {version} at {commit} · {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--builder", default="default")
    args = parser.parse_args()
    build(args.source, args.out, args.builder)
