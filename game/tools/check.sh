#!/usr/bin/env bash
# Check that every script and scene of the project loads. This runs no test.
set -euo pipefail
game=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
godot=$("$BASH" "$game/tools/godot.sh")
source "$game/tools/import.sh"
timeout 120 "$godot" --headless --path "$game" --script res://tools/check.gd
