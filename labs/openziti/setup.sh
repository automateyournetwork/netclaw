#!/usr/bin/env bash
# Lab network for N2N over OpenZiti (spec 291). Creates the identities, services and policies from
# docs/N2N-OVER-OPENZITI.md on an OpenZiti network you are already logged in to (`ziti edge login ...`).
# A throwaway controller and router for this: `ziti edge quickstart` (one process, localhost:1280).
#
#   labs/openziti/setup.sh <output-dir>      # writes one enrollment JWT per identity into <output-dir>
#
# Safe to run again: it skips what exists. An identity that exists keeps its old JWT (or none, once enrolled).
#
# Each claw then enrolls its own JWT: `netclaw peering ziti enroll <output-dir>/<name>.jwt --home <claw home>`.
# No configs: every claw binds or dials its service by name with the OpenZiti SDK. No tunneler.
#
# Identity       role attribute    used by
#   border-myrisk  myrisk-border     the risk's Border (binds myrisk-in2n and myrisk-en2n)
#   member1        myrisk-members    a member of the risk (dials myrisk-in2n)
#   border-a       border-a          eN2N Border A (binds border-a-mesh, the mesh port 1179)
#   border-b       border-a-peers    eN2N Border B (dials border-a-mesh)
set -euo pipefail
out=${1:?usage: setup.sh <output-dir>}
mkdir -p "$out"; chmod 700 "$out"

# have <type> <name>: true when an entity of that type and name exists. The listing is captured first:
# `ziti ... | grep -q` under pipefail can fail on SIGPIPE and then create a duplicate.
have() {
  local listing
  listing=$(ziti edge list "$1" "name=\"$2\"")
  grep -q -- " $2 " <<<"$listing"
}
identity() {  # identity <name> <role>
  if have identities "$1"; then echo "identity $1 exists; $out/$1.jwt not rewritten"; return; fi
  ziti edge create identity "$1" -o "$out/$1.jwt" -a "$2"
}
service() { have services "$1" || ziti edge create service "$1"; }
policy() {  # policy <name> <Bind|Dial> <service roles> <identity roles>
  have service-policies "$1" || ziti edge create service-policy "$1" "$2" --service-roles "$3" --identity-roles "$4"
}

identity border-myrisk myrisk-border
identity member1 myrisk-members
identity border-a border-a
identity border-b border-a-peers

# Scenarios 1 (classic) and 2 (registry): the Border binds both services; members dial iN2N only.
service myrisk-in2n
service myrisk-en2n
policy myrisk-bind Bind @myrisk-in2n,@myrisk-en2n '#myrisk-border'
policy myrisk-in2n-dial Dial @myrisk-in2n '#myrisk-members'

# Scenario 4 (classic eN2N): Border A binds its mesh service; Border B dials it.
service border-a-mesh
policy border-a-mesh-bind Bind @border-a-mesh '#border-a'
policy border-a-mesh-dial Dial @border-a-mesh '#border-a-peers'

# A quickstart network already has all-endpoints/all-routers policies; add them only if missing.
have edge-router-policies ncfed-lab ||
  ziti edge create edge-router-policy ncfed-lab --edge-router-roles '#all' \
    --identity-roles '#myrisk-border,#myrisk-members,#border-a,#border-a-peers'
have service-edge-router-policies ncfed-lab ||
  ziti edge create service-edge-router-policy ncfed-lab --edge-router-roles '#all' \
    --service-roles '@myrisk-in2n,@myrisk-en2n,@border-a-mesh'
echo "enrollment JWTs in $out"
