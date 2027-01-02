# Architecture

To make a game with the framework, start with the [guide](GUIDE.md).

These rules keep co-op play possible later without rewriting movement, combat
and saves. Networking itself is not part of the framework.

| Folder | Content |
| --- | --- |
| `core/` | Commands, entities and the tick. |
| `input/` | Turns devices into commands. |
| `presentation/` | Cameras, visuals, audio and UI. |
| `movement/` | Walking, jumping, climbing, gliding, stamina and the states of a character. |
| `combat/` | Health, attacks, a skill and a dodge. |
| `enemies/` | Decisions of enemies, and places where they appear. |
| `party/` | Characters that take turns in one body. |
| `interaction/` | Things to use, such as chests. |
| `streaming/` | Loads and unloads the parts of a large world. |
| `save/` | Save slots with a section for each system. |
| `elements/` | Elements on a target and their reactions. |
| any other | More gameplay, such as quests. |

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

## Move a character

A character is a `CharacterBody3D` with a collision shape and a
`CharacterMotor` as its child. Use a shape with a flat bottom, such as a
cylinder: a capsule gets stuck at steps. The origin of the body is at its feet.
`MovementSettings` and `CameraSettings` are resources that can be saved as files
and edited in the inspector.

To add a way to move, such as climbing, extend `MovementState` and pass it to
`motor.add_state`. The motor runs one state per tick:

- A state starts when `_can_start` returns true and its `_priority` is higher
  than that of the current state. Ground and air have priority 0.
- It ends when `_step` returns false. Then the best state that can start
  follows.
- In `_step`, set `motor.velocity` and call `motor.move`, or use helpers such as
  `motor.steer` and `motor.fall`.
- `motor.just_pressed` tells a press from a held button. Call `motor.use_jump`
  if the state reacts to the jump button itself.
- Everything it remembers between ticks belongs into `_export_state`.

Add the same states before restoring a saved game.

`ClimbState` lets a character climb every surface that is steeper than
`max_slope`, except other characters, loose objects and bodies in the group
`not_climbable`. The sizes in `ClimbSettings` must match its collision shape.

Give the motor a `Stamina` node to limit sprinting and climbing. A state that
costs something calls `drain` in each tick or `pay` once, and ends or stays away
when that returns false. `hold` keeps recovery from starting. `StaminaBar` shows it.
A state that needs free hands also checks `motor.is_free`.


`GlideState` opens a glider when jump is pressed high enough in the air, and
closes it at the next press, on the ground or without stamina. An `Updraft` node
lifts gliders. A `StateVisual` shows a model only during one state.

`OrbitCamera` follows a character and gives its view to the command source. It
stays in front of collision shapes only. Leaves and the like have none and could
hide the character, so let their material fade out near the camera, as in
`demo/adventure/tree.tscn`.

## Let a character fight

Use `Fighter` in place of `CharacterMotor`. Players and enemies differ only in
their command source and their resources:

| Resource | Content |
| --- | --- |
| `CombatStats` | Health, attack, defense, team and the size that attacks can hit. |
| `AttackData` | Times of warning, hit and pause, damage, hit area and cooldown. |
| `DodgeData` | Length, speed, invulnerable time and stamina cost. |

All fighters that can hit each other belong to one `CombatArena`:

    arena.add(hero.combat)
    arena.add(slime.combat)

- Add the fighters of a streamed chunk in `chunk_loaded`. They leave the arena
  by themselves when they are freed.
- Damage is `attack * damage * 100 / (100 + defense)`. To change it, extend
  `DamageFormula` and set `arena.formula`.
- The normal attacks in `combo` follow each other when attack is pressed again.
  An attack hits a target once, and its own team only with `hits_own_team`.
- During its warning an attack turns to the held direction. Without one it
  turns at once to the closest opponent within `aim_distance` metres. Set that
  on the `Fighter` of the player. It is 0 by default, which means off.
- A dodge costs stamina if the fighter has a `Stamina` node. To pay in another
  way, set `combat.spend_stamina` to a function that takes the cost and returns
  whether it was paid.
- `happened` reports `attack_started`, `hit`, `damaged`, `defeated`, `dodged`
  and `healed`. `DamageNumbers` and `AttackArea` show examples.
- A state with a priority above 5 interrupts an attack, unless it waits for
  `motor.is_free`, like climbing.
- On a wall a fighter can only fight while its feet are on the ground. Then it
  lets go of the wall.
- Something that fights without walking, such as a turret, can own a
  `CombatComponent` directly. See `demo/training_target.gd`.

The station `demo/stations/20_combat.tscn` shows it in the main scene.

## Add enemies

An enemy is a body with a `Fighter` and an `EnemyBrain` next to each other, such
as `demo/enemies/brute.tscn`. The brain looks for the closest fighter of another
team and sends commands like a player. `EnemySettings` holds its behavior, and
the `startup` of its attacks is the warning. `AttackArea` makes that visible.

