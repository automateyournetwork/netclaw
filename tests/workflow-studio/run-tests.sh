#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
python3 -m unittest discover -s tests/workflow-studio -v
