extends GameTestCase
## Enemies with real bodies, walls, steps and fights.

const TICK: float = 1.0 / 60.0
const MAIN: PackedScene = preload("res://demo/main.tscn")
const ATTACK: int = EntityCommand.Action.ATTACK

var world: SimWorld
var arena: CombatArena = CombatArena.new()
var prey: Fighter
var events: Array[String] = []


func before_each() -> void:
	block(Vector3(0, -0.5, 0), Vector3(160, 1, 160))
	world = add(SimWorld.new()) as SimWorld
	world.automatic = false
	prey = character(&"prey", &"party", Vector3(0, 0, -10))
	world.register(prey)
	arena.add(prey.combat)


func test_it_walks_up_to_its_target_and_hits_it_after_a_warning() -> void:
	var enemy: Fighter = spawn()
	var warned: float = 0.0
	while prey.combat.health == prey.stats.max_health and warned < 10.0:
		await play(TICK)
		warned = warned + TICK if enemy.combat.is_warning() else warned
		if world.tick > 600:
			break
	check(prey.combat.health < prey.stats.max_health, "no hit")
	near(warned, enemy.combo[0].startup, 0.05, "warning")
	check("chase" in events)


func test_target_that_steps_aside_during_the_warning_is_not_hit() -> void:
	var enemy: Fighter = spawn()
	while not enemy.combat.is_warning() and world.tick < 600:
		await play(TICK)
	check(enemy.combat.is_warning())
	await play(0.4)
	# Still close enough, if the enemy would follow.
	prey.body().global_position = enemy.body().global_position + Vector3(1.5, 0, 0)
	await play(0.5)
	equal(prey.combat.health, prey.stats.max_health)


func test_ranged_enemy_shoots_from_afar_and_steps_back() -> void:
	prey.body().global_position = Vector3(0, 0, -2.5)
	var enemy: Fighter = spawn("slinger")
	await play(6.0)
	check(prey.combat.health < prey.stats.max_health, "no hit")
	check(distance(enemy) > 3.8, "it is only %.1f m away" % distance(enemy))


func test_it_does_not_see_through_a_wall_but_past_other_characters() -> void:
	spawn()
	arena.add(character(&"bystander", &"monsters", Vector3(0, 0, -4)).combat)
	var wall: Node3D = block(Vector3(0, 1.5, -7), Vector3(10, 3, 1))
	await play(1.0)
	check("chase" not in events, "it saw through the wall")
	wall.free()
	await play(0.2)
	check("chase" in events, "another character hid the target")


func test_it_gives_up_a_target_on_a_ledge_or_in_the_air() -> void:
	for kind: String in ["brute", "slinger"]:
		for flies: bool in [false, true]:
			var enemy: Fighter = spawn(kind)
			var attacks: Array[int] = [0]
			enemy.happened.connect(func(event: StringName, _data: Dictionary) -> void: attacks[0] += int(event == &"attack_started"))
			if not flies:
				block(Vector3(0, 1.5, -12), Vector3(10, 3, 4.2))
			for i: int in 60 * 30:
				if flies or i == 0:
					prey.body().global_position = Vector3(0, 3, -4 if flies else -10)
					prey.velocity = Vector3.ZERO
				await play(TICK)
				if "return" in events:
					break
			var case: String = "%s, flies: %s" % [kind, flies]
			check("return" in events, case + ": it stays at %s" % enemy.body().global_position)
			equal(attacks[0], 0, case)
			world.free()
			prey.body().free()
			enemy.body().get_parent().get_parent().free()  # The camp, which would stand in the way.
			events.clear()
			await before_each()


