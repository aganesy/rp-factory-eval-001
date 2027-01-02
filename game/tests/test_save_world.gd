extends GameTestCase
## Saves a running game with a character on streamed ground, and the saving station of the main scene.

const CHUNK: float = 20.0
const CHUNK_FILE: String = "user://save_world_%d.tscn"

var script_of_hero: Array[EntityCommand] = []


func before_each() -> void:
	var root: Node3D = Node3D.new()
	var ground: DemoBlock = DemoBlock.new()
	ground.size = Vector3(CHUNK, 1, CHUNK)
	ground.position.y = -0.5
	root.add_child(ground)
	ground.owner = root
	var counter: SimEntity = (load("res://tests/fixtures/counter_entity.gd") as GDScript).new()
	root.add_child(counter)
	counter.owner = root
	for x: int in 12:
		counter.id = StringName("counter_%d" % x)
		var scene: PackedScene = PackedScene.new()
		scene.pack(root)
		ResourceSaver.save(scene, CHUNK_FILE % x)
	root.free()
	# Sprints over several chunks with a jump now and then.
	for i: int in 800:
		var jump: int = EntityCommand.Action.JUMP if i % 70 < 5 else 0
		script_of_hero.append(EntityCommand.create(Vector2.RIGHT, EntityCommand.Action.SPRINT | jump, Vector2(0.1 * sin(i * 0.02), 0)))


func test_loaded_game_continues_like_the_saved_one() -> void:
	var first: Game = _game()
	for i: int in 660:
		first.tick()
	check(first.streamer.find_chunk(Vector2i(0, 0)) == null, "the first chunk should be away by now")
	var left_behind: Dictionary = first.streamer.export_state()["chunks"]["0,0"]
	equal(first.saves.save("run"), SaveGame.Result.OK)
	var second: Game = _game()
	equal(second.saves.load_slot("run"), SaveGame.Result.OK)
	equal(second.world.tick, first.world.tick)
	check(second.streamer.find_chunk(second.streamer.manifest.key_at(second.hero.global_position)) != null, "no ground under the hero")
	for i: int in 90:
		first.tick()
		second.tick()
	equal(second.hero_state(), first.hero_state())
	equal(JSON.stringify(second.streamer.export_state()["chunks"]["0,0"], "", true, true), JSON.stringify(JSON.parse_string(JSON.stringify(left_behind)), "", true, true))
	near(second.hero.global_position.y, first.hero.global_position.y)
	check(second.hero.global_position.y > -0.05, "fell to %f" % second.hero.global_position.y)


func test_main_scene_saves_and_loads_by_key() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var hero: CharacterBody3D = main.get_node("Hero")
	var station: Node3D = main.get_node("Saving")
	(station.get("saves") as SaveGame).folder = "user://main_scene"
	var plate: StepPlate = station.get_node("Plate/Counter")
	var message: Label = station.get_node("Hud/Message")
	await ticks(5)
	await _press(KEY_F9)
	equal(message.text, "Nothing saved yet")
	var start: Vector3 = hero.global_position
	await _press(KEY_F5)
	equal(message.text, "Saved")
	var party: PartyFighter = hero.get_node("Motor") as PartyFighter
	hero.global_position = station.global_position + Vector3.UP * 0.2
	party.combat.lose_health(INF, &"test", &"test")
	await ticks(20)
	equal([plate.count, party.active, party.health_of(0)], [1, 1, 0.0])
	await _press(KEY_F9)
	equal([message.text, plate.count, party.active], ["Loaded", 0, 0])
	equal(party.combat.health, party.members[0].stats.max_health)
	near(hero.global_position.distance_to(start), 0.0, 0.05)
	check(message.is_visible_in_tree() and message.modulate.a == 1.0, "the player sees no answer")
	await ticks(240)
	near(message.modulate.a, 0.0)
	await _press(KEY_F5)
	near(message.modulate.a, 1.0)
	await ticks(120)
	await _press(KEY_F5)
	await ticks(100)
	near(message.modulate.a, 1.0, 0.001, "the first message fades the second")


func test_main_scene_recovers_from_a_damaged_save() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var station: Node3D = main.get_node("Saving")
	var saves: SaveGame = station.get("saves")
	saves.folder = "user://damaged_scene"
	var message: Label = station.get_node("Hud/Message")
	var plate: StepPlate = station.get_node("Plate/Counter")
	var path: String = "user://damaged_scene/demo.save"
	await ticks(5)
	saves.delete("demo")
	for count: int in [1, 2]:
		plate.count = count
		await _press(KEY_F5)
	FileAccess.open(path, FileAccess.WRITE).store_string("damaged")
	await _press(KEY_F9)
	expect_error("is no save")
	equal([message.text, plate.count], ["The last save is damaged. Loaded the one before", 1])
	await _press(KEY_F5)
	equal(message.text, "Saved")
	# Without a backup only saving helps, after a second press.
	saves.delete("demo")
	FileAccess.open(path, FileAccess.WRITE).store_string("damaged")
	await _press(KEY_F9)
	expect_error("is no save")
	check(message.text.begins_with("Not loaded"), message.text)
	message.text += message.text
	await ticks(1)
	check(message.size.x < 1200.0, "%s runs off the screen" % message.size)
	await _press(KEY_F5)
	expect_error("cannot be read")
	check("Save again" in message.text, message.text)
	await _press(KEY_F5)
	equal(message.text, "Saved")


func _press(code: Key) -> void:
	for pressed: bool in [true, false]:
		var event: InputEventKey = InputEventKey.new()
		event.keycode = code
		event.pressed = pressed
		Input.parse_input_event(event)
	await ticks(2)


func _game() -> Game:
	# A viewport with its own physics lets two games run side by side.
	var view: SubViewport = SubViewport.new()
	view.own_world_3d = true
	add(view)
	return Game.new(view, script_of_hero)


class Game:
	var world: SimWorld = SimWorld.new()
	var streamer: WorldStreamer = WorldStreamer.new()
	var saves: SaveGame = SaveGame.new()
	var hero: CharacterBody3D = (load("res://demo/hero.tscn") as PackedScene).instantiate()

	func _init(view: SubViewport, commands: Array[EntityCommand]) -> void:
		saves.folder = "user://save_world"
		streamer.manifest = WorldManifest.new()
		streamer.manifest.chunk_size = CHUNK
		for x: int in 12:
			streamer.manifest.chunks[Vector2i(x, 0)] = CHUNK_FILE % x
		streamer.world = world
		streamer.background = false
		world.automatic = false
		for node: Node in [world, streamer, hero]:
			view.add_child(node)
		streamer.set_physics_process(false)
		world.register(hero.get_node("Motor") as SimEntity, ScriptedCommandSource.new(commands))
		saves.register_world(world, (hero.get_node("Motor") as SimEntity).id, streamer)

	func hero_state() -> Dictionary:
		return (hero.get_node("Motor") as SimEntity).export_state()

	func tick() -> void:
		streamer.update(hero.global_position)
		world.advance(1.0 / 60.0)
