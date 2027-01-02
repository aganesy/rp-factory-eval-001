# Make a game with the framework

`demo/adventure/` is a complete small game to copy from. The rules behind the
framework and the details of each part are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Start a new game

1. Create a Godot 4.8 project and copy the folder `addons/openworld` into it.
2. In the project settings choose Jolt Physics for 3D physics and switch on
   physics interpolation. Both match the values that the framework is tested with.
3. Make the scene of the player: a `CharacterBody3D` with a collision shape
   that has a flat bottom, and a `PartyFighter` or a `Fighter` as its child. The
   origin is at the feet. Give the fighter the ID `hero`.
4. Make the main scene: a `Node3D` with this script, some ground, a light and
   the scene of the player as the child `Hero`.

```gdscript
extends Node3D

var arena: CombatArena = CombatArena.new()
var saves: SaveGame = SaveGame.new()
var world: SimWorld = SimWorld.new()
var camera: OrbitCamera = OrbitCamera.new()


func _ready() -> void:
	add_child(world)
	add_child(camera)
	var hero: Fighter = $Hero/Motor
	hero.add_state(ClimbState.new())
	hero.add_state(GlideState.new())
	var source: PlayerCommandSource = PlayerCommandSource.new()
	world.register(hero, source)
	arena.add(hero.combat)
	camera.source = source
	camera.target = $Hero
	EnemyBrain.join(world, arena, self)
	saves.register_world(world, hero.id)
```

Keep `arena` in a variable, because fighters do not keep it in memory. The
input actions get default keys and buttons. Define an action with the same name
in the project settings to change it, for example `jump` or `attack`.

For a menu that a gamepad can use, add button A to `ui_accept` and B to
`ui_cancel` in the project settings, as in `game/project.godot`. Call
`source.ignore_pressed()` when it closes, or the same press makes the hero jump.

`hero.gd` in the demo adds the same two states with settings of their own. Leave
out the lines for climbing and gliding if the game does not need them.

## Add a character

1. Create a `CombatStats` resource with its health, attack and defense. Use the
   same `team` for the whole party.
2. Create an `AttackData` resource for each attack of the combo and one for the
   skill. `startup`, `active` and `recovery` are the times of an attack. Set
   `element` to give it an element.
3. Make a scene with the figure, with the origin at the feet.
4. Create a `PartyMember` resource that refers to all of these, and add it to
   `members` of the `PartyFighter`. See `demo/party/cinder.tres`.

A party has up to four members. To show them, add `PartyFigure` to the body and
`PartyBar` to the HUD.

## Add an enemy

1. Copy the folder `demo/enemies` to the same place in your project, because its
   scenes refer to the other files there. `brute.tscn` is a body with a `Fighter`
   named `Fighter` and an `EnemyBrain` named `Brain`.
2. Give the fighter other `CombatStats` and attacks. Use another `team` than
   that of the party. A long `startup` is a clear warning.
3. Give the brain other `EnemySettings`. For a ranged enemy set
   `attack_distance`, `retreat_distance` and the `hit_length` of the attack.
4. Place a `Node3D` in the level with a `SpawnPoint` as its child. Set a unique
   `id` and the scene of the enemy.

`EnemyBrain.join` brings every spawn point below a node into the game.

## Add an element

1. Create an `ElementData` resource with a unique name and a color.
2. Create a `ReactionData` resource for each element that it reacts with, and
   choose the effects.
3. Add these to a `ReactionTable` and give it to the arena once:
   `arena.reactions = preload("res://reactions.tres")`.
4. Set the element in the attacks that should apply it.

`demo/elements/reactions.tres` has five elements to start with. Copy its whole
folder to the same place to use them.

## Add a chunk to a large world

1. Make a scene with a `Node3D` at its root. The origin is the centre of the
   chunk, and the ground covers a square with the `chunk_size` of the manifest.
2. Give every entity in it, such as a `SpawnPoint` or an `Interactable`, an ID
   that no other chunk uses.
3. Add the path to `chunks` of the `WorldManifest`. The key is the place in the
   grid: `(1, -2)` is one chunk east and two chunks north of the origin.

For the first chunk, also add a `WorldStreamer` to the main scene, with the
manifest, the world and the body of the player as `focus`. Then connect it
before the first tick, and save the world with it:

```gdscript
streamer.chunk_loaded.connect(
		func(_key: Vector2i, chunk: Node3D) -> void: EnemyBrain.join(world, arena, chunk))
streamer.ensure_ground($Hero.global_position)
saves.register_world(world, hero.id, streamer)
```

## Add something to use, such as a chest

Add an `Interactable` with a unique `id` below the object. Its `guards` are the
spawn points whose enemies must be defeated first. Set `actor` to the fighter of
the player, register it in the world, and connect to `happened` for the event
`used`. See `demo/adventure/chest.tscn`.
