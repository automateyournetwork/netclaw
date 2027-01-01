#!/usr/bin/env bash
# Isolated runtimes for the two bundled analysis providers. No user data is needed.
set -euo pipefail
umask 077
if [[ $# != 1 || $1 != /* ]]; then
    echo 'Usage: bash scripts/workflow-onboarding-setup.sh /absolute/runtime-home/workflow-studio' >&2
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
mkdir -m 700 onboarding-mcp
cd onboarding-mcp
uv venv --python 3.12 env
uv pip install --link-mode copy --python env/bin/python \
    'fastmcp==4.1.2' 'fastmcp-tasks==4.1.2' 'fastmcp-slim==4.1.2' 'mcp==2.3.0' 'duckdb>=1.0,<2'
uv pip check --python env/bin/python
if [[ ! -L env/.lock && -f env/.lock && -O env/.lock ]]; then
    chmod 0600 env/.lock
fi
python3 -I -B "$scripts/workflow_studio/export_provider.py" --prepare "$PWD"
