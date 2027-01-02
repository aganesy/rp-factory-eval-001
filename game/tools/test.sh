#!/usr/bin/env bash
# Import the project and run its tests without a window.
# Without arguments it runs every game/tests/test_*.gd, otherwise only the named files.
set -euo pipefail
game=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
files=()
for file in "$@"; do
  if [[ "$file" != res://* ]]; then
    if [[ ! -f "$file" ]]; then
      echo "No such test file: $file" >&2
      exit 1
    fi
    file=$(realpath "$file")
  fi
  files+=("$file")
done
godot=$("$BASH" "$game/tools/godot.sh")
source "$game/tools/import.sh"
# A fixed frame rate lets the physics run as fast as the computer can, with one tick per frame.
# The runner limits each test. This limit also ends a test that never yields.
timeout "${GAME_TEST_TIMEOUT:-900}" "$godot" --headless --fixed-fps 60 --path "$game" --script res://tools/run_tests.gd -- "${files[@]}"
