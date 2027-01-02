class_name DemoAdventure
extends Node3D
## A small game on a streamed map: climb, glide, clear two camps and open their chests.

const MAIN: String = "res://demo/main.tscn"
const SLOT: String = "adventure"
## The hero returns to the start from below this height.
const LOWEST: float = -6.0
## Ticks that a defeated party lies there before the next try.
const REST: int = 150

var arena: CombatArena = CombatArena.new()
var saves: SaveGame = SaveGame.new()
var controls: PlayerCommandSource = PlayerCommandSource.new()

var _start: Vector3
var _down: int = 0
var _may_replace: bool = false
var _save_due: bool = false
var _fading: Tween

@onready var world: SimWorld = $World
@onready var streamer: WorldStreamer = $Streamer
@onready var hero: CharacterBody3D = $Hero
@onready var party: PartyFighter = $Hero/Motor
@onready var goal: DemoGoal = $Goal
@onready var _camera: OrbitCamera = $Camera
@onready var _numbers: DamageNumbers = $DamageNumbers
@onready var _message: Label = $Hud/Message


func _ready() -> void:
	_start = hero.position
	arena.reactions = preload("res://demo/elements/reactions.tres")
	controls.ignore_pressed()
	world.register(party, controls)
	world.register(goal)
	arena.add(party.combat)
	_camera.source = controls
	_camera.target = hero
	_numbers.watch(party, hero)
	($Hud/Party as PartyBar).party = party
	($Hud/Stamina as StaminaBar).stamina = party.stamina
	streamer.chunk_loaded.connect(_on_chunk_loaded)
	streamer.ensure_ground(_start)
	world.ticked.connect(_on_ticked)
	goal.happened.connect(_on_goal_happened)
	party.happened.connect(_on_party_happened)
	saves.register_world(world, party.id, streamer)
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	if has_save():
		load_game()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		save_quietly()


## Returns whether it worked. A save that cannot be read is replaced only if the player asks again.
func save_game() -> bool:
	var result: SaveGame.Result = saves.save(SLOT, _may_replace)
	_may_replace = result in [SaveGame.Result.DAMAGED, SaveGame.Result.NEWER]
	if _may_replace:
		show_message("The present save cannot be read. Save again to replace it")
	else:
		show_message("Saved" if result == SaveGame.Result.OK else "Not saved: " + saves.error)
	return result == SaveGame.Result.OK


## Returns whether it worked. In place of a damaged save it loads the one before. A newer one is only reported,
## because the player may still have the version of the game that wrote it.
func load_game() -> bool:
	if not has_save():
		show_message("Nothing saved yet")
		return false
	var result: SaveGame.Result = saves.load_slot(SLOT)
	_may_replace = result == SaveGame.Result.DAMAGED and saves.inspect(SLOT, true) == SaveGame.Result.OK
	if _may_replace:
		result = saves.load_slot(SLOT, true)
		show_message("The last save is damaged. Loaded the one before")
	else:
		show_message("Loaded" if result == SaveGame.Result.OK else "Not loaded: " + saves.error)
	return result == SaveGame.Result.OK


## Forgets the saved progress and starts again.
func start_again() -> void:
	saves.delete(SLOT)
	get_tree().change_scene_to_file(scene_file_path)


func has_save() -> bool:
	return saves.inspect(SLOT) != SaveGame.Result.MISSING


func show_message(text: String) -> void:
	_message.text = text
	_message.modulate.a = 1.0
	if _fading:
		_fading.kill()
	_fading = _message.create_tween()
	_fading.tween_property(_message, "modulate:a", 0.0, 1.0).set_delay(3.0)


func _on_chunk_loaded(_key: Vector2i, chunk: Node3D) -> void:
	EnemyBrain.join(world, arena, chunk)
	for fighter: Fighter in chunk.find_children("*", "Fighter", true, false):
		_numbers.watch(fighter, fighter.body())
		var label: HealthLabel = HealthLabel.new()
		label.combat = fighter.combat
		fighter.body().add_child(label)
		var area: AttackArea = AttackArea.new()
		area.combat = fighter.combat
		fighter.body().add_child(area)
	for chest: DemoChest in chunk.find_children("*", "DemoChest", true, false):
		chest.entity.actor = party
		chest.entity.happened.connect(goal.note.bind(chest.entity.id))
	for field: HealthField in chunk.find_children("*", "HealthField", true, false):
		field.party = party


## Brings back a party that fell into the sea or was defeated. Runs within the tick.
func _on_ticked(_tick: int) -> void:
	if _save_due:
		_save_due = false
		save_quietly()
	_down = _down + 1 if party.combat.is_defeated() else 0
	if _down < REST and hero.global_position.y >= LOWEST:
		return
	if _down >= REST:
		for place: int in party.members.size():
			party.heal(place, party.members[place].stats.max_health)
	else:
		show_message("You fell into the sea and return to the start")
	streamer.ensure_ground(_start)
	hero.global_position = _start
	hero.reset_physics_interpolation()
	party.velocity = Vector3.ZERO


func _on_party_happened(event: StringName, _data: Dictionary) -> void:
	if event == &"party_defeated":
		show_message("Your party is defeated. It returns to the start")


func _on_goal_happened(event: StringName, _data: Dictionary) -> void:
	show_message("You opened all chests. Well done!" if event == &"completed" else "You opened a chest")
	_save_due = true  # The other entities of this tick come first.


## Returns whether it worked, but says nothing then, so that the message about the chest stays.
func save_quietly() -> bool:
	# After the fallback the player knows of the damage. A newer save is never replaced without a question.
	var is_damaged: bool = _may_replace and saves.inspect(SLOT) == SaveGame.Result.DAMAGED
	if saves.save(SLOT, is_damaged) == SaveGame.Result.OK:
		return true
	show_message("Not saved: " + saves.error)
	return false
