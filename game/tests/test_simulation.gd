extends GameTestCase
## The rules in addons/openworld/ARCHITECTURE.md that keep co-op play possible.

const DELTA: float = 1.0 / 60.0
const ADDON: String = "res://addons/openworld"


## Walks with inertia, tires while sprinting and sometimes stumbles.
class Walker:
	extends SimEntity

	var position: Vector2 = Vector2.ZERO
	var velocity: Vector2 = Vector2.ZERO
	var stamina: float = 1.0
	var stumbles: int = 0
	var rng: RandomNumberGenerator = RandomNumberGenerator.new()

	func _step(command: EntityCommand, delta: float) -> void:
		var sprints: bool = command.holds(EntityCommand.Action.SPRINT) and stamina > 0.0
		stamina = clampf(stamina + (-delta if sprints else delta * 0.5), 0.0, 1.0)
		velocity = velocity.lerp(command.move * (6.0 if sprints else 3.0), 0.2)
		if rng.randf() < 0.1:
			stumbles += 1
			velocity *= 0.5
			happened.emit(&"stumbled", {"count": stumbles})
		position += velocity * delta

	func _export_state() -> Dictionary:
		return {"position": [position.x, position.y], "velocity": [velocity.x, velocity.y], "stamina": stamina,
				"stumbles": stumbles, "seed": str(rng.seed), "rng": str(rng.state)}

	func _restore_state(state: Dictionary) -> void:
		position = Vector2(state["position"][0], state["position"][1])
		velocity = Vector2(state["velocity"][0], state["velocity"][1])
		stamina = state["stamina"]
		stumbles = int(state["stumbles"])
		rng.seed = int(state["seed"])
		rng.state = int(state["rng"])


## Writes down when it acts, and can free another entity.
class Recorder:
	extends SimEntity

	var calls: PackedStringArray
	var victim: Recorder

	func _step(_command: EntityCommand, _delta: float) -> void:
		calls.append("act:" + id)
		if is_instance_valid(victim):
			victim.free()


## Writes down when it decides.
class RecordingSource:
	extends CommandSource

	var calls: PackedStringArray

	func sample(entity: SimEntity, _tick: int) -> EntityCommand:
		calls.append("decide:" + entity.id)
		return EntityCommand.new()


## Walks toward another entity, like a simple AI.
class Chaser:
	extends CommandSource

	var world: SimWorld
	var target: StringName

	func _init(p_world: SimWorld, p_target: StringName) -> void:
		world = p_world
		target = p_target

	func sample(entity: SimEntity, _tick: int) -> EntityCommand:
		return EntityCommand.create((world.find_entity(target) as Walker).position - (entity as Walker).position)


func test_same_commands_give_the_same_result_in_any_order_of_registration() -> void:
	var results: PackedStringArray = []
	for order: Array in [[&"a", &"b"], [&"b", &"a"]]:
		var world: SimWorld = _world(order)
		world.set_source(&"a", ScriptedCommandSource.new(_route()))
		world.set_source(&"b", Chaser.new(world, &"a"))
		_advance(world, 240)
		check((world.find_entity(&"b") as Walker).position.length() > 0.1, "the chaser did not move")
		results.append(_json(world))
	equal(results[0], results[1])


func test_restored_state_continues_like_the_original() -> void:
	var original: SimWorld = _world([&"a"])
	original.set_source(&"a", ScriptedCommandSource.new(_route()))
	_advance(original, 100)
	var saved: String = _json(original)
	_advance(original, 140)
	var copy: SimWorld = _world([&"a"])
	copy.set_source(&"a", ScriptedCommandSource.new(_route()))
	equal(copy.restore_state(JSON.parse_string(saved)).size(), 0)
	equal(_json(copy), saved)
	_advance(copy, 140)
	equal(_json(copy), _json(original))
	equal(copy.tick, 240)


func test_state_without_an_entity_is_reported() -> void:
	var saved: Dictionary = _world([&"a", &"b"]).export_state()
	equal(_world([&"a", &"c"]).restore_state(saved), [&"b"] as Array[StringName])
	# Also one that was freed in the same tick.
	var world: SimWorld = _world([&"a", &"b"])
	world.find_entity(&"b").free()
	equal(world.restore_state(saved), [&"b"] as Array[StringName])


func test_all_entities_decide_before_the_first_one_acts_in_the_order_of_ids() -> void:
	var world: SimWorld = _world([])
	var calls: PackedStringArray = []
	for id: StringName in [&"c", &"b", &"d", &"a"]:
		_record(world, id, calls)
	_advance(world, 1)
	equal(" ".join(calls), "decide:a decide:b decide:c decide:d act:a act:b act:c act:d")


