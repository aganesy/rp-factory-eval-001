extends MotorTestCase
## Climbs with the same commands as a player. The wall stands at z = 0, faces +z and is 4 m high.

const JUMP: int = EntityCommand.Action.JUMP
const SPRINT: int = EntityCommand.Action.SPRINT
const LET_GO: int = EntityCommand.Action.INTERACT
const TO_WALL: Vector2 = Vector2(0, -1)

var climb: ClimbState
var wall: DemoBlock


func before_each() -> void:
	block(Vector3(0, -0.5, 0), Vector3(40, 1, 40))
	wall = block(Vector3(0, 2, -2), Vector3(4, 4, 4))
	world = add(SimWorld.new()) as SimWorld
	motor = spawn(&"hero", Vector3(0, 0, 0.5))
	climb = motor.find_state(&"climb")
	await play(2)
	events.clear()


func test_climbs_up_and_over_the_edge() -> void:
	await play(10, TO_WALL)
	equal(motor.state, &"climb")
	near(motor.heading, 0.0, 0.01, "faces the wall")
	var start: float = height()
	await play(30, TO_WALL)
	near(height() - start, climb.settings.speed * 0.5, 0.05)
	await play(90, TO_WALL)
	equal([motor.state, motor.grounded], [&"ground", true])
	near(height(), 4.0, 0.03)
	check(at().z < -0.3, str(at()))
	equal(events.count(&"state_changed"), 2, "changes of the state")


func test_directions_follow_the_wall() -> void:
	await play(40, TO_WALL)
	for step: Array in [[Vector2(1, 0), Vector3.RIGHT], [Vector2(0, 1), Vector3.DOWN], [Vector2(-1, 0), Vector3.LEFT]]:
		var before: Vector3 = at()
		await play(15, step[0])
		near((at() - before).dot(step[1]), climb.settings.speed * 0.25, 0.05, str(step))
		near(at().z, 0.38, 0.03)
	var rest: Vector3 = at()
	await play(30)
	near(at().distance_to(rest), 0.0, 0.01, "hangs still")
	# With the camera at the side of the wall, the direction toward the wall is still up.
	await play(15, Vector2(-1, 0), 0, -PI / 2)
	near(height() - rest.y, climb.settings.speed * 0.25, 0.05)


func test_climbs_down_to_the_ground() -> void:
	await play(30, TO_WALL)
	await play(60, -TO_WALL)
	equal([motor.state, motor.grounded], [&"ground", true])
	check(at().z > 1.0, "walks away from the wall")


func test_marked_and_flat_surfaces_cannot_be_climbed() -> void:
	wall.add_to_group(ClimbState.BLOCKED_GROUP)
	await play(30, TO_WALL)
	equal([motor.state, height() < 0.01], [&"ground", true])
	wall.free()
	block(Vector3(0, 1.4, -0.3), Vector3(6, 6, 0.4), 50.0)
	await play(30, TO_WALL)
	equal(motor.state, &"ground", "a strong overhang")


func test_enemies_and_loose_objects_are_no_walls() -> void:
	wall.free()
	var other: CharacterMotor = spawn(&"enemy", Vector3(0, 0, -0.5))
	var crate: RigidBody3D = RigidBody3D.new()
	var target: StaticBody3D = StaticBody3D.new()
	target.add_child(SimEntity.new())
	for body: PhysicsBody3D in [other.body(), crate, target]:
		if body != other.body():
			other.body().position.x = 10.0
			var shape: CollisionShape3D = CollisionShape3D.new()
			shape.shape = BoxShape3D.new()
			(shape.shape as BoxShape3D).size = Vector3(2, 3, 1)
			body.add_child(shape)
			body.position = Vector3(0, 1.5, -0.6)
			add(body)
		place(Vector3(0, 0, 0.5))
		for i: int in 30:
			await play(1, TO_WALL)
			check(motor.state != &"climb", "climbs a %s" % body.get_class())
		body.position.z = -20.0


