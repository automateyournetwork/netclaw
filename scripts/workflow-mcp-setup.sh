#!/usr/bin/env bash
# Opt-in, local, single-operator CML + pyATS clients. Never starts a listener.
set -euo pipefail
umask 077
if [[ $# != 1 || $1 != /* ]]; then
    echo "Usage: bash scripts/workflow-mcp-setup.sh /absolute/path/to/new-private-directory" >&2
    exit 2
fi
root=$1
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
command -v uv >/dev/null
command -v git >/dev/null
mkdir -m 700 -- "$root"
cd -- "$root"
[[ "$(pwd -P)" == "$root" ]] || { echo 'Choose a canonical local directory.' >&2; exit 1; }
studio_checkout_provider() {
    local directory=$1 repository=$2 revision=$3
    git init -q "$directory"
    git -C "$directory" fetch -q --depth 1 "$repository" "$revision"
    git -C "$directory" checkout -q --detach "$revision"
    [[ "$(git -C "$directory" rev-parse HEAD)" == "$revision" ]]
    uv venv --python 3.12 "$directory-env"
}
studio_checkout_provider cml https://github.com/xorrkaz/cml-mcp.git ffc70aa9e3ddc348ba31a379a3ecb20fa6868d6d
studio_checkout_provider pyats https://github.com/automateyournetwork/pyATS_MCP.git 35c2fbbe58835133cc71aa203d1ffc25b71e544e
uv pip install --python cml-env/bin/python ./cml 'fastmcp==3.4.18' 'mcp==1.30.0'
uv pip install --python pyats-env/bin/python -r pyats/requirements.txt --overrides "$source_dir/config/pyats-overrides.txt" 'mcp==2.4.1'
for directory in cml-env pyats-env; do
    uv pip check --python "$directory/bin/python"
    uv pip freeze --python "$directory/bin/python" >"$directory/installed.txt"
done
echo 'MCP dependencies installed. No lab credentials or runtime settings were changed.'
echo 'Review the private inventory procedure in docs/WORKFLOW-MCP.md.'