func test_entity_removed_during_a_tick_acts_no_more() -> void:
	var world: SimWorld = _world([])
	var calls: PackedStringArray = []
	_record(world, &"a", calls).victim = _record(world, &"b", calls)
	_advance(world, 2)
	equal(" ".join(calls), "decide:a decide:b act:a decide:a act:a")


func test_id_is_unique_and_free_again_after_removal() -> void:
	var world: SimWorld = _world([&"a"])
	check(world.find_entity(&"b") == null)
	var first: SimEntity = world.find_entity(&"a")
	var second: Walker = Walker.new()
	world.add_child(second)
	check(not world.register(second), "an entity without an ID was accepted")
	second.id = &"a"
	check(not world.register(second), "a second entity got the same ID")
	check(world.find_entity(&"a") == first)
	first.free()
	equal(world.ids().size(), 0)
	_advance(world, 1)
	check(world.register(second), "the ID of a freed entity is still taken")


func test_order_follows_entities_that_come_and_go() -> void:
	var world: SimWorld = _world([&"b", &"d"])
	equal(world.ids(), [&"b", &"d"] as Array[StringName])
	_record(world, &"c", [])
	_record(world, &"a", [])
	equal(world.ids(), [&"a", &"b", &"c", &"d"] as Array[StringName])
	world.unregister(&"b")
	world.find_entity(&"d").free()
	check(world.find_entity(&"d") == null, "a freed entity was found")
	equal(world.ids(), [&"a", &"c"] as Array[StringName])
	world.ids().remove_at(0)
	equal(world.ids().size(), 2, "the caller changed the world")


func test_world_ticks_with_the_physics_and_reports_it() -> void:
	var world: SimWorld = _world([&"a"])
	await ticks(2)
	equal(world.tick, 0, "a manual world ran by itself")
	world.automatic = true
	var seen: Array[int] = []
	world.ticked.connect(func(tick: int) -> void: seen.append(tick))
	await ticks(4)
	check(world.tick >= 3, "only %d ticks" % world.tick)
	equal(seen, range(1, world.tick + 1) as Array[int])


func test_command_is_plain_data_within_limits() -> void:
	var command: EntityCommand = EntityCommand.create(Vector2(3, 4), EntityCommand.Action.JUMP | EntityCommand.Action.SKILL,
			Vector2(0.5, -0.25))
	near(command.move.length(), 1.0)
	equal(EntityCommand.create(Vector2(NAN, 0)).move, Vector2.ZERO)
	equal(EntityCommand.create(Vector2.ZERO, 0, Vector2(0, INF)).look, Vector2.ZERO)
	var copy: EntityCommand = EntityCommand.from_data(JSON.parse_string(JSON.stringify(command.to_data(), "", true, true)))
	equal(copy.to_data(), command.to_data())
	check(copy.holds(EntityCommand.Action.SKILL) and not copy.holds(EntityCommand.Action.ATTACK))


func test_player_source_reads_the_actions() -> void:
	var source: PlayerCommandSource = PlayerCommandSource.new()
	source.look = Vector2(1, 0)
	var idle: EntityCommand = source.sample(null, 0)
	equal([idle.move, idle.actions], [Vector2.ZERO, 0])
	for action: StringName in [&"move_forward", &"jump", &"attack"]:
		Input.action_press(action)
	var command: EntityCommand = source.sample(null, 0)
	for action: StringName in [&"move_forward", &"jump", &"attack"]:
		Input.action_release(action)
	equal([command.move, command.look], [Vector2(0, -1), Vector2(1, 0)])
	equal(command.actions, EntityCommand.Action.JUMP | EntityCommand.Action.ATTACK)


func test_player_source_keeps_a_tap_shorter_than_a_tick() -> void:
	var source: PlayerCommandSource = PlayerCommandSource.new()
	await ticks(2)
	for pressed: bool in [true, false]:
		var event: InputEventKey = InputEventKey.new()
		event.physical_keycode = KEY_SPACE
		event.pressed = pressed
		Input.parse_input_event(event)
	Input.flush_buffered_events()
	var jumps: int = 0
	for i: int in 3:
		jumps += int(source.sample(null, i).holds(EntityCommand.Action.JUMP))
		await ticks(1)
	equal(jumps, 1, "ticks with the tap")