func test_slopes_up_to_the_limit_are_walked_and_steeper_ones_climbed() -> void:
	wall.free()
	for case: Array in [[44.0, &"ground"], [50.0, &"climb"]]:
		var slope: DemoBlock = block(Vector3.ZERO, Vector3(6, 1, 12), case[0])
		slope.position = -slope.basis.y * 0.5 + Vector3(0, 0, 0)
		place(Vector3(0, 0, 1.2))
		await play(60, TO_WALL)
		equal(motor.state, case[1], "%s degrees" % case[0])
		check(height() > 0.5, "%s degrees: height %f" % [case[0], height()])
		slope.free()


func test_stairs_are_walked() -> void:
	wall.free()
	for i: int in 10:
		block(Vector3(0, 0.15 * (i + 1), -0.2 - 0.25 * i), Vector3(4, 0.3 * (i + 1), 0.25))
	for i: int in 50:
		await play(1, TO_WALL)
		check(motor.state != &"climb", "climbs at %s" % at())
	check(height() > 2.0, str(at()))


func test_stops_at_the_side_and_turns_into_a_corner() -> void:
	await play(20, TO_WALL)
	await play(90, Vector2(1, 0))
	equal(motor.state, &"climb")
	check(at().x > 1.8 and at().x <= 2.0, str(at()))
	block(Vector3(-1.5, 2, 2), Vector3(1, 4, 6))
	await play(80, Vector2(-1, 0))
	equal(motor.state, &"climb")
	near(absf(motor.heading), PI / 2, 0.01, "faces the other wall")


func test_way_into_a_corner_between_two_walls_leads_up() -> void:
	block(Vector3(2.5, 2, 1), Vector3(1, 4, 6))
	for yaw: float in [-0.2, -0.4]:
		place(Vector3(1.4, 0, 0.6))
		await play(60, TO_WALL, 0, yaw)
		equal(motor.state, &"climb")
		check(height() > 1.0, "stays at %s with the view %s" % [at(), yaw])
	# After a jump into the corner, also with a way that points at both walls alike.
	for yaw: float in [-0.2, -0.7, -PI / 4, -0.9, -1.3]:
		place(Vector3(1.55, 1, 0.45))
		motor.grounded = false
		await play(40, TO_WALL, 0, yaw)
		equal(motor.state, &"climb")
		check(height() > 1.7, "stays at %s with the view %s" % [at(), yaw])


func test_corner_can_be_climbed_from_the_ground_at_every_slant() -> void:
	block(Vector3(-1.5, 2, 2), Vector3(1, 4, 6))
	for slanted: Vector2 in [Vector2(-1, -1), Vector2(-0.6, -1), Vector2(-1, -0.6)]:
		place(Vector3(-0.5, 0, 0.5))
		await play(70, slanted)
		check(height() > 1.2, "only at %s with %s" % [at(), slanted])
	# Along one wall it still walks.
	place(Vector3(0.0, 0, 0.5))
	await play(20, Vector2(1, -1))
	equal(motor.state, &"ground")
	check(at().x > 0.3, str(at()))


func test_next_wall_can_be_held_after_one_has_vanished() -> void:
	await play(40, TO_WALL)
	var before: float = height()
	block(Vector3(1.4, 2, 0.5), Vector3(2, 4, 4))
	wall.position.x = -20.0
	await play(40, Vector2(1, 0))
	equal(motor.state, &"climb")
	check(height() > before + 0.8, "hangs at %s" % at())


func test_slanted_way_beside_the_edge_takes_no_hold() -> void:
	var slanted: Vector2 = Vector2(-0.1, -1)
	place(Vector3(2.05, 0, 0.5))
	await play(30, slanted)
	check(at().x > 2.0, "not beside the wall any more: %s" % at())
	equal(motor.state, &"ground")
	await play(10, slanted, JUMP)
	check(height() > 0.5, "cannot jump")
	place(Vector3(2.05, 3, 0.4))
	motor.grounded = false
	await play(60, slanted)
	near(height(), 0.0, 0.01, "hangs in the air")


