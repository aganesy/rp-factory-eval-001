#!/usr/bin/env bash
# Print the path of the pinned Godot build. Download and verify it on first use.
# GODOT_CACHE changes the folder for downloads.
set -euo pipefail
version=4.8-stable
name=Godot_v${version}_linux.x86_64
# From SHA512-SUMS.txt of the same release. Change both lines together.
sha512=3b56f9fe8f0ea24c9af9ed820d6f7897664aef4aa0fba5fa8cfc2ed6022782bba1a7a1ca69b940e680b0e942b3e154c651db1609c9eb9c96f31f2fad8352193b
url=https://github.com/godotengine/godot/releases/download/$version/$name.zip

cache=${GODOT_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/openworld-godot}/$version
if [[ ! -x "$cache/$name" ]]; then
  mkdir -p "$cache"
  # Parallel callers each download their own copy. The rename at the end is atomic.
  work=$(mktemp -d "$cache/download.XXXXXX")
  trap 'rm -rf "$work"' EXIT
  curl -sSfL --retry 3 --max-time 600 -o "$work/godot.zip" "$url"
  if ! sha512sum --check --status <<<"$sha512  $work/godot.zip"; then
    echo "The download of $name does not match its checksum." >&2
    exit 1
  fi
  unzip -q "$work/godot.zip" "$name" -d "$work"
  chmod +x "$work/$name"
  mv -f "$work/$name" "$cache/$name"
fi
echo "$cache/$name"