func test_it_attacks_a_target_on_a_step_above_or_below() -> void:
	for height: float in [-0.9, 0.9]:
		for kind: String in ["brute", "slinger"]:
			# Both stand still on blocks of their own.
			block(Vector3(0, 0.5, 0), Vector3(3, 1, 3))
			block(Vector3(0, (1 + height) / 2, -4), Vector3(3, 1 + height, 4.8))
			prey.body().global_position = Vector3(0, 1 + height, -2)
			var enemy: Fighter = spawn(kind)
			enemy.body().global_position.y = 1.0
			await play(5.0)
			check(prey.combat.health < prey.stats.max_health, "%s, %.1f m" % [kind, height])
			world.free()
			prey.body().free()
			enemy.body().get_parent().get_parent().free()  # The camp, which would stand in the way.
			await before_each()


func test_it_gets_around_a_low_wall() -> void:
	var enemy: Fighter = spawn()
	block(Vector3(0, 0.5, -5), Vector3(6, 1, 1))
	await play(14.0)
	check(prey.combat.health < prey.stats.max_health, "it is at %s" % enemy.body().global_position)


func test_two_enemies_patrol_in_different_ways() -> void:
	prey.body().global_position = Vector3(0, 0, 70)
	var ways: Array[Vector3] = []
	for id: StringName in [&"first", &"second"]:
		var at: Vector3 = Vector3(20.0 * ways.size(), 0, 0)
		var enemy: Fighter = spawn("brute", 5.0, 0.0, id, at)
		await play(4.0)
		ways.append(enemy.body().global_position - at)
	check(ways[0].distance_to(ways[1]) > 0.5, "both are at %s" % ways[0])


func test_it_climbs_steps() -> void:
	var enemy: Fighter = spawn()
	for i: int in 4:
		block(Vector3(0, 0.15 + 0.3 * i, -8 - 0.5 * i), Vector3(10, 0.3, 8))
	prey.body().global_position = Vector3(0, 1.2, -9)
	await play(4.0)
	check(distance(enemy) < 2.0, "it is at %s" % enemy.body().global_position)


func test_it_comes_home_even_if_the_way_is_blocked() -> void:
	var enemy: Fighter = spawn()
	await play(2.0)
	for side: Vector3 in [Vector3.LEFT, Vector3.RIGHT, Vector3.FORWARD, Vector3.BACK]:
		block(side * 2 + Vector3.UP * 1.5, Vector3(4 * absf(side.z) + 0.5, 3, 4 * absf(side.x) + 0.5))
	prey.combat.lose_health(10000.0, &"", &"")
	await play(26.0)
	check("returned" in events, str(events))
	check(enemy.body().global_position.length() < 2.0, "it is at %s" % enemy.body().global_position)


func test_it_returns_after_a_fall_off_the_world() -> void:
	var enemy: Fighter = spawn()
	prey.combat.lose_health(10000.0, &"", &"")
	enemy.body().global_position = Vector3(100, 0, 0)
	await play(3.0)
	check("returned" in events, str(events))
	near(enemy.body().global_position.y, 0.0, 0.1)


func test_hit_from_behind_is_answered_and_does_not_hurt_its_team() -> void:
	prey.body().global_position = Vector3(0, 0, 8)
	var friend: Fighter = character(&"friend", &"monsters", Vector3(0, 0, 1.5))
	arena.add(friend.combat)
	var enemy: Fighter = spawn()
	await play(0.5)
	check("chase" not in events)
	enemy.combat.lose_health(10.0, &"prey", &"arrow")
	await play(0.1)
	check("chase" in events, "it takes no notice")
	await play(8.0)
	check(prey.combat.health < prey.stats.max_health, "no hit")
	equal(friend.combat.health, friend.stats.max_health)


func test_defeated_enemy_disappears_and_returns_as_new() -> void:
	var enemy: Fighter = spawn("brute", 5.0)
	await play(2.0)
	enemy.combat.lose_health(10000.0, &"prey", &"")
	await play(0.5)
	equal([enemy.body().visible, enemy.body().collision_layer], [true, 0])
	await play(1.0)
	check(not enemy.body().visible)
	prey.combat.lose_health(10000.0, &"", &"")
	await play(3.3)
	check(enemy.combat.is_defeated(), "too early")
	await play(0.3)
	equal([enemy.combat.health, enemy.body().visible, enemy.body().collision_layer], [enemy.stats.max_health, true, 1])
	near(enemy.body().global_position.length(), 0.0, 0.1)
	equal(events.count("spawned"), 1)
	check("return" not in events, "it went on without life")
	enemy.combat.lose_health(10000.0, &"prey", &"")
	await play(4.0)
	check(enemy.combat.is_defeated(), "the second return is too early")


