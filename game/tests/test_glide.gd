extends GameTestCase
## Glider and updrafts.

const JUMP: int = EntityCommand.Action.JUMP
const FORWARD: Vector2 = Vector2(0, -1)

var world: SimWorld
var motor: CharacterMotor
var glide: GlideState
var events: Array[StringName] = []


func before_each() -> void:
	block(Vector3(0, -0.5, 0), Vector3(200, 1, 200))
	world = add(SimWorld.new()) as SimWorld
	motor = spawn(&"hero")
	glide = GlideState.new()
	motor.add_state(glide)
	await put(Vector3(0, 20, 0))


func test_opens_in_the_air_and_sinks_at_the_configured_speed() -> void:
	await play(40)
	check(motor.velocity.y < -10.0)
	await play(1, Vector2.ZERO, JUMP)
	equal(motor.state, &"glide")
	await play(30, Vector2.ZERO, JUMP)
	near(motor.velocity.y, -glide.settings.fall_speed)
	equal(motor.state, &"glide", "a held button closed the glider")


func test_steers_in_the_direction_of_the_view() -> void:
	await play(1, Vector2.ZERO, JUMP)
	for yaw: float in [0.0, PI / 2]:
		await play(120, FORWARD, 0, yaw)
		near(speed(), glide.settings.speed)
		near(angle_difference(motor.heading, yaw), 0.0)
		check(motor.velocity.normalized().dot(Vector3.FORWARD.rotated(Vector3.UP, yaw)) > 0.95)


func test_second_press_closes_and_a_third_one_opens_again() -> void:
	for expected: StringName in [&"glide", &"air", &"glide"]:
		await play(1, Vector2.ZERO, JUMP)
		equal(motor.state, expected)
		await play(3)
		equal(motor.state, expected)
	equal(events.filter(func(event: StringName) -> bool: return event.begins_with("glider")),
			[&"glider_opened", &"glider_closed", &"glider_opened"] as Array[StringName])


func test_needs_the_configured_height() -> void:
	await put(Vector3(0, glide.settings.open_height - 0.1, 0))
	await play(1, Vector2.ZERO, JUMP)
	equal(motor.state, &"air")
	await put(Vector3(0, glide.settings.open_height + 0.3, 0))
	await play(1, Vector2.ZERO, JUMP)
	equal(motor.state, &"glide")


func test_jump_button_still_jumps_from_the_ground_and_just_after_an_edge() -> void:
	block(Vector3(0, 9.5, 0), Vector3(2, 1, 2))
	await put(Vector3(0, 10, 0))
	await play(5)
	events.clear()
	while motor.grounded:
		await play(1, FORWARD)
	await play(2, FORWARD)
	await play(1, FORWARD, JUMP)
	equal([events.count(&"jumped"), motor.state], [1, &"air"])
	await play(5, FORWARD)
	await play(1, FORWARD, JUMP)
	equal(motor.state, &"glide", "the next press in the same jump")


func test_lands_on_its_feet_and_walks_on() -> void:
	await put(Vector3(0, 4, 0))
	await play(1, FORWARD, JUMP)
	await play(200, FORWARD)
	equal(motor.state, &"ground")
	equal([events.count(&"landed"), events.count(&"glider_closed"), events.count(&"jumped")], [1, 1, 0])
	near(speed(), motor.settings.walk_speed)


func test_updraft_lifts_only_inside_and_only_a_glider() -> void:
	var updraft: Updraft = Updraft.new()
	updraft.height = 100.0
	add(updraft)
	await play(20)
	check(motor.velocity.y < -5.0, "it lifted a falling character")
	await play(1, Vector2.ZERO, JUMP)
	await play(60)
	near(motor.velocity.y, updraft.speed)
	var height: float = motor.body().global_position.y
	await play(60)
	check(motor.body().global_position.y > height + updraft.speed * 0.9)
	while updraft.holds(motor.body().global_position):
		await play(1, FORWARD)
	await play(30, FORWARD)
	near(motor.velocity.y, -glide.settings.fall_speed, 0.001, "outside")


