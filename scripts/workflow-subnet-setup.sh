#!/usr/bin/env bash
# One optional, private subnet provider. No edits to an existing MCP installation.
set -euo pipefail
umask 077
if [[ $# != 1 || $1 != /* ]]; then
    echo 'Usage: bash scripts/workflow-subnet-setup.sh /absolute/runtime-home/workflow-studio' >&2
    exit 2
fi
scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
command -v uv >/dev/null
mkdir -p -- "$1"
cd -- "$1"
[[ "$(pwd -P)" == "$1" && -O . && "$(stat -c %a .)" == 700 ]] || {
    echo 'Use a canonical, private, owner-only Studio directory.' >&2
    exit 1
}
mkdir -m 700 subnet-mcp
cd subnet-mcp
# The complete one-file Spec176 patch includes the pinned upstream preimage.
# Reuse its checked patcher and never execute the old unbounded implementation.
python3 -I -B - "$scripts" <<'PY'
from pathlib import Path
import hashlib, runpy, sys

scripts = Path(sys.argv[1])
patch = (scripts / "patches/subnet-calculator-bounded.patch").read_bytes()
source = b"".join(line[1:] for line in patch.splitlines(keepends=True)[3:] if line[:1] in (b"-", b" "))
patcher = runpy.run_path(str(scripts / "apply-subnet-summary.py"))
if hashlib.sha256(source).hexdigest() != patcher["BEFORE"]:
    sys.exit("Unreviewed calculator preimage.")
Path("servers").mkdir()
Path("servers/subnetcalculator_mcp.py").write_bytes(source)
patcher["apply"](Path.cwd())
PY
uv venv --python 3.12 env
uv pip install --link-mode copy --python env/bin/python 'fastmcp==4.1.2' 'mcp==2.3.0'
uv pip check --python env/bin/python
# Some uv releases create this empty installation marker with mode 0666.
# Restrict only our newly created regular marker, before recording the closure.
if [[ ! -L env/.lock && -f env/.lock && -O env/.lock ]]; then
    chmod 0600 env/.lock
fi
python3 -I -B "$scripts/workflow_studio/subnet_provider.py" --prepare "$PWD"