func test_enemy_looks_in_the_direction_of_its_place() -> void:
	var enemy: Fighter = spawn("brute", 5.0, PI / 2)
	await play(0.1)
	near(enemy.body().rotation.y, PI / 2)
	enemy.combat.lose_health(10000.0, &"", &"")
	await play(5.2)
	near(enemy.body().rotation.y, PI / 2)


func test_enemy_without_a_respawn_time_stays_away() -> void:
	var enemy: Fighter = spawn("brute", 0.0)
	enemy.combat.lose_health(10000.0, &"prey", &"")
	await play(8.0)
	check(enemy.combat.is_defeated())


func test_saved_camp_continues_in_the_same_way() -> void:
	for moment: float in [3.0, 4.5]:
		world.free()
		await before_each()
		events.clear()
		var enemy: Fighter = spawn("brute", 2.0)
		block(Vector3(0, 0.5, -5), Vector3(4, 1, 1))
		await play(3.5 if moment > 4.0 else moment)
		if moment > 4.0:
			enemy.combat.lose_health(10000.0, &"prey", &"")
			await play(1.0)
		var brain: EnemyBrain = world.find_entity(&"camp/Brain") as EnemyBrain
		var command: Dictionary = brain.command.to_data()
		var saved: String = JSON.stringify(world.export_state(), "", true, true)
		await play(5.0)
		var end: Vector3 = enemy.body().global_position
		var health: float = prey.combat.health
		world.restore_state(JSON.parse_string(saved))
		equal(brain.command.to_data(), command)
		await play(5.0)
		check(enemy.body().global_position.distance_to(end) < 0.05, "%s instead of %s" % [enemy.body().global_position, end])
		equal(prey.combat.health, health)
		world.unregister(&"prey")
		prey.body().free()


## The guide tells developers to copy these folders into a new project.
func test_sample_enemies_and_elements_need_only_their_folder_and_the_addon() -> void:
	for folder: String in ["res://demo/enemies", "res://demo/elements"]:
		var files: int = 0
		for file: String in DirAccess.get_files_at(folder):
			if file.get_extension() not in ["tscn", "tres"]:
				continue
			files += 1
			for needed: String in ResourceLoader.get_dependencies(folder.path_join(file)):
				var path: String = needed.get_slice("::", needed.get_slice_count("::") - 1)
				check(path.begins_with(folder + "/") or path.begins_with("res://addons/openworld/"), "%s needs %s" % [file, path])
		check(files > 1, folder)


func test_arena_finds_the_closest_living_opponent() -> void:
	var seeker: Fighter = character(&"seeker", &"monsters", Vector3.ZERO)
	arena.add(seeker.combat)
	for data: Array in [[&"b", &"party", 3.0], [&"a", &"party", -3.0], [&"ally", &"monsters", 1.0], [&"dead", &"party", 2.0]]:
		var made: Fighter = character(data[0], data[1], Vector3(data[2], 0, 0))
		arena.add(made.combat)
		if data[0] == &"dead":
			made.combat.lose_health(10000.0, &"", &"")
	equal(arena.closest_opponent(seeker.combat, 5.0).id(), &"a")
	equal(arena.closest_opponent(seeker.combat, 2.9), null)
	arena.find(&"a").body.free()
	equal(arena.closest_opponent(seeker.combat, 5.0).id(), &"b")


