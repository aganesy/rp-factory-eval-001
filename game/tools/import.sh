# Sourced by check.sh and test.sh, which set game and godot.
# Runs at the same time must share neither user:// nor the settings of the editor.
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export XDG_DATA_HOME=$scratch/data XDG_CONFIG_HOME=$scratch/config
# A fresh checkout has no .godot folder with the class names and imported files.
# The editor reports broken files here but does not fail. check.gd and run_tests.gd do.
if ! log=$(timeout 300 "$godot" --headless --path "$game" --import 2>&1); then
  echo "$log" >&2
  echo "Godot could not import the project." >&2
  exit 1
fi
