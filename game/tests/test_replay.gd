extends GameTestCase
## Plays the main scene at random, loads the last save and plays the same again. Both must end alike, so a
## part of the state that is missing in the save shows up here, also that of a new station.

const SEGMENTS: int = 8
const TICKS: int = 40
const ACTIONS: Array[EntityCommand.Action] = [EntityCommand.Action.SKILL, EntityCommand.Action.DODGE,
		EntityCommand.Action.JUMP, EntityCommand.Action.SWITCH_1, EntityCommand.Action.SWITCH_2,
		EntityCommand.Action.SWITCH_3, EntityCommand.Action.SWITCH_4]

var main: Node
var world: SimWorld
var hero: PartyFighter
## What all entities reported since the last load.
var events: Array = []


func before_each() -> void:
	main = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	world = main.get_node("World") as SimWorld
	world.automatic = false
	hero = main.get_node("Hero/Motor") as PartyFighter
	for id: StringName in world.ids():
		world.find_entity(id).happened.connect(func(event: StringName, data: Dictionary) -> void:
			events.append([world.tick, String(id), String(event), data.duplicate(true)]))
	await ticks(2)


func test_loaded_game_goes_on_in_the_same_way_at_every_station() -> void:
	var rng: RandomNumberGenerator = RandomNumberGenerator.new()
	rng.seed = 7
	for station: DemoStation in main.get("stations"):
		hero.body().global_position = station.global_position + Vector3(0, 0.05, 6)
		hero.velocity = Vector3.ZERO
		await play(_random_commands(rng, TICKS))
		for segment: int in SEGMENTS:
			var save: String = JSON.stringify(world.export_state(), "", true, true)
			var commands: Array[EntityCommand] = _random_commands(rng, TICKS)
			var first: Dictionary = await play(commands)
			world.restore_state(JSON.parse_string(save))
			var difference: String = _difference(first, await play(commands), "")
			check(difference.is_empty(), "%s, part %d: %s" % [station.title, segment, difference])
			if difference:
				break


## Returns what happened and the state at the end.
func play(commands: Array[EntityCommand]) -> Dictionary:
	events.clear()
	world.set_source(hero.id, ScriptedCommandSource.new(commands, world.tick))
	for i: int in commands.size():
		await ticks(1)
		world.advance(1.0 / 60.0)
	return {"events": events.duplicate(), "state": world.export_state()}


## Changes the direction now and then and presses a button often, mostly toward the back of the station.
func _random_commands(rng: RandomNumberGenerator, count: int) -> Array[EntityCommand]:
	var commands: Array[EntityCommand] = []
	while commands.size() < count:
		var move: Vector2 = Vector2.UP.rotated(rng.randf_range(-1.5, 1.5)) * float(rng.randf() < 0.8)
		var held: int = EntityCommand.Action.SPRINT if rng.randf() < 0.3 else 0
		# Every second choice is a series of attacks.
		var attacks: bool = rng.randf() < 0.5
		var pressed: int = EntityCommand.Action.ATTACK if attacks else ACTIONS[rng.randi_range(0, ACTIONS.size() - 1)]
		for i: int in rng.randi_range(8, 30):
			var is_down: bool = i % 8 < 4 if attacks else i < 4
			commands.append(EntityCommand.create(move, held | (pressed if is_down else 0), Vector2.ZERO))
	return commands.slice(0, count)


## Returns the first place where two states differ, or nothing. Physics and JSON round a little.
func _difference(a: Variant, b: Variant, place: String) -> String:
	if (a is float or a is int) and (b is float or b is int):
		return "" if absf(float(a) - float(b)) < 0.01 else "%s is %s and then %s" % [place, a, b]
	if a is Dictionary and b is Dictionary and a.keys() == b.keys():
		for key: Variant in a:
			var found: String = _difference(a[key], b[key], "%s/%s" % [place, key])
			if found:
				return found
		return ""
	if a is Array and b is Array and a.size() == b.size():
		for i: int in a.size():
			var found: String = _difference(a[i], b[i], "%s/%d" % [place, i])
			if found:
				return found
		return ""
	return "" if typeof(a) == typeof(b) and a == b else "%s is %s and then %s" % [place, a, b]
