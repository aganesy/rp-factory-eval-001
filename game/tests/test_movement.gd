extends GameTestCase
## Walks a character through small courses with scripted commands.

const JUMP: int = EntityCommand.Action.JUMP
const SPRINT: int = EntityCommand.Action.SPRINT
const FORWARD: Vector2 = Vector2(0, -1)

var world: SimWorld
var motor: CharacterMotor
var events: Array[StringName] = []


func before_each() -> void:
	block(Vector3(0, -0.5, 0), Vector3(80, 1, 80))
	world = add(SimWorld.new()) as SimWorld
	motor = spawn(&"hero")
	await play(5)
	check(motor.grounded)
	events.clear()


func test_walks_and_sprints_at_the_configured_speed_and_stops() -> void:
	await play(30, FORWARD)
	near(speed(), motor.settings.walk_speed)
	await play(30, FORWARD, SPRINT)
	near(speed(), motor.settings.sprint_speed)
	await play(30)
	near(speed(), 0.0)
	equal(motor.state, &"ground")
	near(motor.body().global_position.y, 0.0, 0.02)


func test_direction_and_heading_follow_the_view() -> void:
	for yaw: float in [0.0, PI / 2, -2.0]:
		var start: Vector3 = motor.body().global_position
		await play(60, FORWARD, 0, yaw)
		var way: Vector3 = motor.body().global_position - start
		check(way.normalized().dot(Vector3.FORWARD.rotated(Vector3.UP, yaw)) > 0.97, "walked %s at yaw %f" % [way, yaw])
		near(angle_difference(motor.heading, yaw), 0.0)
		near(angle_difference(motor.body().rotation.y, yaw), 0.0)


func test_half_a_stick_walks_at_half_speed() -> void:
	await play(40, FORWARD * 0.5)
	near(speed(), motor.settings.walk_speed * 0.5)


func test_jump_reaches_the_configured_height_once_per_press() -> void:
	var top: float = 0.0
	for i: int in 90:
		await play(1, Vector2.ZERO, JUMP)
		top = maxf(top, motor.body().global_position.y)
	near(top, motor.settings.jump_height, 0.03)
	equal(count(&"jumped"), 1, "a held button jumped again")
	equal([motor.grounded, count(&"landed")], [true, 1])


func test_jump_just_before_the_landing_and_just_after_an_edge_counts() -> void:
	await play(1, Vector2.ZERO, JUMP)
	while motor.velocity.y > -6.5:
		await play(1)
	check(not motor.grounded)
	await play(1, Vector2.ZERO, JUMP)
	await play(10)
	equal(count(&"jumped"), 2, "early press")
	motor.body().global_position = Vector3(0, 5, 0)
	block(Vector3(0, 4.5, 0), Vector3(2, 1, 2))
	motor.velocity = Vector3.ZERO
	await play(10)
	while motor.grounded:
		await play(1, FORWARD)
	await play(3, FORWARD)
	await play(1, FORWARD, JUMP)
	equal(count(&"jumped"), 3, "late press")
	await play(15, FORWARD)
	await play(1, FORWARD, JUMP)
	equal(count(&"jumped"), 3, "a press in the air")


func test_falls_from_an_edge_and_reports_the_landing() -> void:
	motor.body().global_position = Vector3(0, 6, 0)
	await play(3)
	equal(motor.state, &"air")
	await play(60)
	equal(motor.state, &"ground")
	near(motor.body().global_position.y, 0.0, 0.02)
	motor.settings.max_fall_speed = 3.0
	motor.body().global_position = Vector3(0, 6, 0)
	await play(40)
	near(motor.velocity.y, -3.0)


func test_walks_up_and_down_a_slope_without_leaving_it() -> void:
	slope(30.0)
	await play(70, FORWARD)
	check(motor.body().global_position.y > 1.0, "height %f" % motor.body().global_position.y)
	near(speed(), motor.settings.walk_speed, 0.05)
	await play(10)
	var height: float = motor.body().global_position.y
	await play(60)
	near(motor.body().global_position.y, height, 0.001, "slid down")
	await play(60, -FORWARD, SPRINT)
	equal(count(&"state_changed"), 0, "left the ground")
	near(motor.body().global_position.y, 0.0, 0.02)


func test_steep_slope_is_a_wall() -> void:
	slope(60.0)
	await play(120, FORWARD)
	check(motor.body().global_position.y < 0.5, "height %f" % motor.body().global_position.y)
	equal(motor.state, &"ground")


func test_walks_up_and_down_steps_but_not_onto_a_high_one() -> void:
	for i: int in 6:
		var height: float = 0.25 * (i + 1)
		block(Vector3(0, height / 2, -2.2 - 0.4 * i), Vector3(4, height, 0.4))
	block(Vector3(0, 0.75, -6.4), Vector3(4, 1.5, 4))
	block(Vector3(0, 1.75, -7.4), Vector3(4, 0.5, 2))
	await play(150, FORWARD)
	near(motor.body().global_position.y, 1.5, 0.02)
	near(motor.body().global_position.z, -6.4 + 0.35, 0.05, "stopped at the high step")
	await play(120, -FORWARD, SPRINT)
	near(motor.body().global_position.y, 0.0, 0.02)
	equal(count(&"state_changed"), 0, "left the ground")