func test_strongest_of_several_updrafts_counts() -> void:
	for speed_of_air: float in [3.0, 9.0, 5.0]:
		var updraft: Updraft = Updraft.new()
		updraft.speed = speed_of_air
		add(updraft)
	equal(Updraft.speed_at(tree, Vector3(0, 1, 0)), 9.0)
	equal(Updraft.speed_at(tree, Vector3(0, -1, 0)), 0.0, "below them")


func test_updraft_carries_no_higher_than_its_top() -> void:
	var updraft: Updraft = Updraft.new()
	updraft.height = 24.0
	add(updraft)
	await play(1, Vector2.ZERO, JUMP)
	await play(300)
	equal(motor.state, &"glide")
	near(motor.body().global_position.y, updraft.height, 1.0, "hovers at the top")


func test_saved_game_continues_like_the_original() -> void:
	var updraft: Updraft = Updraft.new()
	updraft.position = Vector3(0, 0, -8)
	add(updraft)
	motor.body().collision_layer = 0
	var twin: CharacterMotor = null
	for tick: int in 300:
		if twin:
			twin.body().free()
		twin = spawn(&"twin")
		twin.add_state(GlideState.new())
		twin.body().collision_layer = 0
		twin.restore_state(JSON.parse_string(JSON.stringify(motor.export_state(), "", true, true)))
		await play(1, FORWARD, JUMP if tick in range(5, 30) or tick in range(200, 210) else 0)
		check(twin.body().global_position.distance_to(motor.body().global_position) < 0.002, "tick %d" % tick)
		equal(twin.state, motor.state, "tick %d" % tick)


func test_stamina_runs_out_and_closes_the_glider() -> void:
	motor.stamina = Stamina.new()
	motor.add_child(motor.stamina)
	await play(1, Vector2.ZERO, JUMP)
	await play(60)
	near(motor.stamina.value, 100.0 - glide.settings.stamina_cost, 0.15)
	motor.stamina.value = 1.0
	await play(12)
	equal(motor.state, &"air")
	check(motor.stamina.is_exhausted)
	await play(1, Vector2.ZERO, JUMP)
	equal(motor.state, &"air", "opened without stamina")
	equal(events.count(&"glider_opened"), 1)


func test_takes_hold_of_a_climbable_wall_but_not_of_a_blocked_one() -> void:
	motor.add_state(ClimbState.new())
	var wall: DemoBlock = DemoBlock.new()
	wall.size = Vector3(10, 40, 1)
	wall.position = Vector3(0, 20, -6)
	add(wall)
	await play(1, FORWARD, JUMP)
	await play(90, FORWARD)
	equal(motor.state, &"climb")
	equal(events.count(&"glider_closed"), 1)
	wall.add_to_group(ClimbState.BLOCKED_GROUP)
	await put(Vector3(0, 20, 0))
	await play(1, FORWARD, JUMP)
	await play(90, FORWARD)
	equal(motor.state, &"glide", "slides along the wall")
	near(motor.velocity.y, -glide.settings.fall_speed)


func test_hero_glides_from_tower_to_tower_in_the_main_scene() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var hero: CharacterBody3D = main.get_node("Hero") as CharacterBody3D
	var station: Node3D = main.find_child("Gliding", true, false) as Node3D
	var demo_world: SimWorld = main.get_node("World") as SimWorld
	var own: CharacterMotor = hero.get_node("Motor") as CharacterMotor
	var tower: Vector3 = (station.get_node("Tower") as Node3D).global_position
	var goal: Vector3 = (station.get_node("HighTower") as Node3D).global_position
	var air: Updraft = station.get_node("Updraft") as Updraft
	await ticks(2)
	hero.global_position = tower + Vector3(-2, 4.6, 0)
	var wing: Node3D = hero.get_node("Wing") as Node3D
	var opened: bool = false
	var seen: bool = false
	for i: int in 60 * 20:
		# Into the rising air, up to its top, then to the high tower.
		var to: Vector3 = goal if hero.global_position.y > 17.5 else air.global_position
		var way: Vector3 = to - hero.global_position
		var move: Vector2 = Vector2(way.x, way.z).limit_length(1.0)
		var press: bool = not opened and not own.grounded and own.velocity.y < -3.0
		opened = opened or press
		demo_world.set_source(own.id, ScriptedCommandSource.new([EntityCommand.create(move, JUMP if press else 0)], demo_world.tick))
		await demo_world.ticked
		seen = seen or wing.visible
		if own.grounded and hero.global_position.y > 15.0:
			break
	near(hero.global_position.y, 16.0, 0.05, "hero at %s" % hero.global_position)
	await ticks(2)
	equal([seen, wing.visible], [true, false], "the wing shows only in the air")