To place one, add a `SpawnPoint` with a unique `id` below a `Node3D`. Then one
call registers everything below a node and connects the brains:

    EnemyBrain.join(world, arena, camp)
    streamer.chunk_loaded.connect(
            func(_key: Vector2i, chunk: Node3D) -> void: EnemyBrain.join(world, arena, chunk))

- The enemy is never freed. For its return the spawn point resets it, so saves
  and streaming need nothing special. The time to its return stands still while
  its chunk is away.
- For a ranged attack set `hit_length`, `attack_distance` and
  `retreat_distance`. The enemy shoots only with a clear view, but walls do not
  stop an attack that has begun.
- It walks straight and goes around what blocks it. If it cannot reach its
  target it gives up, and if it cannot walk home it is put there. A target that
  the first attack of the combo cannot hit because of its height, such as on a
  ledge or in the air, is not attacked and soon forgotten. A maze needs
  real path finding, for example in another `CommandSource`.

The station `demo/stations/60_enemies.tscn` has a melee and a ranged enemy.

## Play a party

Use `PartyFighter` in place of `Fighter` and list up to four `PartyMember`
resources. They take turns in one body:

- A switch changes only who fights. Position, motion, the way to move and the
  stamina stay, and so do elements. A switch on a wall or in the air goes on
  there. It ends an attack at once and is refused during a dodge or a hold.
- Each character keeps its health and cooldown, which runs on while it waits.
  Change the health of others with `heal`, and read it with `health_of`.
- A defeated character is replaced at once by the next living one. `happened`
  reports `switched`, and `party_defeated` when nobody is left.
- `PartyFigure` and `PartyBar` show the character in the field and the party.

## Add elements and reactions

An `ElementData` is a name, a color and how fast it fades. Set it as `element`
of an `AttackData`. A `ReactionData` names the element on the target, the one
that arrives, and any mix of effects: a multiplier for the hit, damage around
the target, damage over time and a hold. Collect the reactions in a
`ReactionTable` and give it to the arena:

    arena.reactions = preload("res://demo/elements/reactions.tres")

- An element without a reaction stays and fades. The same element again renews
  its strength, but never adds to it.
- An arriving element reacts with the oldest element first, and goes on with the
  next while it has strength left. What is left after a reaction is lost.
- Of several reactions for the same two elements, the first in the table counts.
- Hits of the same tick count in the order of the attacker IDs.
- An area can spread an element, and that can react again. Each fighter reacts
  at most once to an attack, so this always ends.
- Damage over time of the same reaction starts again instead of adding up. It
  keeps the higher damage. A longer hold replaces a shorter one.
- `happened` reports `element_applied`, `reacted` and `released`. Damage by a
  reaction is a `damaged` event with the name of the reaction as its `cause`.

The station `demo/stations/40_elements.tscn` shows a sample set.

## Stream a large world

Cut the world into square chunk scenes with a `Node3D` at the centre of each.
List their files in a `WorldManifest` and add a `WorldStreamer` to the scene:

    streamer.manifest = preload("res://demo/world/manifest.tres")
    streamer.world = world
    streamer.focus = hero_body

- Each `SimEntity` in a chunk needs an ID that is unique in the whole world. It
  keeps its state while the chunk is away. One that was freed or moved to a
  node outside the chunk does not return with it. Neither does the physics body
  that is its parent, so give each entity a body of its own.
- `chunk_loaded` is the place to give entities a `CommandSource`.
- Chunks arrive when the disk is done, except for the ground next to the focus.
  An entity near the player is therefore always there, but the tick in which a
  distant one starts can differ. Switch `background` off for replays.
- Before placing the player from a save, call `restore_state` and then
  `ensure_ground`. `SaveGame.register_world` does both.
- `ground_margin` must exceed the size of the player plus the way of one tick.
- A missing or broken chunk reports an error and stays empty. It is tried again
  after the player has been far away.

## Save and load

`SaveGame` writes slots to `user://saves`. `register_world` covers all entities,
with the player and the party, and the chunks that have been present:

    saves.register_world(world, &"hero", streamer)
    saves.register("quests", 2, quests.export_state, quests.restore_state, migrate)
    if saves.save("slot1") != SaveGame.Result.OK:
        show_message(saves.error)

- Load between ticks, with the same entities and movement states registered as
  when saving. Enemies of a `SpawnPoint` always exist. Entities that the game
  creates in another way must exist before that.
- Raise the version of a section when its data changes. `migrate` gets the old
  data and its version, and returns the data of the next version.
- Nothing is restored unless the whole file can be read. A section that no
  system claims is kept for the next save. Call `start_new_game` to forget it.
- `save` refuses to replace a damaged or newer save. Ask the player, then pass
  `true`. The previous good save stays as a backup: `load_slot("slot1", true)`.
  If only the file of the slot is missing, the backup takes its place.
- Connect a checkpoint to `autosave`, which has a slot of its own.
- Files hold JSON only. Loading one never creates a script or an object.

The station `demo/stations/70_saving.tscn` shows it in the main scene.