func test_goes_around_a_round_wall_without_leaving_it() -> void:
	var column: StaticBody3D = StaticBody3D.new()
	var holder: CollisionShape3D = CollisionShape3D.new()
	var shape: CylinderShape3D = CylinderShape3D.new()
	shape.radius = 1.5
	shape.height = 8.0
	holder.shape = shape
	column.add_child(holder)
	add(column)
	column.global_position = Vector3(10, 4, 0)
	motor.body().global_position = Vector3(10, 0, 1.95)
	await play(60, TO_WALL)
	equal(motor.state, &"climb")
	var turned: float = 0.0
	var last: float = PI / 2.0
	var farthest: float = 0.0
	for i: int in 900:
		var away: Vector3 = motor.body().global_position - column.global_position
		var angle: float = atan2(away.z, away.x)
		# To the right along the wall.
		await play(1, Vector2(away.z, -away.x).normalized())
		if motor.state != &"climb":
			break
		turned += absf(angle_difference(last, angle))
		last = angle
		farthest = maxf(farthest, Vector2(away.x, away.z).length())
	check(turned > TAU, "lost the wall after %d degrees in %s" % [rad_to_deg(turned), motor.state])
	check(farthest < 1.5 + 0.35 + 0.1, "%.2f m from the middle" % farthest)


func test_low_wall_is_climbed_over() -> void:
	wall.position.y = -1.1
	await play(40, TO_WALL)
	near(height(), 0.9, 0.03)
	check(motor.grounded)


func test_thin_walls_are_climbed_over() -> void:
	for thickness: float in [0.5, 0.1]:
		wall.size.z = thickness
		wall.position.z = -thickness / 2.0
		place(Vector3(0, 0, 0.5))
		var top: float = 0.0
		for i: int in 150:
			await play(1, TO_WALL)
			top = maxf(top, height() if motor.grounded else 0.0)
		near(top, 4.0, 0.03, "stands on a wall of %s m" % thickness)
		check(at().z < -0.5, "stays at a wall of %s m: %s" % [thickness, at()])


func test_steep_slopes_end_on_their_top() -> void:
	wall.free()
	for degrees: float in [50.0, 65.0, 80.0, 100.0]:
		var slope: DemoBlock = block(Vector3.ZERO, Vector3(6, 6, 0.4), degrees - 90.0)
		slope.position = Vector3(0, 1.2, 0) - slope.basis.z * 0.2 - slope.basis.y * 0.5
		var edge: Vector3 = slope.position + slope.basis.y * 3.0 + slope.basis.z * 0.2
		# Behind an overhang, so that it has no lip above the head.
		var roof: DemoBlock = block(Vector3(0, edge.y - 0.25, edge.z - (3.2 if degrees > 90.0 else 3.0)), Vector3(6, 0.5, 6))
		place(Vector3(0, 0, 3.0))
		for i: int in 400:
			await play(1, TO_WALL)
			if motor.grounded and height() > 1.0:
				break
		# The upper end of an overhanging slab is uneven.
		near(height(), edge.y, 0.1 if degrees > 90.0 else 0.03, "%s degrees" % degrees)
		slope.free()
		roof.free()


func test_no_room_on_top_ends_the_way_up() -> void:
	for cover: Array in [
		[Vector3(0, 5.5, -1.5), Vector3(4, 1, 3), "a low ceiling on top"],
		[Vector3(0, 5.0, 1.2), Vector3(4, 1, 2), "a ceiling above the character"],
	]:
		var added: DemoBlock = block(cover[0], cover[1])
		place(Vector3(0, 0, 0.5))
		await play(150, TO_WALL)
		equal(motor.state, &"climb", cover[2])
		check(height() > 1.5 and height() < 4.0, "%s: %f" % [cover[2], height()])
		var left: float = motor.stamina.value
		await play(30, TO_WALL)
		near(motor.stamina.value, left, 0.01, "pays for no way: " + cover[2])
		added.free()


func test_jump_leaps_up_once_per_press() -> void:
	await play(10, TO_WALL)
	var start: float = height()
	await play(21, Vector2.ZERO, JUMP)
	check(height() - start > 1.0, str(height() - start))
	var end: float = height()
	await play(20, Vector2.ZERO, JUMP)
	near(height(), end, 0.05)
	equal(events.count(&"wall_jumped"), 1)
	equal(events.count(&"jumped"), 0)
	near(motor.stamina.value, 100.0 - climb.settings.jump_cost - climb.settings.climb_cost / 6.0, 1.0)


