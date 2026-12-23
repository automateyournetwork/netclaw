#!/usr/bin/env bash
# Shared installer for external, pinned, signed binary MCP servers (spec 286, FR-002/FR-003).
# Contract: specs/286-proxmox-mcp/contracts/external-binary-helper.md. Callers pass only an id;
# everything else comes from config/external-binaries.json (override: NETCLAW_EXTBIN_PINS, for tests).
#
# Exit codes: 0 ok, 2 unsupported platform / empty or malformed pin, 3 verification failed,
#             4 download failed, 5 extraction or --version check failed.
# Install target: $RUNTIME_HOME/<id>/bin/<version>/ , symlink bin/current -> <version>/<binary>,
# bin/installed.json written last. No sudo, no writes outside $RUNTIME_HOME.

EXTBIN_PINS="${NETCLAW_EXTBIN_PINS:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../config" && pwd)/external-binaries.json}"

# Read one scalar from the pin file by dotted path (empty when absent or not a scalar).
_extbin_get() {
    python3 -I -c 'import json, sys
node = json.load(open(sys.argv[1]))
for key in sys.argv[2].split("."):
    node = node.get(key) if isinstance(node, dict) else None
print("" if node is None or isinstance(node, (dict, list)) else node)' "$EXTBIN_PINS" "$1" 2>/dev/null
}

_extbin_home() { printf '%s' "${RUNTIME_HOME:-$HOME/.openclaw}"; }

_extbin_sha256() { sha256sum "$1" | cut -d' ' -f1; }

# HTTPS only, including redirects; the caller builds the URL from the pin.
_extbin_fetch() {
    case "$1" in https://*) ;; *) return 4 ;; esac
    curl --proto '=https' --proto-redir '=https' --tlsv1.2 -fsSL --max-time 300 -o "$2" "$1" || return 4
}

# Reject (never sanitise) anything but plain files and directories with in-tree paths, then extract.
_extbin_extract() {
    python3 -I - "$1" "$2" <<'PY'
import os, sys, tarfile
source, dest = sys.argv[1], os.path.realpath(sys.argv[2])
try:
    with tarfile.open(source, "r:gz") as tar:
        members, total = tar.getmembers(), 0
        for member in members:
            name = member.name
            if name.startswith("/") or ".." in name.split("/"):
                raise ValueError("unsafe member path: " + name)
            if not (member.isreg() or member.isdir()):
                raise ValueError("links and special files are not allowed: " + name)
            total += member.size
        if total > 512 * 1024 * 1024:
            raise ValueError("archive too large")
        tar.extractall(dest, members, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
except (OSError, tarfile.TarError, ValueError) as err:
    print("unsafe or unreadable archive: %s" % err, file=sys.stderr)
    sys.exit(1)
PY
}

# Print the supported platform and return 2 before any network call.
extbin_check_platform() {
    local os arch
    os=$(_extbin_get "servers.$1.platform.os")
    arch=$(_extbin_get "servers.$1.platform.arch")
    if [ -n "$os" ] && [ -n "$arch" ] \
        && [ "$(uname -s | tr '[:upper:]' '[:lower:]')" = "$os" ] && [ "$(uname -m)" = "$arch" ]; then
        return 0
    fi
    echo "external binary '$1' supports ${os:-?} ${arch:-?} only (this host: $(uname -s) $(uname -m))" >&2
    return 2
}

# Print the path of a cosign >= minMajor: PATH first, else the pinned fetch under <runtime-home>/tools/.
extbin_cosign() (
    umask 077
    local min_major version expected_sha tools_dir target tmp major
    min_major=$(_extbin_get tools.cosign.minMajor)
    version=$(_extbin_get tools.cosign.fallbackVersion)
    expected_sha=$(_extbin_get tools.cosign.fallbackSha256)
    if command -v cosign >/dev/null 2>&1; then
        major=$(cosign version 2>/dev/null | sed -n 's/^GitVersion:[[:space:]]*v\{0,1\}\([0-9][0-9]*\)\..*/\1/p' | head -n1)
        if [ -n "$major" ] && [ -n "$min_major" ] && [ "$major" -ge "$min_major" ]; then
            command -v cosign
            return 0
        fi
    fi
    [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && "$expected_sha" =~ ^[0-9a-f]{64}$ ]] || {
        echo "cosign pin is missing or malformed" >&2; return 2; }
    tools_dir="$(_extbin_home)/tools"
    target="$tools_dir/cosign-$version"
    if [ -x "$target" ] && [ "$(_extbin_sha256 "$target")" = "$expected_sha" ]; then
        printf '%s\n' "$target"
        return 0
    fi
    mkdir -p "$tools_dir" || return 4
    tmp=$(mktemp -d "$tools_dir/.extbin.XXXXXX") || return 4
    trap 'rm -rf "$tmp"' EXIT
    echo "cosign >= ${min_major:-3} not found on PATH; fetching pinned cosign $version" >&2
    _extbin_fetch "https://github.com/sigstore/cosign/releases/download/v$version/cosign-linux-amd64" "$tmp/cosign" || return 4
    [ "$(_extbin_sha256 "$tmp/cosign")" = "$expected_sha" ] || { echo "cosign sha256 mismatch" >&2; return 3; }
    chmod 0755 "$tmp/cosign" && mv -f "$tmp/cosign" "$target" || return 4
    printf '%s\n' "$target"
)

