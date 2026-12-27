#!/bin/zsh
# Capture ONE window (front window of one app), never the whole screen.
# usage: shoot.sh "<App name>" <shot-name> [delay-seconds]
# e.g.   shoot.sh "Google Chrome" devnet-01-reservations 5
set -eu
app="$1"; name="$2"; delay="${3:-4}"
out="${0:A:h}/../shots/${name}.png"
echo "Bring the right tab/window of '$app' to the front. Capturing in ${delay}s..."; sleep "$delay"
osascript -e "tell application \"$app\" to activate" >/dev/null
sleep 1
b=$(osascript -e "tell application \"$app\" to get bounds of front window")
IFS=', ' read -r x1 y1 x2 y2 <<<"$b"
screencapture -x -R"$x1,$y1,$((x2-x1)),$((y2-y1))" "$out"
echo "saved $out"
