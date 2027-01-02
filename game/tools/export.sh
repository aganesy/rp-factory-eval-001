#!/usr/bin/env bash
# Export the game for Windows, Linux and macOS into an empty folder, start the Linux build and write release notes.
set -euo pipefail
out=${1:?usage: export.sh FOLDER}
mkdir -p "$out"
out=$(cd "$out" && pwd)
if [[ -n "$(ls -A "$out")" ]]; then
  echo "$out is not empty." >&2
  exit 1
fi
game=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# An export can succeed with a broken script in it, so load everything first.
"$BASH" "$game/tools/check.sh"
godot=$("$BASH" "$game/tools/godot.sh")
templates=$("$BASH" "$game/tools/templates.sh")
source "$game/tools/import.sh"
mkdir -p "$XDG_DATA_HOME/godot/export_templates"
ln -s "$templates" "$XDG_DATA_HOME/godot/export_templates/$(cat "$templates/version.txt")"

export_to() {
  mkdir -p "$(dirname "$2")"
  # Without an export template, for example, Godot can report an error and still exit with 0.
  if ! timeout 600 "$godot" --headless --path "$game" --export-release "$1" "$2" > "$scratch/export.log" 2>&1 || [[ ! -s "$2" ]]; then
    cat "$scratch/export.log" >&2
    echo "Godot could not export the $1 build." >&2
    exit 1
  fi
}
export_to Windows "$scratch/windows/openworld/openworld.exe"
export_to Linux "$scratch/linux/openworld/openworld.x86_64"
export_to macOS "$out/openworld-macos.zip"

# The game has to run until the limit ends it. A release build hides most script errors,
# so the engine of the editor, which reports them, also runs the exported files.
runs() {
  local code=0
  timeout "${GAME_START_SECONDS:-10}" "$@" --headless > "$scratch/start.log" 2>&1 || code=$?
  if [[ $code != 124 ]] || grep -qE '^(SCRIPT |USER )?ERROR:' "$scratch/start.log"; then
    cat "$scratch/start.log" >&2
    echo "The exported game does not run without errors (exit code $code)." >&2
    exit 1
  fi
}
runs "$scratch/linux/openworld/openworld.x86_64"
runs "$godot" --main-pack "$scratch/linux/openworld/openworld.pck"
runs "$godot" --main-pack "$scratch/linux/openworld/openworld.pck" res://demo/adventure/adventure.tscn
# The map names its chunks by path and loads only those around the hero, so look for the others as well.
if ! timeout 120 "$godot" --main-pack "$scratch/linux/openworld/openworld.pck" --headless \
    --script "$game/tools/check_pack.gd" > "$scratch/start.log" 2>&1; then
  cat "$scratch/start.log" >&2
  echo "The exported game has no complete map." >&2
  exit 1
fi

# The help on screen lists the controls and features of this build, so the notes show the same text.
# After a script error the engine would keep running.
timeout "${HELP_SECONDS:-60}" "$godot" --headless --path "$game" --script res://tools/write_help.gd -- "$scratch/help" > "$scratch/start.log" 2>&1 || true
if [[ ! -s "$scratch/help" ]]; then
  cat "$scratch/start.log" >&2
  echo "The help text of the game could not be read." >&2
  exit 1
fi

(cd "$scratch/windows" && zip -q -r "$out/openworld-windows.zip" openworld)
tar -czf "$out/openworld-linux.tar.gz" -C "$scratch/linux" openworld
{
  echo "Built from commit $(git -C "$game" rev-parse HEAD) on $(date -u '+%Y-%m-%d %H:%M UTC') ($(TZ=Asia/Tokyo date '+%H:%M JST'))."
  printf '\n## Controls and features\n\n```text\n'
  cat "$scratch/help"
  echo '```'
  cat <<'NOTES'

## Start

The builds are not signed by a registered developer, so Windows and macOS show a warning on the first start.

- **Windows (64-bit):** Download `openworld-windows.zip`, extract the whole archive and start `openworld.exe`. If "Windows protected your PC" appears, choose "More info" and "Run anyway".
- **macOS (Intel and Apple silicon):** Download `openworld-macos.zip`, open it and start the app. After the warning, open System Settings, "Privacy & Security", and choose "Open Anyway". On older versions, right-click the app and choose "Open".
- **Linux (64-bit):** Download `openworld-linux.tar.gz`, extract it with `tar -xzf openworld-linux.tar.gz` and start `openworld/openworld.x86_64`.

The game needs a graphics card with Vulkan, Direct3D 12 or Metal.
NOTES
} > "$out/notes.md"
ls -l "$out"