# Print the installed version for <id>, or nothing.
extbin_current() {
    local info
    info="$(_extbin_home)/$1/bin/installed.json"
    [ -f "$info" ] && [ -x "$(_extbin_home)/$1/bin/current" ] || return 0
    python3 -I -c 'import json, sys
print(json.load(open(sys.argv[1])).get("version", ""))' "$info" 2>/dev/null
    return 0
}

# Install the pinned release of <id>; all-or-nothing (the temp dir is the only thing a failure can leave, and it is removed).
extbin_install() (
    umask 077
    local id="$1" server repo version sha asset member issuer identity base home tmp
    [[ "$id" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "invalid external binary id" >&2; return 2; }
    extbin_check_platform "$id" || return 2
    server="servers.$id"
    repo=$(_extbin_get "$server.repo");           version=$(_extbin_get "$server.version")
    sha=$(_extbin_get "$server.sha256");          asset=$(_extbin_get "$server.assetTemplate")
    member=$(_extbin_get "$server.binaryMember"); issuer=$(_extbin_get "$server.signature.issuer")
    identity=$(_extbin_get "$server.signature.identityRegexp")
    asset=${asset//\{version\}/$version}; member=${member//\{version\}/$version}
    if [ -z "$sha" ]; then
        echo "pin for '$id' has no sha256 (release not published yet); refusing to install" >&2; return 2
    fi
    [[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ && "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ \
        && "$sha" =~ ^[0-9a-f]{64}$ && "$asset" =~ ^[A-Za-z0-9._-]+$ \
        && "$member" =~ ^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$ && "$member" != *..* \
        && -n "$issuer" && -n "$identity" ]] || { echo "pin for '$id' is malformed" >&2; return 2; }

    home=$(_extbin_home)
    mkdir -p "$home" || return 4
    tmp=$(mktemp -d "$home/.extbin.XXXXXX") || return 4
    trap 'rm -rf "$tmp"' EXIT
    base="https://github.com/$repo/releases/download/v$version"
    local suffix
    for suffix in "" .sha256 .cosign.bundle; do
        _extbin_fetch "$base/$asset$suffix" "$tmp/$asset$suffix" || { echo "download failed: $asset$suffix" >&2; return 4; }
    done

    # Untrusted until all three checks pass, in this order; nothing is executed before then.
    local actual published cosign_bin
    actual=$(_extbin_sha256 "$tmp/$asset")
    [ "$actual" = "$sha" ] || { echo "tarball sha256 does not match the pin" >&2; return 3; }
    published=$(awk 'NR==1 {print $1}' "$tmp/$asset.sha256")
    [ "$actual" = "$published" ] || { echo "tarball sha256 does not match the published .sha256" >&2; return 3; }
    cosign_bin=$(extbin_cosign) || { echo "no usable cosign" >&2; return 3; }
    "$cosign_bin" verify-blob --bundle "$tmp/$asset.cosign.bundle" \
        --certificate-oidc-issuer "$issuer" --certificate-identity-regexp "$identity" "$tmp/$asset" >/dev/null \
        || { echo "cosign signature verification failed" >&2; return 3; }

    local stage="$tmp/x" binary output
    if ! { mkdir "$stage" && _extbin_extract "$tmp/$asset" "$stage"; }; then echo "extraction refused" >&2; return 5; fi
    binary="$stage/$member"
    if [ ! -f "$binary" ] || [ -L "$binary" ]; then echo "binary not found in the tarball: $member" >&2; return 5; fi
    chmod 0755 "$binary"
    output=$(timeout 10 env -i "$binary" --version 2>/dev/null) || { echo "--version failed" >&2; return 5; }
    output=" $(printf '%s' "$output" | tr -s '[:space:]' ' ') "
    [[ "$output" == *" $version "* || "$output" == *" v$version "* ]] || {
        echo "binary does not report pinned version $version" >&2; return 5; }

    # Local renames only. The previous install is parked in $tmp and restored on any failure, so a
    # failed promotion leaves the old version, symlink and installed.json exactly as they were.
    local root="$home/$id/bin" name
    name=$(basename "$member")
    mkdir -p "$root" || return 5
    python3 -I -c 'import json, sys, time
cid, ver, sha, cosign, cosign_ver, out = sys.argv[1:7]
json.dump({"id": cid, "version": ver, "sha256": sha,
           "verifiedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "cosign": {"path": cosign, "version": cosign_ver}}, open(out, "w"), indent=2)' \
        "$id" "$version" "$sha" "$cosign_bin" \
        "$("$cosign_bin" version 2>/dev/null | sed -n 's/^GitVersion:[[:space:]]*v\{0,1\}//p' | head -n1)" "$tmp/installed.json" || return 5
    mkdir "$tmp/old" || return 5
    # Copies first: until the directory move below, a failure has changed nothing.
    [ ! -L "$root/current" ] || cp -P "$root/current" "$tmp/old/current" || return 5
    [ ! -f "$root/installed.json" ] || cp -p "$root/installed.json" "$tmp/old/installed.json" || return 5
    [ ! -e "$root/$version" ] || mv "$root/$version" "$tmp/old/dir" || return 5
    if mv "$stage/$(dirname "$member")" "$root/$version" \
        && ln -sfn "$version/$name" "$root/.current.new" && mv -T "$root/.current.new" "$root/current" \
        && mv -f "$tmp/installed.json" "$root/installed.json"; then
        echo "installed $id $version"
        return 0
    fi
    rm -rf "${root:?}/$version" "$root/.current.new"
    [ ! -e "$tmp/old/dir" ] || mv "$tmp/old/dir" "$root/$version"
    if [ -L "$tmp/old/current" ]; then mv -T "$tmp/old/current" "$root/current"; else rm -f "$root/current"; fi
    if [ -f "$tmp/old/installed.json" ]; then mv -f "$tmp/old/installed.json" "$root/installed.json"; else rm -f "$root/installed.json"; fi
    echo "promotion failed; previous installation restored" >&2
    return 5
)

# Install the pinned release alongside the current one; `current` only moves after the new binary passes --version
# (extbin_install guarantees that and restores the old install on any failure). Older version directories are pruned
# only after success. Restarting the service is the caller's job.
extbin_upgrade() (
    local id="$1" before after root dir
    before=$(extbin_current "$id")
    extbin_install "$id" || return $?
    after=$(extbin_current "$id")
    root="$(_extbin_home)/$id/bin"
    for dir in "$root"/*/; do
        dir=${dir%/}
        [[ "$(basename "$dir")" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && "$(basename "$dir")" != "$after" ]] && rm -rf "$dir"
    done
    echo "upgraded $id ${before:-none} -> $after"
)

# Remove the binaries, symlink and installed.json of <id>; config and credentials stay unless --purge removes the whole id directory.
extbin_remove() (
    local id="$1" home
    [[ "$id" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "invalid external binary id" >&2; return 2; }
    home=$(_extbin_get "servers.$id.repo")
    [ -n "$home" ] || [ -f "$(_extbin_home)/$id/bin/installed.json" ] || { echo "unknown external binary '$id'" >&2; return 2; }
    home=$(_extbin_home)
    rm -rf "${home:?}/$id/bin" || { echo "could not remove $home/$id/bin" >&2; return 1; }
    [ "${2:-}" != "--purge" ] || rm -rf "${home:?}/$id" || { echo "could not remove $home/$id" >&2; return 1; }
    echo "removed $id${2:+ ($2)}"
)
