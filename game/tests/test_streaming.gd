extends GameTestCase
## Streams small worlds of flat chunks that the test writes to user://.

const Counter: GDScript = preload("res://tests/fixtures/counter_entity.gd")
const Runner: GDScript = preload("res://tests/fixtures/runner_entity.gd")
const SIZE: float = 20.0

static var _worlds: int = 0

var streamer: WorldStreamer
var world: SimWorld
var loads: Array[Vector2i] = []
var unloads: Array[Vector2i] = []
var failures_seen: Array[Vector2i] = []
var _folder: String


func before_each() -> void:
	_worlds += 1
	_folder = "user://world_%d" % _worlds
	DirAccess.make_dir_recursive_absolute(_folder)
	world = add(SimWorld.new())
	streamer = WorldStreamer.new()
	streamer.manifest = WorldManifest.new()
	streamer.manifest.chunk_size = SIZE
	streamer.world = world
	streamer.chunk_loaded.connect(func(key: Vector2i, _chunk: Node3D) -> void: loads.append(key))
	streamer.chunk_unloading.connect(func(key: Vector2i, _chunk: Node3D) -> void: unloads.append(key))
	streamer.chunk_failed.connect(func(key: Vector2i, _path: String) -> void: failures_seen.append(key))
	add(streamer)


func test_position_belongs_to_the_chunk_around_it() -> void:
	var manifest: WorldManifest = streamer.manifest
	for case: Array in [[0.0, 0], [9.9, 0], [10.0, 1], [-10.0, 0], [-10.1, -1], [-30.1, -2]]:
		equal(manifest.key_at(Vector3(case[0], 50.0, 0.0)), Vector2i(case[1], 0), "x = %s" % case[0])
		equal(manifest.key_at(Vector3(0.0, 0.0, case[0])), Vector2i(0, case[1]), "z = %s" % case[0])
	equal(manifest.centre_of(Vector2i(-2, 3)), Vector3(-40.0, 0.0, 60.0))


func test_chunks_around_the_focus_load_in_the_background() -> void:
	_grid(4)
	streamer.update(Vector3.ZERO)
	# Only the ground at the focus is worth waiting for.
	check(Vector2i.ZERO in loads)
	check(loads.size() <= 2, "%d chunks in the first tick" % loads.size())
	await _settle(Vector3.ZERO)
	equal(loads.size(), 25)
	equal(streamer.find_chunk(Vector2i(2, -1)).global_position, Vector3(40.0, 0.0, -20.0))
	equal(streamer.find_chunk(Vector2i(3, 0)), null)


func test_number_of_new_chunks_per_tick_is_limited() -> void:
	_grid(3)
	streamer.changes_per_tick = 2
	var most: int = 0
	for i: int in 200:
		var before: int = loads.size()
		streamer.update(Vector3.ZERO)
		if i > 0:
			most = maxi(most, loads.size() - before)
		await ticks(1)
	equal(loads.size(), 25)
	check(most <= 2, "%d chunks in one tick" % most)


func test_moving_on_a_border_reloads_nothing() -> void:
	_grid(5)
	await _settle(Vector3(9.0, 0.0, 0.0))
	await _settle(Vector3(11.0, 0.0, 0.0))
	loads.clear()
	for i: int in 10:
		await _settle(Vector3(9.0 if i % 2 else 11.0, 0.0, 0.0))
	equal(loads, [] as Array[Vector2i])
	equal(unloads, [] as Array[Vector2i])


func test_distant_chunks_are_unloaded() -> void:
	_grid(6)
	await _settle(Vector3.ZERO)
	await _settle(Vector3(4 * SIZE, 0.0, 0.0))
	check(streamer.find_chunk(Vector2i(1, 0)) != null, "within the larger radius")
	equal(streamer.find_chunk(Vector2i(0, 0)), null)
	equal(streamer.get_child_count(), streamer.loaded_keys().size())
	for key: Vector2i in streamer.loaded_keys():
		check(absi(key.x - 4) <= 3, "%s is still present" % key)


