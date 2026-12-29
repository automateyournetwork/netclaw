#!/usr/bin/env python3
"""Build the CatClaw "kit": the five files installer phase 11 (`risk`) delivers to the Border (Risk runtimes, members, chat, HUD).

    python3 scripts/catalyst-edge/catclaw_kit.py [OUTDIR] [--no-hud]        default OUTDIR: ~/.local/share/netclaw/catclaw-kit

Everything comes from this repository (tracked files only, so no .env, keys or local state can enter) plus four upstream
MCP servers fetched at the exact commits pinned in PINS below (each fetch is by full commit id and checked). The HUD (ui/netclaw-visual) is
built with `npm ci && npm run build` (needs Node 22+); --no-hud skips it and the Border then has no HUD page. Writes SHA256SUMS and
manifest.json. Nothing from your machine other than this checkout is included.
"""
import hashlib, io, json, os, re, shutil, subprocess as sp, sys, tarfile, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PINS = {   # name: (repository, full commit id): what the installer's own sources pin for these four servers
    "pyATS_MCP": ("https://github.com/automateyournetwork/pyATS_MCP.git", "d4971436328369ef0a581ca5359dc8700fb2939b"),
    "mcp-nvd": ("https://github.com/marcoeg/mcp-nvd.git", "568a603946715b7b3d520556841d826d2f73a222"),
    "netbox-mcp-server": ("https://github.com/netboxlabs/netbox-mcp-server.git", "14ec2fe7fb7d1f998eb2bfc50aaa67382447cdd5"),
    "subnet-calculator-mcp": ("https://github.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension.git", "5178da6f83ebd894fa7331a62e1087ec9550751b"),
}
REPO_PATHS = ["config", "scripts", "workspace", "deploy/catalyst-edge", "mcp-servers/catalyst-edge-mcp", "mcp-servers/cisco-psirt-mcp",
              "mcp-servers/ipfix-mcp", "mcp-servers/jev-mcp", "mcp-servers/n2n-mcp", "mcp-servers/netbox-crud-mcp-server",
              "mcp-servers/netclaw-border-mcp", "mcp-servers/protocol-mcp"]
SECRETISH = re.compile(r"(^|/)(\.env(\..*)?|.*\.(pem|key|p12|pfx|p8|jks)|id_rsa.*|.*secret.*\.(json|txt|env)|slack\.env)$", re.I)


def run(*a, cwd=None):
    r = sp.run(a, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(a[:3])} failed: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def tracked(path):
    return [f for f in run("git", "ls-files", "-z", "--", path, cwd=ROOT).split("\0") if f and (ROOT / f).is_file()]


def add_files(tar, files, base=ROOT, prefix=""):
    n = 0
    for f in sorted(files):
        if SECRETISH.search(f):
            continue
        ti = tar.gettarinfo(str(base / f), arcname=prefix + f)
        ti.uid = ti.gid = 0; ti.uname = ti.gname = ""; ti.mtime = 0
        with open(base / f, "rb") as h:
            tar.addfile(ti, h)
        n += 1
    return n


def fetch_pinned(name, tmp):
    url, sha = PINS[name]
    d = Path(tmp) / name
    d.mkdir()
    run("git", "init", "-q", cwd=d)
    run("git", "fetch", "-q", "--depth", "1", url, sha, cwd=d)
    run("git", "checkout", "-q", "FETCH_HEAD", cwd=d)
    head = run("git", "rev-parse", "HEAD", cwd=d).strip()
    if head != sha:
        sys.exit(f"{name}: fetched {head}, expected the pinned {sha}")
    shutil.rmtree(d / ".git")
    return d


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(argv):
    hud = "--no-hud" not in argv
    args = [a for a in argv if not a.startswith("--")]
    out = Path(args[0]) if args else Path.home() / ".local/share/netclaw/catclaw-kit"
    out.mkdir(parents=True, exist_ok=True)
    commit = run("git", "rev-parse", "HEAD", cwd=ROOT).strip()
    dirty = bool(run("git", "status", "--porcelain", "--", *REPO_PATHS, "ui/netclaw-visual", cwd=ROOT).strip())
    with tempfile.TemporaryDirectory() as tmp:
        print("risk-src.tgz: repository files + four pinned upstream servers")
        with tarfile.open(out / "risk-src.tgz", "w:gz") as tar:
            total = sum(add_files(tar, tracked(p)) for p in REPO_PATHS)
            for name in PINS:
                d = fetch_pinned(name, tmp)
                files = [str(p.relative_to(d)) for p in d.rglob("*") if p.is_file()]
                total += add_files(tar, files, base=d, prefix=f"mcp-servers/{name}/")
                print(f"  {name} @ {PINS[name][1][:12]}")
            print(f"  {total} files")
        if hud:
            print("hud-src.tgz: ui/netclaw-visual + a fresh build")
            h = Path(tmp) / "hud"
            h.mkdir()
            for f in tracked("ui/netclaw-visual") + tracked("docs/reference"):   # the HUD build reads docs/reference/*.json
                (h / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / f, h / f)
            ui = h / "ui/netclaw-visual"
            if not shutil.which("npm"):
                sys.exit("npm not found: install Node 22+ or run with --no-hud")
            run("npm", "ci", "--no-audit", "--no-fund", cwd=ui)
            run("npm", "run", "build", cwd=ui)
            shutil.rmtree(ui / "node_modules", ignore_errors=True)
            with tarfile.open(out / "hud-src.tgz", "w:gz") as tar:
                add_files(tar, [str(p.relative_to(h)) for p in h.rglob("*") if p.is_file()], base=h)
    for name in ("risk_bootstrap.py", "risk_init.py", "ps-shim"):
        shutil.copy2(ROOT / "deploy/catalyst-edge" / name, out / name)
    files = sorted(p.name for p in out.iterdir() if p.is_file() and p.name not in ("SHA256SUMS", "manifest.json"))
    sums = {f: sha256(out / f) for f in files}
    (out / "SHA256SUMS").write_text("".join(f"{v}  {k}\n" for k, v in sums.items()))
    (out / "manifest.json").write_text(json.dumps({"repository_commit": commit, "working_tree_modified": dirty,
                                                    "pinned_upstream": {k: v[1] for k, v in PINS.items()}, "sha256": sums}, indent=2) + "\n")
    print(f"kit ready in {out}")
    for k, v in sums.items():
        print(f"  {v[:16]}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