func test_every_action_has_a_desktop_and_a_gamepad_binding() -> void:
	PlayerCommandSource.add_missing_actions()
	PlayerCommandSource.add_missing_actions()
	for action: StringName in PlayerCommandSource.ACTIONS.keys() + PlayerCommandSource.STICK.keys():
		var pad: int = 0
		var events: Array[InputEvent] = InputMap.action_get_events(action)
		for event: InputEvent in events:
			pad += int(event is InputEventJoypadButton or event is InputEventJoypadMotion)
		equal([events.size(), pad], [2, 1], action)


func test_bindings_work_on_every_device_and_never_replace_those_of_the_project() -> void:
	PlayerCommandSource.add_missing_actions()
	for event: InputEvent in InputMap.action_get_events(&"jump"):
		equal(event.device, -1, event.as_text())
	var own: InputEventKey = InputEventKey.new()
	own.physical_keycode = KEY_K
	InputMap.action_erase_events(&"jump")
	InputMap.action_add_event(&"jump", own)
	PlayerCommandSource.add_missing_actions()
	equal(InputMap.action_get_events(&"jump"), [own] as Array[InputEvent])
	InputMap.erase_action(&"jump")
	PlayerCommandSource.add_missing_actions()
	equal(InputMap.action_get_events(&"jump").size(), 2, "the defaults are back")


func test_script_starts_at_its_first_tick() -> void:
	var step: EntityCommand = EntityCommand.create(Vector2.RIGHT)
	var script: ScriptedCommandSource = ScriptedCommandSource.new([step], 5)
	for tick: int in [4, 5, 6]:
		equal(script.sample(null, tick).move, Vector2.RIGHT if tick == 5 else Vector2.ZERO, "tick %d" % tick)


func test_simulation_code_reads_no_input_clock_or_global_chance() -> void:
	# Only input/ turns devices into commands, and only presentation/ may react to events directly.
	var forbidden: RegEx = RegEx.create_from_string(
			"\\b(Input|InputMap|Time|OS)\\.|\\bfunc _(process|input|unhandled_\\w*input)\\b|(?<![.\\w])(rand\\w*|seed)\\("
			# These array functions use the global generator, and randomize() the clock.
			+ "|\\.(pick_random|shuffle|randomize|create_timer)\\(|\\bEngine\\.get_\\w*frames")
	for line: String in ["if Input.is_action_pressed(&\"jump\"):", "var chance: float = randf()", "drop = loot.pick_random()",
			"deck.shuffle()", "rng.randomize()", "await get_tree().create_timer(1.0).timeout",
			"var now: int = Engine.get_physics_frames()"]:
		check(forbidden.search("\t" + line) != null, line)
	check(forbidden.search("\tvar chance: float = rng.randf()") == null)
	var searched: int = 0
	for folder: String in DirAccess.get_directories_at(ADDON):
		if folder in ["input", "presentation"]:
			continue
		for file: String in _scripts(ADDON.path_join(folder)):
			searched += 1
			for line: String in FileAccess.get_file_as_string(file).split("\n"):
				check(forbidden.search(line.get_slice("#", 0)) == null, "%s: %s" % [file, line.strip_edges()])
	check(searched >= 5, "only %d scripts searched" % searched)


func _world(order: Array) -> SimWorld:
	var world: SimWorld = add(SimWorld.new()) as SimWorld
	world.automatic = false
	for id: StringName in order:
		var walker: Walker = Walker.new()
		walker.id = id
		walker.rng.seed = String(id).unicode_at(0)
		world.add_child(walker)
		world.register(walker)
	return world


func _record(world: SimWorld, id: StringName, calls: PackedStringArray) -> Recorder:
	var recorder: Recorder = Recorder.new()
	recorder.id = id
	recorder.calls = calls
	var source: RecordingSource = RecordingSource.new()
	source.calls = calls
	world.add_child(recorder)
	world.register(recorder, source)
	return recorder


func _route() -> Array[EntityCommand]:
	var commands: Array[EntityCommand] = []
	for i: int in 240:
		commands.append(EntityCommand.create(Vector2.from_angle(i * 0.05),
				EntityCommand.Action.SPRINT if i % 90 < 60 else 0))
	return commands


func _advance(world: SimWorld, count: int) -> void:
	for i: int in count:
		world.advance(DELTA)


func _json(world: SimWorld) -> String:
	return JSON.stringify(world.export_state(), "", true, true)


func _scripts(folder: String) -> PackedStringArray:
	var files: PackedStringArray = []
	for name: String in DirAccess.get_files_at(folder):
		if name.get_extension() == "gd":
			files.append(folder.path_join(name))
	for name: String in DirAccess.get_directories_at(folder):
		files.append_array(_scripts(folder.path_join(name)))
	return files