func test_fast_runner_never_falls_through() -> void:
	_grid(12)
	var runner: Node = _runner(Vector3(-200.0, 0.0, -100.0))
	runner.velocity = Vector3(90.0, 0.0, 45.0)  # Crosses a chunk in 13 ticks, faster than a tick per chunk allows.
	await ticks(240)
	check(streamer.focus.global_position.x > 100.0, "the runner is stuck")
	check(runner.lowest > -0.1, "fell to %f" % runner.lowest)


func test_ground_is_present_after_a_teleport() -> void:
	_grid(12)
	var runner: Node = _runner(Vector3.ZERO)
	await ticks(5)
	for target: Vector3 in [Vector3(200.0, 0.0, 200.0), Vector3(-210.0, 0.0, 190.0), Vector3.ZERO]:
		streamer.focus.global_position = target
		streamer.focus.velocity.y = -60.0  # A metre per tick, so one tick without ground is too late.
		await ticks(20)
		check(runner.lowest > -0.1, "fell to %f at %s" % [runner.lowest, target])
		check(streamer.focus.is_on_floor())


func test_ground_can_be_loaded_before_something_is_placed() -> void:
	_grid(3)
	check(streamer.ensure_ground(Vector3(40.0, 0.0, 0.0)))
	check(not streamer.ensure_ground(Vector3(400.0, 0.0, 0.0)), "there is no such chunk")
	equal(loads, [Vector2i(2, 0)] as Array[Vector2i])


func test_ground_beyond_a_near_border_is_present() -> void:
	_grid(3)
	streamer.ensure_ground(Vector3(5.0, 0.0, 0.0))
	equal(loads, [Vector2i(0, 0)] as Array[Vector2i])
	streamer.ensure_ground(Vector3(7.0, 0.0, 0.0))
	equal(loads, [Vector2i(0, 0), Vector2i(1, 0)] as Array[Vector2i])


func test_chunks_can_share_a_scene() -> void:
	_grid(2)
	for key: Vector2i in streamer.manifest.chunks:
		streamer.manifest.chunks[key] = _folder + "/plain.tscn"
	await _settle(Vector3.ZERO)
	equal(loads.size(), 25)


func test_state_survives_unloading() -> void:
	_grid(8, {Vector2i.ZERO: [&"chest", &"crate"]})
	await _settle(Vector3.ZERO)
	var chest: Counter = world.find_entity(&"chest")
	chest.count = 1000
	world.find_entity(&"crate").queue_free()
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	equal(world.ids(), [] as Array[StringName], "an unloaded entity is not stepped")
	for visit: int in 2:
		await _settle(Vector3.ZERO)
		check(world.find_entity(&"chest").count >= 1000, "the chest forgot its state")
		equal(world.find_entity(&"crate"), null, "a removed entity stays away")
		await _settle(Vector3(6 * SIZE, 0.0, 0.0))


func test_removed_entity_takes_the_entities_in_it_along() -> void:
	_grid(8)
	var root: Node3D = _chunk([&"boss", &"chest"])
	var sword: Counter = Counter.new()
	sword.id = &"sword"
	root.get_child(1).add_child(sword)
	_write(root, "nested")
	streamer.manifest.chunks[Vector2i.ZERO] = _folder + "/nested.tscn"
	await _settle(Vector3.ZERO)
	equal(world.ids(), [&"boss", &"chest", &"sword"] as Array[StringName])
	world.find_entity(&"boss").queue_free()
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	loads.clear()
	await _settle(Vector3.ZERO)
	check(Vector2i.ZERO in loads, "the chunk was not reported")
	equal(world.ids(), [&"chest"] as Array[StringName])


func test_entity_that_left_its_chunk_is_not_created_again() -> void:
	_grid(8, {Vector2i.ZERO: [&"pet"]})
	await _settle(Vector3.ZERO)
	var pet: SimEntity = world.find_entity(&"pet")
	pet.reparent(add(Node3D.new()))
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	equal(world.find_entity(&"pet"), pet)
	await _settle(Vector3.ZERO)
	equal(world.ids(), [&"pet"] as Array[StringName])
	equal(streamer.find_chunk(Vector2i.ZERO).find_children("*", "SimEntity", true, false), [] as Array[Node])
	equal(world.find_entity(&"pet"), pet)