func test_defeated_or_held_fighter_falls() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	var fighter: PartyFighter = main.get_node("Hero/Motor") as PartyFighter
	fighter.members = fighter.members.slice(0, 1)  # Nobody takes over.
	var demo_world: SimWorld = main.get_node("World") as SimWorld
	for defeats: bool in [false, true]:
		fighter.body().global_position = Vector3(0, 30, 0)
		fighter.velocity = Vector3.ZERO
		demo_world.set_source(fighter.id, null)
		await ticks(10)
		demo_world.set_source(fighter.id, ScriptedCommandSource.new([EntityCommand.create(Vector2.ZERO, JUMP)], demo_world.tick))
		await ticks(5)
		equal(fighter.state, &"glide")
		if defeats:
			fighter.combat.lose_health(INF, &"test", &"test")
		else:
			fighter.combat.elements.hold = 0.5
		await ticks(20)
		equal(fighter.state, &"fight")
		check(fighter.velocity.y < -5.0, "falls with %f" % fighter.velocity.y)


## Places the hero in the air at rest. The time for a late jump is over.
func put(at: Vector3) -> void:
	motor.body().global_position = at
	motor.velocity = Vector3.ZERO
	await play(8)
	motor.body().global_position = at
	motor.velocity = Vector3.ZERO
	events.clear()


func spawn(id: StringName, shape: Shape3D = null) -> CharacterMotor:
	var body: CharacterBody3D = CharacterBody3D.new()
	var holder: CollisionShape3D = CollisionShape3D.new()
	if shape == null:
		shape = CylinderShape3D.new()
		(shape as CylinderShape3D).height = 1.8
		(shape as CylinderShape3D).radius = 0.35
	holder.shape = shape
	holder.position.y = 0.9
	body.add_child(holder)
	var made: CharacterMotor = CharacterMotor.new()
	made.id = id
	made.settings = MovementSettings.new()
	body.add_child(made)
	add(body)
	made.happened.connect(func(event: StringName, _data: Dictionary) -> void: events.append(event))
	check(world.register(made))
	return made


## Gives the same command to every character for some ticks.
func play(count_of_ticks: int, move: Vector2 = Vector2.ZERO, actions: int = 0, yaw: float = 0.0) -> void:
	var commands: Array[EntityCommand] = []
	for i: int in count_of_ticks:
		commands.append(EntityCommand.create(move, actions, Vector2(yaw, 0)))
	for id: StringName in world.ids():
		world.set_source(id, ScriptedCommandSource.new(commands, world.tick))
	var until: int = world.tick + count_of_ticks
	while world.tick < until:
		await world.ticked


func speed() -> float:
	return Vector2(motor.velocity.x, motor.velocity.z).length()


func count(event: StringName) -> int:
	return events.count(event)


func block(at: Vector3, size: Vector3, turned: float = 0.0) -> void:
	var made: DemoBlock = DemoBlock.new()
	made.size = size
	made.position = at
	made.rotation_degrees.x = turned
	add(made)


## Rises away from the character, beginning two meters in front of it.
func slope(degrees: float) -> void:
	var up: Vector3 = Vector3.UP.rotated(Vector3.RIGHT, deg_to_rad(degrees))
	var along: Vector3 = Vector3.FORWARD.rotated(Vector3.RIGHT, deg_to_rad(degrees))
	block(Vector3(0, 0, -2) + along * 10.0 - up * 0.5, Vector3(6, 1, 20), degrees)