func test_arena_follows_changes_of_teams_and_removals() -> void:
	var seeker: Fighter = character(&"seeker", &"monsters", Vector3.ZERO)
	var other: Fighter = character(&"other", &"party", Vector3(2, 0, 0))
	var loner: Fighter = character(&"loner", &"", Vector3(3, 0, 0))
	var stranger: Fighter = character(&"stranger", &"", Vector3(3.5, 0, 0))
	for made: Fighter in [seeker, other, loner, stranger]:
		arena.add(made.combat)
	equal(arena.closest_opponent(seeker.combat, 5.0).id(), other.id)
	var changed: CombatStats = CombatStats.new()
	changed.team = &"monsters"
	other.combat.stats = changed
	equal(arena.closest_opponent(seeker.combat, 5.0).id(), loner.id, "it has joined the team")
	equal(arena.closest_opponent(loner.combat, 5.0).id(), stranger.id, "without a team everyone is an opponent")
	arena.remove(&"loner")
	arena.remove(&"stranger")
	check(arena.closest_opponent(seeker.combat, 5.0) == null)
	loner.combat.stats = CombatStats.new()
	check(arena.closest_opponent(seeker.combat, 5.0) == null, "new stats must not bring it back")


func test_arena_and_fighters_are_freed_together() -> void:
	var made: Fighter = character(&"alone", &"", Vector3.ZERO)
	var other: CombatArena = CombatArena.new()
	other.add(made.combat)
	var fighter: WeakRef = weakref(made.combat)
	var place: WeakRef = weakref(other)
	other = null
	made.body().free()
	equal([fighter.get_ref(), place.get_ref()], [null, null])


func test_camp_of_the_main_scene_attacks_the_hero() -> void:
	var main: Node = add(MAIN.instantiate())
	var hero: Fighter = main.call("motor")
	var attackers: Dictionary[String, bool] = {}
	hero.happened.connect(func(event: StringName, data: Dictionary) -> void:
		if event == &"damaged":
			attackers[data["source"]] = true)
	await ticks(5)
	for station: DemoStation in main.get("stations"):
		if station.title == "Enemies":
			hero.body().global_position = station.global_position + Vector3(-1, 0, 2)
	await ticks(60 * 8)
	equal(attackers.size(), 2, "both enemies hit")


func spawn(kind: String = "brute", respawn_time: float = 5.0, yaw: float = 0.0, id: StringName = &"camp",
		at: Vector3 = Vector3.ZERO) -> Fighter:
	var place: Node3D = Node3D.new()
	place.position = at
	place.rotation.y = yaw
	var point: SpawnPoint = SpawnPoint.new()
	point.id = id
	point.enemy = load("res://demo/enemies/%s.tscn" % kind)
	point.respawn_time = respawn_time
	place.add_child(point)
	add(place)
	EnemyBrain.join(world, arena, place)
	for entity: SimEntity in [point, point.body.get_node("Brain")]:
		entity.happened.connect(func(event: StringName, data: Dictionary) -> void: events.append(data.get("state", String(event))))
	return point.fighter


func play(seconds: float) -> void:
	for i: int in maxi(roundi(seconds / TICK), 1):
		await tree.physics_frame
		world.advance(TICK)


func distance(enemy: Fighter) -> float:
	return enemy.body().global_position.distance_to(prey.body().global_position)


func block(at: Vector3, size: Vector3) -> Node3D:
	var made: DemoBlock = DemoBlock.new()
	made.size = size
	made.position = at
	return add(made) as Node3D


func character(id: StringName, team: StringName, at: Vector3) -> Fighter:
	var body: CharacterBody3D = CharacterBody3D.new()
	var shape: CollisionShape3D = CollisionShape3D.new()
	var cylinder: CylinderShape3D = CylinderShape3D.new()
	cylinder.radius = 0.35
	cylinder.height = 1.8
	shape.shape = cylinder
	shape.position.y = 0.9
	body.add_child(shape)
	var fighter: Fighter = Fighter.new()
	fighter.id = id
	fighter.stats = CombatStats.new()
	fighter.stats.team = team
	body.add_child(fighter)
	body.position = at
	add(body)
	return fighter
