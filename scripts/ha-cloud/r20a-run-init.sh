#!/usr/bin/env bash
# Spec 209 T057: start an R20A run: private run directory, run.json (run id, window, expiry)
# and, on macOS, a launchd watchdog that tears the run down after its deadline.
#   r20a-run-init.sh <W0|W1|W2> [hours]      prints the run id
# Local only: no cloud resource is created here. Remove with r20a-run-fini.sh after zero.
set -euo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd)"
window="${1:?window W0|W1|W2}"; hours="${2:-}"
run="$(python3 -I "$here/labs/cloud/r20a/campaign.py" init "$window" ${hours:+--hours "$hours"})"
dir="${R20A_HOME:-$HOME/.local/share/netclaw}/$run"
if [ "$(uname)" = Darwin ] && [ -z "${R20A_NO_LAUNCHD:-}" ]; then
  label="com.netclaw.$run-watchdog"; plist="$HOME/Library/LaunchAgents/$label.plist"
  [ ! -e "$plist" ] || { echo "refused: watchdog $label already exists" >&2; exit 3; }
  py="$(command -v python3)"
  cat > "$plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
<key>Label</key><string>$label</string>
<key>ProgramArguments</key><array><string>$py</string><string>-I</string><string>$here/labs/cloud/r20a/watchdog.py</string><string>$dir/run.json</string></array>
<key>RunAtLoad</key><true/>
<key>StartInterval</key><integer>60</integer>
<key>StandardOutPath</key><string>$dir/watchdog.stdout.log</string>
<key>StandardErrorPath</key><string>$dir/watchdog.stderr.log</string>
</dict></plist>
PL
  launchctl bootstrap "gui/$(id -u)" "$plist"
fi
echo "$run"