func test_body_of_a_removed_entity_stays_away_too() -> void:
	# An enemy is a scene of its own. Its entity is a child of the body that it moves.
	_grid(8)
	var body: CharacterBody3D = CharacterBody3D.new()
	body.name = "Slime"
	var entity: SimEntity = Counter.new()
	entity.id = &"slime"
	body.add_child(entity)
	entity.owner = body
	_write(body, "slime")
	var chunk: Node3D = _chunk([&"chest"])
	var slime: Node = (load(_folder.path_join("slime.tscn")) as PackedScene).instantiate()
	chunk.add_child(slime)
	slime.owner = chunk
	_write(chunk, "camp")
	streamer.manifest.chunks[Vector2i.ZERO] = _folder.path_join("camp.tscn")
	await _settle(Vector3.ZERO)
	check(streamer.find_chunk(Vector2i.ZERO).has_node("Slime"))
	world.find_entity(&"slime").get_parent().free()
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	await _settle(Vector3.ZERO)
	equal(world.find_entity(&"slime"), null)
	check(not streamer.find_chunk(Vector2i.ZERO).has_node("Slime"), "the body came back without its entity")
	check(world.find_entity(&"chest") != null, "the rest of the chunk is missing")


func test_saved_state_covers_present_and_absent_chunks() -> void:
	world.automatic = false
	_grid(8, {Vector2i.ZERO: [&"chest"], Vector2i(6, 0): [&"far_chest", &"crate"]})
	await _settle(Vector3.ZERO)
	world.find_entity(&"chest").count = 7
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	world.find_entity(&"far_chest").count = 8
	world.find_entity(&"crate").free()
	var saved: Dictionary = JSON.parse_string(JSON.stringify(streamer.export_state()))
	world.find_entity(&"far_chest").count = 99
	streamer.restore_state(saved)
	equal(streamer.loaded_keys().size(), 0)
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	equal(world.find_entity(&"far_chest").count, 8)
	equal(world.find_entity(&"crate"), null)
	await _settle(Vector3.ZERO)
	equal(world.find_entity(&"chest").count, 7)


func test_older_save_knows_nothing_of_chunks_that_came_later() -> void:
	world.automatic = false
	_grid(8, {Vector2i(6, 0): [&"far_chest", &"crate"]})
	await _settle(Vector3.ZERO)
	var saved: Dictionary = JSON.parse_string(JSON.stringify(streamer.export_state()))
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	world.find_entity(&"far_chest").count = 99
	world.find_entity(&"crate").free()
	await _settle(Vector3.ZERO)
	streamer.restore_state(saved)
	await _settle(Vector3(6 * SIZE, 0.0, 0.0))
	equal(world.find_entity(&"far_chest").count, 0, "it kept what happened after the save")
	check(world.find_entity(&"crate") != null, "it was removed only after the save")


func test_chunk_says_that_it_leaves_while_it_is_still_there() -> void:
	_grid(8)
	await _settle(Vector3.ZERO)
	var present: Array[bool] = []
	streamer.chunk_unloading.connect(func(_key: Vector2i, chunk: Node3D) -> void: present.append(chunk.is_inside_tree()))
	await _settle(Vector3(8 * SIZE, 0.0, 0.0))
	check(Vector2i.ZERO in unloads)
	check(not present.is_empty() and false not in present)


func test_world_can_lie_anywhere() -> void:
	streamer.position = Vector3(1000.0, 5.0, -500.0)
	_grid(2)
	check(streamer.ensure_ground(streamer.position))
	check(streamer.find_chunk(Vector2i.ZERO) != null)
	await _settle(streamer.position + Vector3(SIZE, 0.0, 0.0))
	equal(streamer.find_chunk(Vector2i(1, 0)).global_position, streamer.position + Vector3(SIZE, 0.0, 0.0))


