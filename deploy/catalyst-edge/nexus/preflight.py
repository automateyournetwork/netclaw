#!/usr/bin/env python3
"""Read-only Linux host checks before loading a NexusClaw archive.

Use on the switch only after reviewing the platform prerequisites and design.
These planning limits are conservative, not a Cisco hardware certification.
"""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess


def validate(manifest, installed, available, free, cml, architecture, peer_update=False, cached=()):
    problems = []
    if architecture not in ("x86_64", "amd64"):
        problems.append("The images require linux/amd64.")
    if installed < (12 if cml else 16):
        problems.append(
            "Review installed switch RAM. Allow 16 GiB on hardware or 12 GiB for the virtual proof."
        )
    if available < 2048:
        problems.append("Allow 2 GiB of available memory for this profile before starting.")
    if manifest["profile"] != "nxos" or set(manifest["images"]) != {"nexusclaw-peer", "netclaw-edge"}:
        raise ValueError("Unexpected NexusClaw image set")
    sizes = [v["layer_bytes"] for v in manifest["images"].values()]
    if any(type(s) is not int or s <= 0 for s in sizes):
        raise ValueError("Invalid image sizes")
    # A rolling peer update retains the running Edge and existing state.
    # Budget the new peer layers and Docker's temporary copy of the archive.
    if peer_update:
        peer = manifest["images"]["nexusclaw-peer"]
        archive = manifest["files"]["nexusclaw-peer.tar"]["bytes"]
        if type(archive) is not int or archive <= 0:
            raise ValueError("Invalid peer archive")
        # A Docker layer is reusable only with its full parent chain.
        shared = 0
        layers = peer.get("layers", [])
        if layers and sum(x["bytes"] for x in layers) != peer["layer_bytes"]:
            raise ValueError("Inconsistent image size")
        for layer, old in zip(layers, cached):
            if layer["id"] != old:
                break
            shared += layer["bytes"]
        needed = (peer["layer_bytes"] - shared + archive + 1048575) // 1048576 + 192
    else:
        needed = (sum(sizes) + 1048575) // 1048576 + 512
    if free < needed:
        problems.append("Insufficient space for image loading and runtime state.")
    return dict(
        ok=not problems,
        virtual_lab=cml,
        peer_update=peer_update,
        available_mib=available,
        free_mib=free,
        required_mib=needed,
        issues=problems,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest", type=Path)
    ap.add_argument(
        "--installed-gib", type=int, required=True, help="Installed memory from the platform inventory"
    )
    ap.add_argument("--cml", action="store_true", help="Virtual lab only")
    ap.add_argument(
        "--peer-update", action="store_true", help="Update only the peer image of a running installation"
    )
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_bytes())
    info = Path("/proc/meminfo").read_text().splitlines()
    available = next((int(s.split()[1]) // 1024 for s in info if s.startswith("MemAvailable:")), 0)
    docker = shutil.which("docker")
    if not docker or platform.system() != "Linux" or not os.access("/isan/bin/vsh", os.X_OK):
        raise SystemExit("Run on the NX-OS application host with Docker and vsh available.")
    details = subprocess.check_output([docker, "info"], timeout=15).decode()
    root = next(
        (
            s.partition(":")[2].strip()
            for s in details.splitlines()
            if s.strip().startswith("Docker Root Dir:")
        ),
        "",
    )
    if not root.startswith("/") or not Path(root).is_dir():
        raise SystemExit("Cannot establish the Docker data root.")
    actual = shutil.disk_usage(root).free // 1048576
    cached = []
    if args.peer_update:
        for name in ("nexusclaw", "nexus-peer"):
            status = subprocess.check_output(
                [docker, "inspect", "-f", "{{.State.Running}}", name], timeout=10
            )
            if status.strip() != b"true":
                raise SystemExit("A rolling update needs an existing running pair of services.")
        image = "nexusclaw-peer:" + manifest["version"]
        known = subprocess.run(
            [docker, "image", "inspect", "-f", "{{json .RootFS.Layers}}", image],
            capture_output=True,
            timeout=10,
        )
        if known.returncode == 0:
            cached = json.loads(known.stdout)
    result = validate(
        manifest,
        args.installed_gib,
        available,
        actual,
        args.cml,
        platform.machine(),
        args.peer_update,
        cached,
    )
    print(json.dumps(dict(result, docker_root=root), indent=2))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
