# Architecture

These rules keep co-op play possible later without rewriting movement, combat
and saves. Networking itself is not part of the framework.

| Folder | Content |
| --- | --- |
| `core/` | Commands, entities and the tick. |
| `input/` | Turns devices into commands. |
| `presentation/` | Cameras, visuals, audio and UI. |
| any other | Gameplay, such as movement or combat. |

1. **Commands are the only way in.** A `CommandSource` turns a player, an AI or
   a script into one `EntityCommand` per tick. Gameplay never reads `Input`.
2. **State changes only in the physics tick.** `SimWorld` first asks for all
   commands, then calls `step` on each `SimEntity` in the order of the IDs.
   `_process`, input events, animations and the UI change no game state.
3. **Presentation observes.** It reads state or connects to `SimEntity.happened`
   and `SimWorld.ticked`. Removing it must not change a result.
4. **IDs are stable.** An ID is unique in its world and never changes. Saved
   data names other entities by ID, never by node path.
5. **State is plain data.** `export_state` returns only what JSON can hold.
   After `restore_state`, the same commands give the same result.
6. **Chance is state.** An entity owns its `RandomNumberGenerator` and exports
   its `seed` and `state` as strings, because JSON rounds large integers.
   Global random functions and the clock have no place in gameplay. That
   includes `pick_random()` and `shuffle()` of arrays, `randomize()`, scene tree
   timers and frame counters. Pick with `items[rng.randi_range(0, last)]` and
   count time down in `_step`.

`tests/test_simulation.gd` checks the results, and that no script outside
`input/` and `presentation/` uses input, the clock or global random functions.

## Add an entity

Extend `SimEntity` and override `_step`, `_export_state` and `_restore_state`.
It may be a child of the body that it moves. Then give it to the world:

    hero.id = &"hero"
    world.register(hero, PlayerCommandSource.new())

`set_source` hands it to an AI or to a `ScriptedCommandSource` at any time.
`PlayerCommandSource` adds default bindings for keyboard, mouse and gamepad. An
action that the project defines itself is left alone.

To save with full precision, use `JSON.stringify(state, "", true, true)`.