func test_missing_and_broken_chunks_are_reported_once_and_the_rest_loads() -> void:
	_grid(1)
	streamer.manifest.chunks[Vector2i(1, 0)] = _folder + "/missing.tscn"
	FileAccess.open(_folder + "/broken.tscn", FileAccess.WRITE).store_string("[gd_scene format=3]\n[node name=")
	streamer.manifest.chunks[Vector2i(0, 1)] = _folder + "/broken.tscn"
	_write(Node.new(), "flat_root")
	streamer.manifest.chunks[Vector2i(0, 0)] = _folder + "/flat_root.tscn"
	await _settle(Vector3.ZERO)
	var errors: String = "\n".join(take_errors.call())
	for part: String in ["(1, 0) stays empty, the file is missing: ", "(0, 1) stays empty, the file is broken: ",
			"(0, 0) stays empty, the root of the scene is no Node3D: "]:
		equal(errors.count(part), 1, part)
	failures_seen.sort()
	equal(failures_seen, [Vector2i(0, 0), Vector2i(0, 1), Vector2i(1, 0)] as Array[Vector2i])
	equal(loads.size(), 6)
	check(not streamer.ensure_ground(Vector3.ZERO))


func test_streaming_stops_cleanly_during_a_load() -> void:
	_grid(3)
	streamer.update(Vector3.ZERO)
	streamer.get_parent().remove_child(streamer)
	equal(streamer.loaded_keys().size() > 0, true)
	streamer.free()


func test_same_ticks_on_every_computer_without_background_loading() -> void:
	_grid(3)
	streamer.background = false
	for i: int in 24:
		streamer.update(Vector3.ZERO)
		equal(loads.size(), i + 2)
	equal(loads[0], Vector2i.ZERO)
	equal(loads[1], Vector2i(-1, 0))


## Updates until nothing changes any more.
func _settle(at: Vector3) -> void:
	var quiet: int = 0
	for i: int in 2000:
		var before: int = loads.size() + unloads.size() + failures_seen.size()
		streamer.update(at)
		await ticks(1)
		quiet = quiet + 1 if loads.size() + unloads.size() + failures_seen.size() == before and streamer._requested.is_empty() else 0
		if quiet == 3:
			return
	check(false, "streaming does not settle")


## Writes chunks up to [param radius] steps from the origin, each to a file of its own, because a shared
## one would be in memory after the first load.
func _grid(radius: int, entities: Dictionary = {}) -> void:
	_write(_chunk([]), "plain")
	for x: int in range(-radius, radius + 1):
		for z: int in range(-radius, radius + 1):
			var path: String = "%s/plain_%d_%d.tscn" % [_folder, x, z]
			DirAccess.copy_absolute(_folder + "/plain.tscn", path)
			streamer.manifest.chunks[Vector2i(x, z)] = path
	for key: Vector2i in entities:
		var name: String = "chunk_%d_%d" % [key.x, key.y]
		_write(_chunk(entities[key]), name)
		streamer.manifest.chunks[key] = "%s/%s.tscn" % [_folder, name]


func _chunk(ids: Array) -> Node3D:
	var root: Node3D = Node3D.new()
	var ground: StaticBody3D = StaticBody3D.new()
	root.add_child(ground)
	var shape: CollisionShape3D = CollisionShape3D.new()
	var box: BoxShape3D = BoxShape3D.new()
	box.size = Vector3(SIZE, 1.0, SIZE)
	shape.shape = box
	shape.position.y = -0.5
	ground.add_child(shape)
	for id: StringName in ids:
		var entity: Counter = Counter.new()
		entity.id = id
		root.add_child(entity)
	return root


func _write(root: Node, name: String) -> void:
	for node: Node in root.find_children("*", "", true, false):
		if node.owner == null:  # Nodes of a scene within the scene stay its own.
			node.owner = root
	var scene: PackedScene = PackedScene.new()
	scene.pack(root)
	ResourceSaver.save(scene, "%s/%s.tscn" % [_folder, name])
	root.free()


## Places a body with its feet at [param at] and makes it the focus.
func _runner(at: Vector3) -> Runner:
	var body: CharacterBody3D = CharacterBody3D.new()
	var shape: CollisionShape3D = CollisionShape3D.new()
	shape.shape = CapsuleShape3D.new()
	shape.position.y = 1.0
	body.add_child(shape)
	var runner: Runner = Runner.new()
	runner.id = &"runner"
	body.add_child(runner)
	add(body)
	body.global_position = at
	streamer.focus = body
	world.register(runner)
	return runner