func test_letting_go_falls_past_the_wall() -> void:
	await play(50, TO_WALL)
	var high: float = height()
	await play(1, TO_WALL, LET_GO)
	await play(18, TO_WALL)
	equal(motor.state, &"air")
	check(high - height() > 0.5)
	await play(12, TO_WALL)
	equal(motor.state, &"climb", "holds on again while still falling")


func test_stamina_limits_climbing_until_it_has_recovered() -> void:
	wall.size.y = 30.0
	motor.stamina.value = 12.0
	await play(30, TO_WALL)
	equal(motor.state, &"climb")
	var left: float = motor.stamina.value
	await play(90)
	equal(motor.stamina.value, left, "hanging still is no rest")
	while motor.state == &"climb":
		await play(1, TO_WALL)
	check(motor.stamina.is_exhausted and not motor.grounded)
	await play(60, TO_WALL)
	equal(motor.state, &"ground", "too tired to hold on again")
	while not motor.stamina.available():
		equal(motor.state, &"ground")
		await play(1, TO_WALL)
	await play(2, TO_WALL)
	equal(motor.state, &"climb")
	check(motor.stamina.value > motor.stamina.rested_at - 1.0)


func test_sprint_costs_stamina_only_while_moving() -> void:
	await play(60, Vector2.ZERO, SPRINT)
	equal(motor.stamina.value, 100.0)
	await play(60, -TO_WALL, SPRINT)
	near(motor.stamina.value, 100.0 - motor.settings.sprint_cost, 0.01)
	near(motor.velocity.z, motor.settings.sprint_speed)
	motor.stamina.value = 1.0
	await play(30, -TO_WALL, SPRINT)
	near(motor.velocity.z, motor.settings.walk_speed, 0.01, "too tired to sprint")


func test_vanished_wall_lets_the_character_fall() -> void:
	await play(40, TO_WALL)
	wall.free()
	await play(2, TO_WALL)
	equal(motor.state, &"air")


func test_climbs_without_stamina_component() -> void:
	motor.stamina = null
	await play(60, TO_WALL)
	equal(motor.state, &"climb")


func test_loading_at_any_tick_continues_the_same_way() -> void:
	# Up with a jump, sideways, letting go, up again and over the edge.
	wall.size.y = 12.0
	var ways: PackedStringArray = []
	for tick: int in 290:
		var twin: CharacterMotor = spawn(&"twin", Vector3.ZERO)
		for both: Array in [[motor, twin], [twin, motor]]:
			(both[0] as CharacterMotor).body().add_collision_exception_with((both[1] as CharacterMotor).body())
		twin.restore_state(JSON.parse_string(JSON.stringify(motor.export_state(), "", true, true)))
		var move: Vector2 = Vector2(1, 0) if tick in range(60, 80) else TO_WALL
		await play(1, move, (JUMP if tick in range(20, 25) else 0) | (LET_GO if tick == 90 else 0))
		check(twin.body().global_position.distance_to(at()) < 0.002, "tick %d: %s and %s" % [tick, twin.body().global_position, at()])
		equal(twin.state, motor.state, "tick %d" % tick)
		# Without full precision, because a number can change in its last digit on the way through JSON.
		equal(JSON.stringify(twin.export_state()["states"]), JSON.stringify(motor.export_state()["states"]), "tick %d" % tick)
		near(twin.stamina.value, motor.stamina.value, 0.0001)
		if ways.is_empty() or ways[-1] != motor.state:
			ways.append(motor.state)
		twin.body().free()
	equal(" ".join(ways), "ground climb air climb ground")
	check(at().x > 0.7, "no way to the side")
	near(height(), 8.0, 0.03, "arrived on top")


func test_fighter_climbs_only_when_it_is_free() -> void:
	var fighter: Fighter = spawn_fighter(Vector3(1, 0, 0.5))
	await play(2)
	await play(1, TO_WALL, EntityCommand.Action.ATTACK)
	equal(fighter.combat.act, CombatComponent.Act.ATTACK)
	await play(5, TO_WALL)
	equal(fighter.state, &"fight", "an attack at a wall is not cut short")
	while fighter.state != &"climb":
		await play(1, TO_WALL)
	await play(40, TO_WALL)
	fighter.combat.lose_health(INF, &"test", &"test")
	await play(90, TO_WALL)
	equal([fighter.state, fighter.grounded], [&"fight", true], "a defeated character climbs")
	near(fighter.body().global_position.y, 0.0, 0.02)


