#!/usr/bin/env bash
# Spec 209 T057: finish an R20A run. Unloads the watchdog and closes the ledgers ONLY after
# teardown.py verifies zero run-owned resources on every surface (receipt in the run dir).
#   r20a-run-fini.sh <run-id>
set -euo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd)"
run="${1:?run id}"
ok=0
python3 -I "$here/labs/cloud/r20a/teardown.py" --inventory --run "$run" --surfaces gcp,azure,aws,local >/dev/null 2>&1 || ok=$?
[ "$ok" = 0 ] || { echo "refused: teardown has not verified zero for $run (exit $ok); run teardown.py --apply --run $run" >&2; exit 3; }
for cloud in gcp azure aws; do python3 -I "$here/labs/cloud/r20a/campaign.py" release "$run" "$cloud"; done
label="com.netclaw.$run-watchdog"; dir="${R20A_HOME:-$HOME/.local/share/netclaw}/$run"
if [ "$(uname)" = Darwin ]; then
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  if [ -e "$HOME/Library/LaunchAgents/$label.plist" ]; then
    mv "$HOME/Library/LaunchAgents/$label.plist" "$dir/watchdog.plist.disabled"
  fi
fi
echo "run $run finished: verified zero, ledgers closed, watchdog unloaded"
