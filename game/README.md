# Open World Framework

A reusable Godot 4.8 framework for single-player, anime-style open-world
action games. Desktop PC comes first, with keyboard, mouse and gamepad.

| Folder | Content |
| --- | --- |
| `addons/openworld/` | The framework. It never refers to the other folders. |
| `demo/` | Sample content that uses the framework. |
| `tests/` | Headless tests. |
| `tools/` | Scripts for the checks and tests below. |

## Open and run

Open `game/project.godot` with Godot 4.8 stable and press F5. On 64-bit Linux
the pinned official build can also be downloaded and started from the root of
the repository:

    "$(bash game/tools/godot.sh)" --path game

The main scene shows all features so far. Its controls are listed on screen.
Each feature has its own area, a scene in `demo/stations/`. To add one, put
`demo/station.gd` at the root of a new scene there, such as `20_gliding.tscn`,
and fill in its title and description. The game finds it by itself, so no other
file changes.

The gate of the last area leads to a small game on a streamed map, in
`demo/adventure/`. To make a game of your own, read the
[guide](addons/openworld/GUIDE.md).

`godot.sh` verifies the download with the checksum in the script and keeps it
in `~/.cache/openworld-godot`. Set `GODOT_CACHE` to use another folder. To move
to a new version, change `version` and `sha512` together.

## Check and test

    bash game/tools/check.sh                            # Loads all scripts and scenes.
    bash game/tools/test.sh game/tests/test_project.gd  # Runs the named test files.
    bash game/tools/test.sh                             # Runs all tests.

All three need Linux with `curl` and `unzip`, but no display. The check runs
before each merge, all tests run every hour.

A test file is named `test_*.gd`, lies in `tests/` and extends `GameTestCase`:

    extends GameTestCase

    func test_node_enters_the_tree() -> void:
        var node: Node = add(Node.new())
        await ticks(1)
        check(node.is_inside_tree())

Tests run faster than real time, with one physics tick per frame. Measure time
in ticks or with the timers of the engine, never with the system clock.

A test fails on a failed check, on any engine or script error, without any
check, and after 60 seconds. If the error is the expected result, call
`expect_error("part of its text")` after it.

`tests/test_replay.gd` plays each station at random, loads the last save and plays
the same again. If it fails after you have added a station, `_export_state` or
`_restore_state` leaves something out.

## Build

The workflow `.github/workflows/game-build.yml` exports the default branch
twice each morning, at 05:37 and 07:37 JST, and can be started manually. It
replaces the files of the prerelease `game-latest`, so the links stay the same.
If the export fails or the game does not run, the last build stays there.

    bash game/tools/export.sh /tmp/game  # The same builds, in an empty folder.

The first export downloads 1.3 GB of export templates and keeps 300 MB of them.
`templates.sh` verifies them like `godot.sh`. Change the version in both files.
The release notes show the help text of the main scene.

## Rules

- Declare all types. An untyped declaration is an error.
- Keep input, game state and presentation apart, as described in
  [ARCHITECTURE.md](addons/openworld/ARCHITECTURE.md).
- Commit the `.uid` and `.import` files that Godot creates next to a file.
- Add only original or freely licensed material.
