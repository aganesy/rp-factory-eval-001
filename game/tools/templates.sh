#!/usr/bin/env bash
# Print the folder with the export templates of the pinned Godot build. Download and verify them on first use.
# GODOT_CACHE changes the folder for downloads, as in godot.sh.
set -euo pipefail
version=4.8-stable
# From SHA512-SUMS.txt of the same release. Change both lines together with those in godot.sh.
sha512=1a9f118018565249d83751c9278940b08c1c00bf5c02951a55741a122cefed497fe7178832ec3818b3887f7adab03b0e4f07b0526080325292d2a08679f7e307
url=https://github.com/godotengine/godot/releases/download/$version/Godot_v${version}_export_templates.tpz
# Only these of the 1.3 GB are needed.
files=(version.txt windows_release_x86_64.exe linux_release.x86_64 macos.zip)

cache=${GODOT_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/openworld-godot}/$version
if [[ ! -d "$cache/templates" ]]; then
  mkdir -p "$cache"
  work=$(mktemp -d "$cache/download.XXXXXX")
  trap 'rm -rf "$work"' EXIT
  curl -sSfL --retry 3 --max-time 1200 -o "$work/templates.tpz" "$url"
  if ! sha512sum --check --status <<<"$sha512  $work/templates.tpz"; then
    echo "The download of the export templates does not match its checksum." >&2
    exit 1
  fi
  mkdir "$work/templates"
  unzip -q -j "$work/templates.tpz" "${files[@]/#/templates/}" -d "$work/templates"
  # Another caller may have been faster. Its files are the same.
  mv -T "$work/templates" "$cache/templates" 2> /dev/null || [[ -d "$cache/templates" ]]
fi
echo "$cache/templates"