func test_fighter_can_still_fight_at_the_foot_of_a_wall() -> void:
	for action: int in [EntityCommand.Action.ATTACK, EntityCommand.Action.DODGE]:
		var fighter: Fighter = spawn_fighter(Vector3(1, 0, 0.5))
		await play(2)
		while fighter.state != &"climb":
			await play(1, TO_WALL)
		await play(1)
		equal(fighter.state, &"climb")
		await play(1, Vector2.ZERO, action)
		equal(fighter.state, &"fight", "action %d at the foot" % action)
		await play(90)
		equal([fighter.state, fighter.grounded], [&"ground", true])
		# The dodge has left the wall.
		fighter.body().global_position = Vector3(1, 0, 0.5)
		await play(50, TO_WALL)
		check(fighter.body().global_position.y > 0.5, "not on the wall")
		await play(1, Vector2.ZERO, action)
		await play(3)
		equal([fighter.state, fighter.combat.act], [&"climb", CombatComponent.Act.NONE], "action %d on the wall" % action)
		world.unregister(fighter.id)
		fighter.body().free()


func test_dodge_costs_stamina() -> void:
	var fighter: Fighter = spawn_fighter(Vector3(1, 0, 4))
	await play(2)
	await play(1, -TO_WALL, EntityCommand.Action.DODGE)
	equal(fighter.combat.act, CombatComponent.Act.DODGE)
	near(fighter.stamina.value, 100.0 - fighter.dodge.stamina_cost)
	await play(40)
	fighter.stamina.value = fighter.dodge.stamina_cost - 5.0
	fighter.stamina.hold()
	await play(1, -TO_WALL, EntityCommand.Action.DODGE)
	equal(fighter.combat.act, CombatComponent.Act.NONE, "too tired to dodge")


func test_hero_climbs_the_tower_of_the_demo() -> void:
	var main: Node = add((load("res://demo/main.tscn") as PackedScene).instantiate())
	await ticks(2)
	var hero: CharacterBody3D = main.get_node("Hero")
	var station: Node3D = main.get_node("Climbing")
	hero.global_position = station.global_position + Vector3(0, 0, 1)
	hero.reset_physics_interpolation()
	var commands: Array[EntityCommand] = []
	for i: int in 420:
		commands.append(EntityCommand.create(TO_WALL))
	var demo_world: SimWorld = main.get_node("World")
	demo_world.set_source(&"hero", ScriptedCommandSource.new(commands, demo_world.tick))
	var bar: StaminaBar = station.get_node("Hud/Stamina")
	await ticks(60)
	check(bar.visible and bar.value < bar.max_value, "no stamina shown")
	for i: int in 360:
		if hero.global_position.y > 7.9:
			break
		await ticks(1)
	await ticks(20)
	near(hero.global_position.y, 8.0, 0.05, "hero at %s" % hero.global_position)


func spawn_fighter(where: Vector3) -> Fighter:
	var fighter: Fighter = Fighter.new()
	fighter.combo = [AttackData.new()]
	fighter.dodge = DodgeData.new()
	spawn(&"fighter", where, fighter)
	return fighter


## The character can climb.
func spawn(id: StringName, where: Vector3 = Vector3.ZERO, made: CharacterMotor = CharacterMotor.new()) -> CharacterMotor:
	made.stamina = Stamina.new()
	made.add_child(made.stamina)
	made.add_state(ClimbState.new(ClimbSettings.new()))
	return super(id, where, made)


## Starts again on the ground.
func place(where: Vector3) -> void:
	motor.body().global_position = where
	motor.velocity = Vector3.ZERO
	motor.state = &""
	motor.grounded = true
	motor.stamina.value = motor.stamina.maximum
	motor.stamina.is_exhausted = false


func at() -> Vector3:
	return motor.body().global_position


func height() -> float:
	return at().y