func test_slow_steps_reach_the_top_as_well() -> void:
	block(Vector3(0, 0.15, -3), Vector3(4, 0.3, 4))
	await play(300, FORWARD * 0.1)
	near(motor.body().global_position.y, 0.3, 0.02)


## Takes over in the air while skill is held, as a glider would.
class Hover:
	extends MovementState

	var ticks: int = 0

	func _name() -> StringName:
		return &"hover"

	func _priority() -> int:
		return 5

	func _can_start(from: CharacterMotor, command: EntityCommand) -> bool:
		return not from.grounded and command.holds(EntityCommand.Action.SKILL)

	func _step(from: CharacterMotor, command: EntityCommand, delta: float) -> bool:
		ticks += 1
		from.velocity = Vector3.ZERO
		from.move(delta, false)
		return command.holds(EntityCommand.Action.SKILL)

	func _export_state() -> Dictionary:
		return {"ticks": ticks}

	func _restore_state(data: Dictionary) -> void:
		ticks = int(data["ticks"])


func test_added_state_takes_over_and_gives_back() -> void:
	motor.add_state(Hover.new())
	await play(10, Vector2.ZERO, EntityCommand.Action.SKILL)
	equal(motor.state, &"ground")
	motor.body().global_position.y = 3.0
	await play(2)
	await play(10, Vector2.ZERO, EntityCommand.Action.SKILL)
	equal(motor.state, &"hover")
	var height: float = motor.body().global_position.y
	await play(10, Vector2.ZERO, EntityCommand.Action.SKILL)
	near(motor.body().global_position.y, height)
	await play(2)
	equal(motor.state, &"air")


func test_saved_game_continues_like_the_original() -> void:
	motor.add_state(Hover.new())
	motor.body().collision_layer = 0
	slope(30.0)
	var twin: CharacterMotor = null
	var landings: int = 0
	for tick: int in 200:
		# A new character in every tick, as after a restart of the game.
		if twin:
			twin.body().free()
		twin = spawn(&"twin")
		twin.add_state(Hover.new())
		twin.body().collision_layer = 0
		twin.restore_state(JSON.parse_string(JSON.stringify(motor.export_state(), "", true, true)))
		# Every second press comes shortly before the landing.
		var actions: int = (JUMP if tick % 38 < 30 else 0) | (EntityCommand.Action.SKILL if tick in range(90, 98) else 0)
		events.clear()
		await play(1, FORWARD if tick < 120 else -FORWARD, actions)
		check(twin.body().global_position.distance_to(motor.body().global_position) < 0.002,
				"tick %d: %s and %s" % [tick, twin.body().global_position, motor.body().global_position])
		equal(twin.export_state()["states"], motor.export_state()["states"], "tick %d" % tick)
		equal([twin.state, twin.grounded], [motor.state, motor.grounded], "tick %d" % tick)
		landings += count(&"landed")
		check(count(&"landed") % 2 == 0, "tick %d: only one landed" % tick)
	check(landings > 4)


func test_late_jump_still_works_after_loading() -> void:
	block(Vector3(0, 4.5, 0), Vector3(2, 1, 2))
	motor.body().global_position = Vector3(0, 5, 0)
	await play(5)
	while motor.grounded:
		await play(1, FORWARD)
	var saved: Dictionary = motor.export_state()
	motor.body().free()
	motor = spawn(&"hero")
	motor.restore_state(saved)
	events.clear()
	await play(1, FORWARD, JUMP)
	equal(count(&"jumped"), 1)


func test_sprint_jump_keeps_its_speed() -> void:
	await play(40, FORWARD, SPRINT)
	await play(20, FORWARD, SPRINT | JUMP)
	check(not motor.grounded)
	near(speed(), motor.settings.sprint_speed)


func test_stands_only_on_a_slope_below_the_configured_limit() -> void:
	slope(30.0)
	for limit: float in [35.0, 25.0]:
		motor.settings.max_slope = deg_to_rad(limit)
		motor.velocity = Vector3.ZERO
		motor.body().global_position = Vector3(0, 6, -9)
		await play(60)
		equal(motor.grounded, limit > 30.0, "limit %d" % limit)


func test_only_a_state_with_a_higher_priority_interrupts() -> void:
	motor.add_state(EagerState.new(&"equal", 0))
	await play(3)
	equal(motor.state, &"ground")
	motor.add_state(EagerState.new(&"higher", 1))
	await play(1)
	equal(motor.state, &"higher")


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


## Can always start and never ends by itself.
class EagerState:
	extends MovementState

	var _own_name: StringName
	var _own_priority: int

	func _init(own_name: StringName, own_priority: int) -> void:
		_own_name = own_name
		_own_priority = own_priority

	func _name() -> StringName:
		return _own_name

	func _priority() -> int:
		return _own_priority

	func _can_start(_motor: CharacterMotor, _command: EntityCommand) -> bool:
		return true

	func _step(_motor: CharacterMotor, _command: EntityCommand, _delta: float) -> bool:
		return true
